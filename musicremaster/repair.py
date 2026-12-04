"""Repair: fix files that fail a full decode, have broken headers, wrong
durations (missing Xing/VBR header) or garbage before the first frame.

Strategy per file: 1) lossless remux (rebuilds headers, drops junk/bad frames);
2) if errors remain, re-encode with error concealment. Tags are carried over.
Originals are backed up under _mmr/backup before being replaced."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from .audit import load_report
from .probe import decode_errors, probe
from .tags import read_tags, write_tags, FIELDS
from .util import Journal, iter_audio, require_tool, run

log = logging.getLogger("mmr")


def _remux(src: Path, dst: Path) -> bool:
    res = run([require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-v", "error",
               "-err_detect", "ignore_err", "-fflags", "+discardcorrupt", "-i", str(src),
               "-map", "0:a:0", "-c:a", "copy", "-map_metadata", "-1", "-write_xing", "1",
               "-id3v2_version", "0", str(dst)], timeout=900)
    return res.returncode == 0 and dst.exists() and dst.stat().st_size > 1024


def _reencode(src: Path, dst: Path, settings: dict) -> bool:
    res = run([require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-v", "error",
               "-err_detect", "ignore_err", "-fflags", "+discardcorrupt", "-i", str(src),
               "-map", "0:a:0", "-map_metadata", "-1", "-ar", str(settings["sample_rate"]),
               "-ac", str(settings["channels"]), "-c:a", "libmp3lame", "-b:a", settings["bitrate"],
               "-id3v2_version", "0", str(dst)], timeout=1800)
    return res.returncode == 0 and dst.exists() and dst.stat().st_size > 1024


def find_broken(root: Path, report: Path | None) -> list[Path]:
    if report:
        rows = load_report(report)
        return [Path(r["path"]) for r in rows
                if any(i in r["issues"].split(";") for i in ("decode_errors", "unreadable", "read_error"))
                and Path(r["path"]).exists()]
    out = []
    for p in iter_audio(root):
        if not probe(p)["ok"] or decode_errors(p):
            out.append(p)
    return out


def run_repair(root: Path, settings: dict, apply: bool, report: Path | None = None) -> None:
    broken = find_broken(root, report)
    log.info(f"{len(broken)} damaged files found.")
    if not apply:
        for p in broken:
            errs = decode_errors(p) if probe(p)["ok"] else ["unreadable"]
            log.info(f"  {p}\n      {' | '.join(errs)[:160]}")
        if broken:
            log.info("\nDry run only. Re-run with --apply to repair (originals are backed up). "
                     "Files that cannot be repaired can be re-downloaded with `recover`.")
        return
    journal = Journal(root)
    fixed = failed = 0
    for p in broken:
        tags = read_tags(p)
        tmp = p.with_name(p.stem + ".mmrfix.mp3")
        method = None
        if p.suffix.lower() == ".mp3" and _remux(p, tmp) and not decode_errors(tmp):
            method = "remux"
        elif _reencode(p, tmp, settings) and probe(tmp)["ok"]:
            method = "re-encode"
        if not method:
            tmp.unlink(missing_ok=True)
            failed += 1
            log.warning(f"  FAILED {p.name}: unrecoverable, try `recover`")
            continue
        backup = journal.backup(p)
        dst = p.with_suffix(".mp3")
        os.replace(tmp, dst)
        if dst != p:
            p.unlink()
        write_tags(dst, {k: tags.get(k) or "" for k in FIELDS}, tags.get("cover"),
                   settings["cover_max_px"], settings["v1_transliterate"])
        journal.record("repair", src=str(p), dst=str(dst), backup=str(backup), method=method)
        fixed += 1
        log.info(f"  fixed ({method}) {dst.name}")
    log.info(f"\nRepaired {fixed}, failed {failed}.")
