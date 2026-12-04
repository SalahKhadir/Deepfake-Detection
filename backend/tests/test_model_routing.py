import hashlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

import app.main as main
from app.core.config import Settings
from app.inference import gend_spec
from app.inference.analysis import MODEL_INFO
from app.inference.gend import GenDDetector
from app.inference.routing import SelectedDetector
from app.schemas.analysis import ModelInfo, Scores

GEND = ModelInfo(name=gend_spec.GEND_NAME, architecture=gend_spec.GEND_ARCHITECTURE)


class Stub:
    def classify(self, image):
        return Scores(real=0.25, fake=0.75)


def upload(client):
    with Image.new("RGB", (16, 16)) as image, BytesIO() as stream:
        image.save(stream, "PNG")
        return client.post(
            "/api/v1/analyze/image", files={"file": ("test.png", stream.getvalue())}
        )


def test_video_requires_explicit_opt_in():
    assert Settings().video_model == "vit"
    with pytest.raises(ValidationError, match="EXPERIMENTAL_GEND_VIDEO"):
        Settings(video_model="gend")
    assert (
        Settings(video_model="gend", experimental_gend_video=True).video_model == "gend"
    )


@pytest.mark.parametrize(
    ("settings", "expected_loads", "image_model", "video_model"),
    [
        (Settings(), ["vit"], MODEL_INFO, MODEL_INFO),
        (Settings(image_model="gend"), ["gend", "vit"], GEND, MODEL_INFO),
        (
            Settings(
                image_model="gend", video_model="gend", experimental_gend_video=True
            ),
            ["gend"],
            GEND,
            GEND,
        ),
        (
            Settings(video_model="gend", experimental_gend_video=True),
            ["vit", "gend"],
            MODEL_INFO,
            GEND,
        ),
    ],
)
def test_routes_and_rollback(
    monkeypatch, settings, expected_loads, image_model, video_model
):
    calls = []

    def load(name, _settings):
        calls.append(name)
        return SelectedDetector(Stub(), GEND if name == "gend" else MODEL_INFO)

    monkeypatch.setattr(main.app.state, "settings", settings)
    monkeypatch.setattr(main, "load_detector", load)
    with TestClient(main.app) as client:
        assert upload(client).json()["model"] == image_model.model_dump()
        assert client.get("/ready").json()["model"] == image_model.model_dump()
        assert main.app.state.detectors["video"].model == video_model
    assert calls == expected_loads


def test_invalid_artifacts_keep_liveness_and_prevent_model_substitution(
    monkeypatch, tmp_path
):
    artifact = b"official"
    monkeypatch.setattr(
        gend_spec,
        "ARTIFACTS",
        {"weights": (len(artifact), hashlib.sha256(artifact).hexdigest())},
    )
    monkeypatch.setattr(main.app.state, "settings", Settings(image_model="gend"))

    def load(name, _settings):
        if name == "gend":
            gend_spec.verify_artifacts(tmp_path)
        return SelectedDetector(Stub(), MODEL_INFO)

    monkeypatch.setattr(main, "load_detector", load)
    for content in (None, b"corrupt!"):
        if content is not None:
            (tmp_path / "weights").write_bytes(content)
        with TestClient(main.app) as client:
            assert client.get("/health").status_code == 200
            assert client.get("/ready").status_code == 503
            assert upload(client).status_code == 503
            assert main.app.state.detectors["video"].model == MODEL_INFO
    (tmp_path / "weights").write_bytes(artifact)
    gend_spec.verify_artifacts(tmp_path)


def test_no_face_fallback_keeps_gend_and_logs_only_reason(caplog):
    detector = GenDDetector.__new__(GenDDetector)
    detector.locator = SimpleNamespace(aligned_face=lambda image: (None, "no_face"))
    seen = []
    detector.classifier = SimpleNamespace(
        classify=lambda image: seen.append(image) or Scores(real=0.25, fake=0.75)
    )
    with (
        Image.new("RGB", (16, 16)) as image,
        caplog.at_level("INFO", logger="uvicorn.error"),
    ):
        assert detector.classify(image).fake == 0.75
        assert seen == [image]
    assert "GenD full-frame fallback: no_face" in caplog.text


def test_busy_request_keeps_503_contract(monkeypatch):
    started, release = Event(), Event()

    class Blocking(Stub):
        def classify(self, image):
            started.set()
            assert release.wait(timeout=5)
            return super().classify(image)

    monkeypatch.setattr(
        main, "load_detector", lambda *_: SelectedDetector(Blocking(), MODEL_INFO)
    )
    with TestClient(main.app) as client, ThreadPoolExecutor(1) as executor:
        running = executor.submit(upload, client)
        try:
            assert started.wait(timeout=5)
            response = upload(client)
            assert response.status_code == 503
            assert "busy" in response.json()["detail"]
        finally:
            release.set()
        assert running.result(timeout=5).status_code == 200
