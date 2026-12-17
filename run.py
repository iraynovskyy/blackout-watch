"""Run directly from the checkout without installing the project package."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from blackout_watch.app import main

if __name__ == "__main__":
    raise SystemExit(main())
