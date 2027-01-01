"""Source candidate must be reproducible, self-contained and read-only to data."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(sys.version_info < (3, 11), reason='packager uses tomllib')
def test_source_candidate_runs_clean_cli(tmp_path):
    archives = [tmp_path / name for name in ('a.zip', 'b.zip')]
    for archive in archives:
        subprocess.run([sys.executable, str(ROOT / 'tools/package_candidate.py'), str(archive)], check=True)
    assert archives[0].read_bytes() == archives[1].read_bytes()
    extracted = tmp_path / 'extract'
    with zipfile.ZipFile(archives[0]) as zipped:
        assert zipped.testzip() is None
        manifest = json.loads(zipped.read('MANIFEST.json'))
        assert set(zipped.namelist()) == set(manifest['sha256']) | {'MANIFEST.json'}
        for name, expected in manifest['sha256'].items():
            assert hashlib.sha256(zipped.read(name)).hexdigest() == expected
        zipped.extractall(extracted)
    catalog = tmp_path / 'demo.json'
    backup = tmp_path / 'backup.json'

    def cli(*args, data=catalog):
        return subprocess.run([sys.executable, '-m', 'contratos_prazos.cli', '--data', str(data), *args],
                              cwd=extracted, env={**os.environ, 'PYTHONPATH': str(extracted / 'src'), 'PYTHONUTF8': '1'},
                              capture_output=True, encoding='utf-8', timeout=15, check=True).stdout

    cli('add', 'DEMO01', 'Contrato fictício', 'Empresa fictícia', '2040-01-01', '2040-12-31', '100', '--renewal-days', '30')
    before = catalog.read_bytes()
    cli('backup', str(backup))
    assert cli('validate', data=backup).strip() == 'Catálogo válido (contratos: 1)'
    cli('renew', 'DEMO01', '--dry-run')
    assert catalog.read_bytes() == backup.read_bytes() == before
    assert 'DEMO01' in cli('list')
    counts = json.loads(cli('summary', '--counts-only', '--as-of', '2040-01-01'))
    assert counts == {'total': 1, 'active': 1, 'due': 0, 'expired': 0, 'renewals': 0}
    assert json.loads(cli('summary', '--by-month-json', '--status', 'active', '--as-of', '2040-01-01')) == [{'month': '2040-12', 'count': 1}]
    assert json.loads(cli('summary', '--by-month-json', '--status', 'due', '--as-of', '2040-01-01')) == []
    assert json.loads(cli('summary', '--counts-only', '--begins-between', '2040-01-01', '2040-01-01'))['total'] == 1
    assert json.loads(cli('summary', '--counts-only', '--begins-between', '2040-01-02', '2040-01-02'))['total'] == 0
    assert catalog.read_bytes() == before
    # Legacy notes may include nonprinting controls, but CSV must display
    # them as visible text. The extracted JSON export remains lossless.
    control_catalog = tmp_path / 'control-demo.json'
    fixture = json.loads(before)
    text = "Nota fictícia\x00\x1b\x85\u2028\t\ncontinuação"
    fixture['contracts'][0]['notes'] = text
    control_catalog.write_text(json.dumps(fixture), encoding='utf-8')
    original = control_catalog.read_bytes()
    report = cli('export', '--format', 'csv', data=control_catalog)
    row = next(csv.DictReader(io.StringIO(report), delimiter=';'))
    assert row['notes'] == r'Nota fictícia\u0000\u001b\u0085\u2028' + '\t\ncontinuação'
    json_report = cli('export', data=control_catalog)
    assert not any(mark in json_report for mark in ('\x00', '\x1b', '\x85', '\u2028'))
    assert json.loads(json_report)['contracts'][0]['notes'] == text
    assert control_catalog.read_bytes() == original
    fixture['contracts'][0]['notes'] = ' \ufeff =1+1'
    control_catalog.write_text(json.dumps(fixture), encoding='utf-8')
    original = control_catalog.read_bytes()
    report = cli('export', '--format', 'csv', data=control_catalog)
    assert next(csv.DictReader(io.StringIO(report), delimiter=';'))['notes'] == "' \ufeff =1+1"
    assert json.loads(cli('export', data=control_catalog))['contracts'][0]['notes'] == ' \ufeff =1+1'
    assert control_catalog.read_bytes() == original
    if os.name == 'posix':
        alias = tmp_path / 'alias.json'
        os.link(catalog, alias)
        rejection = subprocess.run(
            [sys.executable, '-m', 'contratos_prazos.cli', '--data', str(alias), 'remove', 'DEMO01'],
            cwd=extracted,
            env={**os.environ, 'PYTHONPATH': str(extracted / 'src'), 'PYTHONUTF8': '1'},
            capture_output=True, encoding='utf-8', timeout=15,
        )
        assert rejection.returncode == 2
        assert 'links físicos' in rejection.stderr
        assert not rejection.stdout
        assert catalog.read_bytes() == alias.read_bytes() == before
        assert os.path.samefile(catalog, alias)


@pytest.mark.skipif(sys.version_info < (3, 11) or os.name != 'posix', reason='POSIX permissions and links; tomllib')
def test_package_private_mode_and_rejects_linked_sources(tmp_path, monkeypatch):
    import importlib.util
    import stat

    spec = importlib.util.spec_from_file_location('candidate', ROOT / 'tools/package_candidate.py')
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)

    archive = tmp_path / 'private.zip'
    previous_umask = os.umask(0o022)
    try:
        candidate.build(archive)
    finally:
        os.umask(previous_umask)
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600
    before = archive.read_bytes()
    with pytest.raises(FileExistsError):
        candidate.build(archive)
    assert archive.read_bytes() == before

    fake_root = tmp_path / 'fake'
    fake_root.mkdir()
    (fake_root / 'pyproject.toml').write_text('[project]\nversion = "0.1.1"\n', encoding='utf-8')
    private = tmp_path / 'private-fixture.txt'
    private.write_bytes(b'SYNTHETIC_PRIVATE_FILE')
    linked = fake_root / 'README.md'
    monkeypatch.setattr(candidate, 'ROOT', fake_root)
    monkeypatch.setattr(candidate, 'FILES', ('README.md', 'pyproject.toml'))
    for create_link in (lambda: linked.symlink_to(private), lambda: os.link(private, linked)):
        create_link()
        output = tmp_path / 'blocked.zip'
        with pytest.raises(ValueError, match='regular'):
            candidate.build(output)
        assert not output.exists()
        assert private.read_bytes() == b'SYNTHETIC_PRIVATE_FILE'
        linked.unlink()
