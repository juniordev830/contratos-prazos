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


def test_monthly_summary_uses_the_same_filters_without_exposing_details(tmp_path):
    path = tmp_path / "contracts.json"
    for contract_id, start, expiration in (
        ("late", "2026-10-01", "2027-02-01"),
        ("not-started", "2027-01-03", "2027-01-20"),
        ("outside", "2026-10-01", "2026-12-31"),
        ("end", "2026-10-01", "2027-01-31"),
        ("start", "2026-10-01", "2027-01-01"),
    ):
        result = _cli(path, "add", contract_id, "Private Title", "Private Counterparty", start, expiration, "54321")
        assert result.returncode == 0, result.stderr
    original = path.read_bytes()
    filters = ["--as-of", "2027-01-02", "--only-started", "--expires-between", "2027-01-01", "2027-02-01"]
    report = _cli(path, "summary", "--by-month-json", *filters)
    assert report.returncode == 0, report.stderr
    assert json.loads(report.stdout) == [
        {"month": "2027-01", "count": 2},
        {"month": "2027-02", "count": 1},
    ]
    ordinary = _cli(path, "summary", *filters)
    assert ordinary.returncode == 0 and ordinary.stdout.startswith("Contratos: 3\n")
    assert path.read_bytes() == original


def test_monthly_summary_empty_catalog_and_invalid_filters(tmp_path):
    path = tmp_path / "missing.json"
    empty = _cli(path, "summary", "--by-month-json")
    assert empty.returncode == 0 and json.loads(empty.stdout) == []
    for options in (
        ("--days", "3651"),
        ("--as-of", "2027-02-29"),
        ("--expires-between", "2027-02-01", "2027-01-01"),
    ):
        result = _cli(path, "summary", "--by-month-json", *options)
        assert result.returncode == 2 and not result.stdout and result.stderr
    result = _cli(path, "list", "--by-month-json")
    assert result.returncode == 2 and not result.stdout
    assert not path.exists()


@pytest.mark.parametrize("query", ["ATENÇÃO", "ATENC\u0327A\u0303O", "CAFÉ", "cafe\u0301"])
def test_search_matches_equivalent_unicode_without_rewriting_storage(tmp_path, query):
    path = tmp_path / "contracts.json"
    for contract_id, title, counterparty in (
        ("accented", "Atenção", "Cafe\u0301 Ltda."),
        ("unaccented", "Atencao", "Cafe Ltda."),
    ):
        result = _cli(path, "add", contract_id, title, counterparty, "2026-01-01", "2027-01-01", "1")
        assert result.returncode == 0, result.stderr
    original = path.read_bytes()
    options = ["--query", query, "--as-of", "2027-01-01", "--status", "due"]
    listing = _cli(path, "list", *options)
    assert listing.returncode == 0, listing.stderr
    assert [line.split(" | ")[0] for line in listing.stdout.splitlines()] == ["accented"]

    report = _cli(path, "export", *options)
    assert report.returncode == 0, report.stderr
    records = json.loads(report.stdout)["contracts"]
    assert [(item["id"], item["counterparty"]) for item in records] == [("accented", "Cafe\u0301 Ltda.")]
    assert path.read_bytes() == original


def test_summary_query_matches_list_and_keeps_monthly_output_private(tmp_path):
    path = tmp_path / "contracts.json"
    for contract_id, title, counterparty, expiration, cents in [
        ("one", "Manutenção fictícia", "Empresa A", "2027-01-07", "120"),
        ("two", "Suporte fictício", "MANUTENÇÃO B", "2027-02-10", "300"),
        ("other", "Outro serviço", "Empresa C", "2027-01-12", "900"),
    ]:
        result = _cli(path, "add", contract_id, title, counterparty, "2026-12-01", expiration, cents)
        assert result.returncode == 0, result.stderr
    original = path.read_bytes()
    filters = ("--query", "MANUTENC\u0327A\u0303O", "--as-of", "2027-01-01",
               "--expires-between", "2027-01-01", "2027-02-01")
    listing = _cli(path, "list", *filters)
    assert listing.returncode == 0 and listing.stdout.startswith("one |")
    assert len(listing.stdout.splitlines()) == 1
    summary = _cli(path, "summary", *filters)
    assert summary.returncode == 0, summary.stderr
    assert "Contratos: 1" in summary.stdout and "Total em centavos: 120" in summary.stdout
    monthly = _cli(path, "summary", "--by-month-json", *filters)
    assert monthly.returncode == 0, monthly.stderr
    assert json.loads(monthly.stdout) == [{"month": "2027-01", "count": 1}]
    empty = _cli(path, "summary", "--by-month-json", "--query", "inexistente")
    assert empty.returncode == 0 and json.loads(empty.stdout) == []
    invalid = _cli(path, "summary", "--query", "x" * 121)
    assert invalid.returncode == 2 and not invalid.stdout and "busca inválida" in invalid.stderr
    assert path.read_bytes() == original


