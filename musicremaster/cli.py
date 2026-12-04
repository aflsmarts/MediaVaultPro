"""Command line entry point. Every command previews by default; add --apply to change files."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import PROFILES, load_settings, write_example
from .util import setup_logging, work_dir

log = logging.getLogger("mmr")

HELP = """\
Typical workflow (each step previews first; add --apply to do it):
  mmr audit   "D:\\Music\\Tamil"                  report formats, tag gaps, corruption, duplicates
  mmr identify "D:\\Music\\Tamil"                 Shazam-fingerprint untagged/garbled songs
  mmr tag     "D:\\Music\\Tamil" --profile tamil  clean junk, fill tags, write ID3v2.3 + ID3v1
  mmr rename  "D:\\Music\\Tamil" --profile tamil  Artist - Title.mp3 in Album (Year) folders
  mmr repair  "D:\\Music\\Tamil"                  fix damaged files (backups kept)
  mmr recover "D:\\Music\\Tamil" --report D:\\Music\\Tamil\\_mmr\\audit-latest.csv
  mmr remaster "D:\\Music\\Tamil"                 MP3 192 kbps / 44.1 kHz copy of the library
  mmr pendrive "D:\\Music\\Tamil (remastered)" E:\\  car-stereo-ready USB stick
  mmr run     "D:\\Music\\Tamil" --profile tamil  audit+identify+tag+rename+remaster in one go
  mmr undo    "D:\\Music\\Tamil"                  reverse the last applied run
