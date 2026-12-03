import json
import math
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from PIL import Image, ImageOps

from app.core.config import Settings


class MediaError(ValueError):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code


@contextmanager
def decode_image(source: BinaryIO, max_pixels: int) -> Iterator[Image.Image]:
    try:
        with Image.open(source) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise MediaError(415, "Supported image formats are JPEG, PNG and WebP.")
            if image.width * image.height > max_pixels:
                raise MediaError(413, "Image exceeds the decoded pixel limit.")
            with ImageOps.exif_transpose(image) as oriented:
                rgb = oriented.convert("RGB")
    except MediaError:
        raise
    except Image.DecompressionBombError as error:
        raise MediaError(413, "Image exceeds the decoded pixel limit.") from error
    except (OSError, ValueError, SyntaxError) as error:
        raise MediaError(400, "Image is corrupt or unreadable.") from error
    with rgb:
        yield rgb


@contextmanager
def video_file(source: BinaryIO) -> Iterator[Path]:
    with TemporaryDirectory(prefix="deepfake-video-") as directory:
        path = Path(directory) / "upload"
        with path.open("wb") as target:
            shutil.copyfileobj(source, target)
        yield path


def _run_media_tool(command: list[str], timeout: int) -> bytes:
    try:
        return subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
            timeout=timeout,
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise MediaError(
            400, "Video could not be decoded within the processing limits."
        ) from error


def _video_demuxer(path: Path, media_format: dict) -> str:
    formats = media_format["format_name"].split(",")
    brand = media_format.get("tags", {}).get("major_brand", "").strip()
    if "mov" in formats and (
        brand in {"qt", "isom", "mp41", "mp42", "avc1", "M4V", "MSNV", "dash"}
        or (len(brand) == 4 and brand.startswith("iso") and brand[3].isdecimal())
    ):
        return "mov"
    if "webm" in formats:
        with path.open("rb") as source:
            header = source.read(4096)
        if header.startswith(b"\x1aE\xdf\xa3") and b"\x42\x82\x84webm" in header:
            return "matroska"
    raise MediaError(415, "Supported video containers are MP4, MOV and WebM.")


def _duration(value: str | None) -> float | None:
    if value in {None, "N/A"}:
        return None
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Invalid duration")
    return seconds


def video_samples(path: Path, settings: Settings) -> tuple[str, list[float]]:
    with path.open("rb") as source:
        signature = source.read(12)
    if signature.startswith((b"OggS", b"FLV")) or (
        signature.startswith(b"RIFF") and signature[8:12] == b"AVI "
    ):
        raise MediaError(415, "Supported video containers are MP4, MOV and WebM.")
    raw = _run_media_tool(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-format_whitelist",
            "mov,matroska,webm",
            "-enable_drefs",
            "0",
            "-select_streams",
            "V:0",
            "-show_entries",
            "stream=width,height,duration:format=format_name,duration:format_tags=major_brand",
            "-of",
            "json",
            str(path),
        ],
        timeout=6,
    )
    try:
        metadata = json.loads(raw)
        media_format = metadata["format"]
        demuxer = _video_demuxer(path, media_format)
        stream = metadata["streams"][0]
        width, height = stream["width"], stream["height"]
        container_duration = _duration(media_format.get("duration"))
        duration = _duration(stream.get("duration")) or container_duration
        if duration is None or width <= 0 or height <= 0:
            raise ValueError("Invalid duration or dimensions")
    except MediaError:
        raise
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise MediaError(400, "Missing or invalid video stream metadata.") from error

    if max(duration, container_duration or 0) > settings.video_max_seconds:
        raise MediaError(413, "Video exceeds the maximum duration.")
    if width * height > settings.video_max_pixels:
        raise MediaError(413, "Video exceeds the decoded pixel limit.")
    count = min(settings.video_max_frames, math.ceil(duration))
    return demuxer, [index * duration / count for index in range(count)]


@contextmanager
def decode_frame(path: Path, timestamp: float, demuxer: str) -> Iterator[Image.Image]:
    # MOV and MP4 can reference external files. The Matroska demuxer has no drefs option.
    demuxer_options = ["-enable_drefs", "0"] if demuxer == "mov" else []
    raw = _run_media_tool(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-xerror",
            "-ss",
            str(timestamp),
            "-protocol_whitelist",
            "file,pipe",
            "-f",
            demuxer,
            *demuxer_options,
            "-threads",
            "2",
            "-max_pixels",
            "16777216",
            "-i",
            str(path),
            "-map",
            "0:V:0",
            "-frames:v",
            "1",
            "-vf",
            "scale=w='min(512,iw)':h='min(512,ih)':force_original_aspect_ratio=decrease",
            "-filter_threads",
            "1",
            "-threads",
            "1",
            "-c:v",
            "png",
            "-f",
            "image2pipe",
            "pipe:1",
        ],
        timeout=8,
    )
    if not raw:
        raise MediaError(400, "Video has no decodable frame at a requested timestamp.")
    with BytesIO(raw) as source, decode_image(source, 512 * 512) as image:
        yield image
