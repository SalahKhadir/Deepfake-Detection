"""CPU FP32 GenD inference with the validated face preprocessing."""

import json
import logging
from pathlib import Path

import cv2
import torch
from PIL import Image
from safetensors.torch import load_file
from torch import nn
from torchvision.transforms import InterpolationMode
from torchvision.transforms import functional as TF
from transformers import CLIPConfig, CLIPVisionModelWithProjection

from app.inference.gend_spec import GEND_PATH, YUNET_FILE, verify_artifacts
from app.preprocessing.faces import YuNet
from app.schemas.analysis import Scores

logger = logging.getLogger("uvicorn.error")
LABELS = ("real", "fake")


def load_checkpoint(
    state: dict[str, torch.Tensor], clip: nn.Module, head: nn.Module
) -> None:
    sections = (("feature_extractor.", clip), ("model.linear.", head))
    expected = {
        prefix + key for prefix, module in sections for key in module.state_dict()
    }
    missing = sorted(expected - state.keys())
    unexpected = sorted(state.keys() - expected)
    if missing or unexpected:
        raise ValueError(f"GenD checkpoint keys differ: {missing=} {unexpected=}")
    if any(
        tensor.dtype != torch.float32 or tensor.device.type != "cpu"
        for tensor in state.values()
    ):
        raise ValueError("GenD checkpoint tensors must be FP32 on CPU")
    for prefix, module in sections:
        module.load_state_dict(
            {key: state[prefix + key] for key in module.state_dict()},
            strict=True,
            assign=True,
        )


class GenDClassifier:
    def __init__(self, directory: Path) -> None:
        model_info = json.loads(
            (directory / "gend_config.json").read_text(encoding="utf-8")
        )
        if (
            model_info["architectures"] != ["GenD"]
            or model_info["head"] != "LinearNorm"
            or model_info["backbone"] != "openai/clip-vit-large-patch14"
            or model_info["dtype"] != "float32"
        ):
            raise ValueError("Unexpected GenD architecture, backbone or precision")

        clip_config = CLIPConfig.from_json_file(directory / "clip_config.json")
        config = clip_config.vision_config
        self.clip = CLIPVisionModelWithProjection(config).eval()
        self.head = nn.Linear(config.hidden_size, len(LABELS)).eval()
        state = load_file(directory / "model.safetensors", device="cpu")
        load_checkpoint(state, self.clip, self.head)
        prep = json.loads(
            (directory / "clip_preprocessor_config.json").read_text(encoding="utf-8")
        )
        self.size = prep["size"]
        self.rgb_mean = prep["image_mean"]
        self.rgb_std = prep["image_std"]
        if (
            self.size != prep["crop_size"]
            or self.size != config.image_size
            or prep["resample"] != 3
        ):
            raise ValueError("Unexpected GenD image preprocessing configuration")

    def pixels(self, image: Image.Image) -> torch.Tensor:
        if image.mode != "RGB":
            raise ValueError("Expected a decoded RGB image")
        resized = TF.resize(image, self.size, interpolation=InterpolationMode.BICUBIC)
        left = (resized.width - self.size) // 2
        top = (resized.height - self.size) // 2
        with resized.crop((left, top, left + self.size, top + self.size)) as cropped:
            rgb = TF.pil_to_tensor(cropped).to(torch.float32).div_(255.0)
        return TF.normalize(rgb, self.rgb_mean, self.rgb_std).unsqueeze(0)

    @torch.inference_mode()
    def logits(self, image: Image.Image) -> torch.Tensor:
        pooled = self.clip.vision_model(pixel_values=self.pixels(image)).pooler_output
        unit = pooled / torch.linalg.vector_norm(pooled, dim=1, keepdim=True).clamp_min(
            1e-12
        )
        return self.head(unit)

    def classify(self, image: Image.Image) -> Scores:
        real, fake = self.logits(image).softmax(dim=-1)[0].tolist()
        return Scores(real=real, fake=fake)


class GenDDetector:
    def __init__(self, models_dir: Path, threads: int) -> None:
        directory = models_dir / GEND_PATH
        verify_artifacts(directory)
        torch.set_num_threads(threads)
        cv2.setNumThreads(1)
        self.classifier = GenDClassifier(directory)
        self.locator = YuNet(directory / YUNET_FILE)
        with Image.new("RGB", (224, 224)) as blank:
            self.locator.locate(blank)
            self.classifier.classify(blank)

    def classify(self, image: Image.Image) -> Scores:
        aligned, reason = self.locator.aligned_face(image)
        if aligned is None:
            logger.info("GenD full-frame fallback: %s", reason)
            return self.classifier.classify(image)
        with aligned:
            return self.classifier.classify(aligned)
