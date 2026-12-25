"""Tests for the app token registry and its CLI."""

import hashlib
import json
from pathlib import Path

import pytest

from edgevault import cli


def _run(path: Path, *argv: str) -> int:
    return cli.main(["token", *argv, "--file", str(path)])


def test_add_prints_only_the_token_and_stores_only_its_hash(tmp_path: Path, capsys) -> None:
    path = tmp_path / "tokens.json"
    assert _run(path, "add", "taxflow", "--contexts", "taxflow, default") == 0
    captured = capsys.readouterr()
    token = captured.out.strip()
    assert len(token) >= 43
    assert token not in captured.err
    assert token not in path.read_text()
    assert json.loads(path.read_text()) == {
        "taxflow": {
            "hash": hashlib.sha256(token.encode()).hexdigest(),
            "contexts": ["default", "taxflow"],
        }
    }


def test_existing_app_needs_rotate(tmp_path: Path, capsys) -> None:
    path = tmp_path / "tokens.json"
    _run(path, "add", "taxflow", "--contexts", "taxflow")
    before = path.read_text()
    assert _run(path, "add", "taxflow", "--contexts", "taxflow") == 1
    assert "--rotate" in capsys.readouterr().err
    assert path.read_text() == before
    assert _run(path, "add", "taxflow", "--contexts", "taxflow", "--rotate") == 0
    assert path.read_text() != before


def test_list_and_remove(tmp_path: Path, capsys) -> None:
    path = tmp_path / "tokens.json"
    _run(path, "add", "taxflow", "--contexts", "taxflow")
    _run(path, "add", "n8n", "--contexts", "n8n")
    capsys.readouterr()
    assert _run(path, "list") == 0
    assert capsys.readouterr().out == "n8n: n8n\ntaxflow: taxflow\n"
    assert _run(path, "remove", "n8n") == 0
    assert list(json.loads(path.read_text())) == ["taxflow"]
    assert _run(path, "remove", "n8n") == 1


@pytest.mark.parametrize(("app", "contexts"), [("taxflow", "*"), ("taxflow", ","), ("Tax", "a")])
def test_invalid_names_are_rejected(tmp_path: Path, app: str, contexts: str) -> None:
    path = tmp_path / "tokens.json"
    assert _run(path, "add", app, "--contexts", contexts) == 1
    assert not path.exists()


@pytest.mark.parametrize("text", ["[]", "not json", '{"a": {}}', '{"a": 1}'])
def test_broken_registry_is_not_overwritten(tmp_path: Path, text: str) -> None:
    path = tmp_path / "tokens.json"
    path.write_text(text)
    assert _run(path, "add", "taxflow", "--contexts", "taxflow") == 1
    assert path.read_text() == text
