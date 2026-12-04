import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from app.inference import gend_spec
from app.inference.model_spec import (
    ARTIFACT_PATH,
    ARTIFACTS,
    MODEL_NAME,
    MODEL_REVISION,
    verified,
)


def download(root: Path, model: str = "vit") -> Path:
    if model == "gend":
        directory = root / gend_spec.GEND_PATH
        artifacts = gend_spec.ARTIFACTS
        sources = gend_spec.SOURCES
        verify = gend_spec.verified
    else:
        directory = root / ARTIFACT_PATH
        artifacts = ARTIFACTS
        sources = {name: (MODEL_NAME, MODEL_REVISION, name) for name in artifacts}
        verify = verified
    directory.mkdir(parents=True, exist_ok=True)
    for name, (size, _) in artifacts.items():
        destination = directory / name
        if verify(destination, name):
            print(f"Verified existing {name}", flush=True)
            continue
        repository, revision, filename = sources[name]
        url = f"https://huggingface.co/{repository}/resolve/{revision}/{filename}?download=true"
        print(f"Downloading {name} ({size} bytes)", flush=True)
        with NamedTemporaryFile(dir=directory, delete=False) as output:
            temporary = Path(output.name)
            try:
                with urlopen(url, timeout=60) as response:
                    remaining = size
                    while chunk := response.read(min(1024 * 1024, remaining + 1)):
                        remaining -= len(chunk)
                        if remaining < 0:
                            raise ValueError(f"Unexpected size for {name}")
                        output.write(chunk)
                output.close()
                if not verify(temporary, name):
                    raise ValueError(f"Size or SHA-256 mismatch for {name}")
                temporary.chmod(0o644)
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
    return directory


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Download the pinned CPU detector artifacts."
    )
    parser.add_argument("--models-dir", type=Path, default=Path("/models"))
    parser.add_argument("--model", choices=("vit", "gend"), default="vit")
    args = parser.parse_args()
    print(download(args.models_dir, args.model))
