"""Exercise concurrent writers through the real local CLI."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys
from threading import Barrier

from contratos_prazos._locking import exclusive_catalog
from contratos_prazos.storage import load_contracts

ROOT = Path(__file__).resolve().parents[1]
ADD = ("Serviço fictício", "Empresa de teste", "2026-01-01", "2026-12-31",
       "6500", "--renewal-days", "30")


def cli(path, *arguments):
    return subprocess.run(
        [sys.executable, "-m", "contratos_prazos.cli", "--data", str(path), *arguments],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=15,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
    )


def simultaneous(*calls, expected_codes=None):
    start = Barrier(len(calls), timeout=10)

    def at_the_same_time(f):
        start.wait()
        return f()

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        results = list(pool.map(at_the_same_time, calls))
    assert sorted(result.returncode for result in results) == (
        [0] * len(results) if expected_codes is None else expected_codes
    ), [result.stderr for result in results]
    return results


def test_simultaneous_adds_preserve_every_contract(tmp_path):
    path = tmp_path / "nested" / "contracts.json"
    ids = [f"demo-{i}" for i in range(8)]
    simultaneous(*(lambda id=id: cli(path, "add", id, *ADD) for id in ids))
    assert {contract.id for contract in load_contracts(path)} == set(ids)


def test_simultaneous_renewals_accumulate(tmp_path):
    path = tmp_path / "contracts.json"
    assert cli(path, "add", "demo", *ADD).returncode == 0
    simultaneous(lambda: cli(path, "renew", "demo"), lambda: cli(path, "renew", "demo"))
    [contract] = load_contracts(path)
    assert contract.renewal_count == 2
    assert contract.expires_on.isoformat() == "2027-03-01"


def test_same_expiration_guard_allows_exactly_one_concurrent_renewal(tmp_path):
    path = tmp_path / "contracts.json"
    assert cli(path, "add", "demo", *ADD).returncode == 0

    def apply():
        return cli(path, "renew", "demo", "--if-expires-on", "2026-12-31")

    results = simultaneous(apply, apply, expected_codes=[0, 2])
    rejected = next(result for result in results if result.returncode == 2)
    assert "2026-12-31" in rejected.stderr
    assert "2027-01-30" in rejected.stderr
    [contract] = load_contracts(path)
    assert contract.renewal_count == 1
    assert contract.expires_on.isoformat() == "2027-01-30"


def test_occupied_catalog_preserves_bytes_and_retry_works(tmp_path):
    path = tmp_path / "contracts.json"
    assert cli(path, "add", "existing", *ADD).returncode == 0
    before = path.read_bytes()
    with exclusive_catalog(path):
        result = cli(path, "add", "new", *ADD)
        assert result.returncode == 2
        assert "catálogo em uso" in result.stderr
        assert path.read_bytes() == before
        assert cli(path, "renew", "existing", "--dry-run").returncode == 0
    assert cli(path, "add", "new", *ADD).returncode == 0


def test_query_and_preview_do_not_create_sidecar(tmp_path):
    path = tmp_path / "contracts.json"
    assert cli(path, "list").returncode == 0
    assert cli(path, "renew", "missing", "--dry-run").returncode == 2
    assert list(tmp_path.iterdir()) == []


def test_lock_released_after_process_exits_without_cleanup(tmp_path):
    path = tmp_path / "contracts.json"
    worker = subprocess.run(
        [sys.executable, "-c", """
from pathlib import Path
import os, sys
from contratos_prazos._locking import exclusive_catalog
with exclusive_catalog(Path(sys.argv[1])):
    os._exit(0)
""", str(path)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=15,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
    )
    assert worker.returncode == 0, worker.stderr
    assert path.with_name(f".{path.name}.lock").is_file()
    assert not path.exists()
    result = cli(path, "add", "after-exit", *ADD)
    assert result.returncode == 0, result.stderr
