"""Run the frozen comparative callback on the verified confirmation manifest."""

import argparse
import json
import platform
import subprocess
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import cv2
import torch
from PIL import Image

from app.core.config import Settings
from app.inference.detector import Detector
from app.inference.model_spec import ARTIFACTS as VIT_ARTIFACTS
from app.inference.model_spec import MODEL_NAME, MODEL_REVISION
from ml.evaluation import compare_gend as comparison
from ml.evaluation import gend
from ml.evaluation.compare_face_crop import verify_provenance
from ml.evaluation.evaluate import THRESHOLD, read_manifest
from ml.evaluation.prepare_hidf import sha256

WORKSPACE = Path("/workspace")
REPORT = Path("/reports")
DATASET = WORKSPACE / "datasets/processed/hidf-v1/gend-confirm-01-reviewed"
PROTOCOL_HASH = "b992e8aeca85e960e446d5887c8d9284cea49ef4e43f8b975e5349ced0cdebb2"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def criteria(candidate, limits):
    recall = candidate["recall"]
    fpr = candidate["false_positive_rate"]
    p95_ms = candidate["latency"]["processing_time_ms"]["p95"]
    checks = {
        "fake_recall": {
            "observed": recall,
            "minimum": limits["fake_recall_min"],
            "pass": recall is not None and recall >= limits["fake_recall_min"],
        },
        "false_positive_rate": {
            "observed": fpr,
            "maximum": limits["fpr_max"],
            "pass": fpr is not None and fpr <= limits["fpr_max"],
        },
        "cpu_processing_p95_ms": {
            "observed": p95_ms,
            "maximum": limits["processing_p95_ms_max"],
            "pass": p95_ms is not None and p95_ms <= limits["processing_p95_ms_max"],
        },
        "completeness": {
            "observed": candidate["evaluated"],
            "required": candidate["attempted"],
            "pass": candidate["failed"] == 0 and candidate["evaluated"] > 0,
        },
    }
    return {
        "checks": checks,
        "pass_all": all(check["pass"] for check in checks.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media-type", required=True, choices=("image", "video"))
    parser.add_argument("--lock-sha256", required=True)
    args = parser.parse_args()
    output = REPORT / "confirmation" / args.media_type
    require(not output.exists() and not output.is_symlink(), "Results must be fresh")
    protocol = REPORT / "preregistration.json"
    require(sha256(protocol) == PROTOCOL_HASH, "Preregistration changed")
    plan = json.loads(protocol.read_text(encoding="utf-8"))
    for relative, digest in plan["frozen_source_sha256"].items():
        require(
            sha256(WORKSPACE / relative) == digest, f"Frozen source changed: {relative}"
        )
    lock = REPORT / "reviewed-dataset-lock.json"
    require(sha256(lock) == args.lock_sha256, "Dataset lock changed")
    verified = json.loads(lock.read_text(encoding="utf-8"))
    require(
        verified["eligible_for_inference"] and verified["media_count"] == 80,
        "No complete confirmation dataset is approved by the preparation gate",
    )
    require(
        verified["protocol_sha256"] == PROTOCOL_HASH,
        "Dataset lock refers to a different protocol",
    )
    require(
        sha256(REPORT / "visual-exclusions.json")
        == verified["visual_exclusions_sha256"],
        "Visual exclusions changed",
    )
    manifest, provenance = DATASET / "test.csv", DATASET / "provenance.csv"
    require(sha256(manifest) == verified["manifest_sha256"], "Manifest digest mismatch")
    require(
        sha256(provenance) == verified["provenance_sha256"],
        "Provenance digest mismatch",
    )
    samples = read_manifest(
        manifest.read_bytes(), DATASET, plan["confirmation"]["split"]
    )
    verify_provenance(samples, provenance)
    selected = [
        (row, path) for row, path in samples if row["media_type"] == args.media_type
    ]
    pairs = plan["confirmation"]["pairs"][args.media_type]
    require(
        Counter(row["ground_truth"] for row, _ in selected)
        == {"real": pairs, "fake": pairs},
        "Unexpected confirmation counts",
    )

    settings = Settings(models_dir=WORKSPACE / "models")
    require(
        settings.model_dump(exclude={"models_dir"}) == plan["settings"],
        "Settings changed",
    )
    require(
        THRESHOLD == plan["threshold"]
        and list(gend.LABELS) == plan["labels"]
        and list(comparison.ARMS) == plan["arms"],
        "Threshold, classes or arms changed",
    )
    vit_meta = {
        "name": MODEL_NAME,
        "revision": MODEL_REVISION,
        "weights_sha256": VIT_ARTIFACTS["model.safetensors"][1],
    }
    gend_meta = {
        "revision": gend.GEND_REVISION,
        "clip_config_revision": gend.CLIP_REVISION,
    }
    yunet_meta = {
        "revision": gend.YUNET_REVISION,
        "score_threshold": gend.FACE_THRESHOLD,
        "nms_threshold": gend.FACE_NMS,
        "face_scale": gend.FACE_SCALE,
        "max_detect_side": gend.MAX_DETECT_SIDE,
        "max_aligned_side": gend.MAX_ALIGNED_SIDE,
    }
    experimental = {
        name: {"bytes": size, "sha256": digest}
        for name, (size, digest) in gend.ARTIFACTS.items()
    }
    for name, info in (
        ("vit", vit_meta),
        ("gend", gend_meta),
        ("yunet", yunet_meta),
        ("model_artifacts", experimental),
    ):
        require(
            info == plan[name],
            f"Frozen model or detector configuration changed: {name}",
        )
    runtime = {
        "python": platform.python_version(),
        "opencv": cv2.__version__,
        "ffmpeg": subprocess.check_output(
            ["ffmpeg", "-version"], text=True
        ).splitlines()[0],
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
    }
    development = (
        WORKSPACE
        / f"outputs/hidf-v1-gend-dev-01/development/{args.media_type}/metrics.json"
    )
    require(
        runtime == json.loads(development.read_text(encoding="utf-8"))["runtime"],
        "Runtime differs from development",
    )

    directory = settings.models_dir / "artifacts" / "gend-ab"
    torch.set_num_threads(settings.inference_threads)
    cv2.setNumThreads(1)
    gend.verify_artifacts(directory)
    vit = Detector(settings.models_dir, settings.inference_threads)
    tick = perf_counter()
    candidate = gend.GenDClassifier(directory)
    gend_load_ms = 1000 * (perf_counter() - tick)
    locator = gend.YuNet(directory / gend.YUNET_FILE)
    comparison.check_memory()
    with Image.new("RGB", (224, 224)) as blank:
        vit.classify(blank)
        candidate.classify(blank)
        locator.locate(blank)
    started = datetime.now(UTC).isoformat()
    predictions, frames = [], []
    for index, (sample, path) in enumerate(selected):
        outcome, observations = comparison.compare_sample(
            sample,
            path,
            comparison.Comparison(vit, candidate, locator, index),
            settings,
        )
        predictions.extend(outcome)
        frames.extend(observations)
        comparison.check_memory()
        if (index + 1) % 10 == 0:
            print(
                f"{args.media_type}: {index + 1}/{len(selected)} media processed",
                flush=True,
            )
    metrics = comparison.report_metrics(predictions, frames)
    report = {
        "mode": "confirmation",
        "media_type": args.media_type,
        "split": "test",
        "protocol_sha256": PROTOCOL_HASH,
        "dataset_lock_sha256": args.lock_sha256,
        "manifest_sha256": verified["manifest_sha256"],
        "provenance_sha256": verified["provenance_sha256"],
        "started_utc": started,
        "git_base_commit": plan["git_base_commit"],
        "vit": vit_meta,
        "gend": gend_meta,
        "yunet": yunet_meta,
        "experimental_artifacts": experimental,
        "settings": plan["settings"],
        "threshold": THRESHOLD,
        "labels": gend.LABELS,
        "aggregation": plan["aggregation"],
        "docker_image_id": plan["docker_image_id"],
        "runtime": runtime,
        "peak_process_rss_mib": comparison.peak_rss_mib(),
        "gend_loading_ms_excluding_hash_verification": gend_load_ms,
        "timing": plan["measurement"],
        "decision": criteria(
            metrics["arms"]["gend_aligned"], plan["criterion"][args.media_type]
        ),
        **metrics,
    }
    comparison.write_reports(output, predictions, frames, report)
    print(f"{args.media_type}: wrote frozen confirmation report", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
