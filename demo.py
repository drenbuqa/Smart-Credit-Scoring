"""Run the demo of the whole system: python demo.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from smart_credit.demo import run_demo  # noqa: E402

if __name__ == "__main__":
    run_demo()
