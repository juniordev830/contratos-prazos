import json
from datetime import date

import pytest

from contratos_prazos.records import ContractRecord, renew_contract
from contratos_prazos.storage import load_contracts, save_contracts, update_contracts


def example():
    return ContractRecord(
        id="first",
        title="Aluguel demonstrativo",
        counterparty="Cliente Fictício",
        started_on=date(2026, 1, 1),
        expires_on=date(2026, 12, 31),
        amount_cents=12_500,
        renewal_days=30,
        notes="Exemplo sem dados reais",
    )


def test_missing_file_yields_empty_registry(tmp_path):
    assert load_contracts(tmp_path / "missing.json") == []


def test_save_and_reload_versioned_file(tmp_path):
    file = tmp_path / "private" / "contracts.json"
    assert save_contracts([example()], file) == 1
    data = json.loads(file.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["contracts"][0]["id"] == "first"
    assert load_contracts(file) == [example()]
    assert save_contracts([], file) == 0
    assert load_contracts(file) == []


def test_invalid_new_data_keeps_original_file(tmp_path):
    file = tmp_path / "contracts.json"
    save_contracts([example()], file)
    previous = file.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        save_contracts([example(), example()], file)
    assert file.read_text(encoding="utf-8") == previous


def test_rejects_unsupported_or_corrupt_json(tmp_path):
    file = tmp_path / "contracts.json"
    for data in (
        "{invalid",
        '{"version":2,"contracts":[]}',
        '{"version":1,"contracts":"bad"}',
    ):
        file.write_text(data, encoding="utf-8")
        with pytest.raises(ValueError):
            load_contracts(file)


def test_rejects_invalid_contract_in_json(tmp_path):
    file = tmp_path / "contracts.json"
    document = {"version": 1, "contracts": [{**example().to_dict(), "amount_cents": -1}]}
    file.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError):
        load_contracts(file)


def test_refuses_unknown_catalog_fields_without_replacing_original(tmp_path):
    file = tmp_path / "contracts.json"
    original = json.dumps({
        "version": 1,
        "contracts": [example().to_dict()],
        "metadata": {"origem": "migração fictícia"},
    }, ensure_ascii=False).encode("utf-8")
    file.write_bytes(original)

    with pytest.raises(ValueError, match="campos desconhecidos no catálogo"):
        update_contracts(lambda entries: renew_contract(entries, "first"), file)

    assert file.read_bytes() == original
