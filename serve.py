"""Start the data export endpoint on your own computer: python serve.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from smart_credit.web import main  # noqa: E402

if __name__ == "__main__":
    main()
