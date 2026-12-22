from __future__ import annotations

import asyncio
import sys

from app.core.db import SessionFactory
from app.core.errors import AppError
from app.services.two_step_recovery import clear_two_step

USAGE = 'usage: python -m app.scripts.clear_two_step <email> <practice or hq> "<how identified, ticket>"\n'


async def clear(email: str, realm: str, reason: str) -> tuple[int, str]:
    async with SessionFactory() as db:
        try:
            person = await clear_two_step(db, email, realm, reason=reason)
        except AppError as error:
            return 1, error.message
    return 0, f"two-step cleared for account {person.id}; they set it up again at their next sign-in"


def main(arguments: list[str]) -> int:
    if len(arguments) != 3:
        sys.stderr.write(USAGE)
        return 2
    status, line = asyncio.run(clear(*arguments))
    (sys.stderr if status else sys.stdout).write(line + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
