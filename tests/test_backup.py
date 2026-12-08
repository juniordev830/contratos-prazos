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