def test_validate_reports_only_count_and_distinguishes_missing_from_empty(tmp_path):
    path = tmp_path / "contracts.json"
    missing = _cli(path, "validate")
    assert missing.returncode == 2 and not missing.stdout and missing.stderr
    assert not path.exists()

    valid_empty = b'{ "version": 1, "contracts": [] }\n'
    path.write_bytes(valid_empty)
    checked = _cli(path, "validate")
    assert checked.returncode == 0 and checked.stdout == "Catálogo válido (contratos: 0)\n"
    assert path.read_bytes() == valid_empty

    created = _cli(path, "add", "DEMO", "Título fictício", "Contraparte fictícia", "2026-01-01", "2027-01-01", "100")
    assert created.returncode == 0, created.stderr
    before = path.read_bytes()
    checked = _cli(path, "validate")
    assert checked.returncode == 0 and checked.stdout == "Catálogo válido (contratos: 1)\n"
    assert checked.stderr == "" and path.read_bytes() == before

    damaged = b'{"version":1,"contracts":[],"notes":"do not discard"}'
    path.write_bytes(damaged)
    bad = _cli(path, "validate")
    assert bad.returncode == 2 and not bad.stdout and "campos desconhecidos" in bad.stderr
    assert path.read_bytes() == damaged

def test_summary_status_matches_export_and_monthly_report(tmp_path):
    path = tmp_path / "contracts.json"
    for contract_id, expiry in (("expired", "2026-12-31"), ("today", "2027-01-01"),
                                ("boundary", "2027-01-31"), ("active", "2027-02-01")):
        result = _cli(path, "add", contract_id, "Fictitious title", "Fictitious party",
                      "2026-01-01", expiry, "125")
        assert result.returncode == 0, result.stderr
    before = path.read_bytes()
    opts = ("--as-of", "2027-01-01", "--days", "30", "--status", "due")
    totals = _cli(path, "summary", "--json", *opts)
    assert totals.returncode == 0, totals.stderr
    assert json.loads(totals.stdout) == {"total": 2, "expired": 0, "due": 2, "active": 0,
        "amount_cents": 250, "next_expiration": "2027-01-01", "renewals": 0}
    assert json.loads(_cli(path, "summary", "--by-month-json", *opts).stdout) == [
        {"month": "2027-01", "count": 2}]
    counts = json.loads(_cli(path, "summary", "--counts-only", "--as-of", "2027-01-01",
                             "--status", "expired").stdout)
    assert counts == {"total": 1, "expired": 1, "active": 0, "due": 0, "renewals": 0}
    exported = json.loads(_cli(path, "export", *opts).stdout)
    assert len(exported["contracts"]) == 2
    assert path.read_bytes() == before

def test_summary_invalid_status_on_empty_catalog(tmp_path):
    from contratos_prazos.records import registry_summary
    with pytest.raises(ValueError, match="status inválido"):
        registry_summary([], date(2027, 1, 1), status="bad")
    path = tmp_path / "missing.json"
    result = _cli(path, "summary", "--status", "bad")
    assert result.returncode == 2 and not result.stdout and not path.exists()


