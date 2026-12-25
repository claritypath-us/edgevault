"""App token registry: one bearer token per app, limited to named contexts.

The registry is a JSON file that maps an app name to the SHA-256 hash of its
token and the contexts it may read. Only hashes are stored, so the token itself
exists once, where the app keeps it. The Worker reads the same JSON from its
``VAULT_APP_TOKENS`` secret.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from pathlib import Path

NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class AppToken(TypedDict):
    """One registry entry.

    Attributes:
        hash: SHA-256 of the token, as lowercase hex.
        contexts: Contexts the token may read.
    """

    hash: str
    contexts: list[str]


def load_registry(path: Path) -> dict[str, AppToken]:
    """Read the registry file.

    Args:
        path: Registry file; a missing file is an empty registry.

    Returns:
        Entries by app name.

    Raises:
        ValueError: If the file is not a JSON object of token entries.
    """
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")  # noqa: TRY004
    registry: dict[str, AppToken] = {}
    for app, entry in data.items():
        try:
            registry[app] = AppToken(hash=str(entry["hash"]), contexts=list(entry["contexts"]))
        except (KeyError, TypeError) as exc:
            raise ValueError(f"{path}: entry {app!r} needs 'hash' and 'contexts'") from exc
    return registry


def save_registry(path: Path, registry: dict[str, AppToken]) -> None:
    """Write the registry file.

    Args:
        path: Registry file to write.
        registry: Entries by app name.
    """
    path.write_text(json.dumps(registry, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def add_token(path: Path, app: str, contexts: list[str], *, rotate: bool = False) -> str:
    """Create an app's token and record its hash.

    Args:
        path: Registry file to update.
        app: App name.
        contexts: Contexts the token may read.
        rotate: Replace the app's existing token.

    Returns:
        The new token. It is not stored anywhere, so the caller must keep it.

    Raises:
        ValueError: If a name is invalid, no context is given, or the app
            already has a token and ``rotate`` is false.
    """
    if not contexts:
        raise ValueError("At least one context is required")
    for name in (app, *contexts):
        if not NAME.match(name):
            raise ValueError(f"Invalid name {name!r}: use lowercase letters, digits, - and _")
    registry = load_registry(path)
    if app in registry and not rotate:
        raise ValueError(f"{app!r} already has a token; use --rotate to replace it")
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    registry[app] = AppToken(hash=digest, contexts=sorted(set(contexts)))
    save_registry(path, registry)
    return token


def remove_token(path: Path, app: str) -> None:
    """Remove an app's token from the registry.

    Args:
        path: Registry file to update.
        app: App name.

    Raises:
        ValueError: If the app has no token.
    """
    registry = load_registry(path)
    if app not in registry:
        raise ValueError(f"{app!r} has no token in {path}")
    del registry[app]
    save_registry(path, registry)
