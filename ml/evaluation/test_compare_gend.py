from contextlib import contextmanager

import numpy as np
import pytest
import torch
from PIL import Image
from torch import nn

from app.core.config import Settings
from app.inference import analysis
from app.schemas.analysis import Scores
from ml.evaluation import compare_gend, gend


def test_checkpoint_load_is_strict():
    clip = nn.Linear(3, 2, bias=False)
    head = nn.Linear(2, 2)
    state = {
        "feature_extractor.weight": torch.ones(2, 3),
        "model.linear.weight": torch.zeros(2, 2),
        "model.linear.bias": torch.tensor([0.0, 1.0]),
    }
    gend.load_checkpoint(state, clip, head)
    torch.testing.assert_close(clip.weight, state["feature_extractor.weight"])
    torch.testing.assert_close(head.bias, state["model.linear.bias"])
    changed = dict(state)
    changed["unexpected"] = changed.pop("model.linear.bias")
    with pytest.raises(ValueError, match="model.linear.bias.*unexpected"):
        gend.load_checkpoint(changed, clip, head)
    with pytest.raises(ValueError, match="FP32"):
        gend.load_checkpoint(
            {**state, "model.linear.bias": head.bias.double()}, clip, head
        )
    with pytest.raises(RuntimeError, match="size mismatch"):
        gend.load_checkpoint({**state, "model.linear.bias": torch.ones(3)}, clip, head)


def test_primary_face_is_deterministic_and_alignment_preserves_rgb():
    points = (gend.FACE_TEMPLATE * 96).ravel()
    good = [10, 10, 64, 64, *points, 0.8]
    detections = np.array(
        [[0, 0, 35, 35, *points, 0.99], good, [20, 20, -1, 90, *points, 0.9]]
    )
    face = gend.primary_face(detections, 120, 100)
    assert face == gend.primary_face(detections[::-1], 120, 100)
    assert face.box == (10, 10, 64, 64)
    with Image.new("RGB", (120, 100), (120, 30, 50)) as image:
        with gend.align_face(image, face) as aligned:
            assert aligned.size == (125, 125)
            assert aligned.getpixel((60, 60)) == (120, 30, 50)
        assert gend.align_face(image, gend.Face(face.box, (30,) * 10, 0.9)) is None


class Scorer:
    def __init__(self, bias=0.0):
        self.bias = bias
        self.seen = []

    def classify(self, image):
        self.seen.append((image.size, image.getpixel((0, 0))))
        fake = (0.4 if image.width < 96 else 0.2) + self.bias
        return Scores(real=1 - fake, fake=fake)


class Locator:
    def locate(self, image):
        if image.getpixel((0, 0))[0] == 200:
            return None
        points = (gend.FACE_TEMPLATE * 60).ravel()
        return gend.Face((0, 0, 60, 60), tuple(points), 0.9)


def test_paired_video_runs_same_frames_and_two_arms_share_each_crop(
    tmp_path, monkeypatch
):
    path = tmp_path / "sample.mp4"
    path.write_bytes(b"stub")
    seeks = []

    @contextmanager
    def staged(_):
        yield path

    @contextmanager
    def decoded(_, timestamp, demuxer):
        assert demuxer == "mov"
        seeks.append(timestamp)
        with Image.new("RGB", (96, 96), (200 if timestamp else 80, 0, 0)) as image:
            yield image

    monkeypatch.setattr(analysis, "video_file", staged)
    monkeypatch.setattr(analysis, "video_samples", lambda *_: ("mov", [0.0, 0.5]))
    monkeypatch.setattr(analysis, "decode_frame", decoded)
    vit, candidate = Scorer(), Scorer(0.25)
    callback = compare_gend.Comparison(vit, candidate, Locator(), 0)
    sample = {"sample_id": "sample", "media_type": "video", "ground_truth": "fake"}
    rows, frames = compare_gend.compare_sample(sample, path, callback, Settings())
    assert [row["timestamp_seconds"] for row in frames] == seeks == [0.0, 0.5]
    assert [row["fallback_reason"] for row in frames] == ["", "no_face"]
    assert [row["first_arm"] for row in frames] == ["vit_full", "vit_aligned"]
    assert [row["fake_score"] for row in rows] == pytest.approx([0.2, 0.3, 0.55])
    assert [row["prediction"] for row in rows] == ["real", "real", "fake"]
    assert vit.seen[1:3] == candidate.seen
    assert compare_gend.report_metrics(rows, frames)["face"]["fallback_rate"] == 0.5


def test_auroc_uses_half_credit_for_ties():
    rows = [
        {"ground_truth": label, "fake_score": score}
        for label, score in [
            ("real", 0.25),
            ("real", 0.5),
            ("fake", 0.25),
            ("fake", 0.9),
        ]
    ]
    assert compare_gend.auroc(rows) == 0.625
    assert compare_gend.auroc(rows[:2]) is None
