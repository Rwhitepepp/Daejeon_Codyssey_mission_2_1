import argparse
import sys
from pathlib import Path
from typing import Sequence

from .decorators import handle_cli_errors
from .exceptions import BudgetAppError
from .models import Transaction
from .service import BudgetService


class BudgetArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise BudgetAppError(
            f"명령행 인자가 올바르지 않습니다: {message}",
            "명령어 뒤에 --help를 입력해 사용 가능한 옵션을 확인하세요.",
        )


def add_data_dir_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--data-dir",
        default=argparse.SUPPRESS,
        help="데이터 저장 폴더 (기본: ./data)",
    )


def _format_transaction(transaction: Transaction) -> str:
    return (
        f"{transaction.id:<12} | {transaction.date} | {transaction.type:<7} | "
        f"{transaction.category:<12} | {transaction.amount:>10} | "
        f"{transaction.memo} | {','.join(transaction.tags)}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = BudgetArgumentParser(
        prog="python -m budget_app",
        description="데이터가 안전하게 분리 저장되는 콘솔 가계부",
    )
    add_data_dir_option(parser)
    subparsers = parser.add_subparsers(dest="command", required=True, parser_class=BudgetArgumentParser)

    add_parser = subparsers.add_parser("add", help="거래 내역 대화형 추가")
    add_data_dir_option(add_parser)

    list_parser = subparsers.add_parser("list", help="거래 목록 스트리밍 조회")
    list_parser.add_argument("--limit", type=int, default=20, help="최대 출력 건수 (기본: 20)")
    add_data_dir_option(list_parser)

    search_parser = subparsers.add_parser("search", help="조건별 거래 스트리밍 검색")
    search_parser.add_argument("--from", dest="date_from", help="검색 시작일 YYYY-MM-DD")
    search_parser.add_argument("--to", dest="date_to", help="검색 종료일 YYYY-MM-DD")
    search_parser.add_argument("--category", help="카테고리")
    search_parser.add_argument("--type", dest="tx_type", choices=("income", "expense"))
    search_parser.add_argument("--q", help="메모 또는 카테고리 검색어")
    search_parser.add_argument("--tag", help="태그")
    add_data_dir_option(search_parser)

    summary_parser = subparsers.add_parser("summary", help="월별 요약, 예산 사용률, 지출 TOP N")
    summary_parser.add_argument("--month", required=True, help="요약할 월 YYYY-MM")
    summary_parser.add_argument("--top", type=int, default=5, help="지출 카테고리 TOP N")
    add_data_dir_option(summary_parser)

    budget_parser = subparsers.add_parser("budget", help="월 예산 설정 및 조회")
    budget_commands = budget_parser.add_subparsers(
        dest="budget_command",
        required=True,
        parser_class=BudgetArgumentParser,
    )
    budget_set = budget_commands.add_parser("set", help="월 예산 설정")
    budget_set.add_argument("--month", required=True, help="예산 월 YYYY-MM")
    budget_set.add_argument("--amount", required=True, help="월 예산 (양의 정수)")
    add_data_dir_option(budget_set)
    budget_show = budget_commands.add_parser("show", help="월 예산과 사용 현황 조회")
    budget_show.add_argument("--month", required=True, help="조회할 월 YYYY-MM")
    add_data_dir_option(budget_show)

    category_parser = subparsers.add_parser("category", help="카테고리 관리")
    category_commands = category_parser.add_subparsers(
        dest="category_command",
        required=True,
        parser_class=BudgetArgumentParser,
    )
    category_add = category_commands.add_parser("add", help="카테고리 추가")
    category_add.add_argument("--name", required=True, help="카테고리명")
    add_data_dir_option(category_add)
    category_list = category_commands.add_parser("list", help="카테고리 목록")
    add_data_dir_option(category_list)
    category_remove = category_commands.add_parser("remove", help="카테고리 삭제")
    category_remove.add_argument("--name", required=True, help="삭제할 카테고리명")
    add_data_dir_option(category_remove)

    update_parser = subparsers.add_parser("update", help="거래 내역 수정 (옵션 방식)")
    update_parser.add_argument("--id", required=True, help="거래 ID")
    update_parser.add_argument("--date", help="새 날짜 YYYY-MM-DD")
    update_parser.add_argument("--type", dest="tx_type", choices=("income", "expense"))
    update_parser.add_argument("--category", help="새 카테고리")
    update_parser.add_argument("--amount", help="새 금액")
    update_parser.add_argument("--memo", help="새 메모")
    update_parser.add_argument("--tags", help="새 태그 (쉼표 구분, 빈 문자열은 태그 삭제)")
    add_data_dir_option(update_parser)

    delete_parser = subparsers.add_parser("delete", help="거래 내역 삭제")
    delete_parser.add_argument("--id", required=True, help="삭제할 거래 ID")
    add_data_dir_option(delete_parser)

    import_parser = subparsers.add_parser("import", help="CSV 거래 내역 가져오기")
    import_parser.add_argument("--from", dest="csv_file", required=True, help="가져올 CSV 파일")
    add_data_dir_option(import_parser)

    export_parser = subparsers.add_parser("export", help="조건에 맞는 거래를 CSV로 내보내기")
    export_parser.add_argument("--out", required=True, help="내보낼 CSV 파일")
    export_filter = export_parser.add_mutually_exclusive_group()
    export_filter.add_argument("--month", help="대상 월 YYYY-MM")
    export_filter.add_argument("--from", dest="date_from", help="시작일 YYYY-MM-DD ( --to와 함께 지정)")
    export_parser.add_argument("--to", dest="date_to", help="종료일 YYYY-MM-DD")
    add_data_dir_option(export_parser)

    backup_parser = subparsers.add_parser("backup", help="데이터 파일 백업")
    add_data_dir_option(backup_parser)
    return parser


