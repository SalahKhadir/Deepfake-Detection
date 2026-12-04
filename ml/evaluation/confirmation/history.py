"""Recreate the combined history expected by the locked confirmation."""

import csv
import hashlib
import json
from pathlib import Path

workspace = Path("/workspace")
reports = Path("/reports")
plan = json.loads((reports / "preregistration.json").read_text(encoding="utf-8"))
combined = []
for key in ("pilot", "face-dev-01"):
    info = plan["historical_cohorts"][key]
    path = workspace / info["provenance"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
        raise ValueError(f"Unexpected {key} provenance")
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        combined.extend(reader)
        fieldnames = reader.fieldnames

target = reports / "history-provenance.csv"
with target.open("x", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(combined)
if (
    hashlib.sha256(target.read_bytes()).hexdigest()
    != plan["combined_provenance_sha256"]
):
    raise ValueError("Combined provenance failed its preregistered SHA-256")
