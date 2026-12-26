"""Small, provider-agnostic online secret vault for Cloudflare Workers.

The vault has one responsibility: authenticate a caller and return a value
identified by ``context`` and ``key``. Applications such as taxflow own all
provider and routing configuration.

Two kinds of bearer token are accepted. ``VAULT_BEARER_TOKEN`` is the owner's
token and reads every context. ``VAULT_APP_TOKENS`` is a JSON object of app
tokens, each stored as a SHA-256 hash and limited to the contexts it names::

    {"taxflow": {"hash": "<sha256 hex>", "contexts": ["taxflow"]}}
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
from pathlib import Path
from urllib.parse import urlparse

from workers import Response, WorkerEntrypoint

SECRETS_DIR = Path(__file__).parent / "secrets"
DEFAULT_CONTEXT = "default"
DEFAULT_CSV = "secrets.csv"
CONTEXT_SUFFIX = ".secrets.csv"
VERSION = "2.1.0"


def _context_path(context: str) -> Path:
    filename = DEFAULT_CSV if context == DEFAULT_CONTEXT else f"{context}{CONTEXT_SUFFIX}"
    return SECRETS_DIR / filename


def _load_context(context: str) -> dict[str, dict[str, str]]:
    path = _context_path(context)
    if not path.is_file():
        return {}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return {
                key: {
                    "context": context,
                    "key": key,
                    "value": row.get("value", ""),
                    "label": row.get("label", ""),
                    "update_count": row.get("update_count", "0"),
                    "updated_at": row.get("updated_at", ""),
                }
                for row in csv.DictReader(handle)
                if (key := (row.get("key") or "").strip())
            }
    except (OSError, csv.Error, UnicodeDecodeError):
        return {}


def _secret(context: str, key: str) -> dict[str, str] | None:
    """Look up one secret by context + key.

    Worker-level bindings (e.g. ``VAULT_BEARER_TOKEN``) are configuration, never
    served as secrets: every value comes from its context's CSV.
    """
    record = _load_context(context).get(key)
    if record and record["value"]:
        return record
    return None


def _json(body: object, status: int = 200, headers: dict[str, str] | None = None) -> Response:
    merged = {"Content-Type": "application/json", **(headers or {})}
    return Response(json.dumps(body), status=status, headers=merged)


def _cors(env: object, origin: str | None) -> dict[str, str]:
    configured = str(getattr(env, "ALLOWED_ORIGINS", "*") or "*")
    if configured == "*":
        allowed = "*"
    elif origin and origin in {part.strip() for part in configured.split(",")}:
        allowed = origin
    else:
        allowed = ""
    return {"Access-Control-Allow-Origin": allowed, "Vary": "Origin"}


def _app_tokens(env: object) -> list[tuple[str, frozenset[str]]]:
    """Read the app token registry as (hash, contexts) pairs.

    Malformed entries grant nothing: a broken registry locks apps out rather
    than letting them in.
    """
    raw = getattr(env, "VAULT_APP_TOKENS", None)
    if not raw:
        return []
    try:
        registry = json.loads(str(raw))
    except ValueError:
        print("VAULT_APP_TOKENS is not valid JSON; app tokens are disabled")
        return []
    if not isinstance(registry, dict):
        print("VAULT_APP_TOKENS is not a JSON object; app tokens are disabled")
        return []
    entries = []
    for app, entry in registry.items():
        digest = entry.get("hash") if isinstance(entry, dict) else None
        contexts = entry.get("contexts") if isinstance(entry, dict) else None
        if (
            not isinstance(digest, str)
            or not isinstance(contexts, list)
            or not all(isinstance(name, str) for name in contexts)
        ):
            print(f"VAULT_APP_TOKENS entry {app!r} is malformed and was ignored")
            continue
        entries.append((digest.lower(), frozenset(contexts)))
    return entries


def _same(left: str, right: str) -> bool:
    """Compare two strings in constant time, whatever characters they hold."""
    return hmac.compare_digest(left.encode(), right.encode())


class Default(WorkerEntrypoint):
    """Cloudflare Worker entry point for the edgevault vault."""

    async def fetch(self, request):
        """Authenticate and serve one health or secret lookup request."""
        parsed = urlparse(str(request.url))
        method = str(request.method).upper()
        cors = _cors(self.env, request.headers.get("Origin"))

        if method == "OPTIONS":
            return Response(
                None,
                status=204,
                headers={
                    **cors,
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
                    "Access-Control-Allow-Headers": "Authorization, Content-Type",
                },
            )
        if method == "GET" and parsed.path == "/health":
            return _json({"status": "ok", "version": VERSION}, headers=cors)
        if method != "GET":
            return _json({"detail": "Not Found"}, status=404, headers=cors)

        segments = [part for part in parsed.path.split("/") if part]
        if segments[:1] != ["secrets"] and segments[:2] != ["v1", "secrets"]:
            return _json({"detail": "Not Found"}, status=404, headers=cors)
        authorized, granted = self._authorize(request)
        if not authorized:
            return _json({"detail": "Unauthorized"}, status=401, headers=cors)

        offset = 1 if segments[0] == "secrets" else 2
        if len(segments) <= offset:
            return _json({"detail": "Context is required"}, status=400, headers=cors)
        context = segments[offset]
        allowed = str(getattr(self.env, "VAULT_ALLOWED_CONTEXTS", "*") or "*")
        served = allowed == "*" or context in {part.strip() for part in allowed.split(",")}
        if not served or (granted is not None and context not in granted):
            return _json({"detail": "Context is not authorized"}, status=403, headers=cors)

        if len(segments) == offset + 1:
            records = _load_context(context)
            return _json(
                {"context": context, "keys": sorted(records), "count": len(records)},
                headers=cors,
            )
        if len(segments) != offset + 2:
            return _json({"detail": "Not Found"}, status=404, headers=cors)
        record = _secret(context, segments[offset + 1])
        if record is None:
            return _json({"detail": "Secret not found"}, status=404, headers=cors)
        return _json(record, headers=cors)

    def _authorize(self, request) -> tuple[bool, frozenset[str] | None]:
        """Identify the caller from its bearer token.

        Returns:
            Whether the token is known, and the contexts it may read. ``None``
            means every context, which only the owner's token gets.
        """
        scheme, _, supplied = str(request.headers.get("Authorization") or "").partition(" ")
        if scheme != "Bearer" or not supplied:
            return False, frozenset()
        owner = getattr(self.env, "VAULT_BEARER_TOKEN", None)
        if owner and _same(supplied, str(owner)):
            return True, None
        digest = hashlib.sha256(supplied.encode()).hexdigest()
        for known, contexts in _app_tokens(self.env):
            if _same(digest, known):
                return True, contexts
        return False, frozenset()
