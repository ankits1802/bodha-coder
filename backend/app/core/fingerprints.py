from __future__ import annotations

import hmac
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.passages import name_words

__all__ = [
    "BANDS",
    "BAND_BITS",
    "FINGERPRINT_BITS",
    "GRAM_WORDS",
    "NEAR_DISTANCE",
    "Fingerprint",
    "FingerprintKey",
    "band_keys",
    "fingerprint",
    "fingerprint_key",
    "gram_features",
    "hamming",
    "is_near",
    "keyed_value",
    "patient_key",
    "signed64",
    "simhash",
]

KEY_BYTES = 32
KEY_INFO = b"bodha passage fingerprints v1 "
DIGEST = "sha256"
FINGERPRINT_BITS = 64
FINGERPRINT_BYTES = FINGERPRINT_BITS // 8
MASK = (1 << FINGERPRINT_BITS) - 1
SIGN_BIT = 1 << (FINGERPRINT_BITS - 1)
BANDS = 4
BAND_BITS = FINGERPRINT_BITS // BANDS
BAND_MASK = (1 << BAND_BITS) - 1
SALT_BYTES = (FINGERPRINT_BITS - BAND_BITS) // 8
NEAR_DISTANCE = 3
GRAM_WORDS = 3
EXACT_LABEL = b"exact"
GRAM_LABEL = b"gram"
BAND_LABEL = b"band"
PATIENT_LABEL = b"patient"
SEPARATOR = b"\x00"


@dataclass(frozen=True)
class FingerprintKey:
    secret: bytes = field(repr=False)
    band_salts: tuple[int, ...] = field(repr=False)


@dataclass(frozen=True)
class Fingerprint:
    exact: int
    simhash: int
    bands: tuple[int, ...]


def fingerprint_key(secret: str, scope: str) -> FingerprintKey:
    if not secret or not scope:
        raise ValueError("a fingerprint key needs a secret and a scope")
    derived = HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=None, info=KEY_INFO + scope.encode()).derive(
        secret.encode()
    )
    salts = tuple(int.from_bytes(_digest(derived, BAND_LABEL, str(band))[:SALT_BYTES], "big") for band in range(BANDS))
    return FingerprintKey(derived, salts)


def keyed_value(key: FingerprintKey, label: bytes, text: str) -> int:
    return signed64(int.from_bytes(_digest(key.secret, label, text)[:FINGERPRINT_BYTES], "big"))


def fingerprint(key: FingerprintKey, words: Sequence[str]) -> Fingerprint:
    unsigned = simhash(gram_features(key, words))
    return Fingerprint(keyed_value(key, EXACT_LABEL, " ".join(words)), signed64(unsigned), band_keys(unsigned, key))


def gram_features(key: FingerprintKey, words: Sequence[str]) -> list[int]:
    size = min(GRAM_WORDS, len(words))
    if size == 0:
        return []
    grams = (" ".join(words[start : start + size]) for start in range(len(words) - size + 1))
    return [keyed_value(key, GRAM_LABEL, gram) & MASK for gram in grams]


def simhash(features: Iterable[int]) -> int:
    weights = [0] * FINGERPRINT_BITS
    for feature in features:
        for bit in range(FINGERPRINT_BITS):
            weights[bit] += 1 if (feature >> bit) & 1 else -1
    return sum(1 << bit for bit, weight in enumerate(weights) if weight > 0)


def band_keys(simhash_value: int, key: FingerprintKey) -> tuple[int, ...]:
    unsigned = simhash_value & MASK
    return tuple(
        signed64((salt << BAND_BITS) | ((unsigned >> (band * BAND_BITS)) & BAND_MASK))
        for band, salt in enumerate(key.band_salts)
    )


def hamming(first: int, second: int) -> int:
    return ((first ^ second) & MASK).bit_count()


def is_near(first: int, second: int) -> bool:
    return hamming(first, second) <= NEAR_DISTANCE


def patient_key(key: FingerprintKey, name: str | None, birth_date: date | None) -> int | None:
    words = sorted(name_words(name))
    if not words:
        return None
    born = birth_date.isoformat() if birth_date else ""
    return keyed_value(key, PATIENT_LABEL, " ".join(words) + "|" + born)


def signed64(value: int) -> int:
    unsigned = value & MASK
    return unsigned - (1 << FINGERPRINT_BITS) if unsigned & SIGN_BIT else unsigned


def _digest(secret: bytes, label: bytes, text: str) -> bytes:
    return hmac.digest(secret, label + SEPARATOR + text.encode(), DIGEST)
