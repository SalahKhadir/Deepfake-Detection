import csv
import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image

from app.inference import analysis
from app.schemas.analysis import Scores
from ml.evaluation import evaluate

HEADER = "sample_id,relative_path,media_type,ground_truth,source,split"


@pytest.mark.parametrize(
    "path",
    [
        "../outside.png",
        "child/../../outside.png",
        "/outside.png",
        "C:/outside.png",
        "a\\b.png",
    ],
)
def test_paths_must_stay_in_the_dataset(tmp_path, path):
    with pytest.raises(ValueError, match="manifest line 2: relative_path"):
        data = f"{HEADER}\nsample,{path},image,real,fixture,test\n".encode()
        evaluate.read_manifest(data, tmp_path.resolve(), "test")


def test_symlink_cannot_escape_the_dataset(tmp_path):
    root = tmp_path / "dataset"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (root / "linked").symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"cannot create a symlink on this platform: {error}")
    data = f"{HEADER}\nsample,linked/image.png,image,real,fixture,test\n".encode()
    with pytest.raises(ValueError, match="outside the dataset"):
        evaluate.read_manifest(data, root.resolve(), "test")


@pytest.mark.parametrize("alias", ["a.png", "./a.png"])
def test_duplicate_resolved_media_paths_are_rejected_across_splits(tmp_path, alias):
    data = (
        f"{HEADER}\n"
        "first,a.png,image,real,fixture,train\n"
        f"second,{alias},image,real,fixture,validation\n"
        "selected,b.png,image,fake,fixture,test\n"
    ).encode()
    with pytest.raises(ValueError, match="line 3: duplicate resolved media path"):
        evaluate.read_manifest(data, tmp_path.resolve(), "test")


def test_symlink_alias_cannot_duplicate_media(tmp_path):
    target = tmp_path / "a.png"
    target.touch()
    try:
        (tmp_path / "alias.png").symlink_to(target)
    except OSError as error:
        pytest.skip(f"cannot create a symlink on this platform: {error}")
    data = (
        f"{HEADER}\n"
        "first,a.png,image,real,fixture,test\n"
        "second,alias.png,image,real,fixture,test\n"
    ).encode()
    with pytest.raises(ValueError, match="line 3: duplicate resolved media path"):
        evaluate.read_manifest(data, tmp_path.resolve(), "test")


def test_nonempty_group_cannot_appear_in_multiple_splits(tmp_path):
    data = (
        f"{HEADER},group_id\n"
        "first,a.png,image,real,fixture,train,group-a\n"
        "second,b.mp4,video,fake,fixture,validation, group-a \n"
        "selected,c.png,image,fake,fixture,test,group-b\n"
    ).encode()
    with pytest.raises(ValueError, match="line 3: group_id 'group-a'.*multiple splits"):
        evaluate.read_manifest(data, tmp_path.resolve(), "test")


def test_same_split_groups_and_blank_groups_are_allowed(tmp_path):
    data = (
        f"{HEADER},group_id\n"
        "first,a.png,image,real,fixture,test,group-a\n"
        "second,b.png,image,fake,fixture,test,group-a\n"
        "third,c.png,image,real,fixture,validation, \n"
        "fourth,d.png,image,fake,fixture,test,\n"
    ).encode()
    rows = evaluate.read_manifest(data, tmp_path.resolve(), "test")
    assert [sample["group_id"] for sample, _ in rows] == ["group-a", "group-a", ""]


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ("id,a.png,audio,real,fixture,test", "media_type"),
        ("id,a.png,image,unknown,fixture,test", "ground_truth"),
        ("id,a.png,image,real, ,test", "source is required"),
        ("id,a.png,image,real,test", "wrong number of fields"),
        ("id,a.png,image,real,fixture,test,extra", "wrong number of fields"),
        ("id,a.png,image,real,fixture,validation", "no samples for split"),
        (
            "id,a.png,image,real,fixture,test\nid,b.png,image,fake,fixture,validation",
            "duplicate sample_id",
        ),
    ],
)
def test_invalid_manifest_rows(tmp_path, rows, message):
    with pytest.raises(ValueError, match=message):
        evaluate.read_manifest(
            f"{HEADER}\n{rows}\n".encode(), tmp_path.resolve(), "test"
        )


