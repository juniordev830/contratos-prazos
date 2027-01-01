"""Read-only, filtered reports for JSON consumers and spreadsheet users."""
from __future__ import annotations

import csv
import io
import json
from datetime import date

from .records import ContractRecord, contract_status, search_contracts


# Unicode Bidi_Control: expose directional overrides/isolates in human-readable
# outputs without changing stored text or ordinary multilingual characters.
_BIDI_ESCAPES = {code: f"\\u{code:04x}" for code in (
    0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A),
)}


# CSV notes may contain legacy controls which are valid in the lossless JSON
# catalog, but NUL and terminal control bytes are unsafe during display/import.
# Keep ordinary tab/CR/LF for multiline CSV cells and escape other controls.
_VISIBLE_ESCAPES = {
    **_BIDI_ESCAPES,
    **{code: f"\\u{code:04x}" for code in (
        *range(0x20), *range(0x7F, 0xA0), 0x2028, 0x2029,
    ) if code not in (0x09, 0x0A, 0x0D)},
}


def visible_text(value: str) -> str:
    return value.translate(_VISIBLE_ESCAPES)


def _spreadsheet_formula_prefix(value: str) -> bool:
    # Some importers trim whitespace or a leading BOM before interpreting cells.
    # Check the first significant character without changing the text itself.
    if value.startswith(("\t", "\r", "\n")):
        return True
    for char in value:
        if char.isspace() or char == "\ufeff":
            continue
        return char in "=+-@"
    return False


def export_contracts(
    records: list[ContractRecord], today: date, *, format: str = "json",
    status: str = "all", query: str = "", days: int = 30,
    started_only: bool = False, expires_between: tuple[date, date] | None = None,
    started_between: tuple[date, date] | None = None,
    overlaps: tuple[date, date] | None = None,
    omit_notes: bool = False, omit_counterparty: bool = False, sort_by: str = "expiration",
    omit_amount: bool = False,
) -> str:
    if format not in ("json", "csv"):
        raise ValueError("formato deve ser json ou csv")
    selected = search_contracts(
        records, today, status=status, query=query, days=days, started_only=started_only,
        expires_between=expires_between, started_between=started_between, overlaps=overlaps, sort_by=sort_by,
    )
    rows = [dict(item.to_dict(), status=contract_status(item, today, days)) for item in selected]
    omitted = {field for field, omit in (("notes", omit_notes), ("counterparty", omit_counterparty),
                                          ("amount_cents", omit_amount)) if omit}
    for row in rows:
        for field in omitted:
            del row[field]
    if format == "json":
        filters: dict[str, str | int | bool | list[str]] = {"as_of": today.isoformat(), "alert_days": days}
        if started_only:
            filters["started_only"] = True
        if expires_between is not None:
            filters["expires_between"] = [bound.isoformat() for bound in expires_between]
        if started_between is not None:
            filters["started_between"] = [bound.isoformat() for bound in started_between]
        if overlaps is not None:
            filters["overlaps"] = [bound.isoformat() for bound in overlaps]
        # Escape actual presentation controls in the serialized JSON, not in
        # the original values. The encoder already handles C0; translating the
        # remaining characters leaves structure and literal escape text intact.
        document = json.dumps({**filters, "contracts": rows}, ensure_ascii=False, indent=2)
        return visible_text(document) + "\n"

    fields = ("id", "title", "counterparty", "started_on", "expires_on",
              "amount_cents", "renewal_days", "renewal_count", "notes", "status")
    fields = tuple(field for field in fields if field not in omitted)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        # Quoting alone does not stop spreadsheet formula evaluation. Preserve
        # numeric values, but export formula-like user text as literal text.
        safe = {}
        for key, value in row.items():
            if isinstance(value, str):
                value = visible_text(value)
                if _spreadsheet_formula_prefix(value):
                    value = "'" + value
            safe[key] = value
        writer.writerow(safe)
    return output.getvalue()
