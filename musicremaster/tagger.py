"""Tag: clean junk/mojibake, fill gaps from Shazam matches and filenames, and
rewrite every MP3 as universal ID3v2.3 + ID3v1.1."""
from __future__ import annotations

import logging
import re
import urllib.request
from pathlib import Path

from .identify import load_cache, lookup
from .tags import FIELDS, clean_text, read_tags, write_tags
from .util import Journal, iter_audio

log = logging.getLogger("mmr")

_MOVIE = re.compile(r"""[\(\[]\s*(?:from\s+)?["“']?(?P<movie>[^"”'\)\]]+?)["”']?\s*(?:movie|film)?\s*[\)\]]\s*$""",
                    re.IGNORECASE)


def parse_filename(stem: str, junk: list[str]) -> dict:
    """Best-effort guesses from names like:
    '01 - Artist - Title', 'Artist - Title', 'Title (From "Movie")', 'Title | Movie | Artist'."""
    s = clean_text(stem, junk)
    d: dict = {}
    m = re.match(r"^\s*(\d{1,3})\s*[-.)_ ]\s*(.+)$", s)
    if m and len(m.group(2)) > 2:
        d["track"], s = str(int(m.group(1))), m.group(2)
    if "|" in s:
        parts = [p.strip() for p in s.split("|") if p.strip()]
        d["title"] = parts[0]
        if len(parts) > 1:
            d["album"] = parts[1]
        if len(parts) > 2:
            d["artist"] = parts[2]
        return d
    mv = _MOVIE.search(s)
    if mv and mv.start() > 0:
        d["album"] = mv.group("movie").strip()
        s = s[:mv.start()].strip()
    parts = [p.strip() for p in re.split(r"\s+-\s+", s) if p.strip()]
    if len(parts) >= 2:
        d["artist"], d["title"] = parts[0], " - ".join(parts[1:])
    elif parts:
        d["title"] = parts[0]
    return d


def fetch_cover(url: str) -> bytes | None:
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "music-metadata-remaster/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read()
    except Exception as e:
        log.debug(f"cover download failed: {e}")
        return None


def plan_tags(path: Path, settings: dict, match: dict | None, overwrite: bool) -> tuple[dict, dict]:
    cur = read_tags(path)
    junk = settings["all_junk"]
    new = {k: clean_text(str(cur.get(k) or ""), junk) for k in FIELDS}
    if clean_text(cur["comment"], junk) != clean_text(cur["comment"], []):
        new["comment"] = ""  # "Downloaded from xyz.com" style comments go entirely
    if match:
        for k in ("title", "artist", "album", "year", "genre"):
            if match.get(k) and (overwrite or not new[k]):
                new[k] = clean_text(match[k], [])
    guess = parse_filename(path.stem, junk)
    for k, v in guess.items():
        if v and not new.get(k):
            new[k] = v
    if not new["genre"] and settings.get("default_genre"):
        new["genre"] = settings["default_genre"]
    y = re.search(r"(19|20)\d{2}", new["year"] or "")
    new["year"] = y.group() if y else ""
    if not new["albumartist"] and new["artist"] and settings["profile"] == "tamil":
        new["albumartist"] = new["artist"]
    return cur, new


def run_tag(root: Path, settings: dict, apply: bool, overwrite: bool = False) -> None:
    cache = load_cache(root)
    journal = Journal(root) if apply else None
    changed = skipped = 0
    for path in iter_audio(root, only_mp3=True):
        try:
            match = lookup(root, path, cache)
            cur, new = plan_tags(path, settings, match, overwrite)
        except Exception as e:
            log.warning(f"SKIP {path}: {e}")
            skipped += 1
            continue
        diffs = [(k, cur.get(k) or "", new[k]) for k in FIELDS if (cur.get(k) or "") != new[k]]
        need_cover = not cur["has_cover"] and match and match.get("cover_url")
        format_fix = cur["v2_version"] != "2.3" or not cur["has_v1"]
        if not diffs and not need_cover and not format_fix:
            continue
        changed += 1
        log.info(f"\n{path}")
        for k, a, b in diffs:
            log.info(f"   {k:<11} {a!r:>40}  ->  {b!r}")
        if format_fix:
            log.info(f"   format      ID3v{cur['v2_version'] or 'none'} / v1={'yes' if cur['has_v1'] else 'no'}"
                     "  ->  ID3v2.3 + ID3v1.1")
        if need_cover:
            log.info("   cover       (none)  ->  Shazam cover art")
        if apply:
            cover = cur["cover"] or (fetch_cover(match["cover_url"]) if need_cover else None)
            journal.record("tag", path=str(path), old={k: cur.get(k) or "" for k in FIELDS})
            write_tags(path, new, cover, settings["cover_max_px"], settings["v1_transliterate"])
    verb = "Updated" if apply else "Would update"
    log.info(f"\n{verb} {changed} files ({skipped} skipped).")
    if not apply and changed:
        log.info("Dry run only. Re-run with --apply to write these tags.")
