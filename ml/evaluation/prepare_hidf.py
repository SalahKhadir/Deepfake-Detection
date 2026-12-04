"""Prepare an offline, paired HiDF v1 pilot without loading the detector."""

import argparse
import csv
import hashlib
import html
import json
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile, ZipInfo

from PIL import Image

from app.core.config import Settings
from app.preprocessing.media import (
    MediaError,
    decode_frame,
    decode_image,
    video_samples,
)
from ml.evaluation.evaluate import REQUIRED_FIELDS, read_manifest

SOURCE = "HiDF-v1-Zenodo-16140829"
FILES = {
    "Real-vid.zip": (842885152, "ee53b75850a7f54b45d61a78085eda0a"),
    "Fake-vid.zip": (715291222, "708890ccaedc3a6cccee0c1d3e64a711"),
    "metadata.csv": (1647437, "36357e2e43ee9155e314c051c6eb45a8"),
}
HIDF_ID = re.compile(r"[cf][0-9]+")
FAKE_STEM = re.compile(r"([cf][0-9]+)_([cf][0-9]+)")
MANIFEST_FIELDS = (*REQUIRED_FIELDS, "group_id")
PROVENANCE_FIELDS = (
    *MANIFEST_FIELDS,
    "archive",
    "archive_member",
    "base_id",
    "donor_id",
    "source_sha256",
    "sample_sha256",
    "frame_seek_seconds",
    "review_seek_seconds",
)
EXCLUSION_FIELDS = (
    "archive",
    "archive_member",
    "group_id",
    "media_type",
    "reason",
    "detail",
)
NEAR_FIELDS = ("first_id", "second_id", "first_group", "second_group", "distance")
NEAR_DISTANCE = 5


@dataclass(frozen=True)
class Pair:
    base: str
    donor: str
    real: ZipInfo
    fake: ZipInfo


@dataclass
class Asset:
    member: ZipInfo
    path: Path
    source_digest: str
    digest: str
    frame_seek: float | None
    review_seek: float
    pixels_digest: str
    difference_hash: int


class RejectedMedia(ValueError):
    def __init__(self, label: str, reason: str, detail: str) -> None:
        super().__init__(detail)
        self.label = label
        self.reason = reason


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify_inputs(raw: Path) -> dict:
    inputs = {}
    for name, (size, expected_md5) in FILES.items():
        path = raw / name
        if path.stat().st_size != size:
            raise ValueError(f"Unexpected byte count for {name}")
        md5 = hashlib.md5(usedforsecurity=False)
        sha = hashlib.sha256()
        with path.open("rb") as file:
            while chunk := file.read(1024 * 1024):
                md5.update(chunk)
                sha.update(chunk)
        if md5.hexdigest() != expected_md5:
            raise ValueError(f"Official MD5 mismatch for {name}")
        inputs[name] = {"bytes": size, "md5": expected_md5, "sha256": sha.hexdigest()}
    return inputs


def metadata_ids(path: Path) -> tuple[set[str], set[str], dict]:
    roles = defaultdict(set)
    counts: Counter[tuple[str, str]] = Counter()
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        fields = reader.fieldnames or []
        if not {"ID", "Img/Vid", "Base/Swap"} <= set(fields):
            raise ValueError("Unexpected HiDF metadata columns")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(
                    f"Invalid HiDF metadata width at line {reader.line_num}"
                )
            identifier = row["ID"].strip()
            modality = row["Img/Vid"].strip()
            role = row["Base/Swap"].strip()
            if (
                not HIDF_ID.fullmatch(identifier)
                or modality not in {"Vid", "Img"}
                or role not in {"Base", "Swap", "Base, Swap"}
            ):
                raise ValueError(f"Invalid HiDF metadata at line {reader.line_num}")
            roles[modality, identifier].add(role)
            counts[modality, role] += 1
    bases = {
        identifier
        for (modality, identifier), values in roles.items()
        if modality == "Vid" and values == {"Base"}
    }
    donors = {
        identifier
        for (modality, identifier), values in roles.items()
        if modality == "Img" and values in ({"Swap"}, {"Base, Swap"})
    }
    return (
        bases,
        donors,
        {
            "columns": fields,
            "rows": sum(counts.values()),
            "row_types": {
                f"{mode}/{role}": count for (mode, role), count in counts.items()
            },
            "ambiguous_role_ids": sum(len(values) > 1 for values in roles.values()),
        },
    )