def test_started_between_combines_filters_across_outputs(tmp_path):
    path = tmp_path / "contracts.json"
    for contract_id, start, expiry in (
        ("before", "2026-12-31", "2027-02-01"),
        ("first", "2027-01-01", "2027-02-01"),
        ("last", "2027-01-31", "2027-02-01"),
        ("after", "2027-02-01", "2027-02-01"),
        ("expiry-outside", "2027-01-01", "2027-03-01"),
    ):
        result = _cli(path, "add", contract_id, "Synthetic", "Example", start, expiry, "100")
        assert result.returncode == 0, result.stderr
    original = path.read_bytes()
    opts = ("--begins-between", "2027-01-01", "2027-01-31",
            "--expires-between", "2027-02-01", "2027-02-01",
            "--as-of", "2027-01-31", "--status", "due", "--only-started")
    result = _cli(path, "list", *opts)
    assert result.returncode == 0, result.stderr
    assert [line.split(" | ")[0] for line in result.stdout.splitlines()] == ["first", "last"]
    exported = json.loads(_cli(path, "export", *opts).stdout)
    assert exported["started_between"] == ["2027-01-01", "2027-01-31"]
    assert [item["id"] for item in exported["contracts"]] == ["first", "last"]
    csv_report = _cli(path, "export", "--format", "csv", *opts)
    assert [row["id"] for row in csv.DictReader(io.StringIO(csv_report.stdout), delimiter=";")] == ["first", "last"]
    assert json.loads(_cli(path, "summary", "--counts-only", *opts).stdout)["total"] == 2
    assert json.loads(_cli(path, "summary", "--by-month-json", *opts).stdout) == [{"month": "2027-02", "count": 2}]
    assert "started_between" not in json.loads(_cli(path, "export").stdout)
    assert path.read_bytes() == original


@pytest.mark.parametrize("action", ["list", "export", "summary"])
def test_started_between_invalid_empty_catalog(tmp_path, action):
    path = tmp_path / "missing.json"
    result = _cli(path, action, "--begins-between", "2027-02-01", "2027-01-01")
    assert result.returncode == 2 and not result.stdout and "início inicial" in result.stderr
    assert not path.exists()
    with pytest.raises(ValueError, match="intervalo de início"):
        search_contracts([], date(2027, 1, 1), started_between=("2027-01-01", date(2027, 2, 1)))

def test_overlap_includes_boundary_and_spanning_contracts(tmp_path):
    path = tmp_path / "contratos.json"
    for identifier, start, expiry in (
        ("before", "2026-01-01", "2026-12-31"),
        ("left", "2026-01-01", "2027-01-01"),
        ("span", "2026-01-01", "2027-02-01"),
        ("inside", "2027-01-10", "2027-01-20"),
        ("right", "2027-01-31", "2027-02-01"),
        ("after", "2027-02-01", "2027-02-01"),
    ):
        assert _cli(path, "add", identifier, "Synthetic", "Example", start, expiry, "100").returncode == 0
    original = path.read_bytes()
    opts = ("--overlaps", "2027-01-01", "2027-01-31", "--as-of", "2027-01-01")
    expected = ["left", "inside", "right", "span"]
    listing = _cli(path, "list", *opts)
    assert listing.returncode == 0, listing.stderr
    assert [line.split(" | ")[0] for line in listing.stdout.splitlines()] == expected
    report = json.loads(_cli(path, "export", *opts).stdout)
    assert report["overlaps"] == ["2027-01-01", "2027-01-31"]
    assert [item["id"] for item in report["contracts"]] == expected
    csv_report = _cli(path, "export", "--format", "csv", *opts)
    assert [row["id"] for row in csv.DictReader(io.StringIO(csv_report.stdout), delimiter=";")] == expected
    assert json.loads(_cli(path, "summary", "--counts-only", *opts).stdout)["total"] == 4
    assert json.loads(_cli(path, "summary", "--by-month-json", *opts).stdout) == [
        {"month": "2027-01", "count": 2}, {"month": "2027-02", "count": 2}]
    assert json.loads(_cli(path, "summary", "--json", *opts, "--only-started").stdout)["total"] == 2
    assert json.loads(_cli(path, "summary", "--counts-only", *opts, "--status", "active").stdout)["total"] == 2
    assert "overlaps" not in json.loads(_cli(path, "export").stdout)
    assert path.read_bytes() == original


@pytest.mark.parametrize("action", ["list", "export", "summary"])
def test_overlap_rejects_invalid_range_even_when_empty(tmp_path, action):
    path = tmp_path / "missing.json"
    result = _cli(path, action, "--overlaps", "2027-02-01", "2027-01-01")
    assert result.returncode == 2 and not result.stdout and "sobreposição" in result.stderr
    assert not path.exists()
    with pytest.raises(ValueError, match="sobreposição"):
        search_contracts([], date(2027, 1, 1), overlaps=("2027-01-01", date(2027, 2, 1)))
