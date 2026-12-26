"""Tests for the provider-agnostic edgevault Worker."""

import asyncio
import hashlib
import importlib.util
import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

WORKER_PATH = Path(__file__).resolve().parent.parent / "worker" / "index.py"
TOKEN = "test-token"
CSV_HEADER = "key,value,label,update_count,updated_at"


class FakeResponse:
    def __init__(self, body: str, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self.body = body
        self.status = status
        self.headers = headers or {}

    def json(self) -> Any:
        return json.loads(self.body)


class FakeHeaders:
    def __init__(self, values: dict[str, str]) -> None:
        self.values = {key.lower(): value for key, value in values.items()}

    def get(self, name: str, default: str | None = None) -> str | None:
        return self.values.get(name.lower(), default)


class FakeRequest:
    def __init__(
        self,
        url: str,
        method: str = "GET",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.url = url
        self.method = method
        self.headers = FakeHeaders(headers or {})


def _load_worker(monkeypatch: pytest.MonkeyPatch, secrets_dir: Path) -> types.ModuleType:
    fake_workers = types.ModuleType("workers")
    fake_workers.Response = FakeResponse
    fake_workers.WorkerEntrypoint = type("WorkerEntrypoint", (), {})
    monkeypatch.setitem(sys.modules, "workers", fake_workers)
    spec = importlib.util.spec_from_file_location("worker_index", WORKER_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.SECRETS_DIR = secrets_dir
    return module


def _call(
    module: types.ModuleType,
    request: FakeRequest,
    token: str | None = TOKEN,
    **extra: Any,
) -> FakeResponse:
    entry = module.Default()
    values = {
        "VAULT_BEARER_TOKEN": token,
        "ALLOWED_ORIGINS": "*",
        "VAULT_ALLOWED_CONTEXTS": "*",
    }
    values.update(extra)
    entry.env = types.SimpleNamespace(**values)
    return asyncio.run(entry.fetch(request))


@pytest.fixture
def worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "taxflow.secrets.csv").write_text(
        f"{CSV_HEADER}\nKEY_OPENCODE_GO,secret-value,OpenCode,1,2026-01-01\n",
        encoding="utf-8",
    )
    return _load_worker(monkeypatch, secrets_dir)


def test_health_is_public(worker: types.ModuleType) -> None:
    response = _call(worker, FakeRequest("https://vault/health"), token=None)
    assert response.status == 200
    assert response.json()["status"] == "ok"


def test_secret_requires_authentication(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest("https://vault/v1/secrets/taxflow/KEY_OPENCODE_GO"),
        token=None,
    )
    assert response.status == 401


def test_context_and_key_lookup(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest(
            "https://vault/v1/secrets/taxflow/KEY_OPENCODE_GO",
            headers={"Authorization": f"Bearer {TOKEN}"},
        ),
    )
    assert response.status == 200
    assert response.json()["context"] == "taxflow"
    assert response.json()["value"] == "secret-value"


def test_context_listing_exposes_keys_not_values(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest(
            "https://vault/v1/secrets/taxflow",
            headers={"Authorization": f"Bearer {TOKEN}"},
        ),
    )
    assert response.status == 200
    assert response.json()["keys"] == ["KEY_OPENCODE_GO"]
    assert "secret-value" not in response.body


def test_context_allowlist_is_enforced(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest(
            "https://vault/v1/secrets/other/KEY_OPENCODE_GO",
            headers={"Authorization": f"Bearer {TOKEN}"},
        ),
        VAULT_ALLOWED_CONTEXTS="taxflow",
    )
    assert response.status == 403


def test_worker_bindings_are_not_served_as_secrets(worker: types.ModuleType) -> None:
    """Secrets are context + key only; a Worker binding never answers a lookup."""
    for key in ("ONLY_A_BINDING", "VAULT_BEARER_TOKEN"):
        response = _call(
            worker,
            FakeRequest(
                f"https://vault/v1/secrets/taxflow/{key}",
                headers={"Authorization": f"Bearer {TOKEN}"},
            ),
            ONLY_A_BINDING="binding-secret",
        )
        assert response.status == 404


APP_TOKEN = "app-token"


def _registry(**overrides: Any) -> str:
    entry = {
        "hash": hashlib.sha256(APP_TOKEN.encode()).hexdigest(),
        "contexts": ["taxflow"],
        **overrides,
    }
    return json.dumps({"taxflow-app": entry})


def _app_call(worker: types.ModuleType, path: str, token: str = APP_TOKEN, **env: Any) -> int:
    request = FakeRequest(
        f"https://vault/v1/secrets/{path}", headers={"Authorization": f"Bearer {token}"}
    )
    return _call(worker, request, **{"VAULT_APP_TOKENS": _registry(), **env}).status


def test_app_token_reads_only_its_contexts(worker: types.ModuleType) -> None:
    (worker.SECRETS_DIR / "finance.secrets.csv").write_text(
        f"{CSV_HEADER}\nBANK,private,,1,2026-01-01\n", encoding="utf-8"
    )
    assert _app_call(worker, "taxflow/KEY_OPENCODE_GO") == 200
    assert _app_call(worker, "taxflow") == 200
    assert _app_call(worker, "finance/BANK") == 403
    assert _app_call(worker, "finance") == 403
    assert _app_call(worker, "finance/BANK", token=TOKEN) == 200


def test_app_token_works_without_an_owner_token(worker: types.ModuleType) -> None:
    assert _app_call(worker, "taxflow", VAULT_BEARER_TOKEN=None) == 200


def test_unknown_token_and_hash_are_rejected(worker: types.ModuleType) -> None:
    assert _app_call(worker, "taxflow", token="nope") == 401
    assert _app_call(worker, "taxflow", token="n\u00f6pe") == 401
    stored_hash = hashlib.sha256(APP_TOKEN.encode()).hexdigest()
    assert _app_call(worker, "taxflow", token=stored_hash) == 401


def test_deployment_allowlist_limits_app_tokens(worker: types.ModuleType) -> None:
    assert _app_call(worker, "taxflow", VAULT_ALLOWED_CONTEXTS="other") == 403


@pytest.mark.parametrize(
    "registry",
    [
        "not json",
        "[]",
        '{"taxflow-app": "x"}',
        _registry(hash=None),
        _registry(contexts="taxflow"),
        _registry(contexts=[1]),
    ],
)
def test_malformed_registry_grants_nothing(worker: types.ModuleType, registry: str) -> None:
    assert _app_call(worker, "taxflow", VAULT_APP_TOKENS=registry) == 401
    assert _app_call(worker, "taxflow", token=TOKEN, VAULT_APP_TOKENS=registry) == 200


def test_star_is_not_a_wildcard_for_app_tokens(worker: types.ModuleType) -> None:
    assert _app_call(worker, "taxflow", VAULT_APP_TOKENS=_registry(contexts=["*"])) == 403
