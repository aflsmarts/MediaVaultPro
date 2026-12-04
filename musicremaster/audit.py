"""Audit: one read-only pass that records format, quality, tag health,
corruption and exact duplicates for every file, then writes CSV + JSON reports."""
from __future__ import annotations

import csv
import json
import logging
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .probe import decode_errors, probe
from .tags import clean_text, looks_mojibake, read_tags
from .util import audio_hash, human_size, iter_audio, stamp, work_dir

log = logging.getLogger("mmr")

COLUMNS = ["path", "ext", "size_mb", "duration", "codec", "bitrate_kbps", "sample_rate", "channels",
           "v2_version", "has_v1", "has_cover", "title", "artist", "album", "year", "genre", "track",
           "issues", "duplicate_of", "decode_errors", "audio_hash"]


def audit_file(path: Path, settings: dict, deep: bool) -> dict:
    rec = {c: "" for c in COLUMNS}
    rec.update(path=str(path), ext=path.suffix.lower(), size_mb=round(path.stat().st_size / 1e6, 2))
    issues = []
    info = probe(path)
    rec.update({k: info.get(k, "") for k in ("duration", "codec", "bitrate_kbps", "sample_rate", "channels")})
    if not info["ok"]:
        issues.append("unreadable")
    elif info["duration"] < 5:
        issues.append("too_short")
    t = read_tags(path)
    for k in ("v2_version", "has_v1", "has_cover", "title", "artist", "album", "year", "genre", "track"):
        rec[k] = t.get(k, "")
    if rec["ext"] != ".mp3":
        issues.append("not_mp3")
    else:
        if not t["v2_version"]:
            issues.append("no_id3v2")
        elif t["v2_version"] != "2.3":
            issues.append(f"id3v{t['v2_version']}")
        if not t["has_v1"]:
            issues.append("no_id3v1")
    if not t["title"]:
        issues.append("missing_title")
    if not t["artist"]:
        issues.append("missing_artist")
    if not t["album"]:
        issues.append("missing_album")
    if not t["has_cover"]:
        issues.append("no_cover")
    text_fields = [str(t.get(k) or "") for k in ("title", "artist", "album", "albumartist", "comment")]
    if any(looks_mojibake(v) for v in text_fields):
        issues.append("mojibake")
    if any(clean_text(v, settings["all_junk"]) != clean_text(v, []) for v in text_fields if v):
        issues.append("junk_in_tags")
    if clean_text(path.stem, settings["all_junk"]) != clean_text(path.stem, []):
        issues.append("junk_in_filename")
    if info["ok"]:
        br = info["bitrate_kbps"] or 0
        if br and br < settings["low_bitrate_kbps"]:
            issues.append("low_bitrate")
        target_br = int(str(settings["bitrate"]).rstrip("k"))
        if not (info["codec"] == "mp3" and abs(br - target_br) <= 8
                and info["sample_rate"] == settings["sample_rate"] and info["channels"] == settings["channels"]):
            issues.append("not_target_format")
    if deep and info["ok"]:
        errs = decode_errors(path)
        if errs:
            issues.append("decode_errors")
            rec["decode_errors"] = " | ".join(errs)[:400]
    try:
        rec["audio_hash"] = audio_hash(path)
    except OSError as e:
        issues.append("read_error")
        rec["decode_errors"] = str(e)
    rec["issues"] = ";".join(issues)
    return rec


def run_audit(root: Path, settings: dict, deep: bool = True, workers: int = 4) -> Path:
    files = list(iter_audio(root))
    log.info(f"Auditing {len(files)} audio files under {root} ({'deep decode check' if deep else 'quick'})")
    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, rec in enumerate(ex.map(lambda p: _safe(p, settings, deep), files), 1):
            rows.append(rec)
            if i % 50 == 0 or i == len(files):
                log.info(f"  {i}/{len(files)}")

    by_hash = defaultdict(list)
    for r in rows:
        if r["audio_hash"]:
            by_hash[r["audio_hash"]].append(r)
    for group in by_hash.values():
        if len(group) > 1:
            keep = max(group, key=lambda r: (r["has_cover"] is True, bool(r["title"]), -len(r["path"])))
            for r in group:
                if r is not keep:
                    r["duplicate_of"] = keep["path"]
                    r["issues"] = ";".join(filter(None, [r["issues"], "duplicate"]))

    out = work_dir(root) / f"audit-{stamp()}.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:  # BOM so Excel shows Tamil/Arabic
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    (work_dir(root) / "audit-latest.csv").write_bytes(out.read_bytes())

    counts = Counter(i for r in rows for i in r["issues"].split(";") if i)
    summary = {
        "root": str(root), "files": len(rows),
        "total_size": human_size(sum(float(r["size_mb"] or 0) for r in rows) * 1e6),
        "formats": dict(Counter(r["ext"] for r in rows)),
        "bitrates": dict(Counter(str(r["bitrate_kbps"]) for r in rows).most_common(10)),
        "issues": dict(counts.most_common()),
        "duplicate_files": counts.get("duplicate", 0),
        "report_csv": str(out),
    }
    out.with_suffix(".json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("\n=== Audit summary ===")
    log.info(f"Files: {summary['files']}  Size: {summary['total_size']}  Formats: {summary['formats']}")
    for name, n in counts.most_common():
        log.info(f"  {name:<20} {n}")
    log.info(f"\nReport: {out}")
    return out


def _safe(path: Path, settings: dict, deep: bool) -> dict:
    try:
        return audit_file(path, settings, deep)
    except Exception as e:  # never let one bad file stop a 20k-file audit
        rec = {c: "" for c in COLUMNS}
        rec.update(path=str(path), ext=path.suffix.lower(), issues="audit_failed", decode_errors=str(e)[:300])
        return rec


def load_report(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))
