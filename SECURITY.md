# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 2026.12 (2.0.0) | Yes |
| < 2.0.0 (1.x) | No longer supported |

## Reporting a Vulnerability

Report security issues privately through GitHub Security Advisories:
`https://github.com/berkaygediz/SolidSheets/security/advisories/new`

- We acknowledge reports within 48 hours.
- Confirmed vulnerabilities receive a fix and release notes on GitHub Releases.

## SSFS64 Format and Encryption

SolidSheets supports `.ssfs` (plain UTF-8) and `.ssfs64` (encrypted envelope).

- **Authenticated format (`SSFS2:`)**: Current `CryptoEngine.b64_encrypt()` writes version `2` envelopes with a random 16-byte salt, `hashlib.scrypt` (`N=16384, r=8, p=1`) key derivation, a random 16-byte nonce with SHA-256 CTR stream encryption, and an `HMAC-SHA256` authentication tag checked in constant time. Any byte modification, truncation, or wrong passphrase raises `CryptoError` instead of silently returning corrupted data.
- **Legacy compatibility**: Legacy `.ssfs64` files without the `SSFS2:` prefix used MD5-derived repeating XOR obfuscation. `CryptoEngine.b64_decrypt()` still reads them for backward compatibility, but legacy payloads are **unauthenticated obfuscation**, not cryptographic protection.
- **Default passphrase caveat**: Saving `.ssfs64` files through the standard Save dialog without a user-supplied custom passphrase uses the built-in default application key (`"SolidSheets"`). This protects against casual plaintext inspection and accidental corruption, **not** against an attacker with read access to SolidSheets' open-source code. For confidentiality against knowledgeable adversaries, use a custom passphrase via `CryptoEngine(passphrase)` or OS-level disk/file encryption.