def test_manifest_requires_headers_and_supports_missing_group_id(tmp_path):
    with pytest.raises(ValueError, match="missing manifest columns: split"):
        evaluate.read_manifest(
            b"sample_id,relative_path,media_type,ground_truth,source\n",
            tmp_path,
            "test",
        )
    data = f"{HEADER}\nsample,a.png, IMAGE , FAKE ,fixture,test\n".encode("utf-8-sig")
    [(sample, path)] = evaluate.read_manifest(data, tmp_path.resolve(), "test")
    assert (sample["media_type"], sample["ground_truth"], sample["group_id"]) == (
        "image",
        "fake",
        "",
    )
    assert path == tmp_path.resolve() / "a.png"


def test_metrics_use_fake_as_positive_and_exclude_failures():
    pairs = (
        [("fake", "fake")] * 2
        + [("real", "real"), ("real", "fake")]
        + [("fake", "real")] * 2
    )
    rows = [
        {
            "status": "ok",
            "ground_truth": true,
            "prediction": pred,
            "processing_time_ms": 0,
            "inference_time_ms": 0,
        }
        for true, pred in pairs
    ]
    metrics = evaluate.summarize([*rows, {"status": "failed", "ground_truth": "fake"}])
    assert metrics == {
        "attempted": 7,
        "evaluated": 6,
        "failed": 1,
        "coverage": 6 / 7,
        "tp": 2,
        "tn": 1,
        "fp": 1,
        "fn": 2,
        "accuracy": 0.5,
        "precision": 2 / 3,
        "recall": 0.5,
        "f1": 4 / 7,
        "confusion_matrix": [[1, 1], [2, 2]],
        "latency": {
            field: {"mean": 0, "median": 0, "min": 0, "max": 0, "p95": 0}
            for field in ("processing_time_ms", "inference_time_ms")
        },
    }


def test_undefined_metrics_and_measured_zero():
    empty = evaluate.summarize([])
    failed = evaluate.summarize([{"status": "failed"}])
    fn = evaluate.summarize(
        [
            {
                "status": "ok",
                "ground_truth": "fake",
                "prediction": "real",
                "processing_time_ms": 0,
                "inference_time_ms": 0,
            }
        ]
    )
    assert empty["coverage"] is None
    assert failed["coverage"] == 0
    assert (
        failed["accuracy"]
        is failed["precision"]
        is failed["recall"]
        is failed["f1"]
        is None
    )
    assert fn["precision"] is None
    assert fn["recall"] == fn["f1"] == 0
    undefined = dict.fromkeys(("mean", "median", "min", "max", "p95"))
    expected_latency = {
        "processing_time_ms": undefined,
        "inference_time_ms": undefined,
    }
    assert empty["latency"] == failed["latency"] == expected_latency


def test_latency_uses_successful_samples_and_nearest_rank_p95():
    rows = [
        {
            "status": "ok",
            "ground_truth": "real",
            "prediction": "real",
            "processing_time_ms": 2 * ms,
            "inference_time_ms": ms,
        }
        for ms in (120, *range(19, 0, -1))
    ]
    rows.append(
        {"status": "failed", "processing_time_ms": 999, "inference_time_ms": 999}
    )
    assert evaluate.summarize(rows)["latency"] == {
        "processing_time_ms": {
            "mean": 31,
            "median": 21,
            "min": 2,
            "max": 240,
            "p95": 38,
        },
        "inference_time_ms": {
            "mean": 15.5,
            "median": 10.5,
            "min": 1,
            "max": 120,
            "p95": 19,
        },
    }


