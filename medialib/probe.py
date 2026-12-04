"""ffprobe / ffmpeg helpers. Everything degrades gracefully when the
binaries are missing: the tool then relies on file names and sizes only."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from .config import app_dir

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW


@lru_cache(maxsize=None)
def find_tool(name: str) -> str | None:
    exe = name + (".exe" if os.name == "nt" else "")
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / exe)
    base = app_dir()
    candidates += [base / "tools" / exe, base / exe]
    for c in candidates:
        if c.is_file():
            return str(c)
    return shutil.which(name)


def _run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, timeout=timeout,
                          creationflags=_NO_WINDOW)


def probe(path: str) -> dict:
    """Return duration (s), width, height, bitrate_kbps, vcodec, fps.
    Empty dict if ffprobe is unavailable or the file is unreadable."""
    ffprobe = find_tool("ffprobe")
    if not ffprobe:
        return {}
    try:
        res = _run([ffprobe, "-v", "error", "-print_format", "json",
                    "-show_format", "-show_streams", "-select_streams", "v:0",
                    path], timeout=60)
        data = json.loads(res.stdout or b"{}")
    except (subprocess.SubprocessError, OSError, ValueError):
        return {}
    fmt = data.get("format", {}) or {}
    streams = data.get("streams", []) or []
    vs = streams[0] if streams else {}
    out: dict = {}
    try:
        out["duration"] = float(fmt.get("duration") or vs.get("duration") or 0)
    except ValueError:
        out["duration"] = 0.0
    out["width"] = int(vs.get("width") or 0)
    out["height"] = int(vs.get("height") or 0)
    out["vcodec"] = vs.get("codec_name", "")
    try:
        out["bitrate_kbps"] = round(int(fmt.get("bit_rate") or 0) / 1000)
    except ValueError:
        out["bitrate_kbps"] = 0
    rate = vs.get("avg_frame_rate") or "0/1"
    try:
        num, den = rate.split("/")
        out["fps"] = round(float(num) / float(den), 2) if float(den) else 0
    except (ValueError, ZeroDivisionError):
        out["fps"] = 0
    tags = fmt.get("tags", {}) or {}
    out["genre"] = tags.get("genre") or tags.get("GENRE") or ""
    return out


FRAME_W, FRAME_H = 96, 54


def sample_frames(path: str, duration: float, count: int) -> list[bytes]:
    """Grab `count` small RGB24 frames spread through the video."""
    ffmpeg = find_tool("ffmpeg")
    if not ffmpeg or duration <= 0 or count <= 0:
        return []
    frames = []
    size = FRAME_W * FRAME_H * 3
    for i in range(count):
        # Skip the first/last 10% (logos, credits).
        t = duration * (0.1 + 0.8 * (i + 0.5) / count)
        try:
            res = _run([ffmpeg, "-v", "error", "-ss", f"{t:.2f}", "-i", path,
                        "-frames:v", "1", "-vf",
                        f"scale={FRAME_W}:{FRAME_H}:flags=area",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], timeout=60)
        except (subprocess.SubprocessError, OSError):
            continue
        if len(res.stdout) >= size:
            frames.append(res.stdout[:size])
    return frames
