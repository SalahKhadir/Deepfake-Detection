from contextlib import contextmanager
from pathlib import Path

from PIL import Image

from app.core.config import Settings
from app.inference import analysis
from app.schemas.analysis import Scores
from ml.evaluation import compare_face_crop as experiment
from ml.evaluation.prepare_hidf import historical_exclusions


def test_face_selection_and_padding_are_stable_at_image_edges():
    boxes = [(0, 0, 20, 20), (12, 12, 9, 9), (72, 12, 21, 21), (-1, 1, 99, 99)]
    largest = experiment.select_focus(boxes, 100, 80)
    assert largest.face_xywh == (72, 12, 21, 21)
    assert largest.crop_ltrb == (67, 7, 97, 37)
    assert largest.candidates == 3
    assert experiment.select_focus(boxes[::-1], 100, 80) == largest
    assert experiment.select_focus([(0, 0, 20, 20)], 100, 80).crop_ltrb == (
        0,
        0,
        28,
        28,
    )
    assert experiment.select_focus(
        [(15, 35, 20, 20), (40, 35, 20, 20)], 100, 100
    ).face_xywh == (40, 35, 20, 20)
    assert (
        experiment.select_focus([(0, 0, 30, 50)], 30, 70).fallback_reason
        == "face_too_large_for_square"
    )
    assert experiment.select_focus([], 100, 80).fallback_reason == "no_valid_face"


class Stub:
    def __init__(self):
        self.calls = []

    def classify(self, image):
        tone = image.getpixel((0, 0))[0]
        self.calls.append((image.size, tone))
        score = (0.2 if tone == 1 else 0.4) + (0.3 if image.width < 100 else 0)
        return Scores(real=1 - score, fake=score)


class Locator:
    def __init__(self, boxes):
        self.boxes = boxes

    def locate(self, image):
        return experiment.select_focus(self.boxes, image.width, image.height)


def test_video_uses_the_same_decoded_timestamps_and_matches_full_frame_analysis(
    tmp_path, monkeypatch
):
    media = tmp_path / "sample.mp4"
    media.write_bytes(b"mock video")
    seeks = []

    @contextmanager
    def staged(_source):
        yield media

    @contextmanager
    def frame(path, timestamp, demuxer):
        assert path == media and demuxer == "mov"
        seeks.append(timestamp)
        with Image.new(
            "RGB", (100, 100), (1 if timestamp == 0.25 else 2, 0, 0)
        ) as image:
            yield image

    monkeypatch.setattr(analysis, "video_file", staged)
    monkeypatch.setattr(analysis, "video_samples", lambda *_: ("mov", [0.25, 0.75]))
    monkeypatch.setattr(analysis, "decode_frame", frame)
    detector = Stub()
    sample = {"sample_id": "sample", "media_type": "video", "ground_truth": "fake"}
    rows, frames = experiment.compare_sample(
        sample, media, detector, Locator([(10, 10, 20, 20)]), Settings(), 0
    )
    assert seeks == [0.25, 0.75]
    assert [frame["timestamp_seconds"] for frame in frames] == seeks
    assert [frame["first_arm"] for frame in frames] == ["full_frame", "face_crop"]
    assert detector.calls == [
        ((100, 100), 1),
        ((28, 28), 1),
        ((28, 28), 2),
        ((100, 100), 2),
    ]
    with media.open("rb") as source:
        baseline = analysis.analyze(source, "video", Stub(), Settings())
    assert rows[0]["fake_score"] == baseline.scores.fake
    assert rows[0]["prediction"] == baseline.prediction == "real"
    assert rows[1]["fake_score"] == 0.6
    assert rows[1]["prediction"] == "fake"
    metrics = experiment.compare_metrics(rows, frames)["video"]
    assert metrics["face"]["effective_crop_frames"] == 2
    assert metrics["paired"]["corrected"] == 1
    assert metrics["per_frame_score_changes"]["fake"]["increased"] == 2


def test_fallback_rescores_the_same_image(tmp_path: Path):
    media = tmp_path / "sample.png"
    with Image.new("RGB", (100, 100), (1, 0, 0)) as image:
        image.save(media)
    detector = Stub()
    sample = {"sample_id": "sample", "media_type": "image", "ground_truth": "real"}
    rows, [frame] = experiment.compare_sample(
        sample, media, detector, Locator([]), Settings(), 1
    )
    assert detector.calls == [((100, 100), 1), ((100, 100), 1)]
    assert rows[0]["fake_score"] == rows[1]["fake_score"]
    assert frame["first_arm"] == "face_crop"
    assert frame["fallback_reason"] == "no_valid_face"
    assert frame["crop_ltrb"] is None
    metrics = experiment.compare_metrics(rows, [frame])["image"]
    assert metrics["face"]["fallback_rate"] == 1
    assert metrics["face"]["coverage"] == 0


def test_historical_exclusions_keep_separate_ids_and_hashes(tmp_path):
    path = tmp_path / "history.csv"
    path.write_text(
        f"group_id,base_id,donor_id,source_sha256,sample_sha256\n"
        f"old-group,c0001,f0012,{'a' * 64},{'b' * 64}\n",
        encoding="utf-8",
    )
    result = historical_exclusions(path)
    assert result["group_id"] == {"old-group"}
    assert result["base_id"] == {"c0001"}
    assert result["donor_id"] == {"f0012"}
    assert result["source_sha256"] | result["sample_sha256"] == {"a" * 64, "b" * 64}
