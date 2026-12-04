"""Walk library folders and build one record per video file."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Iterable

from . import probe
from .config import VIDEO_EXTS

SKIP_DIRS = {"$recycle.bin", "system volume information", ".trash", ".git",
             "@eadir", ".thumbnails"}


def iter_videos(roots: Iterable[str], exclude: Iterable[str] = ()) -> Iterable[Path]:
    excl = [os.path.normcase(os.path.abspath(e)) for e in exclude if e]
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            here = os.path.normcase(os.path.abspath(dirpath))
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in SKIP_DIRS
                and os.path.normcase(os.path.abspath(os.path.join(dirpath, d))) not in excl
            ]
            if any(here == e for e in excl):
                continue
            for fn in filenames:
                if os.path.splitext(fn)[1].lower() in VIDEO_EXTS:
                    yield Path(dirpath) / fn


def scan(roots: list[str], use_probe: bool = True, workers: int = 4,
         exclude: Iterable[str] = (), progress: Callable[[str], None] = print) -> list[dict]:
    records = []
    for p in iter_videos(roots, exclude):
        try:
            st = p.stat()
        except OSError as e:
            progress(f"[scan] skipped {p}: {e}")
            continue
        records.append({"path": str(p), "size": st.st_size,
                        "mtime": int(st.st_mtime), "ext": p.suffix.lower()})
    progress(f"[scan] found {len(records)} video files")

    if use_probe and probe.find_tool("ffprobe"):
        progress("[scan] reading resolution/duration/bitrate with ffprobe...")

        def job(rec):
            rec.update(probe.probe(rec["path"]))
            if not rec.get("bitrate_kbps") and rec.get("duration"):
                rec["bitrate_kbps"] = round(rec["size"] * 8 / rec["duration"] / 1000)
            return rec

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            for i, _ in enumerate(pool.map(job, records), 1):
                if i % 100 == 0:
                    progress(f"[scan] probed {i}/{len(records)}")
    elif use_probe:
        progress("[scan] ffprobe not found: using file names only "
                 "(put ffprobe.exe/ffmpeg.exe in the tools folder for full results)")
    return records
