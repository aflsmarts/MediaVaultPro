"""Default settings for Media Library Manager.

Every value can be overridden by a JSON file passed with --config
(see config.example.json). Nested dictionaries are merged key by key.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

VIDEO_EXTS = {
    ".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".flv", ".webm", ".mpg",
    ".mpeg", ".m2ts", ".mts", ".ts", ".vob", ".3gp", ".ogv", ".divx", ".rmvb",
    ".asf", ".dav", ".h264", ".264", ".hevc",
}

# Files that travel with a video when it is moved (same file stem).
SIDECAR_EXTS = {".srt", ".ass", ".ssa", ".sub", ".idx", ".vtt", ".nfo", ".jpg",
                ".png", ".txt", ".xml"}

DEFAULTS: dict = {
    "hash": {
        # Multi-block hashing: files of equal size are fingerprinted from
        # `blocks` evenly spaced chunks of `block_size_mb` each.
        "blocks": 8,
        "block_size_mb": 4,
        # "sample" = multi-block fingerprint only (fast),
        # "full"   = confirm every candidate group with a full-file hash.
        "verify": "sample",
        "min_size_mb": 1,
    },
    "categories": {
        # Folder/file keywords that push a file into a category.
        "cctv_keywords": ["cctv", "nvr", "dvr", "surveillance", "ipcam",
                          "ip camera", "security cam", "hikvision", "dahua",
                          "reolink", "blue iris", "doorbell"],
        "personal_keywords": ["personal", "family", "my videos", "projects",
                              "project", "renders", "render", "exports",
                              "premiere", "davinci", "footage", "raw footage",
                              "vlog", "wedding", "birthday", "trip", "holiday",
                              "camera uploads", "dcim", "gopro", "drone"],
        "tv_keywords": ["tv shows", "tv series", "series", "season", "episodes"],
        "movie_keywords": ["movies", "films", "cinema"],
        # Long files with no other clue are treated as movies.
        "movie_min_minutes": 60,
    },
    "animation": {
        "keywords": ["anime", "animation", "animated", "cartoon", "cartoons",
                     "pixar", "ghibli", "dreamworks animation", "disney animation",
                     "illumination", "toei", "crunchyroll", "funimation",
                     "subsplease", "erai-raws", "horriblesubs", "judas",
                     "anime time", "animekaizoku", "doraemon", "pokemon",
                     "naruto", "one piece", "dragon ball", "shinchan"],
        # Visual analysis (only with --deep): frames sampled per file.
        "frames": 6,
        # Score >= threshold is Animation, <= live_threshold is Live-Action,
        # anything between is reported as Uncertain.
        "threshold": 0.60,
        "live_threshold": 0.40,
    },
    "quality": {
        "min_height": 720,          # below this = low quality (e.g. 480p)
        "min_bitrate_kbps": 1200,   # overall bitrate floor for >= 720p files
        "min_bitrate_kbps_sd": 600, # floor used for SD files
        "bad_source_tags": ["cam", "camrip", "hdcam", "ts", "hdts", "telesync",
                            "tc", "telecine", "scr", "screener", "dvdscr",
                            "workprint", "r5", "hdtc", "predvd", "pre-dvd"],
        "min_rating": 5.5,          # IMDb-style 0-10 scale
    },
    "layout": {
        # Destination folder names (relative to --dest).
        "movies": "Movies",
        "tv": "TV Shows",
        "personal": "Personal Projects",
        "cctv": "CCTV",
        "review": "_Review",
        "split_animation": True,
    },
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, val in extra.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], val)
        else:
            out[key] = val
    return out


def load_config(path: str | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    if path:
        with open(path, "r", encoding="utf-8") as fh:
            cfg = _merge(cfg, json.load(fh))
    return cfg


def app_dir() -> Path:
    """Folder of the running script or frozen EXE (used to find tools/)."""
    import sys
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
