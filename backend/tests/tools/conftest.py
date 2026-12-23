from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[3] / "tools"
for folder in (TOOLS / "gold_set", TOOLS / "split_set", TOOLS / "stripe_plans", TOOLS / "load"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
