"""Restore exactly the frozen source snapshot in a fresh replay directory."""

import hashlib
import json
import subprocess
import sys
import tarfile
from io import BytesIO
from pathlib import Path

checkout = Path(__file__).resolve().parents[3]
destination = Path(sys.argv[1]).resolve(strict=True)
plan = json.loads(Path(__file__).with_name("preregistration.json").read_bytes())
if any(destination.iterdir()):
    raise ValueError("Replay source directory must be empty")
archive = subprocess.check_output(
    ["git", "archive", plan["git_base_commit"], "backend"], cwd=checkout
)
with tarfile.open(fileobj=BytesIO(archive)) as source:
    source.extractall(destination, filter="data")
for name, expected in plan["frozen_source_sha256"].items():
    if name.startswith("backend/"):
        original = subprocess.check_output(
            ["git", "show", f"{plan['git_base_commit']}:{name}"], cwd=checkout
        )
    else:
        original = (checkout / name).read_bytes()
    lf = original.replace(b"\r\n", b"\n")
    for body in (original, lf, lf.replace(b"\n", b"\r\n")):
        if hashlib.sha256(body).hexdigest() == expected:
            restored = destination / name
            restored.parent.mkdir(parents=True, exist_ok=True)
            restored.write_bytes(body)
            break
    else:
        raise ValueError(f"Frozen source unavailable: {name}")
