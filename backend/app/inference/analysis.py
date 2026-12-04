from statistics import mean
from time import perf_counter
from typing import BinaryIO, Protocol

from PIL import Image

from app.core.config import Settings
from app.inference.model_spec import MODEL_ARCHITECTURE, MODEL_NAME
from app.preprocessing.media import (
    decode_frame,
    decode_image,
    video_file,
    video_samples,
)
from app.schemas.analysis import (
    AnalysisResponse,
    FrameAnalysis,
    MediaType,
    ModelInfo,
    Scores,
)

MODEL_INFO = ModelInfo(name=MODEL_NAME, architecture=MODEL_ARCHITECTURE)


class Classifier(Protocol):
    def classify(self, image: Image.Image) -> Scores: ...


def analyze(
    source: BinaryIO,
    media_type: MediaType,
    detector: Classifier,
    settings: Settings,
    model: ModelInfo = MODEL_INFO,
) -> AnalysisResponse:
    started = perf_counter()
    inference_seconds = 0.0
    frames: list[FrameAnalysis] = []

    def classify(image: Image.Image) -> Scores:
        nonlocal inference_seconds
        inference_started = perf_counter()
        result = detector.classify(image)
        inference_seconds += perf_counter() - inference_started
        return result

    if media_type == "image":
        with decode_image(source, settings.image_max_pixels) as image:
            scores = classify(image)
    else:
        with video_file(source) as path:
            demuxer, timestamps = video_samples(path, settings)
            for index, timestamp in enumerate(timestamps):
                with decode_frame(path, timestamp, demuxer) as image:
                    scores = classify(image)
                frames.append(
                    FrameAnalysis(
                        frame_index=index,
                        timestamp_seconds=timestamp,
                        fake_score=scores.fake,
                        real_score=scores.real,
                    )
                )
        scores = Scores(
            real=mean(frame.real_score for frame in frames),
            fake=mean(frame.fake_score for frame in frames),
        )
    return AnalysisResponse(
        media_type=media_type,
        prediction="fake" if scores.fake >= 0.5 else "real",
        scores=scores,
        model=model,
        processing_time_ms=round((perf_counter() - started) * 1000),
        inference_time_ms=round(inference_seconds * 1000),
        frames_analyzed=len(frames) if media_type == "video" else 1,
        frames=frames,
    )
