"""Compare the pinned ViT and GenD on the same decoded HiDF development media."""

import argparse
import csv
import json
import platform
import resource
import subprocess
from collections import Counter
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import cast

import cv2
import torch
from PIL import Image

from app.core.config import Settings
from app.inference.analysis import Classifier, analyze
from app.inference.detector import Detector
from app.inference.model_spec import ARTIFACTS as VIT_ARTIFACTS
from app.inference.model_spec import MODEL_NAME, MODEL_REVISION
from app.schemas.analysis import MediaType, Scores
from ml.evaluation import gend
from ml.evaluation.compare_face_crop import verify_provenance
from ml.evaluation.evaluate import THRESHOLD, ratio, read_manifest, summarize
from ml.evaluation.prepare_hidf import MANIFEST_FIELDS, sha256, write_csv

ARMS = ("vit_full", "vit_aligned", "gend_aligned")
PREDICTION_FIELDS = (
    *MANIFEST_FIELDS,
    "arm",
    "status",
    "prediction",
    "real_score",
    "fake_score",
    "frames_analyzed",
    "processing_time_ms",
    "inference_time_ms",
    "error",
)
FRAME_FIELDS = (
    "sample_id",
    "ground_truth",
    "frame_index",
    "timestamp_seconds",
    "face_xywh",
    "landmarks",
    "face_confidence",
    "aligned_side",
    "fallback_reason",
    "alignment_ms",
    "first_arm",
    *(f"{arm}_{field}" for arm in ARMS for field in ("fake", "inference_ms")),
)
MAX_PEAK_RSS_MIB = 4096
EXPECTED = {"image": 24, "video": 12}


def peak_rss_mib() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def check_memory() -> None:
    if peak_rss_mib() > MAX_PEAK_RSS_MIB:
        raise ValueError(f"Process peak RSS exceeded the {MAX_PEAK_RSS_MIB} MiB budget")


class Comparison(Classifier):
    def __init__(
        self,
        vit: Classifier,
        candidate: Classifier,
        locator: gend.YuNet,
        sample_index: int,
    ) -> None:
        self.models = (vit, vit, candidate)
        self.locator = locator
        self.sample_index = sample_index
        self.frames: list[dict] = []
        self.scores: list[dict[str, Scores]] = []
        self.callback_seconds = 0.0

    def classify(self, image: Image.Image) -> Scores:
        start = perf_counter()
        face = self.locator.locate(image)
        cv2.setRNGSeed(0)
        crop = gend.align_face(image, face) if face is not None else None
        row = {
            "face_xywh": face.box if face else None,
            "landmarks": face.landmarks if face else None,
            "face_confidence": face.confidence if face else None,
            "aligned_side": crop.width if crop else None,
            "fallback_reason": "no_face"
            if face is None
            else "invalid_alignment"
            if crop is None
            else "",
            "alignment_ms": 1000 * (perf_counter() - start),
        }
        first = (self.sample_index + len(self.frames)) % len(ARMS)
        row["first_arm"] = ARMS[first]
        scores = {}
        try:
            for offset in range(len(ARMS)):
                index = (first + offset) % len(ARMS)
                arm = ARMS[index]
                pixels = crop if index and crop is not None else image
                tick = perf_counter()
                scores[arm] = self.models[index].classify(pixels)
                row[f"{arm}_inference_ms"] = 1000 * (perf_counter() - tick)
                row[f"{arm}_fake"] = scores[arm].fake
        finally:
            if crop is not None:
                crop.close()
        self.scores.append(scores)
        self.frames.append(row)
        self.callback_seconds += perf_counter() - start
        return scores["vit_full"]


def compare_sample(
    sample: dict[str, str], path: Path, callback: Comparison, settings: Settings
) -> tuple[list[dict], list[dict]]:
    media = cast(MediaType, sample["media_type"])
    try:
        limit = (
            settings.image_max_bytes if media == "image" else settings.video_max_bytes
        )
        if not 0 < path.stat().st_size <= limit:
            raise ValueError("Media is empty or exceeds the backend byte limit")
        with path.open("rb") as source:
            start = perf_counter()
            control = analyze(source, media, callback, settings)
            shared_ms = max(
                0.0, 1000 * (perf_counter() - start - callback.callback_seconds)
            )
    except (OSError, ValueError) as error:
        return [
            {**sample, "arm": arm, "status": "failed", "error": str(error)}
            for arm in ARMS
        ], []

    timestamps = (
        [frame.timestamp_seconds for frame in control.frames]
        if media == "video"
        else [None]
    )
    frames = [
        {
            **frame,
            "sample_id": sample["sample_id"],
            "ground_truth": sample["ground_truth"],
            "frame_index": index,
            "timestamp_seconds": timestamp,
        }
        for index, (timestamp, frame) in enumerate(
            zip(timestamps, callback.frames, strict=True)
        )
    ]
    alignment_ms = sum(frame["alignment_ms"] for frame in frames)
    predictions = []
    for index, arm in enumerate(ARMS):
        real = mean(scores[arm].real for scores in callback.scores)
        fake = mean(scores[arm].fake for scores in callback.scores)
        prediction = "fake" if fake >= THRESHOLD else "real"
        if index == 0 and (
            fake != control.scores.fake or prediction != control.prediction
        ):
            raise RuntimeError("Control diverged from production aggregation")
        inference_ms = sum(frame[f"{arm}_inference_ms"] for frame in frames)
        predictions.append(
            {
                **sample,
                "arm": arm,
                "status": "ok",
                "prediction": prediction,
                "real_score": real,
                "fake_score": fake,
                "frames_analyzed": len(frames),
                "processing_time_ms": round(
                    shared_ms + inference_ms + (alignment_ms if index else 0)
                ),
                "inference_time_ms": round(inference_ms),
            }
        )
    return predictions, frames


