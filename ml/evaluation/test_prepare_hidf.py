import csv
import hashlib
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest
from PIL import Image

from app.core.config import Settings
from app.preprocessing.media import MediaError
from ml.evaluation import prepare_hidf as hidf
from ml.evaluation.evaluate import read_manifest

HEADER = "ID,Img/Vid,Base/Swap,Race,Gender,Age\n"


def test_metadata_roles_are_separate_and_conflicts_are_excluded(tmp_path):
    metadata = tmp_path / "metadata.csv"
    metadata.write_text(
        HEADER
        + "c00001,Vid,Base,White,Female,Adult\n"
        + "c00001,Img,Base,White,Male,Adult\n"
        + 'f00002,Img,"Base, Swap",White,Male,Adult\n'
        + "f003,Vid,Base,White,Female,Adult\n"
        + "f003,Vid,Swap,White,Female,Adult\n",
        encoding="utf-8",
    )
    bases, donors, report = hidf.metadata_ids(metadata)
    assert bases == {"c00001"}
    assert donors == {"f00002"}
    assert report["rows"] == 5
    assert report["ambiguous_role_ids"] == 1


def test_pairs_require_exact_archive_names_and_metadata_roles():
    real = [
        ZipInfo("Real-vid/f001.mp4"),
        ZipInfo("Real-vid/c00001.mp4"),
        ZipInfo("other/c00001.mp4"),
        ZipInfo("Real-vid/c00002.mp4"),
    ]
    fake = [
        ZipInfo("Fake-vid/f001_f00001.mp4"),
        ZipInfo("Fake-vid/c00001_f00001.mp4"),
        ZipInfo("Fake-vid/c00002_f00002.mp4"),
        ZipInfo("Fake-vid/f002_f00001.mp4"),
        ZipInfo("Fake-vid/unknown.mp4"),
    ]
    pairs, exclusions = hidf.find_pairs(
        real, fake, {"f001", "f002", "c00001", "c00002"}, {"f00001"}
    )
    assert [(p.base, p.donor, p.real.filename) for p in pairs] == [
        ("f001", "f00001", "Real-vid/f001.mp4")
    ]
    assert {row["reason"] for row in exclusions} == {
        "ambiguous_real_base",
        "unverified_metadata_ids",
        "missing_real_base",
        "unrecognized_fake_name",
        "unpaired_real_base",
    }


def test_groups_join_shared_bases_and_donors_transitively(tmp_path):
    pairs = [
        hidf.Pair(base, donor, ZipInfo(f"{base}.mp4"), ZipInfo(f"{base}_{donor}.mp4"))
        for base, donor in [
            ("c00001", "c00002"),
            ("c00001", "c00003"),
            ("c00004", "c00003"),
            ("c00002", "c00005"),
        ]
    ]
    groups = hidf.group_pairs(pairs, "stable")
    assert groups == hidf.group_pairs(list(reversed(pairs)), "stable")
    assert sorted(len(group) for _, group in groups) == [1, 3]
    links = tmp_path / "links.csv"
    links.write_text(
        "kind,id,link\nbase,c00001,same-actor\nbase,c00002,same-actor\n",
        encoding="utf-8",
    )
    [(_, grouped)] = hidf.group_pairs(pairs, "stable", hidf.read_reviewed_links(links))
    assert len(grouped) == len(pairs)


def make_archives(root: Path, pairs: list[tuple[str, str]]) -> None:
    with (
        ZipFile(root / "Real-vid.zip", "w") as real,
        ZipFile(root / "Fake-vid.zip", "w") as fake,
    ):
        for base, donor in pairs:
            real.writestr(f"Real-vid/{base}.mp4", f"real {base}")
            fake.writestr(f"Fake-vid/{base}_{donor}.mp4", f"fake {base} {donor}")
    (root / "metadata.csv").write_text(
        HEADER
        + "".join(f"{base},Vid,Base,White,Female,Adult\n" for base, _ in pairs)
        + "".join(f"{donor},Img,Swap,White,Female,Adult\n" for _, donor in pairs),
        encoding="utf-8",
    )


@contextmanager
def synthetic_frame(path, timestamp, demuxer):
    assert demuxer == "mov"
    seed = path.read_bytes() + str(timestamp).encode()
    pixels = hashlib.shake_256(seed).digest(16 * 16 * 3)
    with Image.frombytes("RGB", (16, 16), pixels) as image:
        yield image


