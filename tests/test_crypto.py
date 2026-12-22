"""Tests for CryptoEngine: authenticated SSFS2 round-trip, tamper rejection, and legacy SSFS64."""

from __future__ import annotations

import pytest

from solidsheets.core.crypto import MAGIC_V2, CryptoEngine, CryptoError


def test_crypto_round_trip_v2() -> None:
    engine = CryptoEngine("SolidSheets")
    secret = "Target,Action\nuser1,Ban\nTürkçe karakterler şğıüöç"
    enc = engine.b64_encrypt(secret)
    assert enc.startswith(MAGIC_V2)
    assert "user1" not in enc
    assert engine.b64_decrypt(enc) == secret


def test_tampered_payload_raises_crypto_error() -> None:
    engine = CryptoEngine("SolidSheets")
    enc = engine.b64_encrypt("sensitive data")
    body = list(enc[len(MAGIC_V2) :])
    idx = len(body) // 2
    body[idx] = "A" if body[idx] != "A" else "B"
    tampered = MAGIC_V2 + "".join(body)
    with pytest.raises(CryptoError):
        engine.b64_decrypt(tampered)


def test_wrong_passphrase_raises_crypto_error() -> None:
    enc = CryptoEngine("pass1").b64_encrypt("hello")
    with pytest.raises(CryptoError):
        CryptoEngine("pass2").b64_decrypt(enc)


def test_legacy_ssfs64_still_opens() -> None:
    engine = CryptoEngine("SolidSheets")
    legacy_cipher = engine.b64_encrypt_legacy("col1,col2\n10,20\n")
    assert not legacy_cipher.startswith(MAGIC_V2)
    assert engine.b64_decrypt(legacy_cipher) == "col1,col2\n10,20\n"
