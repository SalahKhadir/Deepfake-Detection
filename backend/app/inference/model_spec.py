import hashlib
from pathlib import Path

MODEL_NAME = "dima806/deepfake_vs_real_image_detection"
MODEL_REVISION = "29e4cf9efc543845610045f6ba7e88e5cf9d9301"
MODEL_ARCHITECTURE = "ViT"
ARTIFACT_PATH = Path("artifacts") / MODEL_NAME / MODEL_REVISION
ARTIFACTS = {
    "config.json": (
        726,
        "11bf93504ca2fed8f285127f407b235739873a85d4ec182939a6f8faebb62d3d",
    ),
    "preprocessor_config.json": (
        325,
        "a34861a24e781942424ad790b82bc99348404a2e64ea882de88c40905851698d",
    ),
    "model.safetensors": (
        343223968,
        "b38e7d3de2be44b224cb4cffe881a0c4b75f7283c5d4a2017fbadd58bd41fdef",
    ),
}


def verified(path: Path, name: str) -> bool:
    size, digest = ARTIFACTS[name]
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == digest
