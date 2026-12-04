"""Shared helpers: tool discovery, file walking, hashing, safe names, journal/undo."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

from .config import AUDIO_EXTS

log = logging.getLogger("mmr")
IS_WIN = os.name == "nt"
WORK_DIR_NAME = "_mmr"  # reports, cache, journal and backups live under <library>/_mmr


def setup_logging(verbose: bool = False, logfile: str | None = None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if logfile:
        handlers.append(logging.FileHandler(logfile, encoding="utf-8"))
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(message)s", handlers=handlers, force=True)
    try:  # Windows consoles default to cp437/cp1252; keep Tamil/Arabic printable
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def app_dir() -> Path:
    """Folder of the EXE (frozen) or of the project (source)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def find_tool(name: str) -> str | None:
    env = os.environ.get(f"MMR_{name.upper()}")
    if env and Path(env).exists():
        return env
    exe = name + (".exe" if IS_WIN else "")
    for cand in (app_dir() / "tools" / exe, app_dir() / "bin" / exe, app_dir() / exe):
        if cand.exists():
            return str(cand)
    return shutil.which(name)


def require_tool(name: str) -> str:
    path = find_tool(name)
    if not path:
        raise SystemExit(
            f"{name} not found. Install it (winget install Gyan.FFmpeg) or put {name}.exe "
            f"in the tools folder next to this program.")
    return path


def run(cmd: list[str], timeout: int | None = None) -> subprocess.CompletedProcess:
    kw = {}
    if IS_WIN:
        kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, **kw)


def run_bytes(cmd: list[str], timeout: int = 300) -> bytes:
    kw = {"creationflags": 0x08000000} if IS_WIN else {}
    return subprocess.run(cmd, capture_output=True, timeout=timeout, **kw).stdout


def iter_audio(root: Path, exts=AUDIO_EXTS, only_mp3: bool = False):
    root = Path(root)
    if root.is_file():
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != WORK_DIR_NAME and not d.startswith("."))
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            ext = p.suffix.lower()
            if (only_mp3 and ext == ".mp3") or (not only_mp3 and ext in exts):
                yield p


def work_dir(root: Path) -> Path:
    root = Path(root)
    base = root.parent if root.is_file() else root
    d = base / WORK_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def quick_hash(path: Path, chunk: int = 1 << 16) -> str:
    """Fast identity hash (size + head/middle/tail). Used as a cache key."""
    h = hashlib.sha1()
    size = path.stat().st_size
    h.update(str(size).encode())
    with open(path, "rb") as fh:
        for off in (0, max(0, size // 2 - chunk // 2), max(0, size - chunk)):
            fh.seek(off)
            h.update(fh.read(chunk))
    return h.hexdigest()


def audio_hash(path: Path) -> str:
    """SHA-1 of the audio payload only (ID3v2 header, ID3v1 and APE footers
    excluded), so two copies with different tags still count as duplicates."""
    with open(path, "rb") as fh:
        data = fh.read()
    start, end = 0, len(data)
    if data[:3] == b"ID3" and len(data) >= 10:
        sz = data[6:10]
        start = 10 + ((sz[0] & 0x7F) << 21 | (sz[1] & 0x7F) << 14 | (sz[2] & 0x7F) << 7 | (sz[3] & 0x7F))
        if data[5] & 0x10:
            start += 10
    if end - start >= 128 and data[end - 128:end - 125] == b"TAG":
        end -= 128
    if end - start >= 32 and data[end - 32:end - 24] == b"APETAGEX":
        ape_size = int.from_bytes(data[end - 20:end - 16], "little")
        end -= ape_size + (32 if data[end - 32 + 23] & 0x80 else 0)
    return hashlib.sha1(data[start:max(start, end)]).hexdigest()


_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def to_ascii(text: str) -> str:
    try:
        from unidecode import unidecode
        out = unidecode(text)
    except ImportError:
        out = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    out = out.replace("`", "")
    return re.sub(r"\s+", " ", out).strip()


def safe_name(text: str, max_len: int = 120, ascii_only: bool = False) -> str:
    text = unicodedata.normalize("NFC", text or "")
    if ascii_only:
        text = to_ascii(text)
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if text.split(".")[0].upper() in _WIN_RESERVED:
        text = "_" + text
    if len(text) > max_len:
        text = text[:max_len].rstrip(" .")
    return text or "Unknown"


def unique_path(p: Path, taken: set[str] | None = None) -> Path:
    taken = taken if taken is not None else set()
    cand, n = p, 2
    while cand.exists() or str(cand).lower() in taken:
        cand = p.with_name(f"{p.stem} ({n}){p.suffix}")
        n += 1
    taken.add(str(cand).lower())
    return cand


class Journal:
    """Append-only JSONL log of every change, so `undo` can reverse renames and
    restore backed-up originals."""

    def __init__(self, root: Path):
        self.dir = work_dir(root)
        self.path = self.dir / "journal.jsonl"
        self.run_id = f"{stamp()}-{os.getpid()}"
        self.backup_root = self.dir / "backup" / self.run_id
        self.root = Path(root) if Path(root).is_dir() else Path(root).parent

    def record(self, op: str, **data) -> None:
        data.update(op=op, run=self.run_id, time=time.strftime("%Y-%m-%d %H:%M:%S"))
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(data, ensure_ascii=False) + "\n")

    def backup(self, path: Path) -> Path:
        try:
            rel = path.resolve().relative_to(self.root.resolve())
        except ValueError:
            rel = Path(path.name)
        dst = self.backup_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dst)
        return dst


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"
