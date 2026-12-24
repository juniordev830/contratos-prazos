"""Measure a local synthetic write/read/summary/backup flow; no real data."""
from datetime import date
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from contratos_prazos.records import ContractRecord, registry_summary
from contratos_prazos.storage import backup_contracts, load_contracts, save_contracts


def main() -> None:
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for count in (100, 1000, 3000):
            records = [ContractRecord(id=f'demo-{i}', title='Contrato fictício',
                       counterparty='Empresa fictícia', started_on=date(2040, 1, 1),
                       expires_on=date(2040, 12, 31), amount_cents=100) for i in range(count)]
            samples = []
            for attempt in range(5):
                path = root / 'catalog.json'
                copy = root / f'copy-{count}-{attempt}.json'
                start = perf_counter()
                save_contracts(records, path)
                loaded = load_contracts(path)
                registry_summary(loaded, date(2040, 12, 1))
                backup_contracts(copy, path)
                samples.append(1000 * (perf_counter() - start))
                assert len(loaded) == count and copy.read_bytes() == path.read_bytes()
            print(f'{count}: {path.stat().st_size} bytes, mediana {median(samples):.2f} ms (5 execuções)')


if __name__ == '__main__':
    main()