def test_cli_writes_split_reports_through_backend_inference(tmp_path, monkeypatch):
    class StubDetector:
        def __init__(self, models_dir: Path, threads: int):
            assert models_dir == tmp_path.resolve()
            assert threads == 1

        def classify(self, image: Image.Image) -> Scores:
            assert image.mode == "RGB"
            return Scores(real=0.5, fake=0.5)

    def stub_analyze(source, media_type, detector, settings):
        if media_type == "video":
            assert source.read() == b"mocked video"
            return analysis.AnalysisResponse(
                media_type="video",
                prediction="real",
                scores=Scores(real=0.75, fake=0.25),
                model=analysis.MODEL_INFO,
                processing_time_ms=41,
                inference_time_ms=14,
                frames_analyzed=2,
                frames=[],
            )
        result = analysis.analyze(source, media_type, detector, settings)
        return result.model_copy(
            update={"processing_time_ms": 8, "inference_time_ms": 3}
        )

    monkeypatch.setenv("DEEPFAKE_API_INFERENCE_THREADS", "1")
    monkeypatch.setattr(evaluate, "Detector", StubDetector)
    monkeypatch.setattr(evaluate, "analyze", stub_analyze)
    with Image.new("L", (2, 2)) as image:
        image.save(tmp_path / "tie.png")
    (tmp_path / "clip.mp4").write_bytes(b"mocked video")
    (tmp_path / "corrupt.png").write_bytes(b"corrupt image")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        f"{HEADER},group_id\n"
        "tie,tie.png,image,FAKE,fixture,test,group-a\n"
        "clip,clip.mp4,video,REAL,fixture,test,group-b\n"
        "missing,missing.png,image,REAL,fixture,test,\n"
        "corrupt,corrupt.png,image,FAKE,fixture,test,\n"
        "excluded,excluded.png,image,REAL,fixture,validation,\n",
        encoding="utf-8",
    )
    reports = tmp_path / "reports"
    args = [
        "--manifest",
        str(manifest),
        "--dataset-root",
        str(tmp_path),
        "--models-dir",
        str(tmp_path),
        "--output-dir",
        str(reports),
    ]
    assert evaluate.main(args) == 0
    with (reports / "predictions.csv").open(encoding="utf-8", newline="") as source:
        tie, clip, missing, corrupt = csv.DictReader(source)
    assert (
        tie["sample_id"],
        tie["group_id"],
        tie["prediction"],
        tie["fake_score"],
    ) == ("tie", "group-a", "fake", "0.5")
    assert (clip["prediction"], clip["real_score"], clip["frames_analyzed"]) == (
        "real",
        "0.75",
        "2",
    )
    assert (missing["status"], missing["prediction"], missing["error_type"]) == (
        "failed",
        "",
        "FileNotFoundError",
    )
    assert (corrupt["status"], corrupt["error_type"]) == ("failed", "MediaError")
    assert (tie["processing_time_ms"], tie["inference_time_ms"]) == ("8", "3")
    assert (clip["processing_time_ms"], clip["inference_time_ms"]) == ("41", "14")
    for failed_row in (missing, corrupt):
        assert failed_row["processing_time_ms"] == failed_row["inference_time_ms"] == ""
    metrics = json.loads((reports / "metrics.json").read_text(encoding="utf-8"))
    assert (
        metrics["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    )
    assert metrics["model"]["revision"] == evaluate.MODEL_REVISION
    assert metrics["threshold"] == 0.5
    assert metrics["settings"]["inference_threads"] == 1
    assert metrics["metrics"]["image"]["coverage"] == 1 / 3
    assert metrics["metrics"]["video"]["confusion_matrix"] == [[1, 0], [0, 0]]
    assert metrics["metrics"]["image"]["latency"]["processing_time_ms"]["p95"] == 8
    assert metrics["metrics"]["video"]["latency"]["processing_time_ms"]["p95"] == 41
    assert metrics["metrics"]["video"]["latency"]["inference_time_ms"]["p95"] == 14
    with pytest.raises(SystemExit) as error:
        evaluate.main(args)
    assert error.value.code == 2

    failed_reports = tmp_path / "failed_reports"
    assert (
        evaluate.main([*args[:-1], str(failed_reports), "--split", "validation"]) == 1
    )
    metrics = json.loads((failed_reports / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["split"] == "validation"
    assert metrics["metrics"]["image"]["coverage"] == 0
    assert metrics["metrics"]["video"]["coverage"] is None
    assert metrics["metrics"]["image"]["latency"]["inference_time_ms"]["p95"] is None
