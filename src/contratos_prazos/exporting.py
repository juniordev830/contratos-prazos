"""Read-only, filtered reports for JSON consumers and spreadsheet users."""
from __future__ import annotations

import csv
import io
import json
from datetime import date

from .records import ContractRecord, contract_status, search_contracts


def export_contracts(
    records: list[ContractRecord], today: date, *, format: str = "json",
    status: str = "all", query: str = "", days: int = 30,
    started_only: bool = False, expires_between: tuple[date, date] | None = None,
    omit_notes: bool = False, omit_counterparty: bool = False, sort_by: str = "expiration",
    omit_amount: bool = False,
) -> str:
    if format not in ("json", "csv"):
        raise ValueError("formato deve ser json ou csv")
    selected = search_contracts(
        records, today, status=status, query=query, days=days, started_only=started_only,
        expires_between=expires_between, sort_by=sort_by,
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
        return json.dumps({**filters, "contracts": rows}, ensure_ascii=False, indent=2) + "\n"

    fields = ("id", "title", "counterparty", "started_on", "expires_on",
              "amount_cents", "renewal_days", "renewal_count", "notes", "status")
    fields = tuple(field for field in fields if field not in omitted)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        # Quoting alone does not stop spreadsheet formula evaluation. Preserve
        # numeric values, but export formula-like user text as literal text.
        safe = {
            key: "'" + value if isinstance(value, str) and
            (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")))
            else value for key, value in row.items()
        }
        writer.writerow(safe)
    return output.getvalue()