def find_pairs(
    real: list[ZipInfo], fake: list[ZipInfo], bases: set[str], donors: set[str]
) -> tuple[list[Pair], list[dict]]:
    by_base = defaultdict(list)
    excluded = []
    counts = Counter(member.filename for member in fake)
    for member in real:
        base = PurePosixPath(member.filename).stem
        if base in bases:
            by_base[base].append(member)
        else:
            excluded.append(
                {
                    "archive": "Real-vid.zip",
                    "archive_member": member.filename,
                    "reason": "unverified_real_base",
                }
            )
    pairs = []
    paired_real = set()
    for member in fake:
        match = FAKE_STEM.fullmatch(PurePosixPath(member.filename).stem)
        if counts[member.filename] != 1:
            reason = "duplicate_archive_member"
        elif not match:
            reason = "unrecognized_fake_name"
        else:
            base, donor = match.groups()
            originals = by_base[base]
            if base not in bases or donor not in donors:
                reason = "unverified_metadata_ids"
            elif len(originals) != 1:
                reason = "ambiguous_real_base" if originals else "missing_real_base"
            else:
                pairs.append(Pair(base, donor, originals[0], member))
                paired_real.add(base)
                continue
        excluded.append(
            {
                "archive": "Fake-vid.zip",
                "archive_member": member.filename,
                "reason": reason,
            }
        )
    for base in by_base.keys() - paired_real:
        for member in by_base[base]:
            excluded.append(
                {
                    "archive": "Real-vid.zip",
                    "archive_member": member.filename,
                    "reason": "unpaired_real_base",
                }
            )
    return pairs, excluded


def rank(seed: str, value: str) -> str:
    return hashlib.sha256(f"{seed}|{value}".encode()).hexdigest()


def read_reviewed_links(path: Path) -> dict[str, set[str]]:
    links = defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if reader.fieldnames != ["kind", "id", "link"]:
            raise ValueError("Review link headers must be kind,id,link")
        for row in reader:
            kind, identifier, link = (row[field] or "" for field in reader.fieldnames)
            if (
                kind not in {"base", "donor"}
                or not HIDF_ID.fullmatch(identifier)
                or not link.strip()
            ):
                raise ValueError(f"Invalid review link at line {reader.line_num}")
            links[f"{kind}:{identifier}"].add(f"review:{link.strip()}")
    return dict(links)


def group_pairs(
    pairs: list[Pair], seed: str, reviewed_links: dict[str, set[str]] | None = None
) -> list[tuple[str, list[Pair]]]:
    # HiDF reuses ID strings across the video and image namespaces.
    by_key = defaultdict(list)
    keys = [{f"base:{pair.base}", f"donor:{pair.donor}"} for pair in pairs]
    if reviewed_links:
        known = set().union(*keys)
        if unknown := reviewed_links.keys() - known:
            raise ValueError(f"Unknown IDs in reviewed links: {sorted(unknown)}")
        keys = [
            pair_keys.union(*(reviewed_links.get(key, ()) for key in pair_keys))
            for pair_keys in keys
        ]
    for index, pair_keys in enumerate(keys):
        for key in pair_keys:
            by_key[key].append(index)
    visited = set()
    groups = []
    for start in range(len(pairs)):
        if start in visited:
            continue
        pending = [start]
        visited.add(start)
        component = []
        component_keys = set()
        while pending:
            index = pending.pop()
            component.append(pairs[index])
            for key in keys[index]:
                if key in component_keys:
                    continue
                component_keys.add(key)
                for neighbor in by_key[key]:
                    if neighbor not in visited:
                        visited.add(neighbor)
                        pending.append(neighbor)
        group_id = f"hidf-{rank(SOURCE, '|'.join(sorted(component_keys)))[:20]}"
        component.sort(key=lambda p: (rank(seed, p.fake.filename), p.fake.filename))
        groups.append((group_id, component))
    return sorted(groups, key=lambda group: (rank(seed, group[0]), group[0]))


