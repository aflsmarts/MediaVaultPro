"""Low-quality and low-rated detection.

Low quality  = small resolution, starved bitrate, or a pirate "CAM/TS/
               Screener" source tag in the name.
Low rated    = rating below `min_rating`, looked up (in order) from a Kodi/
               Jellyfin .nfo next to the file, a user ratings CSV, or the
               OMDb API when an API key is supplied.
"""
from __future__ import annotations

import csv
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from .classify import movie_title


def quality_issues(rec: dict, cfg: dict) -> list[str]:
    q = cfg["quality"]
    issues = []
    stem = re.sub(r"[._\-\[\]\(\)]+", " ", Path(rec["path"]).stem).lower()
    words = set(stem.split())
    tags = [t for t in q["bad_source_tags"] if t in words]
    # Short tags ("ts", "tc", "r5", "scr") are common words/initials too, so
    # only trust them when the name also carries a release year.
    if not re.search(r"(?<!\d)(19|20)\d\d(?!\d)", stem):
        tags = [t for t in tags if len(t) > 3]
    if tags:
        issues.append("pirate source tag: " + ", ".join(sorted(set(tags))).upper())
    h = rec.get("height") or 0
    br = rec.get("bitrate_kbps") or 0
    if h and h < q["min_height"]:
        issues.append(f"low resolution ({rec.get('width')}x{h})")
    if br:
        floor = q["min_bitrate_kbps"] if h >= 720 else q["min_bitrate_kbps_sd"]
        if br < floor:
            issues.append(f"low bitrate ({br} kbps < {floor})")
    return issues


# ------------------------------------------------------------------ ratings

def _nfo_rating(video: Path) -> float | None:
    for nfo in (video.with_suffix(".nfo"), video.parent / "movie.nfo"):
        if not nfo.is_file():
            continue
        try:
            txt = nfo.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        m = re.search(r"<rating[^>]*>\s*<value>\s*([\d.]+)", txt) or \
            re.search(r"<rating>\s*([\d.]+)\s*</rating>", txt)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                pass
    return None


def _key(title: str, year: str | None) -> str:
    t = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    return f"{t}|{year or ''}"


class RatingLookup:
    def __init__(self, ratings_csv: str | None = None, omdb_key: str | None = None,
                 cache_path: Path | None = None, log=print):
        self.table: dict[str, float] = {}
        self.omdb_key = omdb_key
        self.cache_path = cache_path
        self.cache: dict[str, float | None] = {}
        self.log = log
        if ratings_csv:
            self._load_csv(ratings_csv)
        if cache_path and cache_path.is_file():
            try:
                self.cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass

    def _load_csv(self, path: str) -> None:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                try:
                    rating = float(row.get("rating", ""))
                except ValueError:
                    continue
                title = row.get("title", "")
                if title:
                    self.table[_key(title, row.get("year"))] = rating
                    self.table.setdefault(_key(title, None), rating)

    def _omdb(self, title: str, year: str | None) -> float | None:
        ck = _key(title, year)
        if ck in self.cache:
            return self.cache[ck]
        params = {"apikey": self.omdb_key, "t": title, "type": "movie"}
        if year:
            params["y"] = year
        url = "https://www.omdbapi.com/?" + urllib.parse.urlencode(params)
        rating = None
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("imdbRating") not in (None, "N/A"):
                rating = float(data["imdbRating"])
        except Exception as e:  # network errors should never stop an audit
            self.log(f"[rating] OMDb lookup failed for {title}: {e}")
            return None
        self.cache[ck] = rating
        return rating

    def lookup(self, rec: dict) -> tuple[float | None, str]:
        p = Path(rec["path"])
        r = _nfo_rating(p)
        if r is not None:
            return r, "nfo"
        title, year = movie_title(p.stem)
        r = self.table.get(_key(title, year))
        if r is None:
            r = self.table.get(_key(title, None))
        if r is not None:
            return r, "csv"
        if self.omdb_key:
            r = self._omdb(title, year)
            if r is not None:
                return r, "omdb"
        return None, ""

    def save(self) -> None:
        if self.cache_path and self.cache:
            self.cache_path.write_text(json.dumps(self.cache), encoding="utf-8")
