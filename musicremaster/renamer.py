"""Rename (and optionally re-folder) files from their tags with Windows-safe names."""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from .tags import FIELDS, clean_text, read_tags
from .util import Journal, iter_audio, safe_name, unique_path

log = logging.getLogger("mmr")


class _Fmt(dict):
    def __missing__(self, key):
        return ""


def render(template: str, tags: dict, max_len: int, ascii_only: bool) -> str:
    vals = _Fmt({k: safe_name(str(v), max_len, ascii_only) if v else "" for k, v in tags.items()
                 if isinstance(v, (str, int))})
    if str(tags.get("track", "")).split("/")[0].isdigit():
        vals["track"] = f"{int(str(tags['track']).split('/')[0]):02d}"
    out = template.format_map(vals)
    out = out.replace("()", "").replace("[]", "")
    parts = [safe_name(p.strip(" -"), max_len, ascii_only) for p in out.replace("\\", "/").split("/")]
    return "/".join(p for p in parts if p and p != "Unknown") or ""


def run_rename(root: Path, settings: dict, apply: bool, template: str | None = None,
               folders: str | None = None) -> None:
    root = Path(root)
    base = root if root.is_dir() else root.parent
    template = template or settings["rename_template"]
    folders = settings["folder_template"] if folders is None else folders
    journal = Journal(root) if apply else None
    taken: set[str] = set()
    moves = skipped = 0
    for path in list(iter_audio(root)):
        t = read_tags(path)
        t.update({k: clean_text(str(t.get(k) or ""), settings["all_junk"]) for k in FIELDS})
        if not t["title"]:
            log.info(f"SKIP (no title tag; run identify/tag first): {path.name}")
            skipped += 1
            continue
        if not t["artist"]:
            name = safe_name(t["title"], settings["max_name_len"], settings["ascii_filenames"])
        else:
            name = render(template, t, settings["max_name_len"], settings["ascii_filenames"])
        sub = render(folders, t, 60, settings["ascii_filenames"]) if folders else ""
        dest_dir = (base / sub) if sub else path.parent
        dest = dest_dir / (name + path.suffix.lower())
        if dest == path:
            continue
        if str(dest).lower() == str(path).lower():  # case-only change on Windows
            pass
        else:
            dest = unique_path(dest, taken)
        moves += 1
        try:
            shown = dest.relative_to(base)
        except ValueError:
            shown = dest
        log.info(f"{path.relative_to(base) if path.is_relative_to(base) else path}\n    -> {shown}")
        if apply:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if str(dest).lower() == str(path).lower():
                tmp = path.with_name(path.name + ".mmrtmp")
                os.replace(path, tmp)
                os.replace(tmp, dest)
            else:
                shutil.move(str(path), str(dest))
            journal.record("rename", src=str(path), dst=str(dest))
            _prune_empty(path.parent, base)
    log.info(f"\n{'Renamed' if apply else 'Would rename'} {moves} files ({skipped} skipped).")
    if not apply and moves:
        log.info("Dry run only. Re-run with --apply to rename. `undo` reverses it.")


def _prune_empty(d: Path, stop: Path) -> None:
    try:
        while d != stop and d.is_dir() and not any(d.iterdir()):
            d.rmdir()
            d = d.parent
    except OSError:
        pass
