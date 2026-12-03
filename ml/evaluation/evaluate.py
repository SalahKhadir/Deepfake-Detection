"""Run the pinned backend detector against a local evaluation manifest."""

import argparse
import csv
import hashlib
import io
import json
import platform
import stat
from collections.abc import Sequence
from importlib.metadata import version
from math import ceil
from pathlib import Path, PurePosixPath
from statistics import mean, median
from tempfile import TemporaryDirectory
from typing import cast

from app.core.config import Settings
from app.inference.analysis import Classifier, analyze
from app.inference.detector import Detector
from app.inference.model_spec import (
    ARTIFACTS,
    MODEL_ARCHITECTURE,
    MODEL_NAME,
    MODEL_REVISION,
)
from app.schemas.analysis import MediaType

type PredictionRow = dict[str, str | float | int]

REQUIRED_FIELDS = (
    "sample_id",
    "relative_path",
    "media_type",
    "ground_truth",
    "source",
    "split",
)
TIMING_FIELDS = ("processing_time_ms", "inference_time_ms")
PREDICTION_FIELDS = (
    *REQUIRED_FIELDS,
    "group_id",
    "status",
    "prediction",
    "real_score",
    "fake_score",
    "frames_analyzed",
    *TIMING_FIELDS,
    "error_type",
    "error",
)
LABELS = ("real", "fake")
MEDIA_TYPES = ("image", "video")
THRESHOLD = 0.5  # Matches the decision in app.inference.analysis.analyze.
EVALUATION_SETTINGS = {
    "image_max_bytes",
    "image_max_pixels",
    "video_max_bytes",
    "video_max_seconds",
    "video_max_frames",
    "video_max_pixels",
    "inference_threads",
}


def dataset_path(root: Path, relative_path: str) -> Path:
    path = PurePosixPath(relative_path)
    if (
        not path.parts
        or path.is_absolute()
        or ".." in path.parts
        or any(part.endswith((".", " ")) for part in path.parts)
        or any(character in relative_path for character in ("\\", ":", "\x00"))
    ):
        raise ValueError("relative_path must be a dataset-relative POSIX file path")
    resolved = root.joinpath(*path.parts).resolve()
    if resolved == root or not resolved.is_relative_to(root):
        raise ValueError("relative_path resolves outside the dataset or to its root")
    return resolved


def read_manifest(
    data: bytes, root: Path, split: str
) -> list[tuple[dict[str, str], Path]]:
    reader = csv.DictReader(
        io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True
    )
    headers = reader.fieldnames or []
    if not all(headers) or len(set(headers)) != len(headers):
        raise ValueError("manifest headers must be nonempty and unique")
    missing = sorted(set(REQUIRED_FIELDS).difference(headers))
    if missing:
        raise ValueError(f"missing manifest columns: {', '.join(missing)}")

    selected = []
    seen_ids: set[str] = set()
    seen_paths: dict[Path, int] = {}
    group_splits: dict[str, str] = {}
    for row in reader:
        line = f"manifest line {reader.line_num}"
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{line}: wrong number of fields")
        sample = {field: row[field].strip() for field in REQUIRED_FIELDS}
        for field, value in sample.items():
            if not value:
                raise ValueError(f"{line}: {field} is required")
        if sample["sample_id"] in seen_ids:
            raise ValueError(f"{line}: duplicate sample_id {sample['sample_id']!r}")
        seen_ids.add(sample["sample_id"])
        sample["media_type"] = sample["media_type"].lower()
        sample["ground_truth"] = sample["ground_truth"].lower()
        if sample["media_type"] not in MEDIA_TYPES:
            raise ValueError(f"{line}: media_type must be image or video")
        if sample["ground_truth"] not in LABELS:
            raise ValueError(f"{line}: ground_truth must be real or fake")
        group_id = row.get("group_id", "").strip()
        sample["group_id"] = group_id
        try:
            path = dataset_path(root, sample["relative_path"])
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError(f"{line}: {error}") from error
        if path in seen_paths:
            raise ValueError(
                f"{line}: duplicate resolved media path {sample['relative_path']!r} "
                f"(first used on line {seen_paths[path]})"
            )
        seen_paths[path] = reader.line_num
        row_split = sample["split"]
        if group_id:
            first_split = group_splits.setdefault(group_id, row_split)
            if row_split != first_split:
                raise ValueError(
                    f"{line}: group_id {group_id!r} appears in multiple splits "
                    f"({first_split!r} and {row_split!r})"
                )
        if row_split == split:
            selected.append((sample, path))
    if not selected:
        raise ValueError(f"manifest has no samples for split {split!r}")
    return selected


