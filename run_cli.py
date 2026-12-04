"""PyInstaller entry point for medialib.exe (console)."""
import sys

from medialib.cli import main

if __name__ == "__main__":
    sys.exit(main())
