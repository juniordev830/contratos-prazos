import json
import os
import subprocess
import sys

import pytest

from test_cli import ROOT


def run_cli(path, *args):
    return subprocess.run(
        [sys.executable, "-m", "contratos_prazos.cli", "--data", str(path), *args],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"},
        capture_output=True, encoding="utf-8", timeout=10,
    )


@pytest.mark.parametrize(("field", "label"), [
    ("title", "título"), ("counterparty", "contraparte"), ("notes", "observações"),
])
def test_catalog_rejects_unpaired_unicode_before_backup_or_output(tmp_path, field, label):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "copia.json"
    item = dict(id="FICTICIO", title="Título fictício", counterparty="Contraparte inventada",
                started_on="2040-01-01", expires_on="2040-02-01", renewal_days=2)
    item[field] = "valor-ficticio-\ud800"
    original = json.dumps(dict(version=1, contracts=[item])).encode("ascii")
    path.write_bytes(original)
    for flags in (("backup", str(backup)), ("export",), ("renew", "FICTICIO")):
        result = run_cli(path, *flags)
        assert result.returncode == 2
        assert not result.stdout
        assert f"{label} contém caractere Unicode incompleto" in result.stderr
        assert "valor-ficticio" not in result.stderr
        assert path.read_bytes() == original
        assert not backup.exists()


def test_valid_unicode_survives_cli_export_and_byte_identical_backup(tmp_path):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "copia.json"
    title = "Título fictício 🚲"
    notes = "Observação\nFictícia 📚"
    assert run_cli(path, "add", "FICTICIO", title, "Contraparte inventada",
                   "2040-01-01", "2040-02-01", "99", "--notes", notes).returncode == 0
    assert run_cli(path, "backup", str(backup)).returncode == 0
    assert backup.read_bytes() == path.read_bytes()
    exported = run_cli(backup, "export")
    assert exported.returncode == 0
    assert title in exported.stdout
    assert json.dumps(notes, ensure_ascii=False)[1:-1] in exported.stdout


def test_duplicate_json_key_diagnostic_does_not_echo_untrusted_text(tmp_path):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "copia.json"
    key = json.dumps("SEGREDO-FICTICIO\x1b[2J")
    original = ('{"version":1,"contracts":[],' + key + ':1,' + key + ':2}').encode("ascii")
    path.write_bytes(original)
    for flags in (("validate",), ("backup", str(backup)), ("export",), ("renew", "FICTICIO")):
        result = run_cli(path, *flags)
        assert result.returncode == 2
        assert not result.stdout
        assert "chave JSON duplicada" in result.stderr
        assert "SEGREDO-FICTICIO" not in result.stderr
        assert "\x1b" not in result.stderr
        assert path.read_bytes() == original
        assert not backup.exists()


@pytest.mark.parametrize("field", ["title", "counterparty"])
@pytest.mark.parametrize("separator", ["\x7f", "\x85", "\x9b", "\u2028", "\u2029"])
def test_catalog_rejects_ambiguous_single_line_fields(tmp_path, field, separator):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "copia.json"
    item = dict(id="FICTICIO", title="Título fictício", counterparty="Contraparte inventada",
                started_on="2040-01-01", expires_on="2040-02-01", renewal_days=2)
    item[field] = "PRIVATE-SYNTHETIC" + separator + "suffix"
    original = json.dumps(dict(version=1, contracts=[item])).encode("ascii")
    path.write_bytes(original)
    for flags in (("list",), ("backup", str(backup)), ("renew", "FICTICIO")):
        result = run_cli(path, *flags)
        assert result.returncode == 2
        assert result.stdout == ""
        assert "PRIVATE-SYNTHETIC" not in result.stderr
        assert path.read_bytes() == original
        assert not backup.exists()


@pytest.mark.parametrize("command", ["renew", "remove"])
def test_invalid_lookup_identifier_does_not_echo_terminal_control(tmp_path, command):
    path = tmp_path / "catalogo.json"
    assert run_cli(path, "add", "FICTICIO", "Contrato fictício", "Empresa fictícia",
                   "2040-01-01", "2040-02-01", "10").returncode == 0
    original = path.read_bytes()
    result = run_cli(path, command, "PRIVATE-SYNTHETIC\x1b[2J", "--dry-run")
    assert result.returncode == 2
    assert not result.stdout
    assert "PRIVATE-SYNTHETIC" not in result.stderr
    assert "\x1b" not in result.stderr
    assert path.read_bytes() == original
