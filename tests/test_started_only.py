import csv
import io
import json
from datetime import date

import pytest

from contratos_prazos.records import ContractRecord, search_contracts
from contratos_prazos.storage import save_contracts
from test_cli import run_cli


def test_cli_can_exclude_contracts_not_started_at_reference_date(tmp_path):
    path = tmp_path / "catalogo-ficticio.json"

    def record(identifier, start, end, amount, renewals=0):
        return ContractRecord(identifier, "Grupo fictício " + identifier, "Contraparte inventada",
                              date.fromisoformat(start), date.fromisoformat(end),
                              amount, renewal_count=renewals)

    save_contracts([
        record("vencido", "2040-01-01", "2040-01-04", 10),
        record("inicia-hoje", "2040-01-10", "2040-01-31", 20, 1),
        record("futuro", "2040-01-11", "2040-01-15", 40, 5),
        record("ativo", "2040-01-01", "2040-04-01", 30),
    ], path)
    original = path.read_bytes()
    date_args = ("--as-of", "2040-01-10")
    filters = (*date_args, "--only-started")

    default_report = run_cli(path, "export", *date_args)
    assert default_report.returncode == 0, default_report.stderr
    legacy = json.loads(default_report.stdout)
    assert "started_only" not in legacy
    assert [item["id"] for item in legacy["contracts"]] == ["vencido", "futuro", "inicia-hoje", "ativo"]

    due = run_cli(path, "list", *filters, "--sta", "due", "--query", "grupo")
    assert due.returncode == 0, due.stderr
    assert [line.split(" | ")[0] for line in due.stdout.splitlines()] == ["inicia-hoje"]

    filtered = run_cli(path, "export", *filters)
    assert filtered.returncode == 0, filtered.stderr
    report = json.loads(filtered.stdout)
    assert report["started_only"] is True
    assert [item["id"] for item in report["contracts"]] == ["vencido", "inicia-hoje", "ativo"]
    assert [item["status"] for item in report["contracts"]] == ["expired", "due", "active"]

    spreadsheet = run_cli(path, "export", *filters, "--format", "csv", "--status", "due", "--query", "grupo")
    assert spreadsheet.returncode == 0, spreadsheet.stderr
    csv_rows = list(csv.DictReader(io.StringIO(spreadsheet.stdout), delimiter=";"))
    assert [item["id"] for item in csv_rows] == ["inicia-hoje"]
    assert "started_only" not in csv_rows[0]

    summary = run_cli(path, "summary", *filters)
    assert summary.returncode == 0, summary.stderr
    assert summary.stdout.splitlines() == [
        "Contratos: 3", "Ativos: 1", "A vencer: 1", "Vencidos: 1",
        "Renovações registradas: 1", "Próximo vencimento: 2040-01-31",
        "Total em centavos: 60",
    ]
    aggregate = run_cli(path, "summary", *filters, "--json", "--query", "grupo")
    assert aggregate.returncode == 0, aggregate.stderr
    assert json.loads(aggregate.stdout) == {
        "total": 3, "active": 1, "due": 1, "expired": 1, "renewals": 1,
        "next_expiration": "2040-01-31", "amount_cents": 60,
    }
    empty = run_cli(path, "summary", *filters, "--json", "--query", "sem correspondência")
    assert empty.returncode == 0, empty.stderr
    assert json.loads(empty.stdout) == {
        "total": 0, "active": 0, "due": 0, "expired": 0, "renewals": 0,
        "next_expiration": None, "amount_cents": 0,
    }
    incompatible = run_cli(path, "summary", "--json", "--by-month-json")
    assert incompatible.returncode == 2
    assert not incompatible.stdout
    assert "--by-month-json" in incompatible.stderr
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_started_filter_requires_boolean_even_when_catalog_is_empty():
    with pytest.raises(ValueError, match="filtro de início"):
        search_contracts([], date(2040, 1, 10), started_only="yes")
