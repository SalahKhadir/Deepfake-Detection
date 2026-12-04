"""Recompute the decision and export exact sample-level outcomes from the scores."""

import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

REPORT = Path("outputs/hidf-v1-gend-confirm-01")
DATASET = Path("datasets/processed/hidf-v1/gend-confirm-01-reviewed")
ARMS = ("vit_full", "vit_aligned", "gend_aligned")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def csv_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream, strict=True))


def write_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def outcome(label, predicted):
    if label == "fake":
        return "TP" if predicted == label else "FN"
    return "TN" if predicted == label else "FP"


def main():
    plan = json.loads((REPORT / "preregistration.json").read_text(encoding="utf-8"))
    lock_path = REPORT / "reviewed-dataset-lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    manifest = DATASET / "test.csv"
    assert sha(manifest) == lock["manifest_sha256"]
    for field in ("frozen_source_sha256", "preserved_output_sha256"):
        for name, digest in plan[field].items():
            assert sha(Path(name)) == digest, f"Prior artifact changed: {name}"
    assert sha(DATASET / "provenance.csv") == lock["provenance_sha256"]
    assert sha(REPORT / "preregistration.json") == lock["protocol_sha256"]
    assert len(csv_rows(manifest)) == lock["media_count"] == 80
    complete, compared, decision = [], [], {}
    listings = {}
    for media, expected in (("image", 50), ("video", 30)):
        folder = REPORT / "confirmation" / media
        metrics = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
        predictions, frames = (
            csv_rows(folder / "predictions.csv"),
            csv_rows(folder / "frames.csv"),
        )
        assert len(predictions) == 3 * expected
        assert metrics["dataset_lock_sha256"] == sha(lock_path)
        assert metrics["manifest_sha256"] == lock["manifest_sha256"]
        assert metrics["started_utc"] > plan["registered_utc"]
        manifest_rows = {
            row["sample_id"]: row
            for row in csv_rows(manifest)
            if row["media_type"] == media
        }
        by_id, frame_sets = defaultdict(dict), defaultdict(list)
        for frame in frames:
            frame_sets[frame["sample_id"]].append(frame)
            if frame["fallback_reason"]:
                assert frame["vit_full_fake"] == frame["vit_aligned_fake"]
        for row in predictions:
            sample_id, arm = row["sample_id"], row["arm"]
            assert row["ground_truth"] == manifest_rows[sample_id]["ground_truth"]
            assert arm not in by_id[sample_id] and arm in ARMS
            by_id[sample_id][arm] = row
            if row["status"] == "ok":
                observed_frames = frame_sets[sample_id]
                assert len(observed_frames) == int(row["frames_analyzed"])
                fake = mean(float(frame[f"{arm}_fake"]) for frame in observed_frames)
                assert math.isclose(fake, float(row["fake_score"]), abs_tol=1e-12)
                assert row["prediction"] == (
                    "fake" if fake >= plan["threshold"] else "real"
                )
                label = outcome(row["ground_truth"], row["prediction"])
            else:
                label = "FAILED"
            complete.append({**row, "outcome": label})
        assert set(by_id) == set(manifest_rows)
        listings[media] = {}
        for arm in ARMS:
            arm_rows = [
                row
                for row in complete
                if row["media_type"] == media and row["arm"] == arm
            ]
            cases = {
                label: [
                    {
                        "sample_id": row["sample_id"],
                        "fake_score": float(row["fake_score"]),
                    }
                    if row["status"] == "ok"
                    else {"sample_id": row["sample_id"], "error": row["error"]}
                    for row in arm_rows
                    if row["outcome"] == label
                ]
                for label in ("TP", "TN", "FP", "FN", "FAILED")
            }
            listings[media][arm] = cases
            tp, tn, fp, fn = (len(cases[label]) for label in ("TP", "TN", "FP", "FN"))
            values = metrics["arms"][arm]
            assert values["confusion_matrix"] == [[tn, fp], [fn, tp]]
            assert values["failed"] == len(cases["FAILED"])
            assert tp + tn + fp + fn + values["failed"] == expected
            pos = [
                entry["fake_score"] for label in ("TP", "FN") for entry in cases[label]
            ]
            neg = [
                entry["fake_score"] for label in ("TN", "FP") for entry in cases[label]
            ]
            if pos and neg:
                assert math.isclose(
                    values["auroc"],
                    mean((p > n) + 0.5 * (p == n) for p in pos for n in neg),
                )
            measured = sorted(
                int(row["processing_time_ms"])
                for row in arm_rows
                if row["status"] == "ok"
            )
            if measured:
                assert (
                    measured[math.ceil(0.95 * len(measured)) - 1]
                    == values["latency"]["processing_time_ms"]["p95"]
                )
        transitions = Counter()
        for sample_id, results in by_id.items():
            assert set(results) == set(ARMS)
            vit, gend = results["vit_full"], results["gend_aligned"]
            paired = vit["status"] == gend["status"] == "ok"
            label = vit["ground_truth"]
            a = outcome(label, vit["prediction"]) if paired else "FAILED"
            c = outcome(label, gend["prediction"]) if paired else "FAILED"
            transitions[f"{a}->{c}"] += 1
            compared.append(
                {
                    "sample_id": sample_id,
                    "media_type": media,
                    "ground_truth": label,
                    "vit_fake_score": vit["fake_score"],
                    "gend_fake_score": gend["fake_score"],
                    "gend_minus_vit_fake_score": float(gend["fake_score"])
                    - float(vit["fake_score"])
                    if paired
                    else "",
                    "vit_outcome": a,
                    "gend_outcome": c,
                }
            )
        candidate, limits = metrics["arms"]["gend_aligned"], plan["criterion"][media]
        expected_passes = {
            "fake_recall": candidate["recall"] is not None
            and candidate["recall"] >= limits["fake_recall_min"],
            "false_positive_rate": candidate["false_positive_rate"] is not None
            and candidate["false_positive_rate"] <= limits["fpr_max"],
            "cpu_processing_p95_ms": (
                val := candidate["latency"]["processing_time_ms"]["p95"]
            )
            is not None
            and val <= limits["processing_p95_ms_max"],
            "completeness": candidate["evaluated"] == expected,
        }
        assert {
            key: check["pass"] for key, check in metrics["decision"]["checks"].items()
        } == expected_passes
        assert metrics["decision"]["pass_all"] == all(expected_passes.values())
        decision[media] = {
            **metrics["decision"],
            "vit_to_gend_transitions": dict(transitions),
        }
        print(
            media,
            json.dumps(
                {
                    key: metrics[key]
                    for key in ("arms", "face", "peak_process_rss_mib", "decision")
                },
                sort_keys=True,
            ),
        )
        print(media, "paired outcomes", dict(transitions))
    write_csv(REPORT / "classification-outcomes.csv", complete)
    write_csv(REPORT / "paired-differences.csv", compared)
    for name, content in (
        ("sample-ids-by-outcome.json", listings),
        ("decision.json", decision),
    ):
        with (REPORT / name).open("x", encoding="utf-8") as stream:
            print(
                json.dumps(content, indent=2, sort_keys=True, allow_nan=False),
                file=stream,
            )


if __name__ == "__main__":
    main()
