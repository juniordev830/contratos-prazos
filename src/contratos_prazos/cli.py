"""Read-only queries and explicit local changes to contract deadlines."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import sys

from .records import (
    ContractRecord, parse_date, add_contract, remove_contract,
    renew_contract, search_contracts, contract_status, registry_summary,
)
from .storage import backup_contracts, encode_catalog, load_contracts, update_contracts, validate_catalog_file
from .exporting import export_contracts, visible_text


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="contratos-prazos",
        description="Gerencie vencimentos contratuais em um arquivo JSON local.",
    )
    root.add_argument("--data", type=Path, default=None, help="caminho do arquivo JSON local")
    actions = root.add_subparsers(dest="command")

    add = actions.add_parser("add", help="cadastrar contrato")
    add.add_argument("id")
    add.add_argument("title")
    add.add_argument("counterparty")
    add.add_argument("started_on", help="AAAA-MM-DD")
    add.add_argument("expires_on", help="AAAA-MM-DD")
    add.add_argument("amount_cents", type=int)
    add.add_argument("--renewal-days", type=int, default=0)
    add.add_argument("--notes", default="")

    listing = actions.add_parser("list", help="listar e filtrar contratos")
    listing.add_argument("--status", choices=("all", "expired", "due", "active"), default="all")
    listing.add_argument("--days", type=int, default=30)
    listing.add_argument("--query", default="")
    listing.add_argument("--sort-by", choices=("expiration", "amount-desc"), default="expiration",
                         help="ordenar por vencimento ou do maior para o menor valor")
    listing.add_argument("--as-of", default=None, metavar="AAAA-MM-DD",
                         help="data de referência reproduzível para a consulta")

    export = actions.add_parser("export", help="exportar consulta sem modificar o registro")
    export.add_argument("--omit-counterparty", action="store_true", help="omitir a contraparte do relatório")
    export.add_argument("--omit-notes", action="store_true", help="omitir anotações do relatório")
    export.add_argument("--omit-amount", action="store_true", help="omitir os valores dos contratos")
    export.add_argument("--format", choices=("json", "csv"), default="json")
    export.add_argument("--status", choices=("all", "expired", "due", "active"), default="all")
    export.add_argument("--days", type=int, default=30)
    export.add_argument("--query", default="")
    export.add_argument("--sort-by", choices=("expiration", "amount-desc"), default="expiration",
                        help="ordenar por vencimento ou do maior para o menor valor")
    export.add_argument("--as-of", default=None, metavar="AAAA-MM-DD")

    actions.add_parser("validate", help="validar arquivo existente sem copiar ou modificar")

    backup = actions.add_parser("backup", help="criar cópia verificada do catálogo sem sobrescrever")
    backup.add_argument("destination", type=Path, metavar="DESTINO")

    renew = actions.add_parser("renew", help="registrar renovação")
    renew.add_argument("id")
    renew.add_argument("--days", type=int, default=None)
    renew.add_argument("--if-expires-on", metavar="AAAA-MM-DD",
                       help="só renovar se o vencimento atual for esta data")
    renew.add_argument("--dry-run", action="store_true",
                       help="simular renovação sem alterar o arquivo JSON")

    remove = actions.add_parser("remove", help="excluir um contrato")
    remove.add_argument("id")
    remove.add_argument("--if-expires-on", metavar="AAAA-MM-DD",
                        help="excluir apenas se o vencimento atual ainda for esta data")

    remove.add_argument("--dry-run", action="store_true",
                        help="conferir a exclusão sem modificar o catálogo")

    summary = actions.add_parser("summary", help="relatório consolidado")
    summary.add_argument("--query", default="", help="filtrar por título, contraparte ou ID")
    summary.add_argument("--status", choices=("all", "expired", "due", "active"), default="all",
                         help="consolidar somente contratos do status escolhido")
    summary.add_argument("--days", type=int, default=30,
                         help="janela de alerta de 0 a 3650 dias (padrão: 30)")
    summary.add_argument("--as-of", default=None, metavar="AAAA-MM-DD",
                         help="data de referência reproduzível para o relatório")
    summary.add_argument("--omit-amount", action="store_true", help="omitir o total em centavos")
    summary_format = summary.add_mutually_exclusive_group()
    summary_format.add_argument("--json", action="store_true",
                                help="exportar apenas o resumo consolidado em JSON")
    summary_format.add_argument("--counts-only", action="store_true",
                                help="exportar somente contagens em JSON, sem datas ou valores")
    summary_format.add_argument("--by-month-json", action="store_true",
                         help="exportar somente a contagem de vencimentos por mês em JSON")
    for action in (listing, export, summary):
        action.add_argument("--only-started", action="store_true", dest="started_only",
                            help="incluir somente contratos iniciados na data de referência ou antes")
        action.add_argument("--expires-between", nargs=2, type=parse_date,
                            metavar=("INÍCIO", "FIM"), help="intervalo inclusivo de vencimentos (AAAA-MM-DD)")
        action.add_argument("--begins-between", dest="started_between", nargs=2, type=parse_date,
                            metavar=("INÍCIO", "FIM"), help="intervalo inclusivo de início (AAAA-MM-DD)")
        action.add_argument("--overlaps", nargs=2, type=parse_date,
                            metavar=("INÍCIO", "FIM"), help="intervalo que toca ou cruza o prazo cadastrado (inclusive)")
    return root


def main(argv: list[str] | None = None) -> int:
    root = parser()
    args = root.parse_args(argv)
    if args.command is None:
        root.print_help()
        return 0
    try:
        today = (parse_date(args.as_of)
                 if args.command in ("list", "summary", "export") and args.as_of is not None
                 else date.today())
        read_only = args.command in ("list", "summary", "export") or (
            args.command in ("renew", "remove") and args.dry_run
        )
        period = getattr(args, "expires_between", None)
        expires_between = (period[0], period[1]) if period is not None else None
        start_period = getattr(args, "started_between", None)
        started_between = tuple(start_period) if start_period is not None else None
        overlap_period = getattr(args, "overlaps", None)
        overlaps = tuple(overlap_period) if overlap_period is not None else None
        entries = load_contracts(args.data) if read_only else []
        if args.command == "add":
            item = ContractRecord(
                id=args.id,
                title=args.title,
                counterparty=args.counterparty,
                started_on=parse_date(args.started_on),
                expires_on=parse_date(args.expires_on),
                amount_cents=args.amount_cents,
                renewal_days=args.renewal_days,
                notes=args.notes,
            )
            count = len(update_contracts(lambda entries: add_contract(entries, item), args.data))
            print(f"Contrato cadastrado: {item.id} (total: {count})")
        elif args.command == "validate":
            count = validate_catalog_file(args.data)
            print(f"Catálogo válido (contratos: {count})")
        elif args.command == "backup":
            count = backup_contracts(args.destination, args.data)
            print(f"Cópia criada (contratos: {count})")
        elif args.command == "renew":
            expected = parse_date(args.if_expires_on) if args.if_expires_on is not None else None

            def renew(entries):
                return renew_contract(entries, args.id, args.days, expected_expiration=expected)

            updated = renew(entries) if args.dry_run else update_contracts(renew, args.data)
            item = next(item for item in updated if item.id == args.id)
            if args.dry_run:
                encode_catalog(updated)
                original = next(item for item in entries if item.id == args.id)
                print(
                    f"Simulação sem gravação: {item.id}; "
                    f"vencimento atual {original.expires_on}; "
                    f"novo vencimento {item.expires_on}; "
                    f"renovações: {original.renewal_count} -> {item.renewal_count}"
                )
            else:
                print(f"Renovação registrada: {item.id}; novo vencimento {item.expires_on}")
        elif args.command == "remove":
            expected = parse_date(args.if_expires_on) if args.if_expires_on is not None else None
            def remove(entries):
                return remove_contract(entries, args.id, expected_expiration=expected)

            if args.dry_run:
                remaining = remove(entries)
                encode_catalog(remaining)
                print(f"Simulação sem gravação: {args.id} seria excluído; "
                      f"contratos restantes: {len(remaining)}")
            else:
                update_contracts(remove, args.data)
                print(f"Contrato excluído: {args.id}")
        elif args.command == "list":
            selected = search_contracts(
                entries, today, status=args.status, query=args.query, days=args.days,
                started_only=args.started_only, expires_between=expires_between, started_between=started_between, overlaps=overlaps,
                sort_by=args.sort_by,
            )
            if not selected:
                print("Nenhum contrato encontrado.")
            for item in selected:
                status = contract_status(item, today, args.days)
                print(
                    f"{item.id} | {visible_text(item.title)} | {visible_text(item.counterparty)} | "
                    f"vencimento={item.expires_on} | status={status} | "
                    f"R$ {item.amount_cents // 100},{item.amount_cents % 100:02d}"
                )
        elif args.command == "export":
            report = export_contracts(entries, today, format=args.format,
                                      status=args.status, query=args.query, days=args.days,
                                      started_only=args.started_only, expires_between=expires_between, started_between=started_between, overlaps=overlaps,
                                      omit_notes=args.omit_notes, omit_counterparty=args.omit_counterparty,
                                      sort_by=args.sort_by, omit_amount=args.omit_amount)
            output = getattr(sys.stdout, "buffer", None)
            if output is not None:
                # Machine-readable exports use UTF-8 regardless of the console.
                # Writing bytes also preserves the CSV exporter's CRLF on Windows.
                sys.stdout.flush()
                output.write(report.encode("utf-8"))
            else:
                sys.stdout.write(report)
        elif args.command == "summary":
            if args.by_month_json:
                selected = search_contracts(
                    entries, today, days=args.days, query=args.query, status=args.status, started_only=args.started_only,
                    expires_between=expires_between, started_between=started_between, overlaps=overlaps,
                )
                counts = Counter(item.expires_on.isoformat()[:7] for item in selected)
                print(json.dumps([
                    {"month": month, "count": counts[month]} for month in sorted(counts)
                ]))
                return 0
            total = registry_summary(
                entries, today, days=args.days, query=args.query, status=args.status, started_only=args.started_only, expires_between=expires_between, started_between=started_between, overlaps=overlaps,
            )
            if args.counts_only:
                print(json.dumps({key: total[key] for key in ("total", "active", "due", "expired", "renewals")}))
                return 0
            if args.omit_amount:
                total.pop("amount_cents")
            if args.json:
                print(json.dumps(total))
                return 0
            print(f"Contratos: {total['total']}")
            print(f"Ativos: {total['active']}")
            print(f"A vencer: {total['due']}")
            print(f"Vencidos: {total['expired']}")
            print(f"Renovações registradas: {total['renewals']}")
            print(f"Próximo vencimento: {total['next_expiration'] or 'nenhum'}")
            if not args.omit_amount:
                print(f"Total em centavos: {total['amount_cents']}")
    except OSError:
        print("Erro: falha de acesso ou gravação de arquivo; confira caminho e permissões", file=sys.stderr)
        return 2
    except (ValueError, KeyError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    # A confirmação já pode vir depois de gravar o catálogo. Não confunda
    # uma limitação da codificação do terminal com falha do comando.
    sys.stdout.reconfigure(errors="backslashreplace")
    raise SystemExit(main())