def auroc(rows: Sequence[dict]) -> float | None:
    """Exact Mann–Whitney AUROC for a small corpus; tied scores count half."""
    real = [row["fake_score"] for row in rows if row["ground_truth"] == "real"]
    fake = [row["fake_score"] for row in rows if row["ground_truth"] == "fake"]
    if not real or not fake:
        return None
    return mean((pos > neg) + 0.5 * (pos == neg) for pos in fake for neg in real)


def report_metrics(rows: list[dict], frames: list[dict]) -> dict:
    arms = {}
    for arm in ARMS:
        selected = [row for row in rows if row["arm"] == arm]
        metrics = summarize(selected)
        metrics["auroc"] = auroc([row for row in selected if row["status"] == "ok"])
        metrics["false_positive_rate"] = ratio(
            metrics["fp"], metrics["fp"] + metrics["tn"]
        )
        metrics["false_negative_rate"] = ratio(
            metrics["fn"], metrics["fn"] + metrics["tp"]
        )
        arms[arm] = metrics
    fallback = Counter(
        row["fallback_reason"] for row in frames if row["fallback_reason"]
    )
    return {
        "arms": arms,
        "face": {
            "frames": len(frames),
            "detected": sum(row["face_xywh"] is not None for row in frames),
            "detection_coverage": ratio(
                sum(row["face_xywh"] is not None for row in frames), len(frames)
            ),
            "aligned": sum(row["aligned_side"] is not None for row in frames),
            "fallback": sum(fallback.values()),
            "fallback_rate": ratio(sum(fallback.values()), len(frames)),
            "fallback_reasons": dict(fallback),
        },
    }


def parity_on_sample(
    sample: dict[str, str],
    path: Path,
    candidate: gend.GenDClassifier,
    locator: gend.YuNet,
    settings: Settings,
) -> list[dict]:
    class ReferenceCheck:
        def __init__(self) -> None:
            self.results: list[dict] = []

        def classify(self, image: Image.Image) -> Scores:
            face = locator.locate(image)
            cv2.setRNGSeed(0)
            crop = gend.align_face(image, face) if face is not None else None
            try:
                self.results.append(
                    {
                        "sample_id": sample["sample_id"],
                        "frame_index": len(self.results),
                        "used_alignment": crop is not None,
                        **candidate.parity(crop if crop is not None else image),
                    }
                )
            finally:
                if crop is not None:
                    crop.close()
            return Scores(real=0.5, fake=0.5)

    check = ReferenceCheck()
    with path.open("rb") as source:
        analyze(source, cast(MediaType, sample["media_type"]), check, settings)
    return check.results


