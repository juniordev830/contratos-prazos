import json
import os
import subprocess
import sys

from test_cli import ROOT


def run_cli(path, *args):
    return subprocess.run(
        [sys.executable, "-m", "contratos_prazos.cli", "--data", str(path), *args],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "ascii"},
        capture_output=True, timeout=10,
    )


def test_ascii_console_reports_renewal_and_removal_without_false_failure(tmp_path):
    path = tmp_path / "catalogo.json"
    added = run_cli(path, "add", "DEMO", "Suporte", "Empresa Ficticia",
                    "2026-01-01", "2027-01-01", "10000", "--renewal-days", "30")
    assert added.returncode == 0, added.stderr

    renewed = run_cli(path, "renew", "DEMO")
    stored = json.loads(path.read_bytes())["contracts"][0]
    assert stored["expires_on"] == "2027-01-31"
    assert stored["renewal_count"] == 1
    assert renewed.returncode == 0, renewed.stderr
    assert b"DEMO; novo vencimento 2027-01-31" in renewed.stdout
    assert not renewed.stderr

    removed = run_cli(path, "remove", "DEMO")
    assert removed.returncode == 0, removed.stderr
    assert b"DEMO" in removed.stdout
    assert not removed.stderr
    assert json.loads(path.read_bytes())["contracts"] == []
