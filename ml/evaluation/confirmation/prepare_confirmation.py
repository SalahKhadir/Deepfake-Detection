"""Prepare and verify a deterministic, untouched HiDF confirmation corpus."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.core.config import Settings
from app.preprocessing.media import decode_frame, decode_image, video_samples
from ml.evaluation.compare_face_crop import verify_provenance
from ml.evaluation.evaluate import read_manifest
from ml.evaluation.prepare_hidf import frame_signatures, prepare, sha256

WORKSPACE = Path("/workspace")
REPORT = Path("/reports")
PROCESSED = WORKSPACE / "datasets/processed/hidf-v1"
RAW = WORKSPACE / "datasets/raw/hidf-v1"
DEST = Path("/processed/hidf-v1/gend-confirm-01")
PROTOCOL_HASH = "b992e8aeca85e960e446d5887c8d9284cea49ef4e43f8b975e5349ced0cdebb2"


def csv_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as source:
        return list(csv.DictReader(source, strict=True))


def record(path, value):
    with path.open("x", encoding="utf-8") as out:
        print(json.dumps(value, indent=2, sort_keys=True, allow_nan=False), file=out)


def observations(provenance, base, settings, keep_thumbnails=False):
    collected = []
    for row in provenance:
        path = base / row["relative_path"]
        if sha256(path) != row["sample_sha256"]:
            raise ValueError(f"Sample digest mismatch: {row['sample_id']}")
        with ExitStack() as contexts:
            if row["media_type"] == "image":
                source = contexts.enter_context(path.open("rb"))
                image = contexts.enter_context(
                    decode_image(source, settings.image_max_pixels)
                )
            else:
                demuxer, timestamps = video_samples(path, settings)
                seek = float(row["review_seek_seconds"])
                if seek != timestamps[len(timestamps) // 2]:
                    raise ValueError(f"Review frame mismatch: {row['sample_id']}")
                image = contexts.enter_context(decode_frame(path, seek, demuxer))
            pixel_digest, dhash = frame_signatures(image)
            thumb = ImageOps.contain(image, (140, 140)) if keep_thumbnails else None
            collected.append((row, pixel_digest, dhash, thumb))
    return collected


def find_overlap(current, past):
    flags = []
    for i, (row, pixels, dhash, _) in enumerate(current):
        candidates = [("previous", item) for item in past]
        candidates += [("confirmation", item) for item in current[:i]]
        for origin, (other, other_pixels, other_hash, _) in candidates:
            if origin == "confirmation" and row["group_id"] == other["group_id"]:
                continue
            distance = (dhash ^ other_hash).bit_count()
            same_pixels = pixels == other_pixels
            if same_pixels or distance <= 5:
                flags.append(
                    {
                        "sample_id": row["sample_id"],
                        "group_id": row["group_id"],
                        "other_id": other["sample_id"],
                        "other_group": other["group_id"],
                        "origin": origin,
                        "dhash_distance": distance,
                        "same_pixels": same_pixels,
                    }
                )
    return flags


def verify_sources(provenance, previous, settings, candidate):
    for field in ("group_id", "base_id", "donor_id"):
        if {row[field] for row in provenance} & {row[field] for row in previous}:
            raise ValueError(f"Historical overlap: {field}")

    def members(rows):
        return {(row["archive"], row["archive_member"]) for row in rows}

    def digests(rows):
        return {
            row[field] for row in rows for field in ("source_sha256", "sample_sha256")
        }

    if members(provenance) & members(previous) or digests(provenance) & digests(
        previous
    ):
        raise ValueError("Historical archive member or hash overlap")
    if len(members(provenance)) != len(provenance):
        raise ValueError("Duplicate source member")
    for field in ("base_id", "donor_id"):
        image_ids = {row[field] for row in provenance if row["media_type"] == "image"}
        video_ids = {row[field] for row in provenance if row["media_type"] == "video"}
        if image_ids & video_ids:
            raise ValueError(f"Cross-modality overlap: {field}")
    with ExitStack() as contexts:
        archives = {
            label: contexts.enter_context(ZipFile(RAW / f"{label.title()}-vid.zip"))
            for label in ("real", "fake")
        }
        for row in provenance:
            label = row["ground_truth"]
            base, donor = row["base_id"], row["donor_id"]
            expected = f"{base}.mp4" if label == "real" else f"{base}_{donor}.mp4"
            if (
                PurePosixPath(row["archive_member"]).name != expected
                or row["archive"] != f"{label.title()}-vid.zip"
            ):
                raise ValueError(f"Source label/name mismatch: {row['sample_id']}")
            with archives[label].open(row["archive_member"]) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != row["source_sha256"]:
                raise ValueError(f"ZIP member digest mismatch: {row['sample_id']}")
            limit = (
                settings.image_max_bytes
                if row["media_type"] == "image"
                else settings.video_max_bytes
            )
            if not 0 < (candidate / row["relative_path"]).stat().st_size <= limit:
                raise ValueError(f"Media byte limit: {row['sample_id']}")


def render_contact_sheets(current, folder):
    folder.mkdir()
    files = []
    font = ImageFont.load_default(size=13)
    title_font = ImageFont.load_default(size=18)
    for media in ("image", "video"):
        groups = defaultdict(dict)
        for row, _, _, thumb in current:
            if row["media_type"] == media:
                groups[row["group_id"]][row["ground_truth"]] = (row, thumb)
        pairs = list(groups.items())
        for page, start in enumerate(range(0, len(pairs), 9), 1):
            sheet = Image.new("RGB", (930, 590), "#121b2b")
            draw = ImageDraw.Draw(sheet)
            draw.text(
                (12, 10),
                f"HiDF confirmation / {media} / pairs {start + 1} to {min(start + 9, len(pairs))}",
                font=title_font,
                fill="white",
            )
            for index, (group, pair) in enumerate(pairs[start : start + 9]):
                x, y = 12 + (index % 3) * 306, 42 + (index // 3) * 179
                draw.text((x, y), group, font=font, fill="#c9d8ec")
                for column, label in enumerate(("real", "fake")):
                    row, thumb = pair[label]
                    left = x + column * 147
                    seek = (
                        f" {float(row['review_seek_seconds']):.2f}s"
                        if media == "video"
                        else ""
                    )
                    draw.text(
                        (left, y + 15), label.upper() + seek, font=font, fill="#ffffff"
                    )
                    sheet.paste(thumb, (left + (140 - thumb.width) // 2, y + 32))
            name = f"{media}-{page:02d}.jpg"
            sheet.save(folder / name, quality=87, optimize=True)
            sheet.close()
            files.append(name)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visual-exclusions", action="store_true")
    args = parser.parse_args()
    dest = DEST.with_name(DEST.name + "-reviewed") if args.visual_exclusions else DEST
    lock_path = REPORT / (
        "reviewed-dataset-lock.json" if args.visual_exclusions else "dataset-lock.json"
    )
    contact_sheets = REPORT / (
        "reviewed-contact-sheets" if args.visual_exclusions else "contact-sheets"
    )
    if dest.exists() or lock_path.exists():
        raise FileExistsError("Confirmation destination must be fresh")
    protocol = REPORT / "preregistration.json"
    if sha256(protocol) != PROTOCOL_HASH:
        raise ValueError("Preregistration digest mismatch")
    plan = json.loads(protocol.read_text(encoding="utf-8"))
    settings = Settings()
    if settings.model_dump(exclude={"models_dir"}) != plan["settings"]:
        raise ValueError("Preparation settings differ from the frozen environment")
    prior = []
    history_path = REPORT / "history-provenance.csv"
    if sha256(history_path) != plan["combined_provenance_sha256"]:
        raise ValueError("Combined provenance digest mismatch")
    for name, info in plan["historical_cohorts"].items():
        path = WORKSPACE / info["provenance"]
        if sha256(path) != info["sha256"]:
            raise ValueError("Historical provenance digest mismatch")
        prior.extend(observations(csv_rows(path), PROCESSED / name, settings))
    previous = [item[0] for item in prior]

    rules = plan["confirmation"]
    target = rules["pairs"]
    visual_path = REPORT / "visual-exclusions.json"
    visual = (
        json.loads(visual_path.read_text(encoding="utf-8"))
        if args.visual_exclusions
        else {}
    )
    banned = set(visual)
    all_flags = []
    with TemporaryDirectory(dir=dest.parent, prefix="confirm-staging-") as scratch:
        attempt = 0
        while True:
            attempt += 1
            candidate = Path(scratch) / str(attempt)
            print(
                f"Preparing confirmation selection {attempt}, {len(banned)} extra exclusions",
                flush=True,
            )
            summary = prepare(
                RAW,
                candidate,
                settings,
                rules["seed"],
                target,
                banned,
                exclude_provenance=history_path,
                split=rules["split"],
            )
            manifest = candidate / "test.csv"
            provenance_path = candidate / "provenance.csv"
            provenance = csv_rows(provenance_path)
            if provenance:
                samples = read_manifest(
                    manifest.read_bytes(), candidate, rules["split"]
                )
                verify_provenance(samples, provenance_path)
            verify_sources(provenance, previous, settings, candidate)
            current = observations(
                provenance, candidate, settings, keep_thumbnails=True
            )
            matches = find_overlap(current, prior)
            if not matches:
                break
            for match in matches:
                all_flags.append({"attempt": attempt, **match})
                banned.add(match["group_id"])
                if match["origin"] == "confirmation":
                    banned.add(match["other_group"])
        groups = defaultdict(list)
        for row in provenance:
            groups[row["group_id"]].append(row)
        for rows in groups.values():
            if (
                Counter(row["ground_truth"] for row in rows) != {"real": 1, "fake": 1}
                or len(
                    {
                        (row["media_type"], row["base_id"], row["donor_id"])
                        for row in rows
                    }
                )
                != 1
            ):
                raise ValueError("Invalid real/fake group in confirmation manifest")
        counts = Counter((row["media_type"], row["ground_truth"]) for row in provenance)
        complete = all(
            counts[media, label] == size
            for media, size in target.items()
            for label in ("real", "fake")
        )
        sheets = render_contact_sheets(current, contact_sheets)
        manifest_digest, provenance_digest = sha256(manifest), sha256(provenance_path)
        candidate.rename(dest)
    status = {
        "eligible_for_inference": complete,
        "protocol_sha256": PROTOCOL_HASH,
        "manifest_sha256": manifest_digest,
        "provenance_sha256": provenance_digest,
        "groups": len(groups),
        "media_count": len(provenance),
        "counts": summary["selected"],
        "verified_prior_media": len(prior),
        "verified_sample_and_archive_hashes": len(provenance),
        "contact_sheets": sheets,
        "excluded_near_groups": sorted(banned - visual.keys()),
        "removed_suspects": all_flags,
        "visually_excluded_groups": visual,
        "visual_exclusions_sha256": sha256(visual_path)
        if args.visual_exclusions
        else None,
        "contact_sheets_directory": contact_sheets.name,
        "final_cross_group_matches_at_most_5_dhash_bits": len(matches),
        "available_source_ids": ["group_id", "archive/member", "base_id", "donor_id"],
    }
    record(lock_path if complete else REPORT / "incomplete-dataset.json", status)
    print(json.dumps(status, sort_keys=True), flush=True)
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
