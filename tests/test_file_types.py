"""Reject unexpected filesystem objects without reading or replacing them."""
import os
import stat

import pytest

from test_backup import make_catalog
from test_cli import run_cli


@pytest.mark.skipif(os.name != 'posix', reason='POSIX symlinks and FIFOs')
def test_symlink_catalog_never_reads_or_replaces_target(tmp_path):
    original = tmp_path / 'original.json'
    alias = tmp_path / 'alias.json'
    make_catalog(original)
    before = original.read_bytes()
    alias.symlink_to(original)
    for args in [('validate',), ('list',), ('backup', str(tmp_path / 'copy.json')), ('renew', 'FICTICIO'), ('add', 'NEW', 'Title', 'Fake', '2040-01-01', '2041-01-01', '10')]:
        result = run_cli(alias, *args)
        assert result.returncode == 2
        assert 'arquivo regular' in result.stderr
        assert not result.stdout
        assert alias.is_symlink()
        assert original.read_bytes() == before
    assert not (tmp_path / 'copy.json').exists()


@pytest.mark.skipif(os.name != 'posix', reason='POSIX symlink permissions')
def test_symlink_lock_is_rejected(tmp_path):
    catalog = tmp_path / 'catalog.json'
    victim = tmp_path / 'victim'
    victim.write_bytes(b'private synthetic bytes')
    lock = tmp_path / '.catalog.json.lock'
    lock.symlink_to(victim)
    result = run_cli(catalog, 'add', 'NEW', 'Title', 'Fake', '2040-01-01', '2041-01-01', '10')
    assert result.returncode == 2
    assert 'arquivo regular' in result.stderr
    assert victim.read_bytes() == b'private synthetic bytes'
    assert lock.is_symlink()
    assert not catalog.exists()


@pytest.mark.skipif(os.name != 'posix', reason='POSIX file mode bits')
def test_new_catalog_and_backup_are_private(tmp_path):
    catalog = tmp_path / 'catalog.json'
    backup = tmp_path / 'backup.json'
    old = os.umask(0)
    try:
        make_catalog(catalog)
        assert run_cli(catalog, 'backup', str(backup)).returncode == 0
    finally:
        os.umask(old)
    for path in (catalog, backup, tmp_path / '.catalog.json.lock'):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name != 'posix', reason='POSIX FIFO')
def test_fifo_never_blocks_catalog_or_lock(tmp_path):
    catalog = tmp_path / 'catalog.json'
    os.mkfifo(catalog)
    for args in [('list',), ('validate',), ('backup', str(tmp_path / 'copy.json'))]:
        result = run_cli(catalog, *args)
        assert result.returncode == 2
        assert 'arquivo regular' in result.stderr
    assert stat.S_ISFIFO(catalog.lstat().st_mode)
    catalog.unlink()
    lock = tmp_path / '.catalog.json.lock'
    os.mkfifo(lock)
    result = run_cli(catalog, 'add', 'NEW', 'Title', 'Fake', '2040-01-01', '2041-01-01', '10')
    assert result.returncode == 2
    assert not catalog.exists()
    assert stat.S_ISFIFO(lock.lstat().st_mode)


def test_missing_backup_source_diagnostic_omits_private_path(tmp_path):
    result = run_cli(tmp_path / 'PRIVATE_SYNTHETIC_PATH.json', 'backup', str(tmp_path / 'copy.json'))
    assert result.returncode == 2
    assert 'PRIVATE_SYNTHETIC_PATH' not in result.stderr
