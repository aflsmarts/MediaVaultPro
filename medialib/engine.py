"""The audit pipeline shared by the CLI and the GUI."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import classify, hashing, quality, scanner
from .classify import MOVIES, TV


@dataclass
class Options:
    roots: list[str]
    out: str = "MediaLibrary_Report"
    dest: str | None = None
    deep: bool = False             # visual animation analysis (slower)
    probe: bool = True             # use ffprobe for resolution/bitrate
    dupes: bool = True
    verify: str | None = None      # override config hash.verify
    ratings_csv: str | None = None
    omdb_key: str | None = None
    min_rating: float | None = None
    workers: int = 4
    exclude: list[str] = field(default_factory=list)


def run_audit(opts: Options, cfg: dict, log: Callable[[str], None] = print) -> dict:
    out = Path(opts.out)
    out.mkdir(parents=True, exist_ok=True)
    if opts.verify:
        cfg["hash"]["verify"] = opts.verify
    if opts.min_rating is not None:
        cfg["quality"]["min_rating"] = opts.min_rating

    exclude = list(opts.exclude) + [str(out)]
    records = scanner.scan(opts.roots, use_probe=opts.probe, workers=opts.workers,
                           exclude=exclude, progress=log)

    log("[classify] categorising and checking animation/quality...")
    ratings = quality.RatingLookup(opts.ratings_csv, opts.omdb_key,
                                   out / ".rating_cache.json", log)
    for i, rec in enumerate(records, 1):
        cat, why = classify.categorize(rec, cfg)
        rec["category"], rec["category_reasons"] = cat, why
        label, score, areasons = classify.detect_animation(rec, cfg, deep=opts.deep)
        rec["animation"], rec["animation_score"], rec["animation_reasons"] = label, score, areasons
        rec["quality_issues"] = quality.quality_issues(rec, cfg) if cat in (MOVIES, TV) else []
        if cat == MOVIES:
            r, src = ratings.lookup(rec)
            rec["rating"], rec["rating_source"] = r, src
            rec["low_rated"] = r is not None and r < cfg["quality"]["min_rating"]
        if opts.deep and i % 25 == 0:
            log(f"[classify] {i}/{len(records)}")
    ratings.save()

    dupes = []
    if opts.dupes:
        dupes = hashing.find_duplicates(records, cfg, out / ".hash_cache.json", log)

    (out / "inventory.json").write_text(json.dumps(records, indent=1), encoding="utf-8")
    return {"records": records, "dupes": dupes}
