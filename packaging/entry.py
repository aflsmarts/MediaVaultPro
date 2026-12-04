"""PyInstaller entry point for MediaVaultPro.exe."""
import multiprocessing
import sys

from mediavault.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
