from pathlib import Path

from PIL import Image

from app.inference.model_spec import ARTIFACT_PATH, ARTIFACTS, verified
from app.schemas.analysis import Scores


class Detector:
    def __init__(self, models_dir: Path, threads: int) -> None:
        path = models_dir / ARTIFACT_PATH
        for name in ARTIFACTS:
            if not verified(path / name, name):
                raise ValueError(f"Missing or invalid detector artifact: {name}")

        import torch
        from transformers import AutoImageProcessor, AutoModelForImageClassification

        torch.set_num_threads(threads)
        self.torch = torch
        self.processor = AutoImageProcessor.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, use_fast=False
        )
        self.model = AutoModelForImageClassification.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, use_safetensors=True
        )
        self.model.to("cpu").eval()
        config = self.model.config
        self.labels = {
            label.casefold(): index for index, label in config.id2label.items()
        }
        if (
            config.architectures != ["ViTForImageClassification"]
            or config.image_size != 224
            or self.labels != {"real": 0, "fake": 1}
        ):
            raise ValueError("Unexpected detector architecture, image size, or labels")

    def classify(self, image: Image.Image) -> Scores:
        with self.torch.inference_mode():
            inputs = self.processor(images=image, return_tensors="pt")
            logits = self.model(**inputs).logits[0]
            scores = logits.softmax(dim=0).tolist()
        return Scores(
            real=scores[self.labels["real"]], fake=scores[self.labels["fake"]]
        )
