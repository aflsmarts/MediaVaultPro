"""Identify songs by audio fingerprint through Shazam (shazamio). The
fingerprint is computed locally; only the signature is sent. Results are cached
per audio payload (tag edits keep the match) under _mmr/identify.json so re-runs cost nothing."""
from __future__ import annotations

import asyncio
import csv
import json
import os
import logging
import re
from pathlib import Path

from .tags import read_tags
from .util import iter_audio, audio_hash, work_dir

log = logging.getLogger("mmr")

ID_COLUMNS = ["path", "status", "title", "artist", "album", "year", "genre", "label", "cover_url",
              "shazam_url", "current_title", "current_artist"]


def cache_path(root: Path) -> Path:
    return work_dir(root) / "identify.json"


def load_cache(root: Path) -> dict:
    p = cache_path(root)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def save_cache(root: Path, cache: dict) -> None:
    cache_path(root).write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")


def parse_shazam(out: dict) -> dict:
    tr = (out or {}).get("track")
    if not tr:
        return {"status": "no_match"}
    meta = {}
    for sec in tr.get("sections", []):
        for m in sec.get("metadata", []) or []:
            meta[m.get("title", "").lower()] = m.get("text", "")
    year = re.search(r"\d{4}", meta.get("released", "") or "")
    imgs = tr.get("images") or {}
    return {
        "status": "matched",
        "title": tr.get("title", ""),
        "artist": tr.get("subtitle", ""),
        "album": meta.get("album", ""),
        "year": year.group() if year else "",
        "genre": (tr.get("genres") or {}).get("primary", ""),
        "label": meta.get("label", ""),
        "cover_url": imgs.get("coverarthq") or imgs.get("coverart", ""),
        "shazam_url": tr.get("url", ""),
    }


def _decode_wav(path: Path) -> bytes:
    from .util import require_tool, run_bytes
    return run_bytes([require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-err_detect",
                      "ignore_err", "-i", str(path), "-map", "0:a:0", "-t", "300", "-ac", "1", "-ar", "16000",
                      "-f", "wav", "-"])


def needs_id(tags: dict) -> bool:
    from .tags import looks_mojibake
    return not tags["title"] or not tags["artist"] or looks_mojibake(tags["title"] + tags["artist"])


async def _recognize_all(items, settings, cache, root):
    from shazamio import Shazam
    shazam = Shazam()
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    sem = asyncio.Semaphore(settings["shazam_concurrency"])
    done = 0

    async def one(path: Path, key: str):
        nonlocal done
        async with sem:
            res = None
            for attempt in range(3):
                try:
                    try:
                        out = await shazam.recognize(str(path), proxy=proxy)
                    except Exception as e:
                        if "connect" in str(e).lower():
                            raise
                        # damaged or exotic file: let ffmpeg decode it (skipping bad frames)
                        out = await shazam.recognize(await asyncio.to_thread(_decode_wav, path), proxy=proxy)
                    res = parse_shazam(out)
                    break
                except Exception as e:  # network hiccup or 429: back off and retry
                    res = {"status": "error", "error": str(e)[:200]}
                    await asyncio.sleep(5 * (attempt + 1))
            await asyncio.sleep(settings["shazam_delay"])
        if res.get("status") != "error":  # errors are not cached, so the next run retries them
            cache[key] = res
        done += 1
        log.info(f"  [{done}/{len(items)}] {res.get('status'):9} {path.name}"
                 + (f"  ->  {res['artist']} - {res['title']}" if res.get("status") == "matched" else ""))
        if done % 20 == 0:
            save_cache(root, cache)

    try:
        await asyncio.gather(*(one(p, k) for p, k in items))
    finally:
        try:
            await shazam.close()
        except Exception:
            pass


def run_identify(root: Path, settings: dict, all_files: bool = False, retry_failed: bool = False) -> Path:
    cache = load_cache(root)
    rows, todo = [], []
    files = list(iter_audio(root))
    for p in files:
        t = read_tags(p)
        if not all_files and not needs_id(t):
            continue
        key = audio_hash(p)
        cached = cache.get(key)
        if cached is None or cached.get("status") == "error" or (retry_failed and cached.get("status") != "matched"):
            todo.append((p, key))
        rows.append((p, key, t))
    log.info(f"{len(rows)} of {len(files)} files selected for identification; "
             f"{len(todo)} need a Shazam lookup ({len(rows) - len(todo)} cached)")
    if todo:
        try:
            asyncio.run(_recognize_all(todo, settings, cache, root))
        finally:
            save_cache(root, cache)
    out = work_dir(root) / "identify-latest.csv"
    matched = 0
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=ID_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for p, key, t in rows:
            r = dict(cache.get(key) or {"status": "pending"})
            matched += r.get("status") == "matched"
            r.update(path=str(p), current_title=t["title"], current_artist=t["artist"])
            w.writerow(r)
    errors = sum(1 for _, key, _ in rows if key not in cache)
    log.info(f"\nMatched {matched}/{len(rows)}. Review: {out}")
    if errors:
        log.info(f"{errors} lookups failed (no internet, firewall, or Shazam rate limit). "
                 "Run identify again later; failed files are retried automatically.")
    log.info("Run `tag` next: it fills missing tags from these matches (dry run first).")
    return out


def lookup(root: Path, path: Path, cache: dict | None = None) -> dict | None:
    cache = cache if cache is not None else load_cache(root)
    r = cache.get(audio_hash(path))
    return r if r and r.get("status") == "matched" else None
