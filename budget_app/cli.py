import argparse
import sys
from itertools import islice
from pathlib import Path
from typing import Iterable
import unicodedata
from .decorators import handle_cli_errors
from .exceptions import BudgetAppError
from .models import Transaction
from .service import BudgetService


def _print_transactions(transactions: Iterable[Transaction]) -> int:
    def display_width(value: str) -> int:
        return sum(
            0 if unicodedata.combining(char)
            else 2 if unicodedata.east_asian_width(char) in ("F", "W")
            else 1
            for char in value
        )

    def cell(value: str, width: int, right: bool = False) -> str:
        if display_width(value) > width:
            clipped: list[str] = []
            used_width = 0
            for char in value:
                char_width = display_width(char)
                if used_width + char_width > width - 3:
                    break
                clipped.append(char)
                used_width += char_width
            value = "".join(clipped) + "..."
        padding = " " * max(0, width - display_width(value))
        return padding + value if right else value + padding

    count = 0
    for transaction in transactions:
        if count == 0:
            print(
                f"{cell('ID', 12)} {cell('날짜', 10)} {cell('유형', 8)} "
                f"{cell('카테고리', 14)} {cell('금액', 12, right=True)} 메모"
            )
        print(
            f"{cell(transaction.id, 12)} {cell(transaction.date, 10)} "
            f"{cell(transaction.type, 8)} {cell(transaction.category, 14)} "
            f"{cell(f'{transaction.amount:,}', 12, right=True)} {transaction.memo}"
        )
        count += 1
    return count