"""


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--profile", default="default", choices=list(PROFILES),
                        help="tamil | nasheed | car | default")
    common.add_argument("--config", help="JSON settings file (see `mmr init-config`)")
    common.add_argument("--apply", action="store_true", help="actually change files (default: preview only)")
    common.add_argument("--workers", type=int, default=4)
    common.add_argument("-v", "--verbose", action="store_true")
    common.add_argument("--log", help="also write the log to this file")

    p = argparse.ArgumentParser(prog="mmr", description="music-metadata-remaster " + __version__,
                                epilog=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("audit", parents=[common], help="read-only health report")
    a.add_argument("path")
    a.add_argument("--quick", action="store_true", help="skip the full decode check")

    i = sub.add_parser("identify", parents=[common], help="Shazam fingerprint lookup")
    i.add_argument("path")
    i.add_argument("--all", action="store_true", help="identify every file, not only untagged ones")
    i.add_argument("--retry", action="store_true", help="retry earlier no-match/error results")

    t = sub.add_parser("tag", parents=[common], help="clean and write ID3v2.3 + ID3v1 tags")
    t.add_argument("path")
    t.add_argument("--overwrite", action="store_true", help="let Shazam matches replace existing tags")

    r = sub.add_parser("rename", parents=[common], help="rename/move files from tags")
    r.add_argument("path")
    r.add_argument("--template", help='e.g. "{track} - {title}" or "{artist} - {title}"')
    r.add_argument("--folders", help='e.g. "{album} ({year})"; "" keeps files in place')

    rp = sub.add_parser("repair", parents=[common], help="fix damaged/corrupt files")
    rp.add_argument("path")
    rp.add_argument("--report", help="use an audit CSV instead of re-scanning")

    rc = sub.add_parser("recover", parents=[common], help="re-download unrecoverable songs with yt-dlp")
    rc.add_argument("path", help="library folder (downloads go to <path>\\_recovered)")
    g = rc.add_mutually_exclusive_group(required=True)
    g.add_argument("--report", help="audit CSV: recover files flagged corrupt/unreadable/too short")
    g.add_argument("--list", help="text file, one 'Artist - Title' (or 'Title | Movie') per line")
    rc.add_argument("--out", help="output folder")

    m = sub.add_parser("remaster", parents=[common], help="transcode to MP3 192k/44.1kHz")
    m.add_argument("path")
    m.add_argument("--out", help='output folder (default: "<folder> (remastered)" beside it)')
    m.add_argument("--inplace", action="store_true", help="replace originals (backed up under _mmr)")
    m.add_argument("--normalize", action="store_true", help="EBU R128 loudness normalisation")
    m.add_argument("--force", action="store_true", help="re-encode files already at target format")

    pd = sub.add_parser("pendrive", parents=[common], help="build a car-friendly USB copy")
    pd.add_argument("path", help="source folder (ideally the remastered library)")
    pd.add_argument("dest", help="USB drive or folder, e.g. E:\\")
    pd.add_argument("--flat", action="store_true", help="ignore source folders, just number everything")
    pd.add_argument("--per-folder", type=int, help="files per folder (default 99)")

    rn = sub.add_parser("run", parents=[common], help="full pipeline")
    rn.add_argument("path")
    rn.add_argument("--no-identify", action="store_true")
    rn.add_argument("--no-rename", action="store_true")
    rn.add_argument("--no-remaster", action="store_true")
    rn.add_argument("--normalize", action="store_true")
    rn.add_argument("--out", help="remaster output folder")

    u = sub.add_parser("undo", parents=[common], help="reverse the last applied changes")
    u.add_argument("path")
    u.add_argument("--count", type=int, help="undo the last N changes")
    u.add_argument("--since", help='undo everything since "YYYY-MM-DD HH:MM"')

    c = sub.add_parser("init-config", help="write an editable settings.json")
    c.add_argument("dest", nargs="?", default="settings.json")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "init-config":
        write_example(Path(args.dest))
        print(f"Wrote {args.dest}")
        return 0
    setup_logging(args.verbose, args.log)
    path = Path(args.path).expanduser()
    if not path.exists():
        log.error(f"Not found: {path}")
        return 2
    s = load_settings(args.profile, args.config)
    if getattr(args, "normalize", False):
        s["normalize"] = True
    if getattr(args, "per_folder", None):
        s["pendrive_per_folder"] = args.per_folder
    mode = "APPLY" if args.apply else "PREVIEW (no files will change)"
    log.info(f"music-metadata-remaster {__version__} | {args.cmd} | profile={s['profile']} | {mode}\n")
    try:
        dispatch(args, path, s)
    except KeyboardInterrupt:
        log.info("\nStopped by user.")
        return 130
    return 0


def dispatch(args, path: Path, s: dict) -> None:
    if args.cmd == "audit":
        from .audit import run_audit
        run_audit(path, s, deep=not args.quick, workers=args.workers)
    elif args.cmd == "identify":
        from .identify import run_identify
        run_identify(path, s, all_files=args.all, retry_failed=args.retry)
    elif args.cmd == "tag":
        from .tagger import run_tag
        run_tag(path, s, args.apply, overwrite=args.overwrite)
    elif args.cmd == "rename":
        from .renamer import run_rename
        run_rename(path, s, args.apply, args.template, args.folders)
    elif args.cmd == "repair":
        from .repair import run_repair
        run_repair(path, s, args.apply, Path(args.report) if args.report else None)
    elif args.cmd == "recover":
        from .recover import run_recover
        run_recover(path, s, args.apply, Path(args.list) if args.list else None,
                    Path(args.report) if args.report else None, Path(args.out) if args.out else None)
    elif args.cmd == "remaster":
        from .remaster import run_remaster
        run_remaster(path, s, args.apply, Path(args.out) if args.out else None, args.inplace, args.force,
                     workers=max(1, args.workers // 2))
    elif args.cmd == "pendrive":
        from .pendrive import run_pendrive
        run_pendrive(path, Path(args.dest), s, args.apply, args.flat)
    elif args.cmd == "undo":
        from .undo import run_undo
        run_undo(path, args.apply, args.count, args.since)
    elif args.cmd == "run":
        from .audit import run_audit
        from .identify import run_identify
        from .remaster import run_remaster
        from .renamer import run_rename
        from .tagger import run_tag
        log.info("== 1/5 audit ==")
        run_audit(path, s, deep=True, workers=args.workers)
        if not args.no_identify:
            log.info("\n== 2/5 identify ==")
            run_identify(path, s)
        log.info("\n== 3/5 tag ==")
        run_tag(path, s, args.apply)
        if not args.no_rename:
            log.info("\n== 4/5 rename ==")
            if args.apply:
                run_rename(path, s, True)
            else:
                log.info("(preview shows current tags; names will follow the new tags once --apply runs)")
                run_rename(path, s, False)
        if not args.no_remaster:
            log.info("\n== 5/5 remaster ==")
            run_remaster(path, s, args.apply, Path(args.out) if args.out else None,
                         workers=max(1, args.workers // 2))
        log.info(f"\nReports and journal: {work_dir(path)}")


if __name__ == "__main__":
    sys.exit(main())
