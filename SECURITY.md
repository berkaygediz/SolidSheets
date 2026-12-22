# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 2026.12 (2.0.0) | Yes |
| < 2.0.0 (1.x) | No longer supported |

## Reporting a Vulnerability

Please report security issues privately through GitHub Security Advisories at `https://github.com/berkaygediz/SolidSheets/security/advisories/new`.

- Reports are acknowledged within 48 hours.
- Confirmed vulnerabilities receive a fix and release notes on GitHub Releases.

## SSFS64 File Format & Encryption Scope

SolidSheets supports `.ssfs` (plain UTF-8) and `.ssfs64` (encrypted envelope).

- **Authenticated format (`SSFS2:`)**: Current `CryptoEngine.b64_encrypt()` writes version `2` envelopes using a random 16-byte salt, `hashlib.scrypt` (`N=16384, r=8, p=1`) key derivation, a random 16-byte nonce with SHA-256 CTR stream encryption, and an `HMAC-SHA256` authentication tag verified in constant time. Any byte modification, truncation, or wrong passphrase raises `CryptoError` instead of silently returning corrupted data.
- **Legacy compatibility**: Legacy `.ssfs64` files without the `SSFS2:` prefix used MD5-derived repeating XOR obfuscation. `CryptoEngine.b64_decrypt()` can still read those legacy files for backward compatibility, but legacy payloads are **unauthenticated obfuscation**, not cryptographic protection.
- **Default passphrase caveat**: When `.ssfs64` files are saved via the standard Save dialog without a user-supplied custom passphrase, the built-in default application key (`"SolidSheets"`) is used. That protects against casual plaintext inspection and accidental corruption, **not** against an attacker who has read access to SolidSheets' open-source code. Use a custom passphrase via `CryptoEngine(passphrase)` or OS-level disk/file encryption when confidentiality against knowledgeable adversaries is required.
