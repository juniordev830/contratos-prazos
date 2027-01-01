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


@pytest.mark.skipif(os.name != 'posix', reason='POSIX hard links')
def test_hardlinked_catalog_cannot_diverge_after_mutation(tmp_path):
    from contratos_prazos.storage import save_contracts, update_contracts

    catalog = tmp_path / 'catalog.json'
    alias = tmp_path / 'alias.json'
    make_catalog(catalog)
    before = catalog.read_bytes()
    os.link(catalog, alias)
    for path, args in [
        (alias, ('remove', 'FICTICIO')),
        (catalog, ('renew', 'FICTICIO', '--days', '30')),
        (alias, ('add', 'NEW', 'Title', 'Fake', '2040-01-01', '2041-01-01', '10')),
    ]:
        result = run_cli(path, *args)
        assert result.returncode == 2
        assert 'links físicos' in result.stderr
        assert not result.stdout
        assert catalog.read_bytes() == alias.read_bytes() == before
        assert os.path.samefile(catalog, alias)
    with pytest.raises(ValueError, match='links físicos'):
        save_contracts([], alias)
    called = []
    with pytest.raises(ValueError, match='links físicos'):
        update_contracts(lambda records: called.append(records) or [], catalog)
    assert called == []
    # Read-only inspection and independent recovery are still available.
    assert run_cli(alias, 'validate').returncode == 0
    assert run_cli(alias, 'list').returncode == 0
    copy = tmp_path / 'copy.json'
    assert run_cli(alias, 'backup', str(copy)).returncode == 0
    assert copy.read_bytes() == before
    assert not os.path.samefile(copy, catalog)
    assert run_cli(copy, 'remove', 'FICTICIO').returncode == 0
    assert catalog.read_bytes() == alias.read_bytes() == before
    assert not list(tmp_path.glob('.contratos-*.tmp'))


@pytest.mark.skipif(os.name != 'posix', reason='POSIX hard links')
def test_hardlink_created_during_update_aborts_publication(tmp_path):
    from contratos_prazos.storage import update_contracts

    catalog = tmp_path / 'catalog.json'
    alias = tmp_path / 'alias.json'
    make_catalog(catalog)
    before = catalog.read_bytes()

    def transform(records):
        os.link(catalog, alias)
        return []

    with pytest.raises(ValueError, match='links físicos'):
        update_contracts(transform, catalog)
    assert catalog.read_bytes() == alias.read_bytes() == before
    assert os.path.samefile(catalog, alias)
    assert not list(tmp_path.glob('.contratos-*.tmp'))


@pytest.mark.skipif(os.name != 'posix', reason='POSIX hard links')
def test_lock_rejects_hardlink_even_when_empty(tmp_path):
    catalog = tmp_path / 'catalog.json'
    lock = tmp_path / '.catalog.json.lock'
    alias = tmp_path / 'empty'
    alias.touch()
    os.link(alias, lock)
    result = run_cli(catalog, 'add', 'NEW', 'Title', 'Fake', '2040-01-01', '2041-01-01', '10')
    assert result.returncode == 2
    assert 'links físicos' in result.stderr
    assert not result.stdout
    assert alias.read_bytes() == lock.read_bytes() == b''
    assert os.path.samefile(alias, lock)
    assert not catalog.exists()


def test_lock_rejects_nonempty_regular_file(tmp_path):
    catalog = tmp_path / 'catalog.json'
    lock = tmp_path / '.catalog.json.lock'
    lock.write_bytes(b'synthetic unrelated contents')
    result = run_cli(catalog, 'add', 'NEW', 'Title', 'Fake', '2040-01-01', '2041-01-01', '10')
    assert result.returncode == 2
    assert 'trava' in result.stderr
    assert not result.stdout
    assert lock.read_bytes() == b'synthetic unrelated contents'
    assert not catalog.exists()


def test_lock_namespace_cannot_be_replaced_or_used_as_backup(tmp_path):
    from contratos_prazos.storage import save_contracts

    catalog = tmp_path / 'catalog.json'
    lock = tmp_path / '.catalog.json.lock'
    reserved = tmp_path / '.another-catalog.json.lock'
    make_catalog(catalog)
    before = catalog.read_bytes()
    result = run_cli(lock, 'add', 'NEW', 'Title', 'Fake', '2040-01-01', '2041-01-01', '10')
    assert result.returncode == 2
    assert 'trava' in result.stderr
    assert lock.read_bytes() == b''
    result = run_cli(catalog, 'backup', str(reserved))
    assert result.returncode == 2
    assert 'trava' in result.stderr
    assert not reserved.exists()
    with pytest.raises(ValueError, match='trava'):
        save_contracts([], lock)
    assert lock.read_bytes() == b''
    assert catalog.read_bytes() == before


def test_mutation_does_not_normalize_invalid_parent_prefix(tmp_path):
    from contratos_prazos.storage import backup_contracts, save_contracts

    catalog = tmp_path / 'catalog.json'
    make_catalog(catalog)
    before = catalog.read_bytes()
    missing = tmp_path / 'missing-directory'
    ordinary = tmp_path / 'ordinary-file'
    ordinary.write_bytes(b'fictional')
    for component in (missing, ordinary):
        path = component / '..' / catalog.name
        result = run_cli(path, 'remove', 'FICTICIO')
        assert result.returncode == 2, result
        assert not result.stdout
        assert str(tmp_path) not in result.stderr
        assert catalog.read_bytes() == before
        with pytest.raises(ValueError, match='diretório existente'):
            save_contracts([], path)
        with pytest.raises(ValueError, match='diretório existente'):
            backup_contracts(component / '..' / 'copy.json', catalog)
        assert catalog.read_bytes() == before
        assert not (tmp_path / 'copy.json').exists()
    assert not missing.exists()
    real = tmp_path / 'real-directory'
    real.mkdir()
    assert run_cli(real / '..' / catalog.name, 'remove', 'FICTICIO').returncode == 0
