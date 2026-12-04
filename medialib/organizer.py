"""Turn an audit into a move plan, apply it, and undo it.

Nothing is ever deleted. Duplicates, low-quality and low-rated files are
moved into a `_Review` folder so you can check them before deleting by hand.
Every applied move is appended to an undo log (JSON lines) immediately, so
even an interrupted run can be rolled back.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from .classify import CCTV, MOVIES, PERSONAL, TV, UNSORTED, movie_title, tv_info
from .config import SIDECAR_EXTS

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe(name: str) -> str:
    """Make a string safe as a single Windows folder/file name."""
    name = _BAD_CHARS.sub(" ", name).strip().rstrip(".")
    name = re.sub(r"\s{2,}", " ", name)
    if name.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(COM|LPT)\d", name.upper()):
        name = "_" + name
    return name[:120] or "_"


def _date_from(rec: dict) -> datetime:
    m = re.search(r"(?<!\d)(20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])", Path(rec["path"]).stem)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    return datetime.fromtimestamp(rec["mtime"])


def destination(rec: dict, cfg: dict, dest: Path) -> tuple[Path, str]:
    lay = cfg["layout"]
    p = Path(rec["path"])
    review = dest / lay["review"]
    anim = rec.get("animation", "Live-Action")
    sub = [anim] if lay.get("split_animation", True) else []
    cat = rec.get("category", UNSORTED)

    if rec.get("dup_of"):
        return review / "Duplicates" / safe(p.parent.name or "root") / p.name, \
            "exact duplicate of " + rec["dup_of"]
    if cat in (MOVIES, TV) and rec.get("quality_issues"):
        return review / "Low Quality" / cat / p.name, "; ".join(rec["quality_issues"])
    if cat == MOVIES and rec.get("low_rated"):
        return review / "Low Rated" / p.name, f"rating {rec.get('rating')}"

    if cat == MOVIES:
        title, year = movie_title(p.stem)
        folder = safe(f"{title} ({year})" if year else title)
        return dest.joinpath(lay["movies"], *sub, folder, p.name), "movie"
    if cat == TV:
        show, season = tv_info(p.stem)
        parts = [lay["tv"], *sub, safe(show)]
        if season is not None:
            parts.append(f"Season {season:02d}")
        return dest.joinpath(*parts, p.name), "tv episode"
    if cat == PERSONAL:
        d = _date_from(rec)
        return dest / lay["personal"] / str(d.year) / safe(p.parent.name or "Misc") / p.name, \
            "personal footage"
    if cat == CCTV:
        d = _date_from(rec)
        return dest / lay["cctv"] / d.strftime("%Y-%m-%d") / p.name, "cctv recording"
    return review / "Unsorted" / p.name, "could not categorise"


def sidecars(video: Path) -> list[Path]:
    stem = video.stem.lower()
    out = []
    try:
        for f in video.parent.iterdir():
            if f == video or not f.is_file():
                continue
            fl = f.name.lower()
            if f.suffix.lower() in SIDECAR_EXTS and (
                    f.stem.lower() == stem or fl.startswith(stem + ".")):
                out.append(f)
    except OSError:
        pass
    return out


def build_plan(records: list[dict], cfg: dict, dest: str) -> list[dict]:
    dest_p = Path(dest)
    plan = []
    taken: set[str] = set()

    def unique(target: Path) -> Path:
        cand, n = target, 1
        while os.path.normcase(str(cand)) in taken or cand.exists():
            cand = target.with_name(f"{target.stem} ({n}){target.suffix}")
            n += 1
        taken.add(os.path.normcase(str(cand)))
        return cand

    for rec in sorted(records, key=lambda r: r["path"]):
        src = Path(rec["path"])
        target, reason = destination(rec, cfg, dest_p)
        if os.path.normcase(str(target)) == os.path.normcase(str(src)):
            continue
        target = unique(target)
        plan.append({"src": str(src), "dst": str(target), "kind": "video",
                     "category": rec.get("category"), "reason": reason})
        for sc in sidecars(src):
            sc_dst = target.parent / (target.stem + sc.name[len(src.stem):])
            plan.append({"src": str(sc), "dst": str(unique(sc_dst)), "kind": "sidecar",
                         "category": rec.get("category"), "reason": "travels with video"})
    return plan


def apply_plan(plan: list[dict], undo_log: Path,
               progress: Callable[[str], None] = print) -> dict:
    undo_log.parent.mkdir(parents=True, exist_ok=True)
    moved = skipped = failed = 0
    with open(undo_log, "a", encoding="utf-8") as log:
        for i, step in enumerate(plan, 1):
            src, dst = Path(step["src"]), Path(step["dst"])
            if not src.exists():
                skipped += 1
                progress(f"[apply] missing, skipped: {src}")
                continue
            if dst.exists():
                skipped += 1
                progress(f"[apply] target exists, skipped: {dst}")
                continue
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
            except OSError as e:
                failed += 1
                progress(f"[apply] FAILED {src}: {e}")
                continue
            log.write(json.dumps({"src": str(src), "dst": str(dst),
                                  "time": time.time()}) + "\n")
            log.flush()
            moved += 1
            if i % 100 == 0:
                progress(f"[apply] {i}/{len(plan)}")
    progress(f"[apply] moved {moved}, skipped {skipped}, failed {failed}. "
             f"Undo log: {undo_log}")
    return {"moved": moved, "skipped": skipped, "failed": failed}


def undo(undo_log: Path, progress: Callable[[str], None] = print) -> dict:
    lines = [json.loads(l) for l in undo_log.read_text(encoding="utf-8").splitlines() if l.strip()]
    restored = skipped = 0
    for step in reversed(lines):
        src, dst = Path(step["src"]), Path(step["dst"])
        if not dst.exists() or src.exists():
            skipped += 1
            continue
        try:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(src))
            restored += 1
            _prune_empty(dst.parent)
        except OSError as e:
            skipped += 1
            progress(f"[undo] FAILED {dst}: {e}")
    done = undo_log.with_suffix(undo_log.suffix + f".undone-{int(time.time())}")
    undo_log.rename(done)
    progress(f"[undo] restored {restored}, skipped {skipped}. Log archived as {done.name}")
    return {"restored": restored, "skipped": skipped}


def _prune_empty(folder: Path, levels: int = 4) -> None:
    for _ in range(levels):
        try:
            folder.rmdir()  # only succeeds when empty
        except OSError:
            return
        folder = folder.parent
