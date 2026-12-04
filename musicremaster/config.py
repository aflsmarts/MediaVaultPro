"""Profiles and settings. A JSON file passed with --config overrides any key."""
from __future__ import annotations

import copy
import json
from pathlib import Path

AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".wma", ".wav", ".flac", ".ogg", ".opus", ".amr", ".mp2", ".webm", ".mka"}

# Download/rip-site watermarks that pollute Tamil film and nasheed files.
DEFAULT_JUNK = [
    r"\b(?:www\.)?[\w-]+\.(?:com|net|org|in|info|co|cc|me|io|biz|pk|lk|xyz|site|fun)\b",
    r"\b(?:mass\s*tamilan|tamil\s*wire|star\s*musiq|isai\s*mini|kutty\s*web|tamil\s*tunes|sen\s*songs"
    r"|free\s*tamil\s*mp3|tamil\s*mp3|pagal\s*world|music\s*tamil|tamil\s*beat|vmusiq|5star\s*musiq"
    r"|naa\s*songs|djmaza|songs\.pk|mr\s*jatt|downloadming|islamic\s*mp3|nasheed\s*mp3)\b",
    r"\[\s*\]|\(\s*\)",
    r"^\s*[-_.]+|[-_.]+\s*$",
]

BASE = {
    "bitrate": "192k",
    "sample_rate": 44100,
    "channels": 2,
    "normalize": False,          # EBU R128 loudness normalisation during remaster
    "loudness_target": -14.0,    # LUFS (good for car audio); -16 is gentler
    "true_peak": -1.0,
    "rename_template": "{artist} - {title}",
    "folder_template": "",       # e.g. "{album} ({year})"
    "ascii_filenames": False,    # transliterate names (helps old car stereos)
    "max_name_len": 120,
    "default_genre": "",
    "junk_patterns": DEFAULT_JUNK,
    "extra_junk_patterns": [],
    "v1_transliterate": True,    # ID3v1 is Latin-1 only; transliterate Tamil/Arabic into it
    "cover_max_px": 500,         # many head units refuse big covers
    "shazam_delay": 1.5,         # seconds between Shazam calls (avoid rate limits)
    "shazam_concurrency": 2,
    "min_shazam_overwrite": False,
    "pendrive_per_folder": 99,
    "pendrive_numbered": True,
    "low_bitrate_kbps": 128,
}

PROFILES = {
    "default": {},
    "tamil": {
        "default_genre": "Tamil Film",
        "rename_template": "{artist} - {title}",
        "folder_template": "{album} ({year})",
    },
    "nasheed": {
        "default_genre": "Nasheed",
        "rename_template": "{artist} - {title}",
        "folder_template": "{artist}",
    },
    "car": {
        "normalize": True,
        "ascii_filenames": True,
        "max_name_len": 64,
        "rename_template": "{artist} - {title}",
        "folder_template": "",
        "cover_max_px": 300,
    },
}


def load_settings(profile: str = "default", config_path: str | None = None) -> dict:
    if profile not in PROFILES:
        raise SystemExit(f"Unknown profile '{profile}'. Choose from: {', '.join(PROFILES)}")
    s = copy.deepcopy(BASE)
    s.update(copy.deepcopy(PROFILES[profile]))
    if config_path:
        with open(config_path, encoding="utf-8") as fh:
            user = json.load(fh)
        s.update(user.get("settings", user))
        if profile in user.get("profiles", {}):
            s.update(user["profiles"][profile])
    s["profile"] = profile
    s["all_junk"] = list(s["junk_patterns"]) + list(s.get("extra_junk_patterns", []))
    return s


def write_example(path: Path) -> None:
    example = {"settings": {k: v for k, v in BASE.items() if k != "junk_patterns"}, "profiles": PROFILES}
    path.write_text(json.dumps(example, indent=2, ensure_ascii=False), encoding="utf-8")
