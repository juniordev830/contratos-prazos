import pytest

from test_cli import run_cli


def make_catalog(path):
    created = run_cli(path, "add", "FICTICIO", "Teste técnico", "Contraparte inventada",
                      "2040-01-01", "2040-12-31", "99")
    assert created.returncode == 0, created.stderr


def test_backup_creates_byte_identical_catalog_and_does_not_follow_new_changes(tmp_path):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "copia.json"
    make_catalog(path)
    original = path.read_bytes()

    result = run_cli(path, "backup", str(backup))
    assert result.returncode == 0, result.stderr
    assert backup.read_bytes() == path.read_bytes() == original
    retrieved = run_cli(backup, "list")
    assert retrieved.returncode == 0, retrieved.stderr
    assert "FICTICIO" in retrieved.stdout

    result = run_cli(path, "add", "POSTERIOR", "Outro contrato", "Contraparte inventada",
                     "2041-01-01", "2041-01-31", "123")
    assert result.returncode == 0, result.stderr
    assert path.read_bytes() != original
    assert backup.read_bytes() == original


def test_backup_rejects_existing_destination_and_catalog_itself(tmp_path):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "existente.json"
    make_catalog(path)
    original = path.read_bytes()
    backup.write_bytes(b"copia existente")

    for target in (backup, path):
        result = run_cli(path, "backup", str(target))
        assert result.returncode == 2
        assert not result.stdout
        assert "destino" in result.stderr.lower()
    assert backup.read_bytes() == b"copia existente"
    assert path.read_bytes() == original
    assert not list(tmp_path.glob(".contratos-*.tmp"))


@pytest.mark.parametrize("contents", [None, b'{"version":1,"contracts":null}'])
def test_backup_refuses_missing_or_invalid_source(tmp_path, contents):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "copia.json"
    if contents is not None:
        path.write_bytes(contents)
    result = run_cli(path, "backup", str(backup))
    assert result.returncode == 2
    assert "Erro:" in result.stderr
    assert not result.stdout
    assert not backup.exists()
    if contents is not None:
        assert path.read_bytes() == contents


def test_backup_accepts_a_valid_empty_catalog(tmp_path):
    path = tmp_path / "catalogo.json"
    backup = tmp_path / "copia.json"
    data = b'{"version":1,"contracts":[]}\n'
    path.write_bytes(data)
    result = run_cli(path, "backup", str(backup))
    assert result.returncode == 0, result.stderr
    assert backup.read_bytes() == data


@pytest.mark.parametrize("operation", ["load", "backup", "validate"])
@pytest.mark.parametrize("scenario", ["replace_before_open", "append_during_read"])
def test_catalog_read_rejects_detected_source_changes(tmp_path, monkeypatch, operation, scenario):
    import os
    from contratos_prazos import storage

    source = tmp_path / "PRIVATE_FIXTURE.json"
    backup = tmp_path / "copy.json"
    original = b'{"version":1,"contracts":[]}\n'
    changed = original + b" "
    source.write_bytes(original)
    initial = source.stat()
    if scenario == "replace_before_open":
        real_open = storage.open_regular

        def replace_then_open(path, *args, **kwargs):
            replacement = tmp_path / "new.json"
            replacement.write_bytes(changed)
            os.replace(replacement, source)
            return real_open(path, *args, **kwargs)

        monkeypatch.setattr(storage, "open_regular", replace_then_open)
    else:
        real_fstat = os.fstat
        reads = 0

        def change_after_stat(fd):
            nonlocal reads
            info = real_fstat(fd)
            if os.path.samestat(info, initial):
                reads += 1
                if reads == 2:
                    with source.open("ab") as stream:
                        stream.write(b" ")
            return info

        monkeypatch.setattr(storage.os, "fstat", change_after_stat)

    functions = {
        "load": lambda: storage.load_contracts(source),
        "backup": lambda: storage.backup_contracts(backup, source),
        "validate": lambda: storage.validate_catalog_file(source),
    }
    with pytest.raises(ValueError, match="alterado durante") as error:
        functions[operation]()
    assert "PRIVATE_FIXTURE" not in str(error.value)
    assert source.read_bytes() == changed
    assert not backup.exists()
    assert not list(tmp_path.glob(".contratos-*.tmp"))
    monkeypatch.undo()
    assert storage.validate_catalog_file(source) == 0
    assert storage.backup_contracts(backup, source) == 0
    assert backup.read_bytes() == changed


def test_catalog_disappearance_after_inspection_is_not_empty_registry(tmp_path, monkeypatch):
    from contratos_prazos import storage

    source = tmp_path / "PRIVATE_FIXTURE.json"
    source.write_bytes(b'{"version":1,"contracts":[]}\n')
    original_open = storage.open_regular

    def remove_then_open(path, flags, **kwargs):
        source.unlink()
        return original_open(path, flags, **kwargs)

    monkeypatch.setattr(storage, "open_regular", remove_then_open)
    with pytest.raises(ValueError, match="alterado durante"):
        storage.load_contracts(source)
    assert not source.exists()
    monkeypatch.undo()
    assert storage.load_contracts(source) == []