def write_reports(
    output: Path, predictions: list[dict], frames: list[dict], metrics: dict
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "reports"
        stage.mkdir()
        write_csv(stage / "predictions.csv", PREDICTION_FIELDS, predictions)
        write_csv(stage / "frames.csv", FRAME_FIELDS, frames)
        (stage / "metrics.json").write_text(
            json.dumps(metrics, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        if output.exists() or output.is_symlink():
            raise ValueError(f"Output directory already exists: {output}")
        stage.rename(output)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--dataset-root", required=True, type=Path)
    parser.add_argument("--models-dir", required=True, type=Path)
    parser.add_argument("--media-type", required=True, choices=tuple(EXPECTED))
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--smoke", action="store_true", help="Check parity on one pair per modality"
    )
    args = parser.parse_args(argv)
    try:
        if args.output_dir.exists() or args.output_dir.is_symlink():
            raise ValueError(f"Output directory already exists: {args.output_dir}")
        dataset = args.dataset_root.resolve(strict=True)
        manifest = read_manifest(args.manifest.read_bytes(), dataset, "development")
        provenance = dataset / "provenance.csv"
        verify_provenance(manifest, provenance)
        selected = [
            (sample, path)
            for sample, path in manifest
            if sample["media_type"] == args.media_type
        ]
        per_class = EXPECTED[args.media_type] // 2
        if Counter(sample["ground_truth"] for sample, _ in selected) != {
            "real": per_class,
            "fake": per_class,
        }:
            raise ValueError("Unexpected development corpus counts")
        if args.smoke:
            pair_group = selected[0][0]["group_id"]
            selected = [
                (sample, path)
                for sample, path in selected
                if sample["group_id"] == pair_group
            ]
            if Counter(sample["ground_truth"] for sample, _ in selected) != {
                "real": 1,
                "fake": 1,
            }:
                raise ValueError(
                    "Expected a single verified real/fake pair for the smoke run"
                )

        settings = Settings(models_dir=args.models_dir.resolve(strict=True))
        directory = settings.models_dir / "artifacts" / "gend-ab"
        torch.set_num_threads(settings.inference_threads)
        cv2.setNumThreads(1)
        load_ms = {}
        start = perf_counter()
        gend.verify_artifacts(directory)
        load_ms["gend_and_yunet_artifact_verification"] = 1000 * (
            perf_counter() - start
        )
        start = perf_counter()
        vit = Detector(settings.models_dir, settings.inference_threads)
        load_ms["vit_with_artifact_verification"] = 1000 * (perf_counter() - start)
        start = perf_counter()
        candidate = gend.GenDClassifier(directory, with_reference=args.smoke)
        load_ms["gend"] = 1000 * (perf_counter() - start)
        start = perf_counter()
        locator = gend.YuNet(directory / gend.YUNET_FILE)
        load_ms["yunet"] = 1000 * (perf_counter() - start)
        check_memory()
        with Image.new("RGB", (224, 224)) as blank:
            vit.classify(blank)
            candidate.classify(blank)
            locator.locate(blank)
        rows: list[dict] = []
        frames: list[dict] = []
        parity: list[dict] = []
        if args.smoke:
            for sample, path in selected:
                parity.extend(
                    parity_on_sample(sample, path, candidate, locator, settings)
                )
            with Image.new("RGB", (221, 163), (20, 120, 220)) as non_square:
                parity.append(
                    {"sample_id": "synthetic_rgb", **candidate.parity(non_square)}
                )
            if not any(row.get("used_alignment") for row in parity):
                raise ValueError("No aligned face in smoke parity checks")
            check_memory()
        for index, (sample, path) in enumerate(selected):
            pair, observations = compare_sample(
                sample,
                path,
                Comparison(vit, candidate, locator, index),
                settings,
            )
            rows.extend(pair)
            frames.extend(observations)
            check_memory()
        if args.smoke and any(row["status"] != "ok" for row in rows):
            raise ValueError("A smoke sample failed to score in all three arms")
        ffmpeg = subprocess.check_output(
            ["ffmpeg", "-version"], text=True
        ).splitlines()[0]
        metrics = {
            "media_type": args.media_type,
            "mode": "smoke" if args.smoke else "development",
            "manifest_sha256": sha256(args.manifest),
            "provenance_sha256": sha256(provenance),
            "threshold": THRESHOLD,
            "label_order": gend.LABELS,
            "aggregation": "mean_frame_scores",
            "vit": {
                "name": MODEL_NAME,
                "revision": MODEL_REVISION,
                "weights_sha256": VIT_ARTIFACTS["model.safetensors"][1],
            },
            "gend": {
                "revision": gend.GEND_REVISION,
                "clip_config_revision": gend.CLIP_REVISION,
            },
            "yunet": {
                "revision": gend.YUNET_REVISION,
                "score_threshold": gend.FACE_THRESHOLD,
                "nms_threshold": gend.FACE_NMS,
                "face_scale": gend.FACE_SCALE,
                "max_detect_side": gend.MAX_DETECT_SIDE,
                "max_aligned_side": gend.MAX_ALIGNED_SIDE,
            },
            "experimental_artifacts": {
                name: {"bytes": size, "sha256": digest}
                for name, (size, digest) in gend.ARTIFACTS.items()
            },
            "load_ms": load_ms,
            "parity": parity,
            "peak_process_rss_mib": peak_rss_mib(),
            "settings": settings.model_dump(exclude={"models_dir"}),
            "runtime": {
                "python": platform.python_version(),
                "opencv": cv2.__version__,
                "ffmpeg": ffmpeg,
                **{
                    name: version(name)
                    for name in (
                        "torch",
                        "torchvision",
                        "transformers",
                        "pillow",
                        "safetensors",
                    )
                },
            },
            "timing": "Linux process RSS includes both classifiers. Processing includes shared decode and per-arm work.",
            **report_metrics(rows, frames),
        }
        write_reports(args.output_dir, rows, frames, metrics)
    except (
        OSError,
        ValueError,
        csv.Error,
        RuntimeError,
        AssertionError,
        cv2.error,
    ) as error:
        parser.error(str(error))
    return 0 if frames else 1


if __name__ == "__main__":
    raise SystemExit(main())
