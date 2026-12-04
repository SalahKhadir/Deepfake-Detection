from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, PositiveFloat, PositiveInt, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DEEPFAKE_API_")

    name: str = "Deepfake Detection API"
    version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False

    models_dir: Path = Path("/models")
    image_max_bytes: PositiveInt = 10 * 1024 * 1024
    image_max_pixels: PositiveInt = 25_000_000
    video_max_bytes: PositiveInt = 50 * 1024 * 1024
    video_max_seconds: PositiveFloat = 60
    video_max_frames: Annotated[int, Field(ge=1, le=12)] = 12
    video_max_pixels: PositiveInt = 8_294_400
    inference_threads: PositiveInt = 2
    image_model: Literal["vit", "gend"] = "vit"
    video_model: Literal["vit", "gend"] = "vit"
    experimental_gend_video: bool = False

    @model_validator(mode="after")
    def require_video_opt_in(self) -> "Settings":
        if self.video_model == "gend" and not self.experimental_gend_video:
            raise ValueError(
                "GenD video requires DEEPFAKE_API_EXPERIMENTAL_GEND_VIDEO=true"
            )
        return self
