"""PyInstaller entry point (absolute import; awcommon/__main__.py uses a relative one)."""
import multiprocessing
import sys

from awcommon.agent import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
