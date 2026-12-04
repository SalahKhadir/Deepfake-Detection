import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from app.inference.analysis import analyze
from app.preprocessing.media import MediaError
from app.schemas.analysis import AnalysisResponse, APIError, MediaType, Readiness

router = APIRouter()
MULTIPART_OVERHEAD = 64 * 1024
UPLOAD_TIMEOUT_SECONDS = 30
MULTIPART_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}
ANALYSIS_ERRORS = {
    400: {"model": APIError, "description": "Invalid or corrupt media"},
    413: {"model": APIError, "description": "Media exceeds limits"},
    415: {"model": APIError, "description": "Unsupported format"},
    422: {"model": APIError, "description": "Invalid multipart request"},
    503: {"model": APIError, "description": "Detector unavailable or busy"},
}


class UploadTooLarge(MultiPartException):
    pass


async def _bounded_stream(request: Request, limit: int) -> AsyncGenerator[bytes]:
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > limit:
            raise UploadTooLarge("Upload exceeds the allowed size.")
        yield chunk


@asynccontextmanager
async def _read_upload(request: Request, file_limit: int) -> AsyncIterator[FormData]:
    content_type = (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
    )
    if content_type != "multipart/form-data":
        raise HTTPException(422, "Send multipart/form-data with a single file field.")
    body_limit = file_limit + MULTIPART_OVERHEAD
    try:
        size = int(request.headers.get("content-length", "0"))
    except ValueError as error:
        raise HTTPException(422, "Invalid Content-Length.") from error
    if size > body_limit:
        raise HTTPException(413, "Upload exceeds the allowed size.")
    try:
        async with asyncio.timeout(UPLOAD_TIMEOUT_SECONDS):
            form = await MultiPartParser(
                request.headers,
                _bounded_stream(request, body_limit),
                max_files=1,
                max_fields=0,
            ).parse()
    except UploadTooLarge as error:
        raise HTTPException(413, str(error)) from error
    except (MultiPartException, ClientDisconnect, TimeoutError) as error:
        raise HTTPException(422, "Incomplete or invalid multipart upload.") from error
    try:
        yield form
    finally:
        await form.close()


async def _analyze(request: Request, media_type: MediaType) -> AnalysisResponse:
    state = request.app.state
    detector = state.detectors.get(media_type)
    if detector is None:
        raise HTTPException(503, "Detector model is unavailable.")
    if state.inference_lock.locked():
        raise HTTPException(
            503, "Detector is busy. Retry after the current upload completes."
        )

    settings = state.settings
    file_limit = (
        settings.image_max_bytes if media_type == "image" else settings.video_max_bytes
    )
    async with state.inference_lock:
        async with _read_upload(request, file_limit) as form:
            upload = form.get("file")
            if not isinstance(upload, UploadFile) or not upload.size:
                raise HTTPException(422, "Provide one nonempty file field named file.")
            if upload.size > file_limit:
                raise HTTPException(413, "Upload exceeds the allowed size.")
            try:
                return await run_in_threadpool(
                    analyze,
                    upload.file,
                    media_type,
                    detector.classifier,
                    settings,
                    detector.model,
                )
            except MediaError as error:
                raise HTTPException(error.status_code, str(error)) from error


@router.get("/ready", responses={503: ANALYSIS_ERRORS[503]})
def readiness(request: Request) -> Readiness:
    detectors = request.app.state.detectors
    image = detectors.get("image")
    if image is None or detectors.get("video") is None:
        raise HTTPException(503, "Detector model is unavailable.")
    # The existing response has one model field. Return the image route's model.
    return Readiness(status="ready", model=image.model)


@router.post(
    "/api/v1/analyze/image", openapi_extra=MULTIPART_BODY, responses=ANALYSIS_ERRORS
)
async def analyze_image(request: Request) -> AnalysisResponse:
    return await _analyze(request, "image")


@router.post(
    "/api/v1/analyze/video", openapi_extra=MULTIPART_BODY, responses=ANALYSIS_ERRORS
)
async def analyze_video(request: Request) -> AnalysisResponse:
    return await _analyze(request, "video")
