from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, datetime, timedelta

from app.core.db import SessionFactory
from app.services.passage_backfill import backfill_note, backfill_page
from app.services.passage_index import PASSAGE_RETENTION_DAYS

DEFAULT_BATCH = 500


def parse(arguments: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m app.scripts.backfill_passages")
    parser.add_argument("--practice", help="one practice id; every practice when left out")
    parser.add_argument("--days", type=int, default=PASSAGE_RETENTION_DAYS, help="dates of service this far back")
    parser.add_argument("--batch", type=int, default=DEFAULT_BATCH, help="notes read per page")
    parser.add_argument("--refresh", action="store_true", help="fingerprint indexed notes again, as after a new key")
    return parser.parse_args(arguments)


async def backfill(practice_id: str | None, days: int, batch: int, *, refresh: bool = False) -> tuple[int, int]:
    since = datetime.now(UTC).date() - timedelta(days=days)
    seen = indexed = 0
    cursor = None
    while True:
        async with SessionFactory() as db:
            page = await backfill_page(db, since=since, cursor=cursor, limit=batch, practice_id=practice_id)
        if not page:
            return seen, indexed
        for found in page:
            async with SessionFactory() as db:
                indexed += await backfill_note(db, found.note_id, refresh=refresh)
        seen, cursor = seen + len(page), page[-1]
        sys.stdout.write(f"{seen} notes read, {indexed} indexed\n")


def main(arguments: list[str]) -> int:
    chosen = parse(arguments)
    if chosen.days < 1 or chosen.batch < 1:
        sys.stderr.write("--days and --batch must be at least 1\n")
        return 2
    seen, indexed = asyncio.run(backfill(chosen.practice, chosen.days, chosen.batch, refresh=chosen.refresh))
    sys.stdout.write(f"done: {seen} notes read, {indexed} indexed\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
