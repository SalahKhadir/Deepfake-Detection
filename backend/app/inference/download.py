import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from app.inference.model_spec import (
    ARTIFACT_PATH,
    ARTIFACTS,
    MODEL_NAME,
    MODEL_REVISION,
    verified,
)


def download(root: Path) -> Path:
    directory = root / ARTIFACT_PATH
    directory.mkdir(parents=True, exist_ok=True)
    for name, (size, _) in ARTIFACTS.items():
        destination = directory / name
        if verified(destination, name):
            print(f"Verified existing {name}", flush=True)
            continue
        url = f"https://huggingface.co/{MODEL_NAME}/resolve/{MODEL_REVISION}/{name}?download=true"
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
                if not verified(temporary, name):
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
    print(download(parser.parse_args().models_dir))