def test_short_clip_and_failed_seek_use_one_shared_fallback(tmp_path, monkeypatch):
    make_archives(tmp_path, [("c00001", "f00001")])
    work = tmp_path / "temp"
    work.mkdir()
    calls = []

    @contextmanager
    def frame(path, timestamp, demuxer):
        calls.append((path.stem, timestamp))
        if path.stem == "fake" and timestamp:
            raise MediaError(400, "missing frame at seek")
        with synthetic_frame(path, timestamp, demuxer) as image:
            yield image

    monkeypatch.setattr(
        hidf,
        "video_samples",
        lambda path, _: ("mov", [0.0, 0.6] if path.stem == "fake" else [0.0, 1.2]),
    )
    monkeypatch.setattr(hidf, "decode_frame", frame)
    with (
        ZipFile(tmp_path / "Real-vid.zip") as real,
        ZipFile(tmp_path / "Fake-vid.zip") as fake,
    ):
        pair = hidf.Pair("c00001", "f00001", real.infolist()[0], fake.infolist()[0])
        assets = hidf.read_pair_media(
            {"real": real, "fake": fake}, pair, work, "image", Settings()
        )
    assert calls == [("real", 0.6), ("fake", 0.6), ("real", 0.0), ("fake", 0.0)]
    assert {asset.frame_seek for asset in assets.values()} == {0.0}


def test_smaller_pilot_replaces_failed_group_and_protects_existing_output(
    tmp_path, monkeypatch
):
    raw = tmp_path / "raw"
    raw.mkdir()
    ids = [(f"c{i:05d}", f"f{i:05d}") for i in range(5)]
    make_archives(raw, ids)
    monkeypatch.setattr(hidf, "verify_inputs", lambda _: {})
    monkeypatch.setattr(
        hidf.subprocess, "check_output", lambda *_, **__: "ffmpeg test\n"
    )
    monkeypatch.setattr(hidf, "decode_frame", synthetic_frame)
    signatures = hidf.frame_signatures
    monkeypatch.setattr(
        hidf, "frame_signatures", lambda image: (signatures(image)[0], 0)
    )
    with ZipFile(raw / "Real-vid.zip") as real, ZipFile(raw / "Fake-vid.zip") as fake:
        pairs, _ = hidf.find_pairs(
            real.infolist(), fake.infolist(), {r for r, _ in ids}, {f for _, f in ids}
        )
        first_base = hidf.group_pairs(pairs, "stable")[0][1][0].base

    def probe(path, _):
        if first_base.encode() in path.read_bytes():
            raise MediaError(400, "synthetic damaged clip")
        return "mov", [0.0]

    monkeypatch.setattr(hidf, "video_samples", probe)
    output = tmp_path / "pilot"
    targets = {"image": 5, "video": 5}
    summary = hidf.prepare(raw, output, Settings(), "stable", targets, set())
    assert summary["candidate_pairs"] == summary["groups"] == 5
    assert summary["selected"] == {
        "image": {"real": 2, "fake": 2},
        "video": {"real": 2, "fake": 2},
    }
    assert summary["exclusions"] == {"invalid_video": 1}
    assert summary["near_duplicate_flags"] == 24
    manifest = (output / "test.csv").read_bytes()
    rows = read_manifest(manifest, output, "test")
    assert len(rows) == 8
    assert {r["group_id"] for r, _ in rows if r["media_type"] == "image"}.isdisjoint(
        {r["group_id"] for r, _ in rows if r["media_type"] == "video"}
    )
    with (output / "provenance.csv").open(encoding="utf-8", newline="") as file:
        provenance = list(csv.DictReader(file))
    assert {
        item["frame_seek_seconds"]
        for item in provenance
        if item["media_type"] == "image"
    } == {"0.0"}
    assert all(
        item["sample_sha256"] == hidf.sha256(output / item["relative_path"])
        for item in provenance
    )
    assert (output / "review.html").is_file()
    with pytest.raises(FileExistsError):
        hidf.prepare(raw, output, Settings(), "stable", targets, set())
    assert (output / "test.csv").read_bytes() == manifest


def test_identical_source_bytes_reject_the_whole_pair(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    make_archives(raw, [("c00001", "f00001")])
    with ZipFile(raw / "Fake-vid.zip", "w") as fake:
        fake.writestr("Fake-vid/c00001_f00001.mp4", "real c00001")
    monkeypatch.setattr(hidf, "verify_inputs", lambda _: {})
    monkeypatch.setattr(
        hidf.subprocess, "check_output", lambda *_, **__: "ffmpeg test\n"
    )
    monkeypatch.setattr(hidf, "video_samples", lambda *_: ("mov", [0.0]))
    monkeypatch.setattr(hidf, "decode_frame", synthetic_frame)
    output = tmp_path / "pilot"
    summary = hidf.prepare(
        raw, output, Settings(), "stable", {"image": 1, "video": 1}, set()
    )
    assert summary["exclusions"] == {"duplicate_bytes": 1}
    assert summary["selected"] == {
        "image": {"real": 0, "fake": 0},
        "video": {"real": 0, "fake": 0},
    }
    assert not (output / "media").exists()
