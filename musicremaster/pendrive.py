"""Pendrive: build a car-stereo-friendly USB copy.

Car head units commonly: read FAT32 only, play files in the order they were
*written* (not alphabetically), cap files per folder (often 99-255) and folder
depth, choke on long or non-ASCII names, and only read ID3v1/v2.3. This writes
files in sorted order, numbers them, splits big folders, keeps names short
ASCII, and adds an M3U playlist per folder."""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from .probe import probe
from .remaster import is_target
from .tags import read_tags
from .util import iter_audio, safe_name

log = logging.getLogger("mmr")


def run_pendrive(src: Path, dest: Path, settings: dict, apply: bool, flat: bool = False) -> None:
    src, dest = Path(src), Path(dest)
    per = int(settings["pendrive_per_folder"])
    groups: dict[str, list[Path]] = {}
    for p in iter_audio(src):
        key = "Music" if flat else (str(p.parent.relative_to(src)) if p.parent != src else "Music")
        groups.setdefault(key, []).append(p)
    plan = []
    folder_no = 0
    warn_fmt = 0
    for key in sorted(groups, key=str.lower):
        files = sorted(groups[key], key=lambda x: x.name.lower())
        for chunk_start in range(0, len(files), per):
            chunk = files[chunk_start:chunk_start + per]
            folder_no += 1
            label = safe_name(key.replace("\\", " ").replace("/", " "), 40, True)
            if len(files) > per:
                label += f" {chunk_start // per + 1}"
            folder = dest / f"{folder_no:02d} {label}"
            for n, f in enumerate(chunk, 1):
                t = read_tags(f)
                stem = (f"{t['artist']} - {t['title']}" if t["artist"] and t["title"] else f.stem)
                name = safe_name(stem, 60, True)
                if settings["pendrive_numbered"]:
                    name = f"{n:03d} {name}"
                if f.suffix.lower() != ".mp3" or not is_target(probe(f), settings):
                    warn_fmt += 1
                plan.append((f, folder / (name + f.suffix.lower())))
    log.info(f"{len(plan)} files in {folder_no} folders -> {dest}")
    for f, d in plan[:40]:
        log.info(f"  {d.relative_to(dest)}")
    if len(plan) > 40:
        log.info(f"  ... and {len(plan) - 40} more")
    if warn_fmt:
        log.info(f"\nNote: {warn_fmt} files are not MP3 192k/44.1k yet. Run `remaster` first for best compatibility.")
    if not apply:
        log.info("\nDry run only. Re-run with --apply to copy.")
        return
    probe_dir = dest
    while not probe_dir.exists() and probe_dir.parent != probe_dir:
        probe_dir = probe_dir.parent
    total = shutil.disk_usage(probe_dir).free
    need = sum(f.stat().st_size for f, _ in plan)
    if need > total:
        raise SystemExit(f"Not enough space on {dest}: need {need / 1e9:.2f} GB, free {total / 1e9:.2f} GB")
    by_folder: dict[Path, list[str]] = {}
    for i, (f, d) in enumerate(plan, 1):  # sequential, sorted writes = correct play order
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, d)
        by_folder.setdefault(d.parent, []).append(d.name)
        if i % 100 == 0:
            log.info(f"  copied {i}/{len(plan)}")
    for folder, names in by_folder.items():
        (folder / "playlist.m3u").write_text("#EXTM3U\r\n" + "\r\n".join(names) + "\r\n",
                                              encoding="ascii", errors="replace")
    log.info(f"\nCopied {len(plan)} files. Safely eject the drive before unplugging.")
