from dataclasses import dataclass

from app.core.config import Settings
from app.inference.analysis import MODEL_INFO, Classifier
from app.inference.detector import Detector
from app.inference.gend_spec import GEND_ARCHITECTURE, GEND_NAME
from app.schemas.analysis import ModelInfo


@dataclass(frozen=True)
class SelectedDetector:
    classifier: Classifier
    model: ModelInfo


def load_detector(name: str, settings: Settings) -> SelectedDetector:
    if name == "vit":
        return SelectedDetector(
            Detector(settings.models_dir, settings.inference_threads), MODEL_INFO
        )
    if name == "gend":
        from app.inference.gend import GenDDetector

        return SelectedDetector(
            GenDDetector(settings.models_dir, settings.inference_threads),
            ModelInfo(name=GEND_NAME, architecture=GEND_ARCHITECTURE),
        )
    raise ValueError(f"Unknown configured detector: {name}")
