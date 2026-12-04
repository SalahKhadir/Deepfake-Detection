"""Compare full-frame and face-crop inference on the same decoded development media."""

import argparse
import csv
import hashlib
import json
import math
import platform
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import cast

import cv2
import numpy as np
from PIL import Image

from app.core.config import Settings
from app.inference.analysis import Classifier, analyze
from app.inference.detector import Detector
from app.inference.model_spec import ARTIFACTS, MODEL_NAME, MODEL_REVISION
from app.schemas.analysis import MediaType, Scores
from ml.evaluation.evaluate import THRESHOLD, read_manifest, summarize
from ml.evaluation.prepare_hidf import MANIFEST_FIELDS, sha256, write_csv

ARMS = ("full_frame", "face_crop")
MODALITIES = ("image", "video")
PADDING_PER_SIDE = 0.20
MIN_FACE_SIZE = (24, 24)
SCALE_FACTOR = 1.1
MIN_NEIGHBORS = 5
type Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Focus:
    candidates: int
    face_xywh: Box | None = None
    crop_ltrb: Box | None = None
    fallback_reason: str = ""


def select_focus(boxes: Sequence[Box], width: int, height: int) -> Focus:
    valid = [
        (x, y, w, h)
        for x, y, w, h in boxes
        if x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= width and y + h <= height
    ]
    if not valid:
        return Focus(0, fallback_reason="no_valid_face")
    x, y, w, h = min(
        valid,
        key=lambda box: (
            -box[2] * box[3],
            (2 * box[0] + box[2] - width) ** 2 + (2 * box[1] + box[3] - height) ** 2,
            box,
        ),
    )
    if max(w, h) > min(width, height):
        return Focus(
            len(valid), (x, y, w, h), fallback_reason="face_too_large_for_square"
        )
    side = min(width, height, math.ceil(max(w, h) * (1 + 2 * PADDING_PER_SIDE)))
    left = max(0, min(width - side, (2 * x + w - side) // 2))
    top = max(0, min(height - side, (2 * y + h - side) // 2))
    return Focus(len(valid), (x, y, w, h), (left, top, left + side, top + side))


class FaceLocator:
    def __init__(self) -> None:
        self.path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        self.cascade = cv2.CascadeClassifier(str(self.path))
        if self.cascade.empty():
            raise ValueError(f"Local OpenCV cascade could not be loaded: {self.path}")

    def locate(self, image: Image.Image) -> Focus:
        try:
            gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
            boxes = self.cascade.detectMultiScale(
                gray,
                scaleFactor=SCALE_FACTOR,
                minNeighbors=MIN_NEIGHBORS,
                minSize=MIN_FACE_SIZE,
            )
        except cv2.error:
            return Focus(0, fallback_reason="cascade_error")
        return select_focus(
            [cast(Box, tuple(map(int, box))) for box in boxes],
            image.width,
            image.height,
        )


@dataclass(frozen=True)
class FrameComparison:
    width: int
    height: int
    focus: Focus
    first_arm: str
    full: Scores
    crop: Scores
    full_seconds: float
    crop_seconds: float
    focus_seconds: float


class PairedClassifier:
    """Score both arms in production's decode callback and return the full-frame score."""

    def __init__(
        self, detector: Classifier, locator: FaceLocator, sample_index: int
    ) -> None:
        self.detector = detector
        self.locator = locator
        self.sample_index = sample_index
        self.frames: list[FrameComparison] = []
        self.callback_seconds = 0.0

    def timed_classify(self, image: Image.Image) -> tuple[Scores, float]:
        start = perf_counter()
        scores = self.detector.classify(image)
        return scores, perf_counter() - start

    def focused(self, image: Image.Image) -> tuple[Focus, Scores, float, float]:
        start = perf_counter()
        focus = self.locator.locate(image)
        if focus.crop_ltrb is None:
            focus_seconds = perf_counter() - start
            scores, inference_seconds = self.timed_classify(image)
        else:
            with image.crop(focus.crop_ltrb) as cropped:
                focus_seconds = perf_counter() - start
                scores, inference_seconds = self.timed_classify(cropped)
        return focus, scores, inference_seconds, focus_seconds

    def classify(self, image: Image.Image) -> Scores:
        started = perf_counter()
        if (self.sample_index + len(self.frames)) % 2:
            first_arm = "face_crop"
            focus, crop, crop_s, focus_s = self.focused(image)
            full, full_s = self.timed_classify(image)
        else:
            first_arm = "full_frame"
            full, full_s = self.timed_classify(image)
            focus, crop, crop_s, focus_s = self.focused(image)
        self.frames.append(
            FrameComparison(
                image.width,
                image.height,
                focus,
                first_arm,
                full,
                crop,
                full_s,
                crop_s,
                focus_s,
            )
        )
        self.callback_seconds += perf_counter() - started
        return full


SAMPLE_FIELDS = (
    *MANIFEST_FIELDS,
    "arm",
    "status",
    "prediction",
    "real_score",
    "fake_score",
    "frames_analyzed",
    "face_frames",
    "fallback_frames",
    "processing_time_ms",
    "inference_time_ms",
    "face_preprocessing_ms",
    "error",
)
FRAME_FIELDS = (
    "sample_id",
    "media_type",
    "ground_truth",
    "frame_index",
    "timestamp_seconds",
    "width",
    "height",
    "candidates",
    "face_xywh",
    "crop_ltrb",
    "fallback_reason",
    "first_arm",
    "full_real",
    "full_fake",
    "crop_real",
    "crop_fake",
    "delta_fake",
    "full_inference_ms",
    "crop_inference_ms",
    "face_preprocessing_ms",
)


def compare_sample(
    sample: dict[str, str],
    path: Path,
    detector: Classifier,
    locator: FaceLocator,
    settings: Settings,
    sample_index: int,
) -> tuple[list[dict], list[dict]]:
    media = cast(MediaType, sample["media_type"])
    classifier = PairedClassifier(detector, locator, sample_index)
    try:
        limit = (
            settings.image_max_bytes if media == "image" else settings.video_max_bytes
        )
        if not 0 < path.stat().st_size <= limit:
            raise ValueError("Media is empty or exceeds the backend byte limit")
        with path.open("rb") as source:
            start = perf_counter()
            full = analyze(source, media, classifier, settings)
            shared_s = max(0.0, perf_counter() - start - classifier.callback_seconds)
    except (OSError, RuntimeError, ValueError) as error:
        return [
            {**sample, "arm": arm, "status": "failed", "error": str(error)}
            for arm in ARMS
        ], []

    frames = classifier.frames
    timestamps = (
        [frame.timestamp_seconds for frame in full.frames]
        if media == "video"
        else [None]
    )
    recorded = []
    for index, (timestamp, frame) in enumerate(zip(timestamps, frames, strict=True)):
        recorded.append(
            {
                "sample_id": sample["sample_id"],
                "media_type": media,
                "ground_truth": sample["ground_truth"],
                "frame_index": index,
                "timestamp_seconds": timestamp,
                "width": frame.width,
                "height": frame.height,
                **asdict(frame.focus),
                "first_arm": frame.first_arm,
                "full_real": frame.full.real,
                "full_fake": frame.full.fake,
                "crop_real": frame.crop.real,
                "crop_fake": frame.crop.fake,
                "delta_fake": frame.crop.fake - frame.full.fake,
                "full_inference_ms": 1000 * frame.full_seconds,
                "crop_inference_ms": 1000 * frame.crop_seconds,
                "face_preprocessing_ms": 1000 * frame.focus_seconds,
            }
        )
    b = Scores(
        real=mean(f.crop.real for f in frames), fake=mean(f.crop.fake for f in frames)
    )
    full_s = sum(f.full_seconds for f in frames)
    crop_s = sum(f.crop_seconds for f in frames)
    focus_s = sum(f.focus_seconds for f in frames)
    stats = {
        **sample,
        "status": "ok",
        "frames_analyzed": full.frames_analyzed,
        "face_frames": sum(f.focus.face_xywh is not None for f in frames),
        "fallback_frames": sum(bool(f.focus.fallback_reason) for f in frames),
    }
    return [
        {
            **stats,
            "arm": "full_frame",
            "prediction": full.prediction,
            "real_score": full.scores.real,
            "fake_score": full.scores.fake,
            "processing_time_ms": round(1000 * (shared_s + full_s)),
            "inference_time_ms": round(1000 * full_s),
            "face_preprocessing_ms": 0,
        },
        {
            **stats,
            "arm": "face_crop",
            "prediction": "fake" if b.fake >= THRESHOLD else "real",
            "real_score": b.real,
            "fake_score": b.fake,
            "processing_time_ms": round(1000 * (shared_s + crop_s + focus_s)),
            "inference_time_ms": round(1000 * crop_s),
            "face_preprocessing_ms": round(1000 * focus_s),
        },
    ], recorded


def compare_metrics(samples: list[dict], frames: list[dict]) -> dict:
    report = {}
    for media in MODALITIES:
        rows = [row for row in samples if row["media_type"] == media]
        selected = [frame for frame in frames if frame["media_type"] == media]
        pairs = defaultdict(dict)
        for row in rows:
            if row["status"] == "ok":
                pairs[row["sample_id"]][row["arm"]] = (
                    row["prediction"] == row["ground_truth"]
                )
        changes = Counter(
            (pair["full_frame"], pair["face_crop"]) for pair in pairs.values()
        )
        fallbacks = Counter(
            f["fallback_reason"] for f in selected if f["fallback_reason"]
        )
        detected = sum(frame["face_xywh"] is not None for frame in selected)
        cropped = sum(frame["crop_ltrb"] is not None for frame in selected)
        per_label = {}
        for label in ("real", "fake"):
            deltas = [f["delta_fake"] for f in selected if f["ground_truth"] == label]
            per_label[label] = {
                "frames": len(deltas),
                "mean_delta_fake": mean(deltas) if deltas else None,
                "increased": sum(d > 0 for d in deltas),
                "decreased": sum(d < 0 for d in deltas),
                "unchanged": sum(d == 0 for d in deltas),
            }
        report[media] = {
            **{arm: summarize([r for r in rows if r["arm"] == arm]) for arm in ARMS},
            "paired": {
                "both_correct": changes[True, True],
                "both_wrong": changes[False, False],
                "corrected": changes[False, True],
                "degraded": changes[True, False],
            },
            "face": {
                "frames": len(selected),
                "detected_frames": detected,
                "coverage": detected / len(selected) if selected else None,
                "cropped_frames": cropped,
                "effective_crop_frames": sum(
                    bool(
                        f["crop_ltrb"]
                        and f["crop_ltrb"] != (0, 0, f["width"], f["height"])
                    )
                    for f in selected
                ),
                "fallback_frames": sum(fallbacks.values()),
                "fallback_rate": sum(fallbacks.values()) / len(selected)
                if selected
                else None,
                "fallback_reasons": dict(fallbacks),
            },
            "per_frame_score_changes": per_label,
        }
    return report


def verify_provenance(
    samples: list[tuple[dict[str, str], Path]], provenance: Path
) -> None:
    with provenance.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, strict=True))
    by_id = {row["sample_id"]: row for row in rows}
    if len(by_id) != len(rows) or len(by_id) != len(samples):
        raise ValueError("Provenance must cover each selected sample exactly once")
    for sample, path in samples:
        row = by_id.get(sample["sample_id"], {})
        if any(row.get(field) != value for field, value in sample.items()):
            raise ValueError(
                f"Provenance label or path mismatch: {sample['sample_id']}"
            )
        if sha256(path) != row.get("sample_sha256"):
            raise ValueError(f"Provenance SHA-256 mismatch: {sample['sample_id']}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--dataset-root", required=True, type=Path)
    parser.add_argument("--models-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--split", default="development")
    args = parser.parse_args(argv)
    try:
        output = args.output_dir
        if output.exists() or output.is_symlink():
            raise ValueError(f"Output directory already exists: {output}")
        manifest = args.manifest.read_bytes()
        selected = read_manifest(
            manifest, args.dataset_root.resolve(strict=True), args.split
        )
        provenance = args.dataset_root / "provenance.csv"
        verify_provenance(selected, provenance)
        settings = Settings(models_dir=args.models_dir.resolve(strict=True))
        detector = Detector(settings.models_dir, settings.inference_threads)
        cv2.setNumThreads(1)
        locator = FaceLocator()
        with Image.new("RGB", (224, 224)) as warmup:
            locator.locate(warmup)
            detector.classify(warmup)
        rows: list[dict] = []
        frames: list[dict] = []
        for index, (sample, path) in enumerate(selected):
            pair, recorded = compare_sample(
                sample, path, detector, locator, settings, index
            )
            rows.extend(pair)
            frames.extend(recorded)
        metrics = {
            "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
            "provenance_sha256": sha256(provenance),
            "split": args.split,
            "positive_class": "fake",
            "confusion_matrix_labels": ["real", "fake"],
            "threshold": THRESHOLD,
            "video_aggregation": "mean_frame_scores",
            "model": {
                "name": MODEL_NAME,
                "revision": MODEL_REVISION,
                "weights_sha256": ARTIFACTS["model.safetensors"][1],
            },
            "face_detector": {
                "cascade": locator.path.name,
                "sha256": sha256(locator.path),
                "scale_factor": SCALE_FACTOR,
                "min_neighbors": MIN_NEIGHBORS,
                "min_face_size": MIN_FACE_SIZE,
                "padding_per_side": PADDING_PER_SIDE,
            },
            "settings": settings.model_dump(exclude={"models_dir"}),
            "runtime": {
                "python": platform.python_version(),
                "opencv": cv2.__version__,
                **{name: version(name) for name in ("torch", "transformers", "pillow")},
            },
            "timing": "Shared production decode/orchestration plus measured arm callback work; one synthetic warmup.",
            "metrics": compare_metrics(rows, frames),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as temp:
            stage = Path(temp) / "comparison"
            stage.mkdir()
            write_csv(stage / "predictions.csv", SAMPLE_FIELDS, rows)
            write_csv(stage / "frames.csv", FRAME_FIELDS, frames)
            (stage / "metrics.json").write_text(
                json.dumps(metrics, indent=2, sort_keys=True, allow_nan=False) + "\n",
                encoding="utf-8",
            )
            if output.exists() or output.is_symlink():
                raise ValueError(f"Output directory already exists: {output}")
            stage.rename(output)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    return 0 if frames else 1


if __name__ == "__main__":
    raise SystemExit(main())
