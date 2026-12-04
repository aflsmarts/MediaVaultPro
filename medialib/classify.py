"""Category detection (Movies / TV Shows / Personal Projects / CCTV) and
live-action vs. animation separation.

Each decision is score based and keeps a list of human readable reasons, so
the report always explains *why* a file landed where it did.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import probe

MOVIES, TV, PERSONAL, CCTV, UNSORTED = (
    "Movies", "TV Shows", "Personal Projects", "CCTV", "Unsorted")

RE_TV = [
    re.compile(r"\bs(\d{1,2})[ ._-]?e(\d{1,3})\b", re.I),        # S01E02
    re.compile(r"\b(\d{1,2})x(\d{2,3})\b", re.I),                 # 1x02
    re.compile(r"\bseason[ ._-]?(\d{1,2})\b", re.I),              # Season 1
    re.compile(r"\b(?:ep|episode)[ ._-]?(\d{1,4})\b", re.I),      # Episode 12
    re.compile(r"\[[^\]]+\][ ._-]*.+?[ ._-]-[ ._-](\d{2,4})\b"),  # [Grp] Show - 12
]
RE_YEAR = re.compile(r"(?<!\d)(19[2-9]\d|20[0-4]\d)(?!\d)")
RE_RELEASE = re.compile(
    r"\b(2160p|1080p|720p|480p|bluray|blu-ray|brrip|bdrip|web-?dl|webrip|"
    r"hdrip|dvdrip|x264|x265|h\.?264|h\.?265|hevc|aac|dts|ac3|remux|yify|yts|"
    r"rarbg|10bit|hdr)\b", re.I)
RE_CCTV_NAME = [
    re.compile(r"\bch\d{1,3}[_-]\d{8}", re.I),                  # ch01_20231105...
    re.compile(r"\b(nvr|dvr|ipc|ipcam|cam\d{1,2})[_-]", re.I),
    re.compile(r"^\d{8}[_-]?\d{6}[_-]?\d{0,6}$"),               # 20231105_142233
    re.compile(r"_\d{14}_\d{14}", re.I),                         # Hikvision range
    re.compile(r"^(motion|alarm|event|record)[_-]?\d", re.I),
    re.compile(r"^[A-Z]\d{2}_\d{8}\d{6}", re.I),                 # Reolink style
]
CCTV_EXTS = {".dav", ".h264", ".264", ".hevc"}
RE_PERSONAL_NAME = [
    re.compile(r"^(img|vid|mvi|mov|dsc|dscn|p|pxl|gopr|gp|gh|gx|dji|mah|c)[_-]?\d{3,}", re.I),
    re.compile(r"^(vid|video)[_-]?\d{8}", re.I),                 # VID_20230101
    re.compile(r"^(screen ?recording|screencast|obs|capture)", re.I),
    re.compile(r"^whatsapp video", re.I),
    re.compile(r"\b(final|draft|render|export|edit|v\d{1,2}|rough ?cut)\b", re.I),
]
PERSONAL_EXTS = {".mts", ".m2ts", ".3gp"}


def _norm(text: str) -> str:
    return re.sub(r"[._]+", " ", text).lower()


def _has_kw(text: str, keywords: list[str]) -> str | None:
    for kw in keywords:
        if re.search(r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])", text):
            return kw
    return None


def categorize(rec: dict, cfg: dict) -> tuple[str, list[str]]:
    c = cfg["categories"]
    p = Path(rec["path"])
    stem = p.stem
    name = _norm(stem)
    folders = _norm(" / ".join(p.parent.parts[-4:]))
    ext = p.suffix.lower()
    score = {MOVIES: 0.0, TV: 0.0, PERSONAL: 0.0, CCTV: 0.0}
    why: dict[str, list[str]] = {k: [] for k in score}

    def add(cat, pts, reason):
        score[cat] += pts
        why[cat].append(reason)

    # --- CCTV
    if ext in CCTV_EXTS:
        add(CCTV, 3, f"CCTV container {ext}")
    for rx in RE_CCTV_NAME:
        if rx.search(stem):
            add(CCTV, 3, "NVR/DVR style file name")
            break
    kw = _has_kw(folders, c["cctv_keywords"])
    if kw:
        add(CCTV, 3, f"folder mentions '{kw}'")

    # --- TV
    for rx in RE_TV:
        if rx.search(stem) or (rx is RE_TV[2] and rx.search(folders)):
            add(TV, 4, "episode/season numbering")
            break
    kw = _has_kw(folders, c["tv_keywords"])
    if kw:
        add(TV, 2, f"folder mentions '{kw}'")

    # --- Movies
    if RE_YEAR.search(name):
        add(MOVIES, 2, "release year in name")
    if RE_RELEASE.search(name):
        add(MOVIES, 1.5, "release tags (1080p/BluRay/x264...)")
    kw = _has_kw(folders, c["movie_keywords"])
    if kw:
        add(MOVIES, 2, f"folder mentions '{kw}'")
    dur_min = (rec.get("duration") or 0) / 60
    if dur_min >= c["movie_min_minutes"]:
        add(MOVIES, 1.5, f"feature length ({dur_min:.0f} min)")

    # --- Personal projects
    for rx in RE_PERSONAL_NAME:
        if rx.search(stem):
            add(PERSONAL, 3, "camera/phone/editor style file name")
            break
    if ext in PERSONAL_EXTS:
        add(PERSONAL, 1.5, f"camcorder/phone container {ext}")
    kw = _has_kw(folders, c["personal_keywords"])
    if kw:
        add(PERSONAL, 3, f"folder mentions '{kw}'")

    # Release tags strongly suggest downloaded content, not personal footage.
    if score[PERSONAL] and RE_RELEASE.search(name):
        score[PERSONAL] -= 2

    best = max(score, key=lambda k: score[k])
    if score[best] < 2:
        return UNSORTED, ["no strong clue; please review"]
    return best, why[best]


def tv_info(stem: str) -> tuple[str, int | None]:
    """Best effort (show name, season) from an episode file name."""
    clean = re.sub(r"^\[[^\]]*\]\s*", "", stem)
    m = re.search(r"(.*?)[ ._-]*s(\d{1,2})[ ._-]?e\d{1,3}", clean, re.I) or \
        re.search(r"(.*?)[ ._-]*(\d{1,2})x\d{2,3}\b", clean, re.I)
    if m:
        show, season = m.group(1), int(m.group(2))
    else:
        m = re.search(r"(.*?)[ ._-]+-[ ._-]+\d{2,4}\b", clean)
        show, season = (m.group(1) if m else clean), None
    show = re.sub(r"[._]+", " ", show).strip(" -_")
    return (show.title() if show.islower() else show) or "Unknown Show", season


def movie_title(stem: str) -> tuple[str, str | None]:
    """'The.Matrix.1999.1080p.BluRay' -> ('The Matrix', '1999')."""
    s = re.sub(r"^\[[^\]]*\]\s*", "", stem)
    s = re.sub(r"[._]+", " ", s)
    years = list(RE_YEAR.finditer(s))
    year = None
    if years:
        # Use the last year that isn't at the very start (e.g. "2001 A Space...").
        cands = [y for y in years if y.start() > 0] or years
        y = cands[-1]
        year = y.group(1)
        s = s[:y.start()]
    else:
        m = RE_RELEASE.search(s)
        if m:
            s = s[:m.start()]
    title = re.sub(r"[\[\(\{]\s*$", "", s).strip(" -([{")
    return title or stem, year


# ---------------------------------------------------------------- animation

def _frame_stats(frame: bytes) -> tuple[float, float, float, int]:
    """(flat_ratio, color_diversity, saturation) for one RGB24 frame.

    Cel animation has large flat regions (many neighbouring pixels with an
    identical colour), few distinct colours and strong saturation; live
    action has sensor noise, gradients and many colours.
    """
    w, h = probe.FRAME_W, probe.FRAME_H
    flat = total = 0
    colors = set()
    sat_sum = 0.0
    for y in range(h):
        row = y * w * 3
        for x in range(w):
            i = row + x * 3
            r, g, b = frame[i], frame[i + 1], frame[i + 2]
            colors.add((r >> 3, g >> 3, b >> 3))
            mx, mn = max(r, g, b), min(r, g, b)
            sat_sum += (mx - mn) / mx if mx else 0
            if x + 1 < w:
                j = i + 3
                total += 1
                if abs(r - frame[j]) + abs(g - frame[j + 1]) + abs(b - frame[j + 2]) <= 6:
                    flat += 1
    n = w * h
    return flat / max(total, 1), len(colors) / n, sat_sum / n, len(colors)


def visual_animation_score(frames: list[bytes]) -> float | None:
    usable = []
    for f in frames:
        flat, div, sat, ncolors = _frame_stats(f)
        bright = sum(f[::3]) / (len(f) / 3)
        if ncolors <= 2 or bright < 12:   # blank, black or fade frame
            continue
        usable.append((flat, div, sat))
    if not usable:
        return None
    flat = sum(u[0] for u in usable) / len(usable)
    div = sum(u[1] for u in usable) / len(usable)
    sat = sum(u[2] for u in usable) / len(usable)
    # Map each signal to 0..1 and blend. Tuned on typical 96x54 samples:
    # anime flat ~0.55-0.85, live action ~0.15-0.40.
    s_flat = min(max((flat - 0.30) / 0.40, 0), 1)
    s_div = min(max((0.45 - div) / 0.35, 0), 1)
    s_sat = min(max((sat - 0.25) / 0.35, 0), 1)
    return round(0.6 * s_flat + 0.25 * s_div + 0.15 * s_sat, 3)


def detect_animation(rec: dict, cfg: dict, deep: bool = False) -> tuple[str, float, list[str]]:
    """Return (label, score 0..1, reasons). Label is Animation, Live-Action
    or Uncertain."""
    a = cfg["animation"]
    p = Path(rec["path"])
    text = _norm(" / ".join(p.parts[-4:]))
    reasons = []
    signals = []

    kw = _has_kw(text, a["keywords"])
    if kw:
        signals.append(0.9)
        reasons.append(f"keyword '{kw}'")
    if re.match(r"^\[[^\]]+\]", p.stem):  # [SubGroup] style fansub naming
        signals.append(0.8)
        reasons.append("fansub-style [Group] prefix")
    genre = (rec.get("genre") or "").lower()
    if "anim" in genre or "anime" in genre:
        signals.append(0.95)
        reasons.append(f"genre tag '{rec.get('genre')}'")

    if deep and rec.get("duration"):
        vs = visual_animation_score(
            probe.sample_frames(rec["path"], rec["duration"], a["frames"]))
        if vs is not None:
            signals.append(vs)
            reasons.append(f"visual analysis score {vs:.2f}")

    if not signals:
        return "Live-Action", 0.0, ["no animation signals"]
    score = round(max(signals) if len(signals) == 1 else
                  (max(signals) * 0.6 + sum(signals) / len(signals) * 0.4), 3)
    if score >= a["threshold"]:
        label = "Animation"
    elif score <= a["live_threshold"]:
        label = "Live-Action"
    else:
        label = "Uncertain"
    return label, score, reasons
