"""SSFS64 payload encryption: authenticated scrypt + SHA-256 CTR + HMAC-SHA256 (v2) with legacy reader."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

MAGIC_V2 = "SSFS2:"
_VERSION_BYTE = b"\x02"
_SALT_LEN = 16
_NONCE_LEN = 16
_TAG_LEN = 32
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1


class CryptoError(ValueError):
    """Raised when an encrypted SSFS64 payload is malformed, tampered, or uses the wrong key."""


def _derive_keys(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    dk = hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=64,
    )
    return dk[:32], dk[32:]


def _keystream_xor(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    """Fast 32-byte block SHA-256 CTR stream cipher XOR."""
    out = bytearray(len(data))
    mv = memoryview(data)
    offset = 0
    counter = 0
    total = len(data)
    while offset < total:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "little")).digest()
        chunk_len = min(32, total - offset)
        chunk = mv[offset : offset + chunk_len]
        for i in range(chunk_len):
            out[offset + i] = chunk[i] ^ block[i]
        offset += chunk_len
        counter += 1
    return bytes(out)


class CryptoEngine:
    """Encrypts and decrypts SSFS64 payloads."""

    def __init__(self, key: str = "SolidSheets") -> None:
        self.passphrase = key
        self._legacy_key = hashlib.md5(key.encode("utf-8")).digest()

    def b64_encrypt(self, content: str) -> str:
        """Encrypt `content` with scrypt + SHA-256 CTR + HMAC-SHA256 (SSFS2)."""
        salt = os.urandom(_SALT_LEN)
        nonce = os.urandom(_NONCE_LEN)
        enc_key, mac_key = _derive_keys(self.passphrase, salt)
        plaintext = content.encode("utf-8")
        ciphertext = _keystream_xor(plaintext, enc_key, nonce)
        header = _VERSION_BYTE + salt + nonce
        tag = hmac.new(mac_key, header + ciphertext, hashlib.sha256).digest()
        blob = header + ciphertext + tag
        return MAGIC_V2 + base64.b64encode(blob).decode("ascii")

    def b64_decrypt(self, encrypted_content: str) -> str:
        """Decrypt an SSFS2 authenticated payload or fall back to legacy SSFS64 XOR format."""
        stripped = encrypted_content.strip()
        if stripped.startswith(MAGIC_V2):
            return self._decrypt_v2(stripped[len(MAGIC_V2) :])
        return self.b64_decrypt_legacy(stripped)

    def _decrypt_v2(self, b64_body: str) -> str:
        try:
            blob = base64.b64decode(b64_body, validate=True)
        except Exception as exc:
            raise CryptoError("Malformed SSFS64 base64 payload") from exc

        min_len = 1 + _SALT_LEN + _NONCE_LEN + _TAG_LEN
        if len(blob) < min_len or blob[:1] != _VERSION_BYTE:
            raise CryptoError("Unsupported or truncated SSFS64 header")

        header_end = 1 + _SALT_LEN + _NONCE_LEN
        salt = blob[1 : 1 + _SALT_LEN]
        nonce = blob[1 + _SALT_LEN : header_end]
        ciphertext = blob[header_end:-_TAG_LEN]
        tag = blob[-_TAG_LEN:]

        enc_key, mac_key = _derive_keys(self.passphrase, salt)
        expected_tag = hmac.new(mac_key, blob[:-_TAG_LEN], hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected_tag):
            raise CryptoError("SSFS64 authentication check failed (tampered payload or wrong key)")

        plaintext = _keystream_xor(ciphertext, enc_key, nonce)
        try:
            return plaintext.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CryptoError("Decrypted SSFS64 payload is not valid UTF-8") from exc

    def b64_encrypt_legacy(self, content: str) -> str:
        """Legacy MD5+XOR obfuscation retained only for backward-compatibility tests."""
        buf = bytearray(content, "utf-8")
        key_len = len(self._legacy_key)
        for i in range(len(buf)):
            buf[i] ^= self._legacy_key[i % key_len]
        return base64.b64encode(buf).decode("utf-8")

    def b64_decrypt_legacy(self, encrypted_content: str) -> str:
        """Decrypt legacy MD5+XOR SSFS64 payload."""
        try:
            raw = base64.b64decode(encrypted_content)
        except Exception as exc:
            raise CryptoError("Malformed legacy SSFS64 payload") from exc
        buf = bytearray(raw)
        key_len = len(self._legacy_key)
        for i in range(len(buf)):
            buf[i] ^= self._legacy_key[i % key_len]
        try:
            return buf.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CryptoError("Legacy SSFS64 payload failed UTF-8 decoding") from exc
