import hashlib
from pathlib import Path

GEND_NAME = "yermandy/GenD_CLIP_L_14"
GEND_ARCHITECTURE = "CLIP ViT-L/14"
GEND_PATH = Path("artifacts/gend-ab")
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

SOURCES = {
    "model.safetensors": (GEND_NAME, GEND_REVISION, "model.safetensors"),
    "gend_config.json": (GEND_NAME, GEND_REVISION, "config.json"),
    YUNET_FILE: ("opencv/face_detection_yunet", YUNET_REVISION, YUNET_FILE),
    "clip_config.json": ("openai/clip-vit-large-patch14", CLIP_REVISION, "config.json"),
    "clip_preprocessor_config.json": (
        "openai/clip-vit-large-patch14",
        CLIP_REVISION,
        "preprocessor_config.json",
    ),
}


def verified(path: Path, name: str) -> bool:
    size, digest = ARTIFACTS[name]
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == digest


def verify_artifacts(directory: Path) -> None:
    for name in ARTIFACTS:
        if not verified(directory / name, name):
            raise ValueError(f"Missing or invalid GenD artifact: {name}")