def _print_summary(service: BudgetService, month: str, top: int) -> None:
    summary = service.get_summary(month, top)
    if summary["count"] == 0:
        print(f"데이터 없음: {month}")
        return

    print(
        f"[월별 요약] {month} | 거래 {summary['count']}건 | "
        f"총수입 {summary['income']}원 | 총지출 {summary['expense']}원 | "
        f"잔액 {summary['balance']}원"
    )
    budget = summary["budget"]
    if budget is None:
        print("[예산] 미설정")
    else:
        print(
            f"[예산] {budget}원 | 사용률 {summary['usage_percent']}%"
        )
        if summary["over_budget"]:
            print("[경고] 월 예산을 초과했습니다.")

    print(f"[지출 TOP {top}]")
    top_categories = summary["top_categories"]
    if not top_categories:
        print("- 지출 내역 없음")
    for category, amount in top_categories:
        print(f"- {category}: {amount}원")


@handle_cli_errors
def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    data_dir = Path(getattr(args, "data_dir", None) or "data")
    service = BudgetService(data_dir)

    if args.command == "add":
        date = input("날짜(YYYY-MM-DD): ").strip()
        tx_type = input("유형(income/expense): ").strip()
        category = input("카테고리: ").strip()
        amount = input("금액(양수 정수): ").strip()
        memo = input("메모(선택): ").strip()
        tags_raw = input("태그(쉼표 구분, 선택): ").strip()
        transaction = service.add_transaction(
            date,
            tx_type,
            category,
            amount,
            memo,
            [tag.strip() for tag in tags_raw.split(",") if tag.strip()],
        )
        print(f"[저장 완료] ID={transaction.id}")

    elif args.command == "list":
        for transaction in service.iter_list(args.limit):
            print(_format_transaction(transaction))

    elif args.command == "search":
        found = False
        for transaction in service.iter_search(
            date_from=args.date_from,
            date_to=args.date_to,
            category=args.category,
            tx_type=args.tx_type,
            query=args.q,
            tag=args.tag,
        ):
            found = True
            print(_format_transaction(transaction))
        if not found:
            print("[검색 결과] 조건에 맞는 거래가 없습니다.")

    elif args.command == "summary":
        _print_summary(service, args.month, args.top)

    elif args.command == "budget":
        if args.budget_command == "set":
            amount = service.set_budget(args.month, args.amount)
            print(f"[예산 설정 완료] {args.month} | {amount}원")
        else:
            _print_summary(service, args.month, 5)

    elif args.command == "category":
        if args.category_command == "add":
            service.add_category(args.name)
            print(f"[카테고리 추가 완료] {args.name}")
        elif args.category_command == "remove":
            service.remove_category(args.name)
            print(f"[카테고리 삭제 완료] {args.name}")
        else:
            print("[카테고리]")
            for name in service.cat_store.load():
                print(f"- {name}")

    elif args.command == "update":
        transaction = service.update_transaction(
            args.id,
            date=args.date,
            tx_type=args.tx_type,
            category=args.category,
            amount=args.amount,
            memo=args.memo,
            tags=args.tags,
        )
        print(f"[수정 완료] ID={transaction.id}")

    elif args.command == "delete":
        service.delete_transaction(args.id)
        print(f"[삭제 완료] ID={args.id}")

    elif args.command == "import":
        result = service.import_csv(Path(args.csv_file))
        print(f"[가져오기 완료] 처리 {result.processed}건, 건너뜀 {result.skipped}건")

    elif args.command == "export":
        if args.month is not None and (args.date_from is not None or args.date_to is not None):
            raise BudgetAppError(
                "내보내기 조건은 월 또는 기간 중 하나만 지정할 수 있습니다.",
                "--month만 사용하거나 --from과 --to를 함께 사용하세요.",
            )
        if args.month is None and (args.date_from is None or args.date_to is None):
            raise BudgetAppError(
                "CSV 내보내기 조건이 지정되지 않았습니다.",
                "--month 또는 --from과 --to를 함께 지정하세요.",
            )
        count = service.export_csv(
            Path(args.out),
            month=args.month,
            date_from=args.date_from,
            date_to=args.date_to,
        )
        print(f"[내보내기 완료] {count}건 | {args.out}")

    elif args.command == "backup":
        backup_dir = service.create_backup()
        print(f"[백업 완료] {backup_dir}")

    return 0
