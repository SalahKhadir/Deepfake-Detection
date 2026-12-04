"""Offline GenD classifier and YuNet face alignment for the development experiment."""

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from safetensors.torch import load_file
from torch import nn
from torch.nn import functional as F
from torchvision.transforms import InterpolationMode
from torchvision.transforms import functional as TF
from transformers import (
    CLIPConfig,
    CLIPImageProcessor,
    CLIPModel,
    CLIPVisionModelWithProjection,
)

from app.schemas.analysis import Scores
from ml.evaluation.prepare_hidf import sha256

GEND_REVISION = "891ce014a0308386c4d7d25b3dcf436a22db5504"
YUNET_REVISION = "3cc26e7f1014a5ee5d74a42acee58bafc9d0a310"
CLIP_REVISION = "32bd64288804d66eefd0ccbe215aa642df71cc41"
YUNET_FILE = "face_detection_yunet_2023mar.onnx"
ARTIFACTS = {
    "model.safetensors": (
        1215928160,
        "d76f0bdfd74a29fe1b1c1b84a80ac92486993e426878e8c7a3944281fbb96833",
    ),
    YUNET_FILE: (
        232589,
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "gend_config.json": (
        193,
        "7f2761e13678191774a152121f1630d19baa33a74216dd264d54445d96b16229",
    ),
    "clip_config.json": (
        4519,
        "8a09b467700c58138c29d53c605b34ebc69beaadd13274a8a2af8ad2c2f4032a",
    ),
    "clip_preprocessor_config.json": (
        316,
        "910e70b3956ac9879ebc90b22fb3bc8a75b6a0677814500101a4c072bd7857bd",
    ),
}

FACE_SCALE = 1.3
FACE_THRESHOLD = 0.5
FACE_NMS = 0.3
MAX_DETECT_SIDE = 640
MAX_ALIGNED_SIDE = 2048
FACE_TEMPLATE = np.array(
    [[0.34, 0.46], [0.66, 0.46], [0.50, 0.64], [0.37, 0.82], [0.63, 0.82]],
    dtype=np.float32,
)
LABELS = ("real", "fake")


def verify_artifacts(directory: Path) -> None:
    for name, (length, digest) in ARTIFACTS.items():
        path = directory / name
        if (
            not path.is_file()
            or path.stat().st_size != length
            or sha256(path) != digest
        ):
            raise ValueError(f"Missing or invalid experimental artifact: {name}")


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


class GenDReference:
    """Execute the published CLIPEncoder and LinearNorm operations locally."""

    def __init__(
        self, config: CLIPConfig, prep: dict, state: dict[str, torch.Tensor]
    ) -> None:
        # The upstream class constructs CLIP's text tower but never uses it for GenD.
        with torch.device("meta"):
            clip = CLIPModel(config).eval()
        vision_prefix = "feature_extractor.vision_model."
        self.vision = clip.vision_model
        self.vision.load_state_dict(
            {
                key.removeprefix(vision_prefix): tensor
                for key, tensor in state.items()
                if key.startswith(vision_prefix)
            },
            strict=True,
            assign=True,
        )
        embeddings = self.vision.embeddings
        embeddings.position_ids = torch.arange(embeddings.num_positions).unsqueeze(0)
        self.processor = CLIPImageProcessor.from_dict(prep)
        self.weight = state["model.linear.weight"]
        self.bias = state["model.linear.bias"]

    def logits(self, pixels: torch.Tensor) -> torch.Tensor:
        pooled = self.vision(pixels).pooler_output
        return F.linear(F.normalize(pooled, p=2, dim=1), self.weight, self.bias)


class GenDClassifier:
    def __init__(self, directory: Path, *, with_reference: bool = False) -> None:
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
        self.reference = (
            GenDReference(clip_config, prep, state) if with_reference else None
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

    @torch.inference_mode()
    def parity(self, image: Image.Image) -> dict:
        """Check the port against the authors' CLIP processor and LinearNorm forward."""
        if self.reference is None:
            raise ValueError("GenD reference forward was not initialized")
        reference_pixels = self.reference.processor(images=image, return_tensors="pt")[
            "pixel_values"
        ]
        pixels = self.pixels(image)
        torch.testing.assert_close(pixels, reference_pixels, atol=1e-6, rtol=0)
        reference_logits = self.reference.logits(reference_pixels)
        logits = self.logits(image)
        torch.testing.assert_close(logits, reference_logits, atol=1e-5, rtol=1e-5)
        return {
            "reference_logits_real_fake": reference_logits[0].tolist(),
            "local_logits_real_fake": logits[0].tolist(),
            "input_max_abs_diff": (pixels - reference_pixels).abs().max().item(),
            "logit_max_abs_diff": (logits - reference_logits).abs().max().item(),
        }

    def classify(self, image: Image.Image) -> Scores:
        real, fake = self.logits(image).softmax(dim=-1)[0].tolist()
        return Scores(real=real, fake=fake)


@dataclass(frozen=True)
class Face:
    box: tuple[float, ...]
    landmarks: tuple[float, ...]
    confidence: float


def primary_face(detections: np.ndarray | None, width: int, height: int) -> Face | None:
    faces = []
    if detections is None:
        return None
    for detection in detections:
        if not np.isfinite(detection).all():
            continue
        x, y, w, h, *rest = map(float, detection)
        if w > 0 and h > 0 and x < width and y < height and x + w > 0 and y + h > 0:
            faces.append(Face((x, y, w, h), tuple(rest[:10]), rest[10]))
    return min(
        faces,
        key=lambda face: (
            -face.box[2] * face.box[3],
            (2 * face.box[0] + face.box[2] - width) ** 2
            + (2 * face.box[1] + face.box[3] - height) ** 2,
            -face.confidence,
            face.box,
            face.landmarks,
        ),
        default=None,
    )


def align_face(image: Image.Image, face: Face) -> Image.Image | None:
    landmarks = np.asarray(face.landmarks, dtype=np.float32).reshape(5, 2)
    # YuNet's order is subject-right eye, left eye, nose, right and left mouth.
    pairs = np.triu_indices(5, k=1)
    distances = np.linalg.norm(landmarks[:, None] - landmarks[None, :], axis=-1)[pairs]
    template_distances = np.linalg.norm(
        FACE_TEMPLATE[:, None] - FACE_TEMPLATE[None, :], axis=-1
    )[pairs]
    side = int(np.rint(np.mean(distances / template_distances) * FACE_SCALE))
    if distances.min() < 1 or not 16 <= side <= MAX_ALIGNED_SIDE:
        return None
    target = (FACE_TEMPLATE + (FACE_SCALE - 1) / 2) * (side / FACE_SCALE)
    affine, _ = cv2.estimateAffinePartial2D(landmarks, target, method=cv2.LMEDS)
    if affine is None or not np.isfinite(affine).all() or np.hypot(*affine[0, :2]) <= 0:
        return None
    rgb = cv2.warpAffine(
        np.asarray(image), affine, (side, side), flags=cv2.INTER_LINEAR
    )
    return Image.fromarray(rgb)


class YuNet:
    def __init__(self, model_path: Path) -> None:
        self.detector = cv2.FaceDetectorYN.create(
            str(model_path),
            "",
            (320, 320),
            FACE_THRESHOLD,
            FACE_NMS,
            5000,
            cv2.dnn.DNN_BACKEND_OPENCV,
            cv2.dnn.DNN_TARGET_CPU,
        )

    def locate(self, image: Image.Image) -> Face | None:
        width, height = image.size
        bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
        if max(width, height) > MAX_DETECT_SIDE:
            scale = MAX_DETECT_SIDE / max(width, height)
            bgr = cv2.resize(
                bgr,
                (max(1, round(width * scale)), max(1, round(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        self.detector.setInputSize((bgr.shape[1], bgr.shape[0]))
        _, detections = self.detector.detect(bgr)
        if detections is not None:
            detections[:, [0, 2, 4, 6, 8, 10, 12]] *= width / bgr.shape[1]
            detections[:, [1, 3, 5, 7, 9, 11, 13]] *= height / bgr.shape[0]
        return primary_face(detections, width, height)
