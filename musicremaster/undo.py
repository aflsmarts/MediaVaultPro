"""Undo: reverse the most recent journaled changes (renames, tag rewrites,
in-place repairs/remasters)."""
from __future__ import annotations

import json
import logging
import os
import shutil
from pathlib import Path

from .tags import write_tags
from .util import work_dir

log = logging.getLogger("mmr")


def run_undo(root: Path, apply: bool, count: int | None = None, since: str | None = None) -> None:
    jpath = work_dir(root) / "journal.jsonl"
    if not jpath.exists():
        log.info("Nothing to undo (no journal).")
        return
    entries = [json.loads(l) for l in jpath.read_text(encoding="utf-8").splitlines() if l.strip()]
    pending = [e for e in entries if not e.get("undone")]
    if since:
        sel = [e for e in pending if e["time"] >= since]
    elif count:
        sel = pending[-count:]
    else:  # default: everything from the most recent applied command
        last = pending[-1].get("run") if pending else None
        sel = [e for e in pending if e.get("run") == last]
    log.info(f"{len(sel)} changes to undo.")
    for e in reversed(sel):
        op = e["op"]
        if op == "rename":
            log.info(f"  {Path(e['dst']).name}  ->  {Path(e['src']).name}")
            if apply and Path(e["dst"]).exists():
                Path(e["src"]).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(e["dst"], e["src"])
        elif op == "tag":
            log.info(f"  restore tags on {Path(e['path']).name}")
            if apply and Path(e["path"]).exists():
                from .tags import read_tags
                write_tags(Path(e["path"]), e["old"], read_tags(Path(e["path"]))["cover"])
        elif op in ("repair", "remaster"):
            log.info(f"  restore original {Path(e['src']).name}")
            if apply and Path(e["backup"]).exists():
                if Path(e["dst"]).exists() and e["dst"] != e["src"]:
                    os.remove(e["dst"])
                shutil.copy2(e["backup"], e["src"])
        e["undone"] = apply
    if apply:
        jpath.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")
        log.info("Undone.")
    else:
        log.info("Dry run only. Re-run with --apply to undo.")
