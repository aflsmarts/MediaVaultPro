"""ffprobe/ffmpeg wrappers: stream info and full-decode integrity check."""
from __future__ import annotations

import json
from pathlib import Path

from .util import require_tool, run


def probe(path: Path) -> dict:
    ffprobe = require_tool("ffprobe")
    res = run([ffprobe, "-v", "error", "-print_format", "json", "-show_format",
               "-show_streams", "-select_streams", "a:0", str(path)], timeout=60)
    info = {"ok": res.returncode == 0, "error": res.stderr.strip()[:300]}
    try:
        data = json.loads(res.stdout or "{}")
    except json.JSONDecodeError:
        data = {}
    st = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    br = st.get("bit_rate") or fmt.get("bit_rate")
    info.update(
        codec=st.get("codec_name", ""),
        sample_rate=int(st.get("sample_rate") or 0),
        channels=int(st.get("channels") or 0),
        bitrate_kbps=round(int(br) / 1000) if br and str(br).isdigit() else 0,
        duration=round(float(fmt.get("duration") or st.get("duration") or 0), 2),
        has_audio=bool(st),
    )
    if not st:
        info["ok"] = False
    return info


def decode_errors(path: Path, max_lines: int = 5) -> list[str]:
    """Decode the whole file and return ffmpeg's error lines (empty = clean)."""
    ffmpeg = require_tool("ffmpeg")
    res = run([ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", str(path),
               "-map", "0:a:0", "-f", "null", "-"], timeout=600)
    lines = [ln.strip() for ln in res.stderr.splitlines() if ln.strip()]
    if res.returncode != 0 and not lines:
        lines = [f"ffmpeg exit code {res.returncode}"]
    return lines[:max_lines]
