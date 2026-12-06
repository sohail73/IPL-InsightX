"""
api/security.py
===============
* Passwords are hashed with scrypt (plain text is never stored)
* API keys look like "ipx_live_..." and are random. Only a SHA-256 HASH is stored in the DB,
  so the real keys stay safe even if the database leaks. A key is shown to the user only ONCE.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

KEY_PREFIX = "ipx_live_"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return salt.hex() + "$" + dk.hex()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split("$")
        dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2 ** 14, r=8, p=1)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def new_api_key() -> tuple[str, str, str]:
    """(plain_key, key_hash, display_prefix)"""
    plain = KEY_PREFIX + secrets.token_urlsafe(24)
    return plain, sha256(plain), plain[:12] + "..." + plain[-4:]


def new_session_token() -> tuple[str, str]:
    plain = secrets.token_urlsafe(32)
    return plain, sha256(plain)
