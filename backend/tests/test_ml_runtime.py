"""Offline smoke tests for the runtime using synthetic inputs only."""

import json
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import torch
from PIL import Image
from torchvision.transforms import PILToTensor


def test_torch_uses_the_cpu_build_and_runs_matrix_multiplication() -> None:
    assert torch.__version__.endswith("+cpu")
    assert torch.version.cuda is None
    assert torch.version.hip is None
    assert not torch.backends.cuda.is_built()
    assert not torch.cuda.is_available()

    left = torch.tensor([[1.0, 2.0], [3.0, 4.0]], device="cpu")
    right = torch.tensor([[5.0, 6.0], [7.0, 8.0]], device="cpu")

    result = left @ right

    assert result.device.type == "cpu"
    assert result.tolist() == [[19.0, 22.0], [43.0, 50.0]]


def test_synthetic_linear_layer_runs_in_inference_mode() -> None:
    layer = torch.nn.Linear(2, 1, bias=False, device="cpu").eval()

    with torch.inference_mode():
        layer.weight.copy_(torch.tensor([[2.0, 3.0]]))
        result = layer(torch.tensor([[4.0, 5.0]], device="cpu"))

    assert result.is_inference()
    assert not result.requires_grad
    assert result.device.type == "cpu"
    assert result.tolist() == [[23.0]]


def test_torchvision_converts_a_synthetic_rgb_image_to_a_tensor() -> None:
    image = Image.new("RGB", (3, 2), (5, 60, 120))

    result = PILToTensor()(image)

    assert result.device.type == "cpu"
    assert result.dtype == torch.uint8
    assert result.shape == (3, 2, 3)
    assert result[:, 0, 0].tolist() == [5, 60, 120]


def test_opencv_and_pillow_read_synthetic_png() -> None:
    bgr = np.full((2, 3, 3), (10, 20, 30), dtype=np.uint8)

    encoded, png = cv2.imencode(".png", bgr)

    assert encoded
    decoded = cv2.imdecode(png, cv2.IMREAD_COLOR)
    np.testing.assert_array_equal(decoded, bgr)
    with Image.open(BytesIO(png.tobytes())) as image:
        assert image.format == "PNG"
        assert image.mode == "RGB"
        assert image.size == (3, 2)
        assert image.getpixel((0, 0)) == (30, 20, 10)


def test_ffmpeg_ffprobe_and_opencv_process_synthetic_video() -> None:
    with TemporaryDirectory() as directory:
        video = Path(directory) / "test-pattern.mkv"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=32x24:rate=4",
                "-frames:v",
                "4",
                "-c:v",
                "ffv1",
                "-pix_fmt",
                "yuv420p",
                "-threads",
                "1",
                str(video),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=codec_name,width,height:format=format_name",
                "-of",
                "json",
                str(video),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        metadata = json.loads(probe.stdout)
        assert "matroska" in metadata["format"]["format_name"].split(",")
        assert metadata["streams"] == [
            {"codec_name": "ffv1", "width": 32, "height": 24}
        ]

        capture = cv2.VideoCapture(str(video))
        try:
            assert capture.isOpened()
            success, frame = capture.read()
            assert success
            assert frame.shape == (24, 32, 3)
        finally:
            capture.release()
