from __future__ import annotations

import re
import unicodedata
from typing import Annotated

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError

__all__ = ["PlainName"]

LINE_BREAKS = frozenset(("Cc", "Zl", "Zp"))
WEB_ADDRESS = re.compile(r"://|\bwww\.|\w\.[a-z]{2,}/", re.IGNORECASE)
NOT_PLAIN = "a name must be on one line, without a web address"


def _plain(name: str) -> str:
    if WEB_ADDRESS.search(name) or any(unicodedata.category(character) in LINE_BREAKS for character in name):
        raise PydanticCustomError("plain_name", NOT_PLAIN)
    return name


PlainName = Annotated[str, AfterValidator(_plain)]
