"""Expiration ranges apply consistently without modifying the registry."""
import csv
from datetime import date
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from contratos_prazos.records import search_contracts


def _cli(path, *args):
    src = Path(__file__).resolve().parents[1] / "src"
    return subprocess.run(
        [sys.executable, "-m", "contratos_prazos.cli", "--data", str(path), *args],
        env={**os.environ, "PYTHONPATH": str(src), "PYTHONIOENCODING": "utf-8"},
        capture_output=True, encoding="utf-8", timeout=10,
    )


def test_window_inclusive_for_list_export_summary(tmp_path):
    path = tmp_path / "contracts.json"
    for contract_id, expiration, cents in (
        ("outside", "2027-02-01", "500"), ("end", "2027-01-31", "200"),
        ("start", "2027-01-01", "100"),
    ):
        result = _cli(path, "add", contract_id, "Support", "Example", "2026-10-01", expiration, cents)
        assert result.returncode == 0, result.stderr
    original = path.read_bytes()
    window = ["--expires-between", "2027-01-01", "2027-01-31", "--as-of", "2027-01-02"]
    listing = _cli(path, "list", *window)
    assert listing.returncode == 0, listing.stderr
    assert [line.split(" | ")[0] for line in listing.stdout.splitlines()] == ["start", "end"]

    json_export = _cli(path, "export", *window)
    assert json_export.returncode == 0, json_export.stderr
    payload = json.loads(json_export.stdout)
    assert payload["expires_between"] == ["2027-01-01", "2027-01-31"]
    assert [(item["id"], item["status"]) for item in payload["contracts"]] == [
        ("start", "expired"), ("end", "due"),
    ]
    csv_export = _cli(path, "export", "--format", "csv", "--status", "due", *window)
    assert csv_export.returncode == 0, csv_export.stderr
    assert [item["id"] for item in csv.DictReader(io.StringIO(csv_export.stdout), delimiter=";")] == ["end"]

    summary = _cli(path, "summary", *window)
    assert summary.returncode == 0, summary.stderr
    assert "Contratos: 2" in summary.stdout and "Total em centavos: 300" in summary.stdout
    assert "expires_between" not in json.loads(_cli(path, "export").stdout)
    assert path.read_bytes() == original


def test_inverted_window_fails_even_with_empty_catalog(tmp_path):
    path = tmp_path / "missing.json"
    result = _cli(path, "export", "--expires-between", "2027-01-31", "2027-01-01")
    assert result.returncode == 2
    assert not result.stdout and "vencimento inicial" in result.stderr
    assert not path.exists()
    with pytest.raises(ValueError, match="vencimento inicial"):
        search_contracts([], date(2027, 1, 1), expires_between=(date(2027, 1, 31), date(2027, 1, 1)))
