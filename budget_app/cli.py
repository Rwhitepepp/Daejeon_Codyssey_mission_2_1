import argparse
from pathlib import Path
from typing import Iterator

from .decorators import handle_cli_errors
from .exceptions import BudgetAppError
from .models import Transaction
from .service import BudgetService


def add_data_dir_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--data-dir",
        default=None,
        help="데이터 저장 폴더 (기본: ./data)",
    )


def iter_limited(transactions: Iterator[Transaction], limit: int) -> Iterator[Transaction]:
    for index, tx in enumerate(transactions):
        if index >= limit:
            break
        yield tx


@handle_cli_errors
def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m budget_app",
        description="데이터가 안전하게 분리 저장되는 콘솔 가계부",
    )
    add_data_dir_option(parser)
    sub = parser.add_subparsers(dest="command", required=True)

    add_parser = sub.add_parser("add", help="거래 내역 대화형 추가")
    add_data_dir_option(add_parser)

    list_parser = sub.add_parser("list", help="최신순 거래 목록 조회")
    list_parser.add_argument("--limit", type=int, default=20)
    add_data_dir_option(list_parser)

    search_parser = sub.add_parser("search", help="조건별 거래 검색")
    search_parser.add_argument("--from", dest="date_from")
    search_parser.add_argument("--to", dest="date_to")
    search_parser.add_argument("--category")
    search_parser.add_argument("--type", dest="tx_type")
    search_parser.add_argument("--q")
    search_parser.add_argument("--tag")
    add_data_dir_option(search_parser)

    summary_parser = sub.add_parser("summary", help="월별 요약 및 지출 TOP N")
    summary_parser.add_argument("--month", required=True)
    summary_parser.add_argument("--top", type=int, default=5)
    add_data_dir_option(summary_parser)

    budget_parser = sub.add_parser("budget", help="예산 설정 및 월별 경고")
    budget_sub = budget_parser.add_subparsers(dest="budget_command")
    budget_set = budget_sub.add_parser("set", help="카테고리 월 예산 설정")
    budget_set.add_argument("--month", required=True)
    budget_set.add_argument("--category", required=True)
    budget_set.add_argument("--amount", required=True)
    add_data_dir_option(budget_set)
    budget_status = budget_sub.add_parser("status", help="예산 사용 현황 조회")
    budget_status.add_argument("--month", required=True)
    add_data_dir_option(budget_status)
    budget_parser.add_argument("--month")
    budget_parser.add_argument("--category")
    budget_parser.add_argument("--amount")
    budget_parser.add_argument("--set", action="store_true")
    add_data_dir_option(budget_parser)

    category_parser = sub.add_parser("category", help="카테고리 추가/목록/삭제")
    category_sub = category_parser.add_subparsers(dest="category_command")
    category_add = category_sub.add_parser("add", help="카테고리 추가")
    category_add.add_argument("--name", required=True)
    add_data_dir_option(category_add)
    category_list = category_sub.add_parser("list", help="카테고리 목록")
    add_data_dir_option(category_list)
    category_delete = category_sub.add_parser("delete", help="카테고리 삭제")
    category_delete.add_argument("--name", required=True)
    add_data_dir_option(category_delete)
    category_parser.add_argument("--add")
    category_parser.add_argument("--delete")
    category_parser.add_argument("--list", action="store_true")
    add_data_dir_option(category_parser)

    update_parser = sub.add_parser("update", help="거래 내역 옵션 방식 수정")
    update_parser.add_argument("--id", required=True)
    update_parser.add_argument("--date")
    update_parser.add_argument("--type", dest="tx_type")
    update_parser.add_argument("--category")
    update_parser.add_argument("--amount")
    update_parser.add_argument("--memo")
    update_parser.add_argument("--tag", "--tags", dest="tags")
    add_data_dir_option(update_parser)

    delete_parser = sub.add_parser("delete", help="거래 내역 삭제")
    delete_parser.add_argument("--id", required=True)
    add_data_dir_option(delete_parser)

    import_parser = sub.add_parser("import", help="CSV 가져오기")
    import_parser.add_argument("--file", required=True)
    add_data_dir_option(import_parser)

    export_parser = sub.add_parser("export", help="CSV 내보내기")
    export_parser.add_argument("--file", required=True)
    add_data_dir_option(export_parser)

    args = parser.parse_args()
    data_dir = args.data_dir or "data"
    svc = BudgetService(Path(data_dir))

    if args.command == "add":
        date = input("날짜(YYYY-MM-DD): ").strip()
        tx_type = input("타입(income/expense): ").strip()
        category = input("카테고리: ").strip()
        amount = input("금액(양수): ").strip()
        memo = input("메모(선택): ").strip()
        tags_raw = input("태그(쉼표로 구분, 없으면 엔터): ").strip()
        tags = [tag.strip() for tag in tags_raw.split(",") if tag.strip()]
        tx = svc.add_transaction(date, tx_type, category, amount, memo, tags)
        print(f"[저장 완료] id={tx.id}")

    elif args.command == "list":
        if args.limit < 1:
            raise BudgetAppError(
                "--limit은 1 이상의 정수여야 합니다.",
                "예: python -m budget_app list --limit 20",
            )
        rows = sorted(
            svc.tx_repo.iter_all(),
            key=lambda tx: (tx.date, tx.id),
            reverse=True,
        )
        for tx in rows[:args.limit]:
            print(
                f"{tx.id} | {tx.date} | {tx.type:<7} | "
                f"{tx.category} | {tx.amount} | {tx.memo}"
            )

    elif args.command == "search":
        found = False
        for tx in svc.iter_search(
            args.date_from,
            args.date_to,
            args.category,
            args.tx_type,
            args.q,
            args.tag,
        ):
            found = True
            print(
                f"{tx.id} | {tx.date} | {tx.type:<7} | "
                f"{tx.category} | {tx.amount} | {tx.memo} | tags={','.join(tx.tags)}"
            )
        if not found:
            print("[검색 결과] 조건에 맞는 거래가 없습니다.")

    elif args.command == "summary":
        summary = svc.get_summary(args.month, args.top)
        if summary["count"] == 0:
            print(f"[요약] {args.month} 거래 내역이 없습니다.")
        else:
            print(
                f"[요약] {args.month} | 건수={summary['count']} "
                f"| 수입={summary['income']} | 지출={summary['expense']} "
                f"| 잔액={summary['balance']}"
            )
            print("[지출 TOP]")
            for category, amount in summary["top_categories"]:
                print(f"- {category}: {amount}")

    elif args.command == "budget":
        budget_dir = getattr(args, "data_dir", None) or data_dir
        if getattr(args, "budget_command", None) == "set":
            svc.set_budget(args.month, args.category, args.amount)
            print(f"[예산 설정 완료] {args.month} | {args.category} | {args.amount}")
        elif getattr(args, "budget_command", None) == "status":
            statuses = svc.get_budget_status(args.month)
            if not statuses:
                print(f"[예산] {args.month} 설정된 예산이 없습니다.")
            for status in statuses:
                warning = " [경고: 초과]" if int(status["remaining"]) < 0 else ""
                print(
                    f"{status['category']} | 한도={status['limit']} "
                    f"| 사용={status['used']} | 잔액={status['remaining']} "
                    f"| 사용률={status['percent']}%{warning}"
                )
        elif args.set:
            if not args.month or not args.category or args.amount is None:
                raise BudgetAppError(
                    "예산 설정에는 --month, --category, --amount가 필요합니다.",
                    "예: python -m budget_app budget --set --month 2026-01 --category food --amount 300000",
                )
            svc.set_budget(args.month, args.category, args.amount)
            print(f"[예산 설정 완료] {args.month} | {args.category} | {args.amount}")
        else:
            if not args.month:
                raise BudgetAppError(
                    "예산 조회에는 --month이 필요합니다.",
                    "예: python -m budget_app budget --month 2026-01",
                )
            statuses = svc.get_budget_status(args.month)
            if not statuses:
                print(f"[예산] {args.month} 설정된 예산이 없습니다.")
            for status in statuses:
                warning = " [경고: 초과]" if int(status["remaining"]) < 0 else ""
                print(
                    f"{status['category']} | 한도={status['limit']} "
                    f"| 사용={status['used']} | 잔액={status['remaining']} "
                    f"| 사용률={status['percent']}%{warning}"
                )

    elif args.command == "category":
        if getattr(args, "category_command", None) == "add":
            svc.add_category(args.name)
            print(f"[카테고리 추가 완료] {args.name}")
        elif getattr(args, "category_command", None) == "delete":
            svc.delete_category(args.name)
            print(f"[카테고리 삭제 완료] {args.name}")
        elif getattr(args, "category_command", None) == "list":
            print("[카테고리]")
            for name in svc.cat_store.load():
                print(f"- {name}")
        elif args.add:
            svc.add_category(args.add)
            print(f"[카테고리 추가 완료] {args.add}")
        elif args.delete:
            svc.delete_category(args.delete)
            print(f"[카테고리 삭제 완료] {args.delete}")
        else:
            print("[카테고리]")
            for name in svc.cat_store.load():
                print(f"- {name}")

    elif args.command == "update":
        tags = None
        if args.tags:
            tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
        tx = svc.update_transaction(
            args.id,
            date=args.date,
            tx_type=args.tx_type,
            category=args.category,
            amount=args.amount,
            memo=args.memo,
            tags=tags,
        )
        print(f"[수정 완료] id={tx.id}")

    elif args.command == "delete":
        svc.delete_transaction(args.id)
        print(f"[삭제 완료] id={args.id}")

    elif args.command == "import":
        count = svc.import_csv(Path(args.file))
        print(f"[가져오기 완료] {count}건")

    elif args.command == "export":
        count = svc.export_csv(Path(args.file))
        print(f"[내보내기 완료] {count}건 | {args.file}")

    return 0
