import csv
import io
import json
import os
import subprocess
import sys
from datetime import date

import pytest

from contratos_prazos.exporting import export_contracts
from contratos_prazos.records import ContractRecord
from contratos_prazos.storage import save_contracts
from test_cli import ROOT, run_cli

TODAY = date(2026,11,11)


def contract(id="one", title="Suporte", notes="", expiration=date(2026,11,20)):
    return ContractRecord(id,title,'Empresa "A"; teste',date(2026,1,1),expiration,12345,notes=notes)


def test_filtered_export_matches_reference_date_and_does_not_mutate():
    records=[contract(),contract("two","Hospedagem",expiration=date(2027,1,1))]
    before=list(records)
    report=json.loads(export_contracts(records,TODAY,status="due",query="SUPORTE"))
    assert report["as_of"]=="2026-11-11" and report["alert_days"]==30
    assert [item["id"] for item in report["contracts"]]==["one"]
    assert report["contracts"][0]["status"]=="due"
    assert records==before


@pytest.mark.parametrize("text",["=1+1","+SUM(1;2)","-1+2","@SUM(A1)"," \t=1", "\tplain", "\nplain"])
def test_spreadsheet_formula_text_is_literal_and_json_is_unchanged(text):
    records=[contract(notes=text)]
    csv_row=next(csv.DictReader(io.StringIO(export_contracts(records,TODAY,format="csv")),delimiter=";"))
    assert csv_row["notes"]=="'"+text
    assert csv_row["counterparty"]=='Empresa "A"; teste'
    assert csv_row["amount_cents"]=="12345"
    assert json.loads(export_contracts(records,TODAY))["contracts"][0]["notes"]==text


def test_empty_export_has_header_and_validates_filters():
    assert export_contracts([],TODAY,format="csv").startswith("id;title;")
    assert json.loads(export_contracts([],TODAY))["contracts"]==[]
    for kwargs in ({"format":"xml"},{"days":-1},{"status":"unknown"}):
        with pytest.raises(ValueError):export_contracts([],TODAY,**kwargs)


def test_cli_export_preserves_file_and_has_no_human_text_in_json(tmp_path):
    path=tmp_path/"contracts.json"
    assert run_cli(path,"add","one","Suporte","Empresa","2026-01-01","2026-11-20","12345").returncode==0
    before=path.read_bytes()
    result=run_cli(path,"export","--format","json","--as-of","2026-11-11","--status","due")
    assert result.returncode==0,result.stderr
    assert json.loads(result.stdout)["contracts"][0]["amount_cents"]==12345
    result=run_cli(path,"export","--format","csv","--as-of","2026-11-11","--query","missing")
    assert result.returncode==0 and len(result.stdout.splitlines())==1
    assert run_cli(path,"export","--days","-1").returncode==2
    assert path.read_bytes()==before

