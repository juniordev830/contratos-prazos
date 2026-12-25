"""Build an explicit, reproducible source-only candidate without private data."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import os
import stat
import tomllib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    'README.md', 'pyproject.toml', 'docs/DISTRIBUICAO.md',
    'src/contratos_prazos/__init__.py', 'src/contratos_prazos/_files.py',
    'src/contratos_prazos/_locking.py', 'src/contratos_prazos/cli.py',
    'src/contratos_prazos/core.py', 'src/contratos_prazos/exporting.py',
    'src/contratos_prazos/records.py', 'src/contratos_prazos/storage.py',
    'docs/ENGENHARIA_REVERSA.md', 'docs/GUIA_DE_VALIDACAO.md',
    'docs/specs/001-gravacoes-concorrentes.md',
    'docs/specs/002-vencimento-esperado-na-renovacao.md',
    'docs/specs/003-consultar-contratos-ja-iniciados.md',
    'docs/specs/004-backup-local.md', 'docs/specs/005-integridade-unicode-do-catalogo.md',
)


def _read_source(name: str) -> bytes:
    path = ROOT / name
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f'expected regular source file: {name}')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0)
    flags |= getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f'expected regular source file with one link: {name}')
        return source.read()


def build(destination: Path) -> str:
    entries = {name: _read_source(name) for name in FILES}
    version = tomllib.loads(entries['pyproject.toml'].decode('utf-8'))['project']['version']
    entries['MANIFEST.json'] = (json.dumps({
        'version': version, 'status': 'internal-source-candidate',
        'sha256': {name: sha256(data).hexdigest() for name, data in sorted(entries.items())},
    }, sort_keys=True, indent=2) + '\n').encode('utf-8')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(destination, flags, 0o600), 'wb') as target:
        with ZipFile(target, 'w', compression=ZIP_DEFLATED, compresslevel=9) as bundle:
            for name, data in sorted(entries.items()):
                info = ZipInfo(name, (2020, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                bundle.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return sha256(destination.read_bytes()).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(build(args.output))
