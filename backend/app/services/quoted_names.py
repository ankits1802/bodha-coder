from __future__ import annotations

import unicodedata
from collections.abc import Mapping, Sequence

from app.ai.file_fields import NOT_FOUND, FileFieldsAnswer, Quoted
from app.core.quotes import folded_text
from app.services.payer_matching import PayerRef
from app.services.upload_matching import ProviderRef

__all__ = ["only_named"]

NAME_SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv", "md", "do", "np", "pa", "phd", "dpm"})
COMMON_WORDS = (
    "and care center clinic for group health insurance none other part patient plan provided service services site "
    "the unassigned visit with"
)
SHORTEST_NAME = 3
SHORTEST_INITIALS = 2


def only_named(
    answer: FileFieldsAnswer | None,
    providers: Sequence[ProviderRef],
    places: Mapping[str, str],
    payers: Sequence[PayerRef],
) -> FileFieldsAnswer | None:
    if answer is None:
        return None
    provider = next((item for item in providers if item.id == answer.provider.id.strip()), None)
    code = answer.place.code.strip()
    payer = next((item for item in payers if item.id == answer.payer.id.strip()), None)
    named_place = code in places and _names(answer.place.quote, places[code], code)
    return answer.model_copy(
        update={
            "provider": _kept(answer.provider, _names_provider(answer.provider.quote, provider, providers)),
            "place": _kept(answer.place, named_place),
            "payer": _kept(answer.payer, payer is not None and _names(answer.payer.quote, payer.name)),
        }
    )


def _kept[T: Quoted](found: T, named: bool) -> T:
    return found if named else found.model_copy(update={"found": NOT_FOUND})


def _names_provider(quote: str, provider: ProviderRef | None, providers: Sequence[ProviderRef]) -> bool:
    words = _words(quote)
    if provider is None:
        return any(item.npi in words for item in providers if item.npi)
    if provider.npi and provider.npi in words:
        return True
    name = _name_words(provider.name)
    if not name or name[-1] not in words:
        return False
    sharing = [item for item in providers if _name_words(item.name)[-1:] == name[-1:]]
    return len(sharing) == 1 or name[0] in words


def _names(quote: str, name: str, code: str | None = None) -> bool:
    words, listed = _words(quote), _ordered_words(name)
    if code is not None and code in words:
        return True
    initials = "".join(word[0] for word in listed)
    short = {word for word in words if len(word) >= SHORTEST_INITIALS and initials.startswith(word)}
    telling = {word for word in listed if len(word) >= SHORTEST_NAME} - set(COMMON_WORDS.split())
    return bool(short or telling & words)


def _name_words(name: str) -> list[str]:
    words = _ordered_words(name)
    while len(words) > 1 and words[-1] in NAME_SUFFIXES:
        words.pop()
    return words


def _words(text: str) -> frozenset[str]:
    return frozenset(_ordered_words(text))


def _ordered_words(text: str) -> list[str]:
    split = unicodedata.normalize("NFKD", text)
    return folded_text("".join(char for char in split if not unicodedata.combining(char))).split()