def test_cli_csv_uses_one_crlf_without_windows_text_translation(tmp_path):
    path = tmp_path / "missing.json"
    result = subprocess.run(
        [sys.executable, "-m", "contratos_prazos.cli", "--data", str(path),
         "export", "--format", "csv", "--as-of", "2026-11-11"],
        cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    expected = export_contracts([], TODAY, format="csv").encode("ascii")
    assert result.stdout == expected
    assert not path.exists()


@pytest.mark.parametrize("formato", ("json", "csv"))
@pytest.mark.parametrize("codificacao_terminal", ("cp1252", "ascii"))
def test_export_cli_em_utf8_independente_do_terminal(tmp_path, formato, codificacao_terminal):
    caminho = tmp_path / "demo.json"
    contratos = [contract(title="Revisão de manutenção", notes="Conferir até terça-feira.")]
    save_contracts(contratos, caminho)
    anterior = caminho.read_bytes()
    resultado = subprocess.run(
        [sys.executable, "-m", "contratos_prazos.cli", "--data", str(caminho),
         "export", "--format", formato, "--as-of", TODAY.isoformat()],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": codificacao_terminal},
        capture_output=True,
        timeout=10,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout == export_contracts(contratos, TODAY, format=formato).encode("utf-8")
    assert caminho.read_bytes() == anterior


@pytest.mark.parametrize("formato", ("json", "csv"))
def test_export_orders_filtered_contracts_by_amount_with_expiration_ties(tmp_path, formato):
    path = tmp_path / "catalog.json"
    for identifier, title, expiration, amount in (
        ("large-late", "Suporte", "2026-11-25", "2000"),
        ("large-early", "Suporte", "2026-11-20", "2000"),
        ("small", "Suporte", "2026-11-12", "1000"),
        ("other", "Hospedagem", "2026-11-13", "3000"),
    ):
        assert run_cli(path, "add", identifier, title, "Empresa", "2026-01-01",
                       expiration, amount).returncode == 0
    before = path.read_bytes()
    base = ("export", "--format", formato, "--as-of", TODAY.isoformat(), "--query", "suporte")
    def ids(result):
        assert result.returncode == 0, result.stderr
        rows = (json.loads(result.stdout)["contracts"] if formato == "json"
                else csv.DictReader(io.StringIO(result.stdout), delimiter=";"))
        return [row["id"] for row in rows]
    assert ids(run_cli(path, *base)) == ["small", "large-early", "large-late"]
    assert ids(run_cli(path, *base, "--sort-by", "amount-desc")) == [
        "large-early", "large-late", "small"
    ]
    assert path.read_bytes() == before


def test_omit_amount_preserves_selection_and_catalog(tmp_path):
    path = tmp_path / "contracts.json"
    records = [contract(), contract("later", expiration=date(2027, 1, 1))]
    save_contracts(records, path)
    before = path.read_bytes()
    for formato in ("json", "csv"):
        args = ("export", "--format", formato, "--as-of", TODAY.isoformat(), "--status", "due")
        out = run_cli(path, *args, "--omit-amount", "--omit-counterparty", "--omit-notes")
        assert out.returncode == 0, out.stderr
        rows = (json.loads(out.stdout)["contracts"] if formato == "json"
                else list(csv.DictReader(io.StringIO(out.stdout), delimiter=";")))
        assert [row["id"] for row in rows] == ["one"]
        assert not set(rows[0]) & {"amount_cents", "counterparty", "notes"}
        assert rows[0]["status"] == "due"
    empty = run_cli(path, "export", "--format", "csv", "--query", "missing", "--omit-amount")
    assert empty.returncode == 0
    assert "amount_cents" not in next(csv.reader(io.StringIO(empty.stdout), delimiter=";"))
    assert "amount_cents" not in json.loads(export_contracts(records, TODAY, omit_amount=True))["contracts"][0]
    assert path.read_bytes() == before


def test_summary_without_contract_amounts_keeps_other_totals(tmp_path):
    path = tmp_path / "contracts.json"
    save_contracts([contract()], path)
    before = path.read_bytes()
    args = ("summary", "--as-of", TODAY.isoformat())
    complete = json.loads(run_cli(path, *args, "--json").stdout)
    result = run_cli(path, *args, "--json", "--omit-amount")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {k: v for k, v in complete.items() if k != "amount_cents"}
    text = run_cli(path, *args, "--omit-amount")
    assert text.returncode == 0, text.stderr
    assert "Total em centavos" not in text.stdout
    assert "Contratos: 1" in text.stdout
    assert path.read_bytes() == before


def test_summary_counts_only_omits_dates_and_amounts(tmp_path):
    path = tmp_path / "catalog.json"
    save_contracts([
        contract(title="Fixture privada"),
        contract("other", title="Outro", expiration=date(2027, 1, 1)),
    ], path)
    before = path.read_bytes()
    base = ("summary", "--as-of", TODAY.isoformat(), "--query", "fixture")
    result = run_cli(path, *base, "--counts-only")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "total": 1, "active": 0, "due": 1, "expired": 0, "renewals": 0,
    }
    empty = run_cli(path, "summary", "--counts-only", "--query", "absent")
    assert empty.returncode == 0
    assert json.loads(empty.stdout) == dict.fromkeys(
        ("total", "active", "due", "expired", "renewals"), 0
    )
    for incompatible in ("--json", "--by-month-json"):
        invalid = run_cli(path, "summary", "--counts-only", incompatible)
        assert invalid.returncode == 2 and not invalid.stdout
    assert path.read_bytes() == before


@pytest.mark.parametrize("console_encoding", ["utf-8", "cp1252"])
@pytest.mark.parametrize("mark", ["\u061c", "\u200e", "\u200f", "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",
                                   "\u2066", "\u2067", "\u2068", "\u2069"])
def test_bidi_controls_are_visible_in_human_exports_but_json_is_lossless(tmp_path, mark, console_encoding, monkeypatch):
    # Human-readable listing follows the console encoding; JSON/CSV always use UTF-8.
    monkeypatch.setenv("PYTHONIOENCODING", console_encoding)
    path = tmp_path / "contracts.json"
    title = f"Contrato{mark} fictício"
    notes = f"Nota{mark} preservada"
    save_contracts([contract(title=title, notes=notes)], path)
    before = path.read_bytes()
    listed = run_cli(path, "list", encoding=console_encoding)
    assert listed.returncode == 0, listed.stderr
    visible = f"\\u{ord(mark):04x}"
    assert mark not in listed.stdout
    assert title.replace(mark, visible) in listed.stdout
    csv_report = run_cli(path, "export", "--format", "csv", encoding="utf-8")
    assert csv_report.returncode == 0, csv_report.stderr
    row = next(csv.DictReader(io.StringIO(csv_report.stdout), delimiter=";"))
    assert row["title"] == title.replace(mark, visible)
    assert row["notes"] == notes.replace(mark, visible)
    json_report = run_cli(path, "export", encoding="utf-8")
    assert json_report.returncode == 0, json_report.stderr
    assert mark not in json_report.stdout
    assert visible in json_report.stdout
    row_json = json.loads(json_report.stdout)["contracts"][0]
    assert row_json["title"] == title and row_json["notes"] == notes
    assert path.read_bytes() == before


def test_visible_bidi_preserves_unrelated_unicode_and_formula_guard():
    text = "=1\u202e + 2 👩\u200d💻"
    records = [contract(title="Revisão 👩\u200d💻", notes=text)]
    row = next(csv.DictReader(io.StringIO(export_contracts(records, TODAY, format="csv")), delimiter=";"))
    assert row["notes"] == "'=1\\u202e + 2 👩\u200d💻"
    assert row["title"] == records[0].title
    assert json.loads(export_contracts(records, TODAY))["contracts"][0]["notes"] == text


@pytest.mark.parametrize("mark", ["\x00", "\x1b", "\x7f", "\x85", "\x9b", "\u2028", "\u2029"])
def test_csv_escapes_nonprinting_note_controls_without_changing_catalog(tmp_path, mark):
    path = tmp_path / "contratos.json"
    text = f"Nota fictícia{mark}continuação\tcom tab\r\nsegunda linha 👩\u200d💻"
    save_contracts([contract(notes=text)], path)
    before = path.read_bytes()
    report = run_cli(path, "export", "--format", "csv", encoding="utf-8")
    assert report.returncode == 0, report.stderr
    row = next(csv.DictReader(io.StringIO(report.stdout), delimiter=";"))
    # run_cli normalizes CRLF in subprocess text output.
    expected = text.replace(mark, f"\\u{ord(mark):04x}").replace("\r\n", "\n")
    assert row["notes"] == expected
    assert mark not in report.stdout
    json_report = run_cli(path, "export", "--format", "json", encoding="utf-8")
    assert json_report.returncode == 0, json_report.stderr
    assert mark not in json_report.stdout
    assert json.loads(json_report.stdout)["contracts"][0]["notes"] == text
    assert path.read_bytes() == before


def test_json_presentation_escapes_preserve_literal_sequences_and_unicode():
    text = "Texto fictício " + chr(0x202e) + " 📚 " + r"\u202e" + "\n" + chr(0x85)
    records = [contract(title="Revisão 📚", notes=text)]
    report = export_contracts(records, TODAY)
    assert chr(0x202e) not in report and chr(0x85) not in report
    assert r"\u202e" in report and r"\\u202e" in report
    assert "Revisão 📚" in report
    assert json.loads(report)["contracts"][0]["notes"] == text


@pytest.mark.parametrize("prefix", ["\ufeff", " \ufeff ", "\u00a0\ufeff\ufeff", " \ufeff\t"])
@pytest.mark.parametrize("formula", ["=1+1", "+1", "-2", "@SUM(A1)"])
def test_csv_formula_guard_after_leading_bom(prefix, formula):
    text = prefix + formula
    records = [contract(title="\ufeff" + formula, notes=text)]
    row = next(csv.DictReader(io.StringIO(export_contracts(records, TODAY, format="csv")), delimiter=";"))
    assert row["title"] == "'\ufeff" + formula
    assert row["notes"] == "'" + text
    assert json.loads(export_contracts(records, TODAY))["contracts"][0]["notes"] == text


def test_bom_in_non_formula_text_remains_lossless():
    text = "\ufeff Revisão 📚"
    row = next(csv.DictReader(io.StringIO(export_contracts([contract(notes=text)], TODAY, format="csv")), delimiter=";"))
    assert row["notes"] == text
