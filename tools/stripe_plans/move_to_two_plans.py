from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"
KEY_VARIABLE = "STRIPE_SECRET_KEY"
DRY_RUN = "dry run: nothing changed; run again with --apply"


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create the Complete price per chart and move subscriptions off the retired prices."
    )
    parser.add_argument("--apply", action="store_true", help="make the changes instead of listing them")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    chosen = arguments(argv)
    key = os.environ.get(KEY_VARIABLE, "")
    if not key:
        sys.stderr.write(f"set {KEY_VARIABLE} to the Stripe secret key first\n")
        return 2
    sys.path[:0] = [str(HERE), str(BACKEND)]
    from stripe_client import StripePlans
    from two_plans import MoveRefused, apply_plan, plan_lines, plan_moves

    api = StripePlans(key)
    try:
        plan = plan_moves(api)
        write(plan_lines(plan))
        if not chosen.apply:
            write([DRY_RUN])
            return 0
        applied = apply_plan(api, plan)
    except MoveRefused as refused:
        sys.stderr.write(f"{refused}\n")
        return 1
    write(applied.lines)
    return 0 if applied.finished else 1


def write(lines: Sequence[str]) -> None:
    sys.stdout.write("".join(f"{line}\n" for line in lines))


if __name__ == "__main__":
    raise SystemExit(main())
