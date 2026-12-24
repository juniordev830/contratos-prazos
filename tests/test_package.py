"""Source candidate must be reproducible, self-contained and read-only to data."""
import hashlib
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
