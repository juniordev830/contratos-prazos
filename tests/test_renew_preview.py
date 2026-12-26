"""Integração da prévia de renovação: não deve modificar o cadastro."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def command(path: Path, *arguments: str):
    return subprocess.run(
        [sys.executable, "-m", "contratos_prazos.cli", "--data", str(path),
         *arguments],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        text=True,
        capture_output=True,
        timeout=10,
    )


def test_renew_dry_run_calculates_new_date_without_writing(tmp_path):
    path = tmp_path / "contracts.json"
    created = command(
        path, "add", "demo01", "Contrato fictício", "Empresa de Teste",
        "2026-01-01", "2026-12-31", "10000", "--renewal-days", "30",
    )
    assert created.returncode == 0, created.stderr
    before = path.read_bytes()
    before_mtime = path.stat().st_mtime_ns

    preview = command(path, "renew", "demo01", "--dry-run")
    assert preview.returncode == 0, preview.stderr
    assert "Simulação sem gravação" in preview.stdout
    assert "2026-12-31" in preview.stdout
    assert "2027-01-30" in preview.stdout
    assert "0 -> 1" in preview.stdout
    assert path.read_bytes() == before
    assert path.stat().st_mtime_ns == before_mtime

    override = command(path, "renew", "demo01", "--days", "60", "--dry-run")
    assert override.returncode == 0, override.stderr
    assert "2027-03-01" in override.stdout
    assert path.read_bytes() == before

    committed = command(path, "renew", "demo01", "--days", "60")
    assert committed.returncode == 0, committed.stderr
    assert "2027-03-01" in committed.stdout
    assert path.read_bytes() != before
    assert command(path, "list", "--as-of", "2027-02-01").returncode == 0


def test_invalid_dry_run_leaves_previous_state_intact(tmp_path):
    path = tmp_path / "contracts.json"
    assert command(
        path, "add", "x1", "Serviço", "Empresa",
        "2026-01-01", "2026-11-30", "2500", "--renewal-days", "7",
    ).returncode == 0
    before = path.read_bytes()
    for arguments in (
        ("renew", "not-found", "--dry-run"),
        ("renew", "x1", "--days", "0", "--dry-run"),
        ("renew", "x1", "--days", "3651", "--dry-run"),
    ):
        result = command(path, *arguments)
        assert result.returncode == 2
        assert "Traceback" not in result.stderr
        assert path.read_bytes() == before

    new_file = tmp_path / "missing.json"
    missing = command(new_file, "renew", "missing", "--dry-run")
    assert missing.returncode == 2
    assert not new_file.exists()



def test_expiration_guard_checks_preview_and_preserves_stale_catalog(tmp_path):
    path = tmp_path / "contracts.json"
    created = command(
        path, "add", "guarded", "Contrato fictício", "Empresa de Teste",
        "2026-01-01", "2026-12-31", "10000", "--renewal-days", "30",
    )
    assert created.returncode == 0, created.stderr
    before = path.read_bytes()
    before_mtime = path.stat().st_mtime_ns

    preview = command(path, "renew", "guarded", "--if-expires-on", "2026-12-31", "--dry-run")
    assert preview.returncode == 0, preview.stderr
    assert "2027-01-30" in preview.stdout
    for expected, message in (("2026-12-30", "2026-12-31"), ("2026-02-29", "calendário")):
        result = command(path, "renew", "guarded", "--if-expires-on", expected)
        assert result.returncode == 2
        assert result.stdout == ""
        assert message in result.stderr
        assert path.read_bytes() == before
        assert path.stat().st_mtime_ns == before_mtime


def test_remove_preview_respects_expiration_and_does_not_write(tmp_path):
    path = tmp_path / "contracts.json"
    assert command(path, "add", "demo01", "Contrato fictício", "Empresa fictícia",
                   "2026-01-01", "2026-12-31", "10000").returncode == 0
    before = path.read_bytes()
    mtime = path.stat().st_mtime_ns
    preview = command(path, "remove", "demo01", "--if-expires-on", "2026-12-31", "--dry-run")
    assert preview.returncode == 0, preview.stderr
    assert "demo01 seria excluído; contratos restantes: 0" in preview.stdout
    for contract_id, expiration in (("demo01", "2026-12-30"), ("missing", "2026-12-31")):
        rejected = command(path, "remove", contract_id, "--if-expires-on", expiration, "--dry-run")
        assert rejected.returncode == 2
        assert not rejected.stdout
    assert path.read_bytes() == before
    assert path.stat().st_mtime_ns == mtime
    assert command(path, "remove", "demo01", "--if-expires-on", "2026-12-31").returncode == 0


@pytest.mark.parametrize("operation", [("renew", "item0", "--days", "1"), ("remove", "item0")])
def test_previews_reject_catalog_that_would_exceed_serialized_limit(tmp_path, operation):
    import json

    path = tmp_path / "compact.json"
    # A legacy compact catalog fits on disk, but the canonical write adds
    # indentation and default fields. Both mutation previews must reject it.
    records = [
        {"id": f"item{i}", "title": "Fictício", "counterparty": "Empresa",
         "started_on": "2026-01-01", "expires_on": "2027-01-01",
         "notes": "x" * 820}
        for i in range(1000)
    ]
    raw = json.dumps({"version": 1, "contracts": records},
                     separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    assert len(raw) < 1_000_000
    path.write_bytes(raw)
    assert command(path, "validate").returncode == 0
    before = set(tmp_path.iterdir())
    preview = command(path, *operation, "--dry-run")
    assert preview.returncode == 2
    assert not preview.stdout
    assert "1 MB" in preview.stderr
    assert path.read_bytes() == raw
    assert set(tmp_path.iterdir()) == before

    actual = command(path, *operation)
    assert actual.returncode == 2
    assert not actual.stdout
    assert "1 MB" in actual.stderr
    assert path.read_bytes() == raw
