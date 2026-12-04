"""Single entry point for MediaVault Pro.

    MediaVaultPro.exe                     open the window
    MediaVaultPro.exe video <command>     video library tools (see: video --help)
    MediaVaultPro.exe music <command>     music tools (see: music --help)

The EXE is built as a console program so the command line works normally
(output, prompts, exit codes). When it is double-clicked, it detaches from
the console it was given so that only the window stays open.
"""
from __future__ import annotations

import io
import os
import sys

from . import __version__

USAGE = f"""MediaVault Pro {__version__}

Usage:
  MediaVaultPro                       open the window
  MediaVaultPro video <command> ...   audit, dupes, organize, apply, undo
  MediaVaultPro music <command> ...   audit, identify, tag, rename, repair,
                                      recover, remaster, pendrive, run, undo
  MediaVaultPro video --help | music --help
"""


def _detach_console_if_double_clicked() -> None:
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        procs = (ctypes.c_uint * 4)()
        # 1 process attached = console was created just for us (Explorer
        # double-click), so hide it. From cmd/PowerShell the count is >= 2.
        if k32.GetConsoleProcessList(procs, 4) <= 1:
            k32.FreeConsole()
            sys.stdout = io.StringIO()
            sys.stderr = io.StringIO()
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[0].lower() if argv else "gui"

    if cmd in ("video", "videos", "media"):
        from medialib.cli import main as video_main
        if len(argv) == 1:
            argv.append("--help")
        return video_main(argv[1:]) or 0
    if cmd in ("music", "audio", "mmr"):
        from musicremaster.cli import main as music_main
        if len(argv) == 1:
            argv.append("--help")
        return music_main(argv[1:]) or 0
    if cmd in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    if cmd in ("--version", "version"):
        print(__version__)
        return 0
    if cmd == "gui":
        _detach_console_if_double_clicked()
        from .gui import main as gui_main
        return gui_main()
    print(USAGE)
    print(f"Unknown command: {argv[0]}")
    return 2
