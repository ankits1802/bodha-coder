import hashlib
import hmac
from datetime import date

import pytest

from app.core.fingerprints import (
    FingerprintKey,
    band_keys,
    fingerprint,
    fingerprint_key,
    gram_features,
    hamming,
    is_near,
    keyed_value,
    patient_key,
    signed64,
    simhash,
)

SECRET = "a-long-application-secret-used-only-in-this-test"
KEY = FingerprintKey(b"k" * 32, (1, 2, 3, 4))


def _reference_hkdf(secret: bytes, info: bytes) -> bytes:
    extracted = hmac.new(bytes(32), secret, hashlib.sha256).digest()
    return hmac.new(extracted, info + b"\x01", hashlib.sha256).digest()


def _reference_hmac(secret: bytes, message: bytes, size: int) -> bytes:
    return hmac.new(secret, message, hashlib.sha256).digest()[:size]


def test_the_practice_key_is_hkdf_sha256_of_the_secret_with_the_practice_in_its_info():
    key = fingerprint_key(SECRET, "practice-1")

    assert key.secret == _reference_hkdf(SECRET.encode(), b"bodha passage fingerprints v1 practice-1")
    assert key.band_salts[2] == int.from_bytes(_reference_hmac(key.secret, b"band\x002", 6), "big")
    assert fingerprint_key(SECRET, "practice-2").secret != key.secret
    assert repr(key) == "FingerprintKey()"


def test_a_key_needs_a_secret_and_a_scope():
    with pytest.raises(ValueError):
        fingerprint_key("", "practice-1")
    with pytest.raises(ValueError):
        fingerprint_key(SECRET, "")


def test_a_keyed_value_is_the_first_eight_bytes_of_the_hmac_as_a_signed_number():
    expected = int.from_bytes(_reference_hmac(b"k" * 32, b"exact\x00stable dementia", 8), "big", signed=True)

    assert keyed_value(KEY, b"exact", "stable dementia") == expected


def test_signed64_reads_the_low_sixty_four_bits_as_twos_complement():
    assert signed64(2**64 - 1) == -1
    assert signed64(2**63) == -(2**63)
    assert signed64(2**63 - 1) == 2**63 - 1
    assert signed64(-5) == -5


def test_simhash_sets_a_bit_where_most_features_have_it():
    assert simhash([0b1100, 0b1010, 0b1001]) == 0b1000
    assert simhash([1 << 63, 1 << 63, 1]) == 1 << 63
    assert simhash([]) == 0


def test_word_three_grams_are_the_features():
    features = gram_features(KEY, ("stable", "chronic", "kidney", "disease"))

    assert features == [
        int.from_bytes(_reference_hmac(b"k" * 32, b"gram\x00stable chronic kidney", 8), "big"),
        int.from_bytes(_reference_hmac(b"k" * 32, b"gram\x00chronic kidney disease", 8), "big"),
    ]
    assert gram_features(KEY, ("stable", "ckd")) == [
        int.from_bytes(_reference_hmac(b"k" * 32, b"gram\x00stable ckd", 8), "big")
    ]
    assert gram_features(KEY, ()) == []


def test_four_sixteen_bit_bands_each_carry_their_practice_salt():
    assert band_keys(0x0123_4567_89AB_CDEF, KEY) == (0x1CDEF, 0x289AB, 0x34567, 0x40123)
    assert band_keys(-1, KEY) == (0x1FFFF, 0x2FFFF, 0x3FFFF, 0x4FFFF)
    assert band_keys(0, FingerprintKey(b"k", (1 << 47, 0, 0, 0)))[0] == -(1 << 63)


def test_hamming_counts_differing_bits_and_near_means_three_or_fewer():
    assert hamming(0b1011, 0b0001) == 2
    assert hamming(-1, 0) == 64
    assert hamming(5, 5) == 0
    assert is_near(0, 0b111)
    assert not is_near(0, 0b1111)


def test_a_fingerprint_is_the_exact_hash_the_simhash_of_its_grams_and_their_bands():
    words = ("stable", "chronic", "kidney", "disease")

    found = fingerprint(KEY, words)

    assert found.exact == keyed_value(KEY, b"exact", "stable chronic kidney disease")
    assert found.simhash == signed64(simhash(gram_features(KEY, words)))
    assert found.bands == band_keys(found.simhash, KEY)
    assert fingerprint(KEY, words) == found
    assert fingerprint(fingerprint_key(SECRET, "practice-1"), words).exact != found.exact


def test_the_patient_key_ignores_name_order_case_punctuation_and_initials():
    born = date(1940, 5, 2)
    expected = int.from_bytes(_reference_hmac(b"k" * 32, b"patient\x00ana diaz|1940-05-02", 8), "big", signed=True)

    assert patient_key(KEY, "Diaz, Ana", born) == expected
    assert patient_key(KEY, "ANA diaz", born) == expected
    assert patient_key(KEY, "Diaz, Ana M.", born) == expected
    assert patient_key(KEY, "Ana Diaz", date(1940, 5, 3)) != expected
    assert patient_key(KEY, "Ana Diaz", None) != expected
    assert patient_key(KEY, None, born) is None
    assert patient_key(KEY, " , ", born) is None
