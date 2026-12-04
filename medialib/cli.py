"""Command line interface.

    medialib audit    D:\\Videos E:\\Movies              report only
    medialib dupes    D:\\Videos                         duplicate report only
    medialib organize D:\\Videos --dest D:\\Library      preview the move plan
    medialib organize D:\\Videos --dest D:\\Library --apply
    medialib apply    --plan MediaLibrary_Report\\plan.json
    medialib undo     --log  MediaLibrary_Report\\undo_log.jsonl
    medialib gui
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, organizer, report
from .config import load_config
from .engine import Options, run_audit


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("roots", nargs="+", help="library folders to scan")
    p.add_argument("--out", default="MediaLibrary_Report",
                   help="folder for reports, plan and undo log (default: %(default)s)")
    p.add_argument("--config", help="JSON file overriding default settings")
    p.add_argument("--deep", action="store_true",
                   help="sample video frames to detect animation (slower, needs ffmpeg)")
    p.add_argument("--no-probe", action="store_true",
                   help="skip ffprobe (names and sizes only, much faster)")
    p.add_argument("--no-dupes", action="store_true", help="skip duplicate detection")
    p.add_argument("--verify", choices=["sample", "full"],
                   help="duplicate check: multi-block sample (fast) or full-file hash")
    p.add_argument("--ratings", help="CSV with title,year,rating columns")
    p.add_argument("--omdb-key", help="OMDb API key for online IMDb ratings (optional)")
    p.add_argument("--min-rating", type=float, help="movies rated below this go to review")
    p.add_argument("--workers", type=int, default=4, help="parallel ffprobe workers")
    p.add_argument("--exclude", action="append", default=[], help="folder to skip (repeatable)")


def _opts(a, dest=None) -> Options:
    return Options(roots=a.roots, out=a.out, dest=dest, deep=a.deep,
                   probe=not a.no_probe, dupes=not a.no_dupes, verify=a.verify,
                   ratings_csv=a.ratings, omdb_key=a.omdb_key, min_rating=a.min_rating,
                   workers=a.workers, exclude=a.exclude)


def _confirm(msg: str, yes: bool) -> bool:
    if yes:
        return True
    try:
        return input(f"{msg} Type YES to continue: ").strip() == "YES"
    except EOFError:
        return False


def _summary(res: dict) -> None:
    recs, dupes = res["records"], res["dupes"]
    from collections import Counter
    print("\nSummary")
    for k, v in Counter(r["category"] for r in recs).most_common():
        print(f"  {k:<18} {v:>6}")
    for k, v in Counter(r["animation"] for r in recs).most_common():
        print(f"  {k:<18} {v:>6}")
    print(f"  Duplicate groups   {len(dupes):>6}  "
          f"({report.human(sum(d['wasted_bytes'] for d in dupes))} wasted)")
    print(f"  Low quality        {sum(1 for r in recs if r.get('quality_issues')):>6}")
    print(f"  Low rated          {sum(1 for r in recs if r.get('low_rated')):>6}")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:  # Tamil/Arabic file names must not crash a cp1252 console
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="medialib", description="Media Library Manager "
                                 f"{__version__}: audit, de-duplicate and organise video libraries.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")

    _common(sub.add_parser("audit", help="scan and write reports (moves nothing)"))
    _common(sub.add_parser("dupes", help="only find exact duplicates (moves nothing)"))
    org = sub.add_parser("organize", help="build a move plan; --apply to execute it")
    _common(org)
    org.add_argument("--dest", required=True, help="root of the organised library")
    org.add_argument("--apply", action="store_true", help="actually move the files")
    org.add_argument("--yes", action="store_true", help="don't ask for confirmation")

    apl = sub.add_parser("apply", help="execute a saved plan.json")
    apl.add_argument("--plan", required=True)
    apl.add_argument("--yes", action="store_true")

    und = sub.add_parser("undo", help="move files back using an undo log")
    und.add_argument("--log", required=True)

    sub.add_parser("gui", help="open the graphical interface")

    a = ap.parse_args(argv)
    if a.cmd in (None, "gui"):
        from .gui import main as gui_main
        return gui_main()

    if a.cmd == "apply":
        plan_path = Path(a.plan)
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        if not _confirm(f"This will move {len(plan)} files.", a.yes):
            print("Cancelled.")
            return 1
        organizer.apply_plan(plan, plan_path.parent / "undo_log.jsonl")
        return 0

    if a.cmd == "undo":
        organizer.undo(Path(a.log))
        return 0

    cfg = load_config(a.config)
    out = Path(a.out)
    if a.cmd == "dupes":
        a.no_probe = True
    opts = _opts(a, getattr(a, "dest", None))
    res = run_audit(opts, cfg)

    plan = None
    if a.cmd == "organize":
        plan = organizer.build_plan(res["records"], cfg, a.dest)
        (out / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    report.write_csvs(out, res["records"], res["dupes"], plan)
    html_path = report.write_html(out, res["records"], res["dupes"], plan, a.roots)
    _summary(res)
    print(f"\nReport: {html_path.resolve()}")

    if plan is not None:
        print(f"Plan:   {(out / 'plan.json').resolve()}  ({len(plan)} moves)")
        if a.apply:
            if _confirm(f"\nMove {len(plan)} files into {a.dest}?", a.yes):
                organizer.apply_plan(plan, out / "undo_log.jsonl")
            else:
                print("Cancelled. Nothing was moved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
