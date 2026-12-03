from typing import Annotated, Literal

from pydantic import BaseModel, Field

Score = Annotated[float, Field(ge=0, le=1)]
Prediction = Literal["real", "fake"]
MediaType = Literal["image", "video"]


class Scores(BaseModel):
    real: Score
    fake: Score


class ModelInfo(BaseModel):
    name: str
    architecture: str


class FrameAnalysis(BaseModel):
    frame_index: int
    timestamp_seconds: float
    fake_score: Score
    real_score: Score


class AnalysisResponse(BaseModel):
    media_type: MediaType
    prediction: Prediction
    scores: Scores
    model: ModelInfo
    processing_time_ms: int
    inference_time_ms: int
    frames_analyzed: int
    frames: list[FrameAnalysis]


class Readiness(BaseModel):
    status: Literal["ready"]
    model: ModelInfo


class APIError(BaseModel):
    detail: str