def frame_signatures(image: Image.Image) -> tuple[str, int]:
    digest = hashlib.sha256(f"{image.size}|".encode())
    digest.update(image.tobytes())
    with (
        image.convert("L") as gray,
        gray.resize((9, 8), Image.Resampling.LANCZOS) as small,
    ):
        pixels = small.tobytes()
    fingerprint = 0
    for row in range(8):
        for col in range(8):
            offset = row * 9 + col
            fingerprint = (fingerprint << 1) | (pixels[offset] > pixels[offset + 1])
    return digest.hexdigest(), fingerprint


def read_pair_media(
    archives: dict[str, ZipFile], pair: Pair, work: Path, media: str, settings: Settings
) -> dict[str, Asset]:
    inputs = {}
    for label, member in (("real", pair.real), ("fake", pair.fake)):
        path = work / f"{label}.mp4"
        if not 0 < member.file_size <= settings.video_max_bytes:
            raise RejectedMedia(
                label, "invalid_size", "MP4 is empty or exceeds the backend byte limit"
            )
        try:
            with archives[label].open(member) as source, path.open("xb") as target:
                shutil.copyfileobj(source, target)
        except BadZipFile as error:
            raise RejectedMedia(label, "invalid_zip_member", str(error)) from error
        try:
            demuxer, timestamps = video_samples(path, settings)
        except MediaError as error:
            raise RejectedMedia(label, "invalid_video", str(error)) from error
        inputs[label] = (member, path, sha256(path), demuxer, timestamps)

    if media == "image":
        # Use the same seek for the pair, even if one of the clips is subsecond.
        preferred = min(1.0, *(item[4][-1] for item in inputs.values()))
        attempts = (preferred, 0.0) if preferred else (0.0,)
    else:
        attempts = (None,)

    for attempt, seek in enumerate(attempts):
        assets = {}
        try:
            for label, (
                member,
                path,
                source_digest,
                demuxer,
                timestamps,
            ) in inputs.items():
                if seek is None:
                    review_seek = timestamps[len(timestamps) // 2]
                    for timestamp in timestamps:
                        with decode_frame(path, timestamp, demuxer) as image:
                            if timestamp == review_seek:
                                pixels, fingerprint = frame_signatures(image)
                    asset_path, digest = path, source_digest
                else:
                    review_seek = seek
                    asset_path = work / f"{label}.png"
                    with decode_frame(path, seek, demuxer) as image:
                        image.save(asset_path)
                    if asset_path.stat().st_size > settings.image_max_bytes:
                        raise MediaError(413, "PNG exceeds the backend byte limit")
                    with (
                        asset_path.open("rb") as source,
                        decode_image(source, settings.image_max_pixels) as image,
                    ):
                        pixels, fingerprint = frame_signatures(image)
                    digest = sha256(asset_path)
                assets[label] = Asset(
                    member,
                    asset_path,
                    source_digest,
                    digest,
                    seek,
                    review_seek,
                    pixels,
                    fingerprint,
                )
            if (
                media == "image"
                and assets["real"].pixels_digest == assets["fake"].pixels_digest
            ):
                raise MediaError(400, "The paired frames have identical RGB pixels")
            return assets
        except MediaError as error:
            if attempt == len(attempts) - 1:
                raise RejectedMedia(label, "invalid_frame", str(error)) from error
    raise AssertionError("No frame extraction attempt")


def write_csv(path: Path, fields: Sequence[str], rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_review(stage: Path, rows: list[dict], flags: list[dict]) -> None:
    flagged = {item[field] for item in flags for field in ("first_id", "second_id")}
    cards = []
    for row in rows:
        name = html.escape(row["sample_id"])
        path = html.escape(row["relative_path"], quote=True)
        media = (
            f'<img src="{path}" alt="{name}" loading="lazy">'
            if row["media_type"] == "image"
            else f'<video src="{path}" controls preload="none"></video>'
        )
        source = html.escape(f"{row['archive']} / {row['archive_member']}")
        group = html.escape(row["group_id"])
        flag = (
            "<strong>Potential near-duplicate</strong>"
            if row["sample_id"] in flagged
            else ""
        )
        cards.append(
            f"<article><h2>{name} · {row['ground_truth']}</h2>{media}"
            f"<p>{source}</p><p>{group}</p>{flag}</article>"
        )
    (stage / "review.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        "<title>MédiaTrace · HiDF review</title><style>"
        "body{font:16px system-ui;max-width:64rem;margin:2rem auto;padding:0 1rem}"
        "main{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:1rem}"
        "article{border:1px solid #ccc;padding:1rem;overflow-wrap:anywhere}"
        "img,video{width:100%;max-height:22rem;background:#111}</style>"
        "<h1>MédiaTrace · HiDF review</h1>"
        "<p>Check facial visibility, archive ground truth and cross-group similarities "
        "before evaluation. Record rejected group IDs in a text file for a new run.</p>"
        '<p><a href="provenance.csv">Provenance</a> · '
        '<a href="near_duplicates.csv">Near-duplicate flags</a> · '
        '<a href="exclusions.csv">Exclusions</a></p><main>'
        + "\n".join(cards)
        + "</main></html>\n",
        encoding="utf-8",
    )


def historical_exclusions(path: Path) -> dict[str, set[str]]:
    fields = ("group_id", "base_id", "donor_id", "source_sha256", "sample_sha256")
    exclusions: dict[str, set[str]] = {field: set() for field in fields}
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if not set(fields) <= set(reader.fieldnames or ()):
            raise ValueError(
                "Historical provenance is missing identity or hash columns"
            )
        for row in reader:
            for field in fields:
                value = (row[field] or "").strip()
                if not value or (
                    field.endswith("sha256")
                    and not re.fullmatch(r"[0-9a-f]{64}", value)
                ):
                    raise ValueError(
                        f"Invalid historical {field} at line {reader.line_num}"
                    )
                exclusions[field].add(value)
    if not exclusions["group_id"]:
        raise ValueError("Historical provenance is empty")
    return exclusions


def prepare(
    raw: Path,
    output: Path,
    settings: Settings,
    seed: str,
    targets: dict[str, int],
    rejected_groups: set[str],
    reviewed_links: dict[str, set[str]] | None = None,
    *,
    exclude_provenance: Path | None = None,
    split: str = "test",
) -> dict:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Output already exists: {output}")
    inputs = verify_inputs(raw)
    bases, donors, metadata = metadata_ids(raw / "metadata.csv")
    previous = (
        historical_exclusions(exclude_provenance)
        if exclude_provenance
        else defaultdict(set)
    )
    manifest_name = f"{split}.csv"
    output.parent.mkdir(parents=True, exist_ok=True)

    with ExitStack() as stack:
        archives = {
            label: stack.enter_context(ZipFile(raw / f"{label.title()}-vid.zip"))
            for label in ("real", "fake")
        }
        stage = (
            Path(stack.enter_context(TemporaryDirectory(dir=output.parent))) / "pilot"
        )
        stage.mkdir()
        members = {
            label: [
                entry
                for entry in archive.infolist()
                if not entry.is_dir()
                and PurePosixPath(entry.filename).suffix.lower() == ".mp4"
            ]
            for label, archive in archives.items()
        }
        pairs, exclusions = find_pairs(members["real"], members["fake"], bases, donors)
        groups = group_pairs(pairs, seed, reviewed_links)
        historical_groups = {
            group_id
            for group_id, variants in groups
            if group_id in previous["group_id"]
            or any(
                pair.base in previous["base_id"] or pair.donor in previous["donor_id"]
                for pair in variants
            )
        }
        exclusions.extend(
            {"group_id": group_id, "reason": "historical_provenance"}
            for group_id in sorted(historical_groups)
        )
        unknown_groups = rejected_groups - {group_id for group_id, _ in groups}
        if unknown_groups:
            raise ValueError(
                f"Unknown group IDs in review exclusions: {sorted(unknown_groups)}"
            )
        rows: list[dict] = []
        provenance: list[dict] = []
        near: list[dict] = []
        fingerprints: list[tuple[str, str, int]] = []
        historical_hashes = previous["source_sha256"] | previous["sample_sha256"]
        accepted_hashes = set(historical_hashes)
        accepted_pixels: set[str] = set()
        counts = dict.fromkeys(targets, 0)
        next_media = "video"
        attempted_groups = 0

        for group_id, variants in groups:
            if group_id in historical_groups:
                continue
            eligible = [media for media in targets if counts[media] < targets[media]]
            if not eligible:
                break
            if group_id in rejected_groups:
                exclusions.append(
                    {"group_id": group_id, "reason": "manual_group_exclusion"}
                )
                continue
            media = next_media if next_media in eligible else eligible[0]
            next_media = "image" if media == "video" else "video"
            attempted_groups += 1
            for pair in variants:
                with TemporaryDirectory(dir=stage.parent) as work:
                    try:
                        assets = read_pair_media(
                            archives, pair, Path(work), media, settings
                        )
                        pair_hashes: set[str] = set()
                        for label, asset in assets.items():
                            digests = {asset.source_digest, asset.digest}
                            if digests & historical_hashes:
                                raise RejectedMedia(
                                    label,
                                    "historical_duplicate_bytes",
                                    "SHA-256 in historical provenance",
                                )
                            if digests & (accepted_hashes | pair_hashes):
                                raise RejectedMedia(
                                    label, "duplicate_bytes", "SHA-256 already seen"
                                )
                            if asset.pixels_digest in accepted_pixels:
                                raise RejectedMedia(
                                    label,
                                    "duplicate_pixels",
                                    "Identical RGB reference frame already selected",
                                )
                            pair_hashes.update(digests)
                    except RejectedMedia as error:
                        member = pair.real if error.label == "real" else pair.fake
                        exclusions.append(
                            {
                                "archive": f"{error.label.title()}-vid.zip",
                                "archive_member": member.filename,
                                "group_id": group_id,
                                "media_type": media,
                                "reason": error.reason,
                                "detail": str(error),
                            }
                        )
                        continue

                    for label, asset in assets.items():
                        sample_id = f"{group_id}-{media}-{label}"
                        relative = (
                            f"media/{media}/{label}/{sample_id}{asset.path.suffix}"
                        )
                        destination = stage / relative
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        asset.path.rename(destination)
                        row = {
                            "sample_id": sample_id,
                            "relative_path": relative,
                            "media_type": media,
                            "ground_truth": label,
                            "source": SOURCE,
                            "split": split,
                            "group_id": group_id,
                        }
                        rows.append(row)
                        provenance.append(
                            {
                                **row,
                                "archive": f"{label.title()}-vid.zip",
                                "archive_member": asset.member.filename,
                                "base_id": pair.base,
                                "donor_id": pair.donor,
                                "source_sha256": asset.source_digest,
                                "sample_sha256": asset.digest,
                                "frame_seek_seconds": asset.frame_seek,
                                "review_seek_seconds": asset.review_seek,
                            }
                        )
                        for old_id, old_group, old_hash in fingerprints:
                            distance = (old_hash ^ asset.difference_hash).bit_count()
                            if old_group != group_id and distance <= NEAR_DISTANCE:
                                near.append(
                                    {
                                        "first_id": old_id,
                                        "second_id": sample_id,
                                        "first_group": old_group,
                                        "second_group": group_id,
                                        "distance": distance,
                                    }
                                )
                        fingerprints.append(
                            (sample_id, group_id, asset.difference_hash)
                        )
                        accepted_pixels.add(asset.pixels_digest)
                    accepted_hashes.update(pair_hashes)
                    counts[media] += 1
                    break

        write_csv(stage / manifest_name, MANIFEST_FIELDS, rows)
        if rows:
            read_manifest((stage / manifest_name).read_bytes(), stage, split)
        write_csv(stage / "provenance.csv", PROVENANCE_FIELDS, provenance)
        write_csv(stage / "exclusions.csv", EXCLUSION_FIELDS, exclusions)
        write_csv(stage / "near_duplicates.csv", NEAR_FIELDS, near)
        write_review(stage, provenance, near)
        summary = {
            "source": SOURCE,
            "seed": seed,
            "split": split,
            "historical_provenance_sha256": sha256(exclude_provenance)
            if exclude_provenance
            else None,
            "historical_groups_excluded": len(historical_groups),
            "inputs": inputs,
            "metadata": metadata,
            "archive_mp4_members": {
                label: len(entries) for label, entries in members.items()
            },
            "candidate_pairs": len(pairs),
            "groups": len(groups),
            "attempted_groups": attempted_groups,
            "reviewed_link_ids": len(reviewed_links or {}),
            "reviewed_links_sha256": hashlib.sha256(
                json.dumps(
                    {
                        key: sorted(links)
                        for key, links in (reviewed_links or {}).items()
                    },
                    sort_keys=True,
                ).encode()
            ).hexdigest(),
            "manually_excluded_groups": sorted(rejected_groups),
            "target_pairs": targets,
            "selected": {
                media: {"real": count, "fake": count} for media, count in counts.items()
            },
            "exclusions": dict(Counter(row["reason"] for row in exclusions)),
            "near_duplicate_flags": len(near),
            "near_duplicate_max_hamming_distance": NEAR_DISTANCE,
            "manifest_sha256": sha256(stage / manifest_name),
            "settings": settings.model_dump(
                include={
                    "image_max_bytes",
                    "image_max_pixels",
                    "video_max_bytes",
                    "video_max_seconds",
                    "video_max_frames",
                    "video_max_pixels",
                }
            ),
            "ffmpeg": subprocess.check_output(
                ["ffmpeg", "-version"], text=True, timeout=10
            ).splitlines()[0],
            "review_status": "pending",
        }
        (stage / "summary.json").write_text(
            json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        if output.exists() or output.is_symlink():
            raise FileExistsError(f"Output already exists: {output}")
        stage.rename(output)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", default="mediatrace-hidf-v1")
    parser.add_argument("--image-pairs", type=int, default=50)
    parser.add_argument("--video-pairs", type=int, default=10)
    parser.add_argument("--split", choices=("test", "development"), default="test")
    parser.add_argument(
        "--exclude-provenance",
        type=Path,
        help="historical media, groups, base IDs and donors to exclude",
    )
    parser.add_argument(
        "--exclude-groups", type=Path, help="reviewed group IDs, one per line"
    )
    parser.add_argument(
        "--reviewed-links",
        type=Path,
        help="known source or identity links in kind,id,link CSV",
    )
    args = parser.parse_args(argv)
    if min(args.image_pairs, args.video_pairs) < 1:
        parser.error("Both pair targets must be positive")
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        parser.error("FFmpeg and FFprobe must be available")
    try:
        excluded = set()
        if args.exclude_groups:
            excluded = set(args.exclude_groups.read_text(encoding="utf-8-sig").split())
        links = (
            read_reviewed_links(args.reviewed_links) if args.reviewed_links else None
        )
        summary = prepare(
            args.archives_dir,
            args.output_dir,
            Settings(),
            args.seed,
            {"image": args.image_pairs, "video": args.video_pairs},
            excluded,
            links,
            exclude_provenance=args.exclude_provenance,
            split=args.split,
        )
    except (OSError, ValueError, BadZipFile, csv.Error) as error:
        parser.error(str(error))
    print(
        json.dumps(
            {"output_dir": str(args.output_dir), "selected": summary["selected"]}
        )
    )
    return 0 if all(item["real"] for item in summary["selected"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
