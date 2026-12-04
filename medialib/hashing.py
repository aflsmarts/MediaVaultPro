"""Exact duplicate detection with multi-block hashing.

Stage 1  group files by exact byte size (different sizes can't be identical).
Stage 2  for same-size files, hash N evenly spaced blocks (first and last
         included) plus the size -> "sample" fingerprint. This reads a few MB
         per file instead of the whole multi-GB file.
Stage 3  (optional, verify="full") confirm each candidate group with a full
         BLAKE2b hash of the whole file.

Hashes are cached by (path, size, mtime) so re-runs are near instant.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Callable

CHUNK = 8 * 1024 * 1024


def block_offsets(size: int, blocks: int, block_size: int) -> list[int]:
    if size <= blocks * block_size:
        return [0]  # small file: hash it whole
    span = size - block_size
    return sorted({round(span * i / (blocks - 1)) for i in range(blocks)})


def sample_hash(path: str, size: int, blocks: int, block_size: int) -> str:
    h = hashlib.blake2b(digest_size=20)
    h.update(str(size).encode())
    with open(path, "rb") as fh:
        offsets = block_offsets(size, blocks, block_size)
        if offsets == [0] and size <= blocks * block_size:
            for chunk in iter(lambda: fh.read(CHUNK), b""):
                h.update(chunk)
        else:
            for off in offsets:
                fh.seek(off)
                h.update(fh.read(block_size))
    return h.hexdigest()


def full_hash(path: str) -> str:
    h = hashlib.blake2b(digest_size=32)
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


class HashCache:
    def __init__(self, path: Path | None):
        self.path = path
        self.data: dict = {}
        if path and path.is_file():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.data = {}

    def get(self, rec: dict, kind: str) -> str | None:
        e = self.data.get(rec["path"])
        if e and e.get("size") == rec["size"] and e.get("mtime") == rec["mtime"]:
            return e.get(kind)
        return None

    def put(self, rec: dict, kind: str, value: str) -> None:
        e = self.data.get(rec["path"])
        if not e or e.get("size") != rec["size"] or e.get("mtime") != rec["mtime"]:
            e = {"size": rec["size"], "mtime": rec["mtime"]}
            self.data[rec["path"]] = e
        e[kind] = value

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data), encoding="utf-8")


_COPY_MARKERS = (" - copy", "copy of", "(1)", "(2)", "(3)", "_copy", " copy")


def _keeper_key(rec: dict):
    name = Path(rec["path"]).name.lower()
    looks_like_copy = any(m in name for m in _COPY_MARKERS)
    in_review = "_review" in rec["path"].lower()
    # Prefer: not a "copy", not already in review, oldest, shortest path.
    return (looks_like_copy, in_review, rec["mtime"], len(rec["path"]), rec["path"])


def find_duplicates(records: list[dict], cfg: dict, cache_path: Path | None = None,
                    progress: Callable[[str], None] = print) -> list[dict]:
    """Return duplicate groups: [{"hash", "size", "keeper", "copies": [...]}].
    Also sets rec["dup_of"] on every non-keeper copy."""
    hc = cfg["hash"]
    blocks = max(2, int(hc["blocks"]))
    bsize = int(float(hc["block_size_mb"]) * 1024 * 1024)
    min_size = int(float(hc["min_size_mb"]) * 1024 * 1024)
    cache = HashCache(cache_path)

    by_size: dict[int, list[dict]] = defaultdict(list)
    for r in records:
        if r["size"] >= min_size:
            by_size[r["size"]].append(r)
    candidates = [g for g in by_size.values() if len(g) > 1]
    total = sum(len(g) for g in candidates)
    progress(f"[dupes] {total} files share a size with another file; hashing blocks...")

    done = 0
    by_sample: dict[str, list[dict]] = defaultdict(list)
    for group in candidates:
        for r in group:
            done += 1
            h = cache.get(r, "sample")
            if h is None:
                try:
                    h = sample_hash(r["path"], r["size"], blocks, bsize)
                except OSError as e:
                    progress(f"[dupes] cannot read {r['path']}: {e}")
                    continue
                cache.put(r, "sample", h)
            by_sample[h].append(r)
            if done % 200 == 0:
                progress(f"[dupes] hashed {done}/{total}")

    groups: list[list[dict]] = [g for g in by_sample.values() if len(g) > 1]

    if hc.get("verify") == "full":
        progress(f"[dupes] verifying {len(groups)} groups with full-file hashes...")
        confirmed = []
        for g in groups:
            by_full: dict[str, list[dict]] = defaultdict(list)
            for r in g:
                h = cache.get(r, "full")
                if h is None:
                    try:
                        h = full_hash(r["path"])
                    except OSError:
                        continue
                    cache.put(r, "full", h)
                by_full[h].append(r)
            confirmed += [x for x in by_full.values() if len(x) > 1]
        groups = confirmed
    cache.save()

    result = []
    for g in groups:
        g = sorted(g, key=_keeper_key)
        keeper, copies = g[0], g[1:]
        for c in copies:
            c["dup_of"] = keeper["path"]
        result.append({
            "size": keeper["size"],
            "keeper": keeper["path"],
            "copies": [c["path"] for c in copies],
            "wasted_bytes": keeper["size"] * len(copies),
            "verified": hc.get("verify") == "full",
        })
    result.sort(key=lambda d: -d["wasted_bytes"])
    progress(f"[dupes] {len(result)} duplicate groups, "
             f"{sum(len(d['copies']) for d in result)} extra copies")
    return result


def same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False
