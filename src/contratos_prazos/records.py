"""Immutable contract records with strict input validation."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
import re
from typing import Mapping, Any
from unicodedata import normalize

MAX_RECORDS = 3000
_ID = re.compile(r"^[A-Za-z0-9_-]{1,50}$")


def _validate_id(value: str) -> None:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("id inválido")


def _check_utf8(text: str, label: str) -> None:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"{label} contém caractere Unicode incompleto") from None


def parse_date(value: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("data deve estar em AAAA-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("data de calendário inválida") from error


@dataclass(frozen=True, slots=True)
class ContractRecord:
    id: str
    title: str
    counterparty: str
    started_on: date
    expires_on: date
    amount_cents: int = 0
    renewal_days: int = 0
    renewal_count: int = 0
    notes: str = ""

    def __post_init__(self) -> None:
        _validate_id(self.id)
        for name, text in (("título", self.title), ("contraparte", self.counterparty)):
            if not isinstance(text, str) or not text.strip() or len(text.strip()) > 160:
                raise ValueError(f"{name} inválido")
            if any(ord(char) < 32 or 0x7F <= ord(char) <= 0x9F or char in "\u2028\u2029" for char in text):
                raise ValueError(f"{name} contém caracteres de controle ou separadores de linha")
            _check_utf8(text, name)
        if type(self.started_on) is not date or type(self.expires_on) is not date:
            raise ValueError("datas precisam ser instâncias date")
        if self.expires_on < self.started_on:
            raise ValueError("vencimento anterior ao início")
        if type(self.amount_cents) is not int or not 0 <= self.amount_cents <= 100_000_000_000:
            raise ValueError("valor em centavos fora do limite")
        if type(self.renewal_days) is not int or not 0 <= self.renewal_days <= 3650:
            raise ValueError("prazo de renovação inválido")
        if type(self.renewal_count) is not int or not 0 <= self.renewal_count <= 1000:
            raise ValueError("contagem de renovações inválida")
        if not isinstance(self.notes, str) or len(self.notes) > 1000:
            raise ValueError("observações inválidas")
        _check_utf8(self.notes, "observações")
        object.__setattr__(self, "title", self.title.strip())
        object.__setattr__(self, "counterparty", self.counterparty.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "counterparty": self.counterparty,
            "started_on": self.started_on.isoformat(),
            "expires_on": self.expires_on.isoformat(),
            "amount_cents": self.amount_cents,
            "renewal_days": self.renewal_days,
            "renewal_count": self.renewal_count,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ContractRecord":
        if not isinstance(payload, Mapping):
            raise ValueError("registro precisa ser objeto JSON")
        expected = {
            "id", "title", "counterparty", "started_on", "expires_on",
            "amount_cents", "renewal_days", "renewal_count", "notes",
        }
        if set(payload) - expected:
            raise ValueError("campos desconhecidos no contrato")
        required = {"id", "title", "counterparty", "started_on", "expires_on"}
        missing = required - set(payload)
        if missing:
            raise ValueError("campos obrigatórios ausentes: " + ", ".join(sorted(missing)))
        values = dict(payload)
        values["started_on"] = parse_date(values["started_on"])
        values["expires_on"] = parse_date(values["expires_on"])
        return cls(**values)


def validate_registry(records: list[ContractRecord]) -> list[ContractRecord]:
    if not isinstance(records, list) or len(records) > MAX_RECORDS:
        raise ValueError("registro deve ser lista com até 3000 contratos")
    seen: set[str] = set()
    for item in records:
        if not isinstance(item, ContractRecord):
            raise ValueError("registro contém contrato inválido")
        if item.id in seen:
            raise ValueError("identificador duplicado: " + item.id)
        seen.add(item.id)
    return list(records)


def add_contract(records: list[ContractRecord], new: ContractRecord) -> list[ContractRecord]:
    existing = validate_registry(records)
    if len(existing) >= MAX_RECORDS:
        raise ValueError("limite de contratos atingido")
    return validate_registry([*existing, new])


def _check_expected_expiration(
    target: ContractRecord, expected_expiration: date | None, action: str,
) -> None:
    if expected_expiration is not None:
        if type(expected_expiration) is not date:
            raise ValueError("vencimento esperado deve ser uma data")
        if target.expires_on != expected_expiration:
            raise ValueError(
                f"vencimento esperado {expected_expiration}, mas o atual é {target.expires_on}; "
                f"confira o contrato antes de {action}"
            )


def remove_contract(
    records: list[ContractRecord], contract_id: str, *, expected_expiration: date | None = None,
) -> list[ContractRecord]:
    _validate_id(contract_id)
    existing = validate_registry(records)
    target = next((item for item in existing if item.id == contract_id), None)
    if target is None:
        raise KeyError("contrato não encontrado: " + contract_id)
    _check_expected_expiration(target, expected_expiration, "excluir")
    return [item for item in existing if item.id != contract_id]


def renew_contract(
    records: list[ContractRecord], contract_id: str, days: int | None = None, *,
    expected_expiration: date | None = None,
) -> list[ContractRecord]:
    _validate_id(contract_id)
    existing = validate_registry(records)
    target = next((item for item in existing if item.id == contract_id), None)
    if target is None:
        raise KeyError("contrato não encontrado: " + contract_id)
    _check_expected_expiration(target, expected_expiration, "renovar")
    renewal_days = target.renewal_days if days is None else days
    if type(renewal_days) is not int or not 1 <= renewal_days <= 3650:
        raise ValueError("renovação precisa de 1 a 3650 dias")
    try:
        new_expiration = target.expires_on + timedelta(days=renewal_days)
    except OverflowError as error:
        raise ValueError("vencimento fora do calendário permitido") from error
    new = replace(
        target, expires_on=new_expiration, renewal_count=target.renewal_count + 1,
    )
    return [new if item.id == contract_id else item for item in existing]


def contract_status(item: ContractRecord, today: date, days: int = 30) -> str:
    if type(today) is not date:
        raise ValueError("data de referência inválida")
    if type(days) is not int or not 0 <= days <= 3650:
        raise ValueError("janela de alerta fora do limite")
    remaining = (item.expires_on - today).days
    return "expired" if remaining < 0 else "due" if remaining <= days else "active"


def _search_key(text: str) -> str:
    # Normalize before and after folding; never rewrite original contract fields.
    return normalize("NFC", normalize("NFD", text).casefold())


def search_contracts(
    records: list[ContractRecord], today: date, *,
    status: str = "all", query: str = "", days: int = 30,
    started_only: bool = False, expires_between: tuple[date, date] | None = None,
    started_between: tuple[date, date] | None = None,
    overlaps: tuple[date, date] | None = None,
    sort_by: str = "expiration",
) -> list[ContractRecord]:
    if sort_by not in ("expiration", "amount-desc"):
        raise ValueError("ordenação inválida")
    if status not in ("all", "expired", "due", "active"):
        raise ValueError("status inválido")
    if not isinstance(query, str) or len(query) > 120:
        raise ValueError("busca inválida")
    # Validar antes de filtrar: uma lista vazia não pode mascarar entradas ruins.
    if type(today) is not date:
        raise ValueError("data de referência inválida")
    if type(days) is not int or not 0 <= days <= 3650:
        raise ValueError("janela de alerta fora do limite")
    if type(started_only) is not bool:
        raise ValueError("filtro de início precisa ser booleano")
    if expires_between is not None:
        if (not isinstance(expires_between, tuple) or len(expires_between) != 2
                or any(type(bound) is not date for bound in expires_between)):
            raise ValueError("intervalo de vencimentos deve conter duas datas")
        if expires_between[0] > expires_between[1]:
            raise ValueError("vencimento inicial posterior ao final")
    if started_between is not None:
        if (not isinstance(started_between, tuple) or len(started_between) != 2
                or any(type(bound) is not date for bound in started_between)):
            raise ValueError("intervalo de início deve conter duas datas")
        if started_between[0] > started_between[1]:
            raise ValueError("data de início inicial posterior à final")
    if overlaps is not None:
        if (not isinstance(overlaps, tuple) or len(overlaps) != 2
                or any(type(bound) is not date for bound in overlaps)):
            raise ValueError("intervalo de sobreposição deve conter duas datas")
        if overlaps[0] > overlaps[1]:
            raise ValueError("intervalo de sobreposição invertido")
    words = _search_key(query.strip())
    return sorted(
        (
            item for item in validate_registry(records)
            if (not started_only or item.started_on <= today)
            and (started_between is None or started_between[0] <= item.started_on <= started_between[1])
            and (overlaps is None or (item.started_on <= overlaps[1] and item.expires_on >= overlaps[0]))
            and (expires_between is None or expires_between[0] <= item.expires_on <= expires_between[1])
            and (status == "all" or contract_status(item, today, days) == status)
            and (not words or any(
                words in _search_key(value)
                for value in (item.title, item.counterparty, item.id)
            ))
        ),
        key=lambda item: (
            -item.amount_cents if sort_by == "amount-desc" else 0, item.expires_on, item.id
        ),
    )


def registry_summary(
    records: list[ContractRecord], today: date, *, days: int = 30, query: str = "",
    status: str = "all",
    started_only: bool = False, expires_between: tuple[date, date] | None = None,
    started_between: tuple[date, date] | None = None,
    overlaps: tuple[date, date] | None = None,
) -> dict[str, Any]:
    entries = search_contracts(
        records, today, days=days, query=query, status=status, started_only=started_only, expires_between=expires_between,
        started_between=started_between, overlaps=overlaps,
    )
    counts = dict.fromkeys(("expired", "due", "active"), 0)
    for item in entries:
        counts[contract_status(item, today, days)] += 1
    return {
        "total": len(entries),
        **counts,
        "amount_cents": sum(item.amount_cents for item in entries),
        "next_expiration": next(
            (item.expires_on.isoformat() for item in entries if item.expires_on >= today),
            None,
        ),
        "renewals": sum(item.renewal_count for item in entries),
    }
