import subprocess
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.inference.analysis import MODEL_INFO
from app.inference.routing import SelectedDetector
from app.main import app
from app.preprocessing import media
from app.schemas.analysis import Scores


class StubDetector:
    def __init__(self, fake_scores: tuple[float, ...] = (0.75,)) -> None:
        self.scores = iter(fake_scores)

    def classify(self, image: Image.Image) -> Scores:
        assert image.mode == "RGB"
        fake = next(self.scores)
        return Scores(real=1 - fake, fake=fake)


@pytest.fixture
def client(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(app.state.settings, "models_dir", tmp_path)
    with TestClient(app) as session:
        yield session


def image_bytes(image_format: str) -> bytes:
    with Image.new("L", (16, 16), 100) as image, BytesIO() as data:
        image.save(data, format=image_format)
        return data.getvalue()


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "WEBP"])
def test_image_contract(client, monkeypatch, image_format: str) -> None:
    app.state.detectors["image"] = SelectedDetector(StubDetector(), MODEL_INFO)
    response = client.post(
        "/api/v1/analyze/image",
        files={
            "file": (
                "misleading.bin",
                image_bytes(image_format),
                "application/octet-stream",
            )
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "media_type": "image",
        "prediction": "fake",
        "scores": {"real": 0.25, "fake": 0.75},
        "model": MODEL_INFO.model_dump(),
        "frames_analyzed": 1,
        "frames": [],
        "processing_time_ms": payload["processing_time_ms"],
        "inference_time_ms": payload["inference_time_ms"],
    }
    assert 0 <= payload["inference_time_ms"] <= payload["processing_time_ms"]


@pytest.mark.parametrize(
    ("content", "status"), [(b"junk", 400), (image_bytes("GIF"), 415)]
)
def test_invalid_and_unsupported_images(
    client, monkeypatch, content: bytes, status: int
) -> None:
    app.state.detectors["image"] = SelectedDetector(StubDetector(), MODEL_INFO)
    response = client.post(
        "/api/v1/analyze/image", files={"file": ("image.png", content, "image/png")}
    )
    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)


def test_image_upload_limit(client, monkeypatch) -> None:
    app.state.detectors["image"] = SelectedDetector(StubDetector(), MODEL_INFO)
    monkeypatch.setattr(app.state.settings, "image_max_bytes", 20)
    url = "/api/v1/analyze/image"
    assert (
        client.post(url, files={"file": ("image.png", image_bytes("PNG"))}).status_code
        == 413
    )
    headers = {"content-type": "multipart/form-data; boundary=test"}
    oversized = iter([b"--test\r\n", b"x" * (70 * 1024)])
    assert client.post(url, content=oversized, headers=headers).status_code == 413


def test_multipart_and_image_pixel_limits(client, monkeypatch) -> None:
    app.state.detectors["image"] = SelectedDetector(StubDetector(), MODEL_INFO)
    monkeypatch.setattr(app.state.settings, "image_max_pixels", 128)
    url = "/api/v1/analyze/image"
    assert client.post(url, json={}).status_code == 422
    assert (
        client.post(url, files={"wrong": ("image.png", image_bytes("PNG"))}).status_code
        == 422
    )
    assert (
        client.post(url, files={"file": ("image.png", image_bytes("PNG"))}).status_code
        == 413
    )


def test_model_unavailable(client) -> None:
    assert client.get("/health").status_code == 200
    unavailable = {"detail": "Detector model is unavailable."}
    ready = client.get("/ready")
    assert ready.status_code == 503
    assert ready.json() == unavailable
    response = client.post("/api/v1/analyze/image", files={"file": ("x", b"abc")})
    assert response.status_code == 503
    assert response.json() == unavailable


def test_video_aggregates_decoded_frames_and_cleans_up(
    client, monkeypatch, tmp_path: Path
) -> None:
    app.state.detectors["video"] = SelectedDetector(
        StubDetector((0.25, 0.875)), MODEL_INFO
    )
    app.state.detectors["image"] = app.state.detectors["video"]
    staged = []
    real_temporary_directory = media.TemporaryDirectory

    def tracked_directory(prefix):
        directory = real_temporary_directory(prefix=prefix, dir=tmp_path)
        staged.append(Path(directory.name))
        return directory

    monkeypatch.setattr(media, "TemporaryDirectory", tracked_directory)
    fixture = tmp_path / "fixture.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=32x32:r=4:d=2",
            "-c:v",
            "mpeg4",
            str(fixture),
        ],
        check=True,
        timeout=10,
    )
    url = "/api/v1/analyze/video"
    with fixture.open("rb") as source:
        response = client.post(url, files={"file": ("clip.mp4", source)})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["media_type"] == "video"
    assert payload["prediction"] == "fake"
    assert payload["scores"] == {"fake": 0.5625, "real": 0.4375}
    assert payload["frames_analyzed"] == 2
    assert payload["frames"] == [
        {
            "frame_index": 0,
            "timestamp_seconds": 0.0,
            "fake_score": 0.25,
            "real_score": 0.75,
        },
        {
            "frame_index": 1,
            "timestamp_seconds": 1.0,
            "fake_score": 0.875,
            "real_score": 0.125,
        },
    ]
    assert client.get("/ready").json() == {
        "status": "ready",
        "model": MODEL_INFO.model_dump(),
    }
    assert client.post(url, files={"file": ("bad.mp4", b"bad")}).status_code == 400
    monkeypatch.setattr(app.state.settings, "video_max_seconds", 1)
    with fixture.open("rb") as source:
        assert client.post(url, files={"file": ("clip.mp4", source)}).status_code == 413
    assert len(staged) == 3
    assert all(not path.exists() for path in staged)
