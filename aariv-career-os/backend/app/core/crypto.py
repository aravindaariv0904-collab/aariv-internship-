"""Authenticated encryption helper with MultiFernet key-rotation support.

Security invariants:
- Fails closed (`CryptoConfigurationError`) when ENCRYPTION_MASTER_KEY is missing or invalid.
- Supports seamless zero-downtime key rotation via `ENCRYPTION_PREVIOUS_KEYS` (comma-separated).
- Never logs keys or decrypted plaintexts.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings


class CryptoConfigurationError(RuntimeError):
    """Raised when ENCRYPTION_MASTER_KEY or ENCRYPTION_PREVIOUS_KEYS is missing or malformed."""


def _get_multi_fernet() -> MultiFernet:
    settings = get_settings()
    primary = settings.encryption_master_key.strip()
    if not primary:
        raise CryptoConfigurationError(
            "ENCRYPTION_MASTER_KEY must be configured via environment variable before encrypting secrets."
        )
    keys = [primary, *settings.encryption_previous_keys_list]
    fernets: list[Fernet] = []
    for idx, raw_key in enumerate(keys):
        try:
            fernets.append(Fernet(raw_key.encode("utf-8")))
        except Exception as exc:
            label = "ENCRYPTION_MASTER_KEY" if idx == 0 else f"ENCRYPTION_PREVIOUS_KEYS[{idx - 1}]"
            raise CryptoConfigurationError(f"Invalid Fernet key format for {label}.") from exc
    return MultiFernet(fernets)


def verify_encryption_config() -> bool:
    """Validate active encryption key(s) with an in-memory roundtrip check."""
    mf = _get_multi_fernet()
    probe = b"aariv-crypto-health-probe"
    return mf.decrypt(mf.encrypt(probe)) == probe


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a secret string using authenticated encryption (Fernet AES-CBC + HMAC-SHA256)."""
    return _get_multi_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt an authenticated ciphertext back to plaintext (supports rotated previous keys)."""
    try:
        return _get_multi_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Encrypted secret failed integrity check or key mismatch.") from exc


def rotate_secret(ciphertext: str) -> str:
    """Re-encrypt an existing ciphertext under the current primary ENCRYPTION_MASTER_KEY."""
    try:
        return _get_multi_fernet().rotate(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Cannot rotate secret: integrity check failed or key unavailable.") from exc


def encrypt_bytes(raw_bytes: bytes) -> bytes:
    """Encrypt binary document payloads at rest with authenticated encryption."""
    return _get_multi_fernet().encrypt(raw_bytes)


def decrypt_bytes(ciphertext_bytes: bytes) -> bytes:
    """Decrypt authenticated binary document payloads (supports rotated previous keys)."""
    try:
        return _get_multi_fernet().decrypt(ciphertext_bytes)
    except InvalidToken as exc:
        raise ValueError("Encrypted document failed integrity verification.") from exc


def rotate_bytes(ciphertext_bytes: bytes) -> bytes:
    """Re-encrypt binary document bytes under the current primary ENCRYPTION_MASTER_KEY."""
    try:
        return _get_multi_fernet().rotate(ciphertext_bytes)
    except InvalidToken as exc:
        raise ValueError("Cannot rotate document bytes: integrity check failed.") from exc