def evaluate_sample(
    sample: dict[str, str], path: Path, detector: Classifier, settings: Settings
) -> PredictionRow:
    media_type = cast(MediaType, sample["media_type"])
    limit = (
        settings.image_max_bytes if media_type == "image" else settings.video_max_bytes
    )
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
            raise ValueError("media must be a nonempty regular file")
        if info.st_size > limit:
            raise ValueError(f"media exceeds the {limit}-byte limit")
        with path.open("rb") as source:
            result = analyze(source, media_type, detector, settings)
    except (OSError, RuntimeError, ValueError) as error:
        detail = (
            (error.strerror or str(error)) if isinstance(error, OSError) else str(error)
        )
        return {
            **sample,
            "status": "failed",
            "error_type": type(error).__name__,
            "error": detail,
        }
    return {
        **sample,
        "status": "ok",
        "prediction": result.prediction,
        "real_score": result.scores.real,
        "fake_score": result.scores.fake,
        "frames_analyzed": result.frames_analyzed,
        "processing_time_ms": result.processing_time_ms,
        "inference_time_ms": result.inference_time_ms,
    }


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def latency_stats(values: Sequence[int]) -> dict[str, int | float | None]:
    if not values:
        return dict.fromkeys(("mean", "median", "min", "max", "p95"))
    ordered = sorted(values)
    return {
        "mean": mean(ordered),
        "median": median(ordered),
        "min": ordered[0],
        "max": ordered[-1],
        "p95": ordered[ceil(0.95 * len(ordered)) - 1],
    }


def summarize(rows: Sequence[PredictionRow]) -> dict:
    successful = [row for row in rows if row["status"] == "ok"]
    pairs = [(row["ground_truth"], row["prediction"]) for row in successful]
    tp = pairs.count(("fake", "fake"))
    tn = pairs.count(("real", "real"))
    fp = pairs.count(("real", "fake"))
    fn = pairs.count(("fake", "real"))
    evaluated = len(pairs)
    return {
        "attempted": len(rows),
        "evaluated": evaluated,
        "failed": len(rows) - evaluated,
        "coverage": ratio(evaluated, len(rows)),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "accuracy": ratio(tp + tn, evaluated),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "latency": {
            field: latency_stats([cast(int, row[field]) for row in successful])
            for field in TIMING_FIELDS
        },
    }


def write_reports(output_dir: Path, rows: list[PredictionRow], metrics: dict) -> None:
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir.parent) as temp_dir:
        reports = Path(temp_dir) / "reports"
        reports.mkdir()
        with (reports / "predictions.csv").open(
            "w", encoding="utf-8", newline=""
        ) as file:
            writer = csv.DictWriter(
                file, fieldnames=PREDICTION_FIELDS, lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        (reports / "metrics.json").write_text(
            json.dumps(metrics, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        if output_dir.exists() or output_dir.is_symlink():
            raise FileExistsError(f"output directory already exists: {output_dir}")
        reports.rename(output_dir)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--dataset-root", required=True, type=Path)
    parser.add_argument("--models-dir", required=True, type=Path)
    parser.add_argument(
        "--output-dir", required=True, type=Path, help="new report directory"
    )
    parser.add_argument(
        "--split", default="test", help="exact split to evaluate (default: test)"
    )
    args = parser.parse_args(argv)

    try:
        root = args.dataset_root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("dataset root must be a directory")
        if args.output_dir.exists() or args.output_dir.is_symlink():
            raise FileExistsError(f"output directory already exists: {args.output_dir}")
        manifest = args.manifest.read_bytes()
        samples = read_manifest(manifest, root, args.split)
        settings = Settings(models_dir=args.models_dir.resolve(strict=True))
        detector = Detector(settings.models_dir, settings.inference_threads)
        rows = [
            evaluate_sample(sample, path, detector, settings)
            for sample, path in samples
        ]
        metrics = {
            "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
            "split": args.split,
            "model": {
                "name": MODEL_NAME,
                "architecture": MODEL_ARCHITECTURE,
                "revision": MODEL_REVISION,
                "weights_sha256": ARTIFACTS["model.safetensors"][1],
            },
            "positive_class": "fake",
            "threshold": THRESHOLD,
            "confusion_matrix_labels": LABELS,
            "device": "cpu",
            "video_aggregation": "mean_frame_scores",
            "settings": settings.model_dump(include=EVALUATION_SETTINGS),
            "runtime": {
                "python": platform.python_version(),
                **{name: version(name) for name in ("torch", "transformers", "pillow")},
            },
            "metrics": {
                media_type: summarize(
                    [row for row in rows if row["media_type"] == media_type]
                )
                for media_type in MEDIA_TYPES
            },
        }
        write_reports(args.output_dir, rows, metrics)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    return 0 if any(row["status"] == "ok" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
