"""Local paths, API key and business profile. Everything lives under ~/.nextdollar."""
from __future__ import annotations

import json
import os
import secrets
import stat
from pathlib import Path

from .errors import NextDollarError

DEFAULT_API = "https://sprouts.fyi"


def home() -> Path:
    p = Path(os.getenv("NEXT_DOLLAR_HOME", Path.home() / ".nextdollar"))
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    return p


def api_base() -> str:
    base = os.getenv("NEXT_DOLLAR_API", DEFAULT_API).rstrip("/")
    if not (base.startswith("https://") or base.startswith("http://127.0.0.1") or base.startswith("http://localhost")):
        raise NextDollarError("bad_api", "NEXT_DOLLAR_API must be an https address.")
    return base


def _read_private(path: Path) -> str:
    if not path.is_file():
        return ""
    if os.name != "nt" and path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        path.chmod(0o600)
    return path.read_text(encoding="utf-8").strip()


def api_key() -> str:
    # Set by Claude Code from the plugin's "Sprouts API key" setting (userConfig, stored in its credential store),
    # otherwise the key the user pasted into next_dollar_save_key. No other environment variable or file is read.
    key = os.getenv("NEXT_DOLLAR_API_KEY", "").strip()
    if not key:
        key = _read_private(home() / "api_key")
    if not key:
        raise NextDollarError(
            "no_key",
            "No Sprouts API key found. Get a free key at https://sprouts.fyi/auth/github, then paste it into the "
            "plugin's Sprouts API key setting or save it with the next_dollar_save_key tool.",
        )
    if not key.startswith("sk_live_") or len(key) > 200 or not key.replace("_", "").isalnum():
        raise NextDollarError("bad_key", "The saved API key doesn't look like a Sprouts key (sk_live_...).")
    return key


def save_key(key: str) -> Path:
    key = key.strip()
    if not key.startswith("sk_live_") or len(key) > 200 or not key.replace("_", "").isalnum():
        raise NextDollarError("bad_key", "That doesn't look like a Sprouts key (sk_live_...).")
    p = home() / "api_key"
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key + "\n")
    return p


def salt() -> bytes:
    """Per-install secret used to make entity ids one-way and unlinkable across users."""
    p = home() / "salt"
    if not p.is_file():
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    return bytes.fromhex(_read_private(p))


PROFILE_FIELDS = {"business_type", "currency", "gross_margin", "value_per_conversion", "repeat_orders",
                  "goal", "monthly_budget", "budget_change", "brand_terms"}


def load_profile() -> dict:
    p = home() / "profile.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except (OSError, ValueError):
        data = {}
    return {k: v for k, v in data.items() if k in PROFILE_FIELDS}


def save_profile(profile: dict) -> None:
    p = home() / "profile.json"
    clean = {k: v for k, v in profile.items() if k in PROFILE_FIELDS and v is not None}
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
