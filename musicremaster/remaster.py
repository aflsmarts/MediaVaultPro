"""Remaster: transcode everything to MP3 192 kbps / 44.1 kHz / stereo (optionally
EBU R128 loudness-normalised) and carry the tags across as ID3v2.3 + ID3v1.

Note: re-encoding cannot add detail a 64/128 kbps source never had. It gives a
uniform format that every car stereo plays, plus even volume when --normalize is on."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .probe import probe
from .tags import FIELDS, clean_text, read_tags, write_tags
from .util import Journal, iter_audio, require_tool, run

log = logging.getLogger("mmr")


def _loudnorm_filter(src: Path, settings: dict) -> str:
    """Two-pass loudnorm: measure, then apply linear gain for transparent results."""
    I, TP = settings["loudness_target"], settings["true_peak"]
    base = f"loudnorm=I={I}:TP={TP}:LRA=11"
    res = run([require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(src), "-map", "0:a:0",
               "-af", base + ":print_format=json", "-f", "null", "-"], timeout=900)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, re.S)
    if not m:
        return base
    d = json.loads(m.group())
    return (f"{base}:measured_I={d['input_i']}:measured_TP={d['input_tp']}:measured_LRA={d['input_lra']}"
            f":measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true")


def is_target(info: dict, settings: dict) -> bool:
    target = int(str(settings["bitrate"]).rstrip("k"))
    return (info.get("codec") == "mp3" and abs((info.get("bitrate_kbps") or 0) - target) <= 8
            and info.get("sample_rate") == settings["sample_rate"] and info.get("channels") == settings["channels"])


def encode(src: Path, dst: Path, settings: dict) -> None:
    tmp = dst.with_name(dst.stem + ".mmrtmp.mp3")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    af = ["aresample=resampler=soxr:precision=28" if _has_soxr() else "aresample"]
    if settings["normalize"]:
        af.append(_loudnorm_filter(src, settings))
        af.append(f"aresample={settings['sample_rate']}")  # loudnorm upsamples internally
    cmd = [require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-v", "error",
           "-err_detect", "ignore_err", "-i", str(src), "-map", "0:a:0", "-map_metadata", "-1",
           "-af", ",".join(af), "-ar", str(settings["sample_rate"]), "-ac", str(settings["channels"]),
           "-c:a", "libmp3lame", "-b:a", settings["bitrate"], "-write_xing", "1", "-id3v2_version", "0",
           str(tmp)]
    res = run(cmd, timeout=1800)
    if res.returncode != 0 or not tmp.exists() or tmp.stat().st_size < 1024:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(res.stderr.strip()[-300:] or "ffmpeg failed")
    os.replace(tmp, dst)


_SOXR = None


def _has_soxr() -> bool:
    global _SOXR
    if _SOXR is None:
        _SOXR = "--enable-libsoxr" in run([require_tool("ffmpeg"), "-hide_banner", "-version"]).stdout
    return _SOXR


def run_remaster(root: Path, settings: dict, apply: bool, out_dir: Path | None = None,
                 inplace: bool = False, force: bool = False, workers: int = 2) -> None:
    root = Path(root)
    base = root if root.is_dir() else root.parent
    if not inplace and out_dir is None:
        out_dir = base.parent / f"{base.name} (remastered)"
    journal = Journal(root) if apply else None
    jobs = []
    for src in iter_audio(root):
        info = probe(src)
        if not info["ok"]:
            log.info(f"SKIP unreadable (try `repair` or `recover`): {src}")
            continue
        rel = src.relative_to(base) if src.is_relative_to(base) else Path(src.name)
        dst = (src.with_suffix(".mp3") if inplace else out_dir / rel.with_suffix(".mp3"))
        already = is_target(info, settings) and not settings["normalize"]
        if already and not force and inplace:
            continue
        note = []
        if info["bitrate_kbps"] and info["bitrate_kbps"] < settings["low_bitrate_kbps"]:
            note.append(f"source only {info['bitrate_kbps']} kbps: format fixed, quality cannot be restored")
        action = "copy+retag" if already and not force else (
            f"{info['codec']} {info['bitrate_kbps']}k/{info['sample_rate']}Hz/{info['channels']}ch -> "
            f"mp3 {settings['bitrate']}/{settings['sample_rate']}Hz/{settings['channels']}ch"
            + (" +loudnorm" if settings["normalize"] else ""))
        jobs.append((src, dst, already and not force, action, note))

    log.info(f"{len(jobs)} files to process -> {'in place (originals backed up)' if inplace else out_dir}")
    for src, dst, _, action, note in jobs:
        log.info(f"  {src.name}: {action}" + (f"  [{'; '.join(note)}]" if note else ""))
    if not apply:
        log.info("\nDry run only. Re-run with --apply to remaster." if jobs else "Nothing to do.")
        return

    def work(job):
        src, dst, copy_only, _, _ = job
        tags = read_tags(src)
        try:
            if inplace:
                journal.record("remaster", src=str(src), dst=str(dst), backup=str(journal.backup(src)))
            if copy_only:
                if src != dst:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
            else:
                encode(src, dst, settings)
            clean = {k: clean_text(str(tags.get(k) or ""), settings["all_junk"]) for k in FIELDS}
            from .tagger import parse_filename
            for k, v in parse_filename(src.stem, settings["all_junk"]).items():
                if v and not clean.get(k):
                    clean[k] = v
            if not clean["genre"] and settings.get("default_genre"):
                clean["genre"] = settings["default_genre"]
            write_tags(dst, clean, tags.get("cover"), settings["cover_max_px"], settings["v1_transliterate"])
            if inplace and src != dst:
                src.unlink()
            return src, None
        except Exception as e:
            return src, str(e)

    ok = fail = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, (src, err) in enumerate(ex.map(work, jobs), 1):
            if err:
                fail += 1
                log.warning(f"  [{i}/{len(jobs)}] FAILED {src.name}: {err}")
            else:
                ok += 1
                log.info(f"  [{i}/{len(jobs)}] done {src.name}")
    log.info(f"\nRemastered {ok} files, {fail} failed.")
