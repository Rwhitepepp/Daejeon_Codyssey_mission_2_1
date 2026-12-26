import argparse
from pathlib import Path
from .decorators import handle_cli_errors
from .service import BudgetService


@handle_cli_errors
def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m budget_app", description="콘솔 가계부")
    parser.add_argument("--data-dir", default="data", help="데이터 저장 폴더 (기본: ./data)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("add", help="거래 내역을 대화형으로 추가")

    p_list = sub.add_parser("list", help="최신순 거래 목록 조회")
    p_list.add_argument("--limit", type=int, default=20)

    p_search = sub.add_parser("search", help="조건별 거래 검색")
    p_search.add_argument("--from", dest="date_from")
    p_search.add_argument("--to", dest="date_to")
    p_search.add_argument("--category")
    p_search.add_argument("--type")
    p_search.add_argument("--q")
    p_search.add_argument("--tag")

    p_sum = sub.add_parser("summary", help="월별 요약 및 TOP N")
    p_sum.add_argument("--month", required=True)
    p_sum.add_argument("--top", type=int, default=5)

    p_del = sub.add_parser("delete", help="거래 삭제")
    p_del.add_argument("--id", required=True)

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
        rows = sorted(
            svc.tx_repo.iter_all(), key=lambda x: (x.date, x.id), reverse=True
        )[:args.limit]
        for r in rows:
            print(f"{r.id} | {r.date} | {r.type:<7} | {r.category} | {r.amount} | {r.memo}")

    elif args.command == "delete":
        svc.delete_transaction(args.id)
        print(f"[삭제 완료] id={args.id}")

    elif args.command == "summary":
        s = svc.get_summary(args.month, args.top)
        if s["count"] == 0:
            print(f"[{args.month}] 해당 월에 거래 내역이 없습니다.")
            return 0

    return 0