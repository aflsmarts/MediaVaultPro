"""PyInstaller entry point for MediaLibraryManager.exe (windowed)."""
import sys

from medialib.gui import main

if __name__ == "__main__":
    sys.exit(main())
