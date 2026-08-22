"""
Credential Vault — AES-256 symmetric encryption via Fernet.

Key lifecycle
─────────────
• On first run, a random Fernet key is generated and written to .env as VAULT_KEY.
• Subsequent runs load the key from .env / environment.
• All persona passwords are encrypted at rest inside vault/credentials.json.
• Decrypted passwords are returned only when explicitly requested and are
  never persisted in plaintext.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

# ── Dependencies ────────────────────────────────────────────────────────────────
try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:  # pragma: no cover
    raise SystemExit(
        "The 'cryptography' package is required for the vault.\n"
        "Install it with:  pip install cryptography"
    )

from dotenv import load_dotenv, set_key

# ── Paths ───────────────────────────────────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).parent
_ENV_FILE = _PROJECT_ROOT / ".env"
_VAULT_DIR = _PROJECT_ROOT / "vault"
_CREDS_FILE = _VAULT_DIR / "credentials.json"

_VAULT_DIR.mkdir(exist_ok=True)


# ── Key management ──────────────────────────────────────────────────────────────

def _load_or_create_key() -> bytes:
    """Load vault key from .env, or generate and persist a new one."""
    load_dotenv(_ENV_FILE, override=False)
    raw = os.environ.get("VAULT_KEY", "").strip()
    if raw:
        return raw.encode()

    # First-run: generate a fresh Fernet key
    new_key = Fernet.generate_key()
    # Write to .env (create file if missing)
    _ENV_FILE.touch(exist_ok=True)
    set_key(str(_ENV_FILE), "VAULT_KEY", new_key.decode())
    os.environ["VAULT_KEY"] = new_key.decode()
    return new_key


_FERNET: Fernet | None = None


def _fernet() -> Fernet:
    global _FERNET
    if _FERNET is None:
        _FERNET = Fernet(_load_or_create_key())
    return _FERNET


# ── Storage helpers ─────────────────────────────────────────────────────────────

def _load_store() -> dict[str, Any]:
    if not _CREDS_FILE.exists():
        return {"personas": {}}
    try:
        return json.loads(_CREDS_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"personas": {}}


def _save_store(store: dict[str, Any]) -> None:
    _CREDS_FILE.write_text(json.dumps(store, indent=2), encoding="utf-8")


# ── Public API ──────────────────────────────────────────────────────────────────

def add_persona(
    name: str,
    username: str,
    password: str,
    login_url: str,
    role: str = "generic",
) -> dict[str, Any]:
    """Encrypt and persist a persona credential set.

    Returns the stored record (password redacted).
    """
    encrypted_pw = _fernet().encrypt(password.encode()).decode()
    store = _load_store()
    record = {
        "name": name,
        "role": role,
        "username": username,
        "encrypted_password": encrypted_pw,
        "login_url": login_url,
    }
    store["personas"][name] = record
    _save_store(store)
    return _redacted(record)


def list_personas() -> list[dict[str, Any]]:
    """Return all personas with passwords redacted."""
    store = _load_store()
    return [_redacted(p) for p in store["personas"].values()]


def get_persona(name: str) -> dict[str, Any] | None:
    """Return a persona record (password still redacted)."""
    store = _load_store()
    record = store["personas"].get(name)
    if record is None:
        return None
    return _redacted(record)


def get_decrypted(name: str) -> dict[str, Any] | None:
    """Return a persona record with the decrypted password exposed.

    **Only call this immediately before executing a test run.**
    Clear the result from memory as soon as it is consumed.
    """
    store = _load_store()
    record = store["personas"].get(name)
    if record is None:
        return None
    try:
        plaintext_pw = _fernet().decrypt(record["encrypted_password"].encode()).decode()
    except InvalidToken:
        raise ValueError(
            f"Cannot decrypt password for persona '{name}'. "
            "The vault key may have changed — please re-add the credential."
        )
    return {**record, "password": plaintext_pw}


def delete_persona(name: str) -> bool:
    """Delete a persona. Returns True if it existed, False otherwise."""
    store = _load_store()
    if name not in store["personas"]:
        return False
    del store["personas"][name]
    _save_store(store)
    return True


# ── Helpers ─────────────────────────────────────────────────────────────────────

def _redacted(record: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the record with the encrypted password redacted."""
    redacted = dict(record)
    if "encrypted_password" in redacted:
        redacted["encrypted_password"] = "********"
    return redacted
