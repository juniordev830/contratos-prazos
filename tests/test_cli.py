import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def run_cli(data_path, *args, encoding=None):
    return subprocess.run(
        [
            sys.executable, "-m", "contratos_prazos.cli",
            "--data", str(data_path), *args,
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        encoding=encoding,
        timeout=10,
    )


def test_cli_add_list_renew_summary_and_remove(tmp_path):
    path = tmp_path / "contracts.json"
    add = run_cli(
        path, "add", "demo1", "Contrato fictício", "Empresa X",
        "2026-01-01", "2027-01-01", "125000", "--renewal-days", "30",
    )
    assert add.returncode == 0, add.stderr
    assert "cadastrado" in add.stdout
    listing = run_cli(path, "list")
    assert listing.returncode == 0
    assert "Contrato fictício" in listing.stdout
    summary = run_cli(path, "summary")
    assert summary.returncode == 0
    assert "Contratos: 1" in summary.stdout
    renewal = run_cli(path, "renew", "demo1")
    assert renewal.returncode == 0
    assert "2027-01-31" in renewal.stdout
    assert run_cli(path, "remove", "demo1").returncode == 0
    assert "Nenhum contrato" in run_cli(path, "list").stdout


def test_cli_rejects_bad_dates_and_duplicate_ids(tmp_path):
    path = tmp_path / "contracts.json"
    invalid = run_cli(
        path, "add", "id1", "Exemplo", "Empresa X",
        "2026-02-30", "2027-01-01", "1000",
    )
    assert invalid.returncode != 0
    assert not path.exists()

    args = (
        "add", "id1", "Exemplo", "Empresa X",
        "2026-01-01", "2027-01-01", "1000",
    )
    assert run_cli(path, *args).returncode == 0
    duplicate = run_cli(path, *args)
    assert duplicate.returncode != 0
    assert "duplicado" in duplicate.stderr
    assert run_cli(path, "renew", "missing").returncode != 0


def test_cli_help_on_no_subcommand(tmp_path):
    help_result = run_cli(tmp_path / "db.json")
    assert help_result.returncode == 0
    assert "usage:" in help_result.stdout


def test_cli_rejects_invalid_utf8_without_traceback_or_file_changes(tmp_path):
    path = tmp_path / "contracts.json"
    original = b'{"version":1,"contracts":["\xff"]}'
    path.write_bytes(original)
    result = run_cli(path, "list")
    assert result.returncode == 2
    assert "JSON" in result.stderr
    assert "Traceback" not in result.stderr
    assert path.read_bytes() == original


def test_cli_explicit_reference_date_reproduces_expiration_status(tmp_path):
    path = tmp_path / "contracts.json"
    add = run_cli(path, "add", "demo1", "Contrato de teste", "Empresa X",
                  "2026-01-01", "2026-11-20", "5000")
    assert add.returncode == 0, add.stderr

    due = run_cli(path, "list", "--status", "due", "--as-of", "2026-11-11")
    assert due.returncode == 0, due.stderr
    assert "demo1" in due.stdout and "status=due" in due.stdout

    active = run_cli(path, "list", "--status", "active", "--as-of", "2026-10-01")
    assert active.returncode == 0, active.stderr
    assert "status=active" in active.stdout

    summary = run_cli(path, "summary", "--as-of", "2026-11-21")
    assert summary.returncode == 0, summary.stderr
    assert "Vencidos: 1" in summary.stdout
    assert "A vencer: 0" in summary.stdout

    malformed = run_cli(path, "list", "--as-of", "2026-02-30")
    assert malformed.returncode == 2
    assert "data" in malformed.stderr
    assert "Traceback" not in malformed.stderr

def test_cli_summary_uses_explicit_alert_window_without_writing(tmp_path):
    path = tmp_path / "contracts.json"
    add = run_cli(path, "add", "demo1", "Contrato de teste", "Empresa X",
                  "2026-01-01", "2026-12-20", "5000")
    assert add.returncode == 0, add.stderr
    original = path.read_bytes()
    reference = ("--as-of", "2026-11-01")
    default = run_cli(path, "summary", *reference)
    assert default.returncode == 0, default.stderr
    assert "A vencer: 0" in default.stdout
    extended = run_cli(path, "summary", *reference, "--days", "49")
    assert extended.returncode == 0, extended.stderr
    assert "A vencer: 1" in extended.stdout
    listing = run_cli(path, "list", "--status", "due", *reference, "--days", "49")
    assert listing.returncode == 0, listing.stderr
    assert "demo1" in listing.stdout and "status=due" in listing.stdout
    assert path.read_bytes() == original

    missing = path.with_name("missing.json")
    invalid = run_cli(missing, "summary", "--days", "3651")
    assert invalid.returncode == 2
    assert "janela de alerta" in invalid.stderr
    assert not missing.exists()


def test_export_without_notes_preserves_filters_and_catalog(tmp_path):
    path = tmp_path / "contracts.json"
    added = run_cli(
        path, "add", "demo1", "Contrato de teste", "Empresa X",
        "2026-01-01", "2027-01-01", "125000", "--notes", "Anotação reservada",
    )
    assert added.returncode == 0, added.stderr
    original = path.read_bytes()
    filters = ["--as-of", "2026-12-25", "--status", "due"]
    for format in ("json", "csv"):
        full = run_cli(path, "export", "--format", format, *filters, encoding="utf-8")
        reduced = run_cli(path, "export", "--format", format, *filters, "--omit-notes", encoding="utf-8")
        assert full.returncode == reduced.returncode == 0, reduced.stderr
        assert "Anotação reservada" in full.stdout
        assert "Anotação reservada" not in reduced.stdout
        if format == "json":
            expected = json.loads(full.stdout)
            del expected["contracts"][0]["notes"]
            assert json.loads(reduced.stdout) == expected
        else:
            expected = list(csv.DictReader(io.StringIO(full.stdout), delimiter=";"))
            del expected[0]["notes"]
            rows = csv.DictReader(io.StringIO(reduced.stdout), delimiter=";")
            assert "notes" not in rows.fieldnames
            assert list(rows) == expected
    assert path.read_bytes() == original


def test_export_can_filter_by_counterparty_without_showing_it(tmp_path):
    path = tmp_path / "contracts.json"
    added = run_cli(path, "add", "demo1", "Contrato de teste", "Fornecedor fictício",
                    "2026-01-01", "2027-01-01", "125000", "--notes", "Texto reservado")
    assert added.returncode == 0, added.stderr
    source = path.read_bytes()
    for format in ("json", "csv"):
        report = run_cli(path, "export", "--format", format, "--query", "Fornecedor fictício",
                         "--omit-counterparty", "--omit-notes", encoding="utf-8")
        assert report.returncode == 0, report.stderr
        if format == "json":
            rows = json.loads(report.stdout)["contracts"]
        else:
            reader = csv.DictReader(io.StringIO(report.stdout), delimiter=";")
            assert "counterparty" not in reader.fieldnames
            rows = list(reader)
        assert len(rows) == 1 and rows[0]["id"] == "demo1"
        assert "counterparty" not in rows[0] and "notes" not in rows[0]
        assert "Fornecedor fictício" not in report.stdout and "Texto reservado" not in report.stdout
    assert path.read_bytes() == source


def test_remove_can_require_last_seen_expiration(tmp_path):
    path = tmp_path / "contracts.json"
    created = run_cli(
        path, "add", "demo1", "Contrato fictício", "Empresa X",
        "2026-01-01", "2027-01-01", "125000", "--renewal-days", "30",
    )
    assert created.returncode == 0, created.stderr
    renewed = run_cli(path, "renew", "demo1")
    assert renewed.returncode == 0, renewed.stderr
    original = path.read_bytes()

    stale = run_cli(path, "remove", "demo1", "--if-expires-on", "2027-01-01")
    assert stale.returncode == 2
    assert stale.stdout == ""
    assert "2027-01-31" in stale.stderr and "antes de excluir" in stale.stderr
    assert path.read_bytes() == original
    invalid = run_cli(path, "remove", "demo1", "--if-expires-on", "2027-02-30")
    assert invalid.returncode == 2
    assert invalid.stdout == ""
    assert path.read_bytes() == original

    current = run_cli(path, "remove", "demo1", "--if-expires-on", "2027-01-31")
    assert current.returncode == 0, current.stderr
    assert "demo1" in current.stdout and b"demo1" not in path.read_bytes()


def test_list_can_prioritize_largest_contracts_after_date_filter(tmp_path):
    path = tmp_path / "contracts.json"
    for ident, expiry, amount in [
        ("small", "2027-01-01", "100"), ("later", "2027-01-15", "2000"),
        ("earlier", "2027-01-05", "2000"), ("outside", "2027-02-01", "9000"),
    ]:
        result = run_cli(path, "add", ident, "Contrato", "Empresa",
                         "2026-01-01", expiry, amount)
        assert result.returncode == 0, result.stderr
    original = path.read_bytes()
    flags = ("list", "--expires-between", "2027-01-01", "2027-01-31")
    default = run_cli(path, *flags)
    assert [line.split(" | ")[0] for line in default.stdout.splitlines()] == [
        "small", "earlier", "later",
    ]
    ranked = run_cli(path, *flags, "--sort-by", "amount-desc")
    assert ranked.returncode == 0, ranked.stderr
    assert [line.split(" | ")[0] for line in ranked.stdout.splitlines()] == [
        "earlier", "later", "small",
    ]
    assert path.read_bytes() == original