@handle_cli_errors
def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m budget_app", description="콘솔 가계부")
    parser.add_argument("-data-dir", "--data-dir", default="data", help="데이터 저장 폴더 (기본: ./data)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="거래 내역을 대화형으로 추가")

    p_list = sub.add_parser("list", help="최신순 거래 목록 조회")
    p_list.add_argument("-limit", "--limit", type=int, default=20)

    p_search = sub.add_parser("search", help="조건별 거래 검색")
    p_search.add_argument("-from", "--from", dest="date_from")
    p_search.add_argument("-to", "--to", dest="date_to")
    p_search.add_argument("-category", "--category")
    p_search.add_argument("-type", "--type")
    p_search.add_argument("-q", "--q")
    p_search.add_argument("-tag", "--tag")

    p_sum = sub.add_parser("summary", help="월별 요약 및 TOP N")
    p_sum.add_argument("-month", "--month", required=True)
    p_sum.add_argument("-top", "--top", type=int, default=5)

    p_budget = sub.add_parser("budget", help="월별 예산 설정 및 현황")
    budget_sub = p_budget.add_subparsers(dest="budget_cmd", required=True)
    p_bset = budget_sub.add_parser("set", help="월별 예산 설정")
    p_bset.add_argument("-month", "--month", required=True)
    p_bset.add_argument("-amount", "--amount", required=True)
    p_bstat = budget_sub.add_parser("status", help="월별 예산 사용률 확인")
    p_bstat.add_argument("-month", "--month", required=True)

    p_cat = sub.add_parser("category", help="카테고리 관리")
    cat_sub = p_cat.add_subparsers(dest="cat_cmd", required=True)
    p_cadd = cat_sub.add_parser("add", help="카테고리 추가")
    p_cadd.add_argument("--name")
    p_cadd.add_argument("category_name", nargs="?")
    p_clist = cat_sub.add_parser("list", help="카테고리 목록 조회")
    p_cdel = cat_sub.add_parser("remove", aliases=["delete"], help="카테고리 삭제")
    p_cdel.add_argument("--name")
    p_cdel.add_argument("category_name", nargs="?")

    p_upd = sub.add_parser("update", help="거래 수정")
    p_upd.add_argument("-id", "--id", required=True)
    p_upd.add_argument("-date", "--date")
    p_upd.add_argument("-type", "--type", dest="tx_type")
    p_upd.add_argument("-category", "--category")
    p_upd.add_argument("-amount", "--amount")
    p_upd.add_argument("-memo", "--memo")
    p_upd.add_argument("-tags", "--tags")

    p_del = sub.add_parser("delete", help="거래 삭제")
    p_del.add_argument("-id", "--id", required=True)

    p_imp = sub.add_parser("import", help="CSV 파일 가져오기")
    p_imp.add_argument("-from", "--from", "--file", dest="file", required=True)

    p_exp = sub.add_parser("export", help="CSV 파일 내보내기")
    p_exp.add_argument("-out", "--out", "--file", dest="file", required=True)
    p_exp.add_argument("-month", "--month")
    p_exp.add_argument("-from", "--from", dest="date_from")
    p_exp.add_argument("-to", "--to", dest="date_to")

    p_backup = sub.add_parser("backup", help="타임스탬프 백업 파일 생성")

    p_recurring = sub.add_parser("recurring", help="반복 거래 관리")
    recurring_sub = p_recurring.add_subparsers(dest="recurring_cmd", required=True)
    p_radd = recurring_sub.add_parser("add", help="월 반복 거래 등록")
    p_radd.add_argument("--start-month", required=True)
    p_radd.add_argument("--day", type=int, required=True)
    p_radd.add_argument("--type", dest="tx_type", required=True)
    p_radd.add_argument("--category", required=True)
    p_radd.add_argument("--amount", required=True)
    p_radd.add_argument("--memo", default="")
    p_radd.add_argument("--tags", default="")
    p_rlist = recurring_sub.add_parser("list", help="반복 거래 목록 조회")
    p_rremove = recurring_sub.add_parser("remove", help="반복 거래 삭제")
    p_rremove.add_argument("--id", required=True)

    for command_parser in (
        parser, p_add, p_list, p_search, p_sum, p_budget, p_bset, p_bstat,
        p_cat, p_cadd, p_clist, p_cdel, p_upd, p_del, p_imp, p_exp,
        p_backup, p_recurring, p_radd, p_rlist, p_rremove,
    ):
        command_parser.add_argument("-help", action="help", help=argparse.SUPPRESS)

    args = parser.parse_args()
    svc = BudgetService(Path(args.data_dir))

    if args.command == "add":
        date = input("날짜(YYYY-MM-DD): ").strip()
        tx_type = input("타입(income/expense): ").strip()
        category = input("카테고리: ").strip()
        amount = input("금액(양수): ").strip()
        memo = input("메모(선택): ").strip()
        tags_raw = input("태그(쉼표로 구분, 없으면 엔터): ").strip()
        tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
        tx = svc.add_transaction(date, tx_type, category, amount, memo, tags)
        print(f"[저장 완료] id={tx.id}")

    elif args.command == "list":
        if args.limit < 0:
            raise BudgetAppError("limit은 0 이상이어야 합니다.", "예: --limit 20")
        _print_transactions(islice(svc.tx_repo.iter_sorted(), args.limit))

    elif args.command == "search":
        found = _print_transactions(
            svc.search_transactions(
                date_from=args.date_from,
                date_to=args.date_to,
                category=args.category,
                tx_type=args.type,
                q=args.q,
                tag=args.tag,
            )
        )
        if found == 0:
            print("조건에 맞는 거래 내역이 없습니다.")

    elif args.command == "delete":
        svc.delete_transaction(args.id)
        print(f"[삭제 완료] id={args.id}")

    elif args.command == "summary":
        s = svc.get_summary(args.month, args.top)
        if s["count"] == 0:
            print(f"[{args.month}] 해당 월에 거래 내역이 없습니다.")
        print(f"=== {s['month']} 요약 ({s['count']}건) ===")
        print(f"총수입: {s['income']:,}원 | 총지출: {s['expense']:,}원 | 잔액: {s['balance']:,}원")
        if s["top_categories"]:
            print(f"지출 TOP {args.top}:")
            for cat, amt in s["top_categories"]:
                print(f"  - {cat}: {amt:,}원")
        if s["budget"] is not None:
            print(f"예산: {s['budget']:,}원 (사용률: {s['usage_pct']:.1f}%)")
            if s["usage_pct"] >= 100:
                print("[경고] 월 예산을 초과했습니다!")
            elif s["usage_pct"] >= 80:
                print("[주의] 월 예산의 80% 이상을 사용했습니다.")

    elif args.command == "budget":
        if args.budget_cmd == "set":
            amount = svc.set_budget(args.month, args.amount)
            print(f"[예산 설정] {args.month}: {amount:,}원")
        elif args.budget_cmd == "status":
            summary = svc.get_budget_status(args.month)
            if summary["budget"] is None:
                print(f"{args.month}에 설정된 예산이 없습니다.")
            else:
                print(f"{args.month} 예산: {summary['budget']:,}원 / 지출: {summary['expense']:,}원 ({summary['usage_pct']:.1f}%)")
                if summary["usage_pct"] >= 100:
                    print("[경고] 월 예산을 초과했습니다!")

    elif args.command == "category":
        if args.cat_cmd == "add":
            name = args.name or args.category_name
            if name is None:
                name = input("카테고리명: ").strip()
            categories = svc.add_category(name)
            print(f"[추가 완료] 현재 카테고리: {', '.join(categories)}")
        elif args.cat_cmd == "list":
            print(", ".join(svc.list_categories()))
        elif args.cat_cmd in ("remove", "delete"):
            name = args.name or args.category_name
            if name is None:
                name = input("삭제할 카테고리명: ").strip()
            categories = svc.delete_category(name)
            print(f"[삭제 완료] 현재 카테고리: {', '.join(categories)}")

    elif args.command == "update":
        tags = None
        if args.tags is not None:
            tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
        tx = svc.update_transaction(
            tx_id=args.id,
            date=args.date,
            tx_type=args.tx_type,
            category=args.category,
            amount=args.amount,
            memo=args.memo,
            tags=tags,
        )
        print(f"[수정 완료] id={tx.id}")

    elif args.command == "import":
        result = svc.import_csv(Path(args.file))
        print(f"[가져오기 완료] {result.imported_count}건 추가됨")
        for row_number, message in result.errors:
            print(f"[오류] CSV {row_number}행: {message}", file=sys.stderr)
        if result.errors:
            return 1

    elif args.command == "export":
        count = svc.export_csv(
            Path(args.file),
            month=args.month,
            date_from=args.date_from,
            date_to=args.date_to,
        )
        print(f"[내보내기 완료] {count}건 저장됨 -> {args.file}")

    elif args.command == "backup":
        backup_path = svc.create_backup()
        print(f"[백업 완료] {backup_path}")

    elif args.command == "recurring":
        if args.recurring_cmd == "add":
            tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()]
            rule = svc.add_recurring_transaction(
                start_month=args.start_month,
                day=args.day,
                tx_type=args.tx_type,
                category=args.category,
                amount=args.amount,
                memo=args.memo,
                tags=tags,
            )
            print(f"[반복 거래 등록 완료] id={rule.id}")
        elif args.recurring_cmd == "list":
            for rule in svc.list_recurring_transactions():
                print(
                    f"{rule.id} | 매월 {rule.day}일 | 시작 {rule.start_month} | "
                    f"{rule.type} | {rule.category} | {rule.amount} | {rule.memo}"
                )
        elif args.recurring_cmd == "remove":
            svc.delete_recurring_transaction(args.id)
            print(f"[반복 거래 삭제 완료] id={args.id}")

    return 0