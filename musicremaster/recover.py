"""Recover: re-acquire songs that are corrupt beyond repair, truncated, or only
known by name, using yt-dlp search. Picks the candidate whose length best
matches the original, converts to MP3 192k/44.1k and tags it. Downloads go to a
separate folder; originals are never touched. Only use for music you own or may
lawfully download in your country."""
from __future__ import annotations

import logging
import re
from pathlib import Path

from .audit import load_report
from .tagger import parse_filename
from .tags import FIELDS, clean_text, read_tags, write_tags
from .util import find_tool, safe_name, unique_path

log = logging.getLogger("mmr")
BAD = ("decode_errors", "unreadable", "too_short", "read_error")
_NOISE = re.compile(r"\b(lyric(al)?s?|video|full\s*(song|video)|4k|hd|official|teaser|trailer|reaction|cover)\b", re.I)


def targets_from_list(path: Path, junk) -> list[dict]:
    out = []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            d = parse_filename(line, junk)
            d["query"] = " ".join(filter(None, [d.get("artist"), d.get("title"), d.get("album")])) or line
            out.append(d)
    return out


def targets_from_audit(report: Path, junk) -> list[dict]:
    out = []
    for r in load_report(report):
        if not any(i in r["issues"].split(";") for i in BAD):
            continue
        d = parse_filename(Path(r["path"]).stem, junk)
        for k in ("title", "artist", "album", "year", "genre"):
            if r.get(k):
                d[k] = clean_text(r[k], junk)
        if not d.get("title"):
            continue
        d["query"] = " ".join(filter(None, [d.get("artist"), d.get("title"), d.get("album")]))
        d["duration"] = float(r.get("duration") or 0)
        d["source"] = r["path"]
        out.append(d)
    return out


class _QuietLogger:
    def debug(self, msg):
        pass

    info = warning = debug

    def error(self, msg):
        log.debug(msg)


def _score(entry: dict, want: dict) -> float:
    dur = entry.get("duration") or 0
    if not dur or dur > 900:
        return -1e9
    title = (entry.get("title") or "").lower()
    score = 0.0
    for w in re.findall(r"\w{3,}", (want.get("title") or "").lower()):
        score += 3 if w in title else 0
    if want.get("artist") and want["artist"].split()[0].lower() in (title + (entry.get("channel") or "").lower()):
        score += 2
    score -= 4 * bool(_NOISE.search(title))  # avoid lyric videos / reactions where possible
    if want.get("duration", 0) > 30:
        score -= abs(dur - want["duration"]) / 10
    return score


def run_recover(base: Path, settings: dict, apply: bool, list_file: Path | None = None,
                report: Path | None = None, out_dir: Path | None = None, candidates: int = 5) -> None:
    try:
        from yt_dlp import YoutubeDL
    except ImportError:
        raise SystemExit("yt-dlp is not installed: pip install yt-dlp")
    junk = settings["all_junk"]
    if list_file:
        targets = targets_from_list(list_file, junk)
    elif report:
        targets = targets_from_audit(report, junk)
    else:
        raise SystemExit("Give --list songs.txt or --report audit.csv")
    out_dir = Path(out_dir or Path(base) / "_recovered")
    log.info(f"{len(targets)} songs to recover -> {out_dir}")
    ffmpeg = find_tool("ffmpeg")
    search_opts = {"logger": _QuietLogger(), "quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": "in_playlist",
                   "noplaylist": True}
    done = 0
    for t in targets:
        q = t["query"]
        try:
            with YoutubeDL(search_opts) as ydl:
                res = ydl.extract_info(f"ytsearch{candidates}:{q}", download=False)
        except Exception as e:
            log.warning(f"  search failed for {q!r}: {str(e)[:160]}")
            continue
        entries = [e for e in (res or {}).get("entries", []) if e]
        if not entries:
            log.info(f"  no results: {q}")
            continue
        best = max(entries, key=lambda e: _score(e, t))
        url = best.get("url") or f"https://www.youtube.com/watch?v={best.get('id')}"
        log.info(f"  {q}\n      -> {best.get('title')} [{int(best.get('duration') or 0)}s] {url}")
        if not apply:
            continue
        name = safe_name(" - ".join(filter(None, [t.get("artist"), t.get("title")])) or q,
                         settings["max_name_len"], settings["ascii_filenames"])
        dest = unique_path(out_dir / f"{name}.mp3")
        out_dir.mkdir(parents=True, exist_ok=True)
        opts = {
            "logger": _QuietLogger(), "quiet": True, "no_warnings": True, "noplaylist": True, "format": "bestaudio/best",
            "outtmpl": str(dest.with_suffix("")) + ".%(ext)s",
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                "preferredquality": str(settings["bitrate"]).rstrip("k")}],
            "postprocessor_args": {"extractaudio": ["-ar", str(settings["sample_rate"]),
                                                   "-ac", str(settings["channels"])]},
        }
        if ffmpeg:
            opts["ffmpeg_location"] = str(Path(ffmpeg).parent)
        try:
            with YoutubeDL(opts) as ydl:
                ydl.download([url])
        except Exception as e:
            log.warning(f"      download failed: {e}")
            continue
        if not dest.exists():
            log.warning("      download produced no MP3")
            continue
        tags = {k: t.get(k, "") for k in FIELDS}
        tags["title"] = tags["title"] or q
        if not tags["genre"] and settings.get("default_genre"):
            tags["genre"] = settings["default_genre"]
        tags["comment"] = "Recovered"
        write_tags(dest, tags, None, settings["cover_max_px"], settings["v1_transliterate"])
        done += 1
        log.info(f"      saved {dest.name}")
    if apply:
        log.info(f"\nRecovered {done}/{len(targets)} into {out_dir}. Check them, then run identify/tag on that folder.")
    else:
        log.info("\nDry run only. Re-run with --apply to download the picks above.")
