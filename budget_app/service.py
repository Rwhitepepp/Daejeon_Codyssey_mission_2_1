import calendar
import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import tempfile
from typing import Iterator, Any
import zipfile
from .exceptions import BudgetAppError
from .models import RecurringTransactionRule, Transaction
from .storage import TransactionRepository, CategoryStore, BudgetStore, RecurringStore


@dataclass(frozen=True)
class CsvImportResult:
    imported_count: int
    errors: tuple[tuple[int, str], ...]


class BudgetService:
    def __init__(self, data_dir: Path) -> None:
        self.tx_repo = TransactionRepository(data_dir) 
        self.cat_store = CategoryStore(data_dir)
        self.budget_store = BudgetStore(data_dir)
        self.recurring_store = RecurringStore(data_dir)

    def _validate_date(self, date_str: str) -> str:
        try:
            datetime.strptime(date_str, "%Y-%m-%d") #strptime은 datetime을 (문자열, 날짜형식) 형태로 하여, 글자로 된 날짜를 파이썬이 읽을 수 있는 datetime으로 바꿈.
            return date_str
        except ValueError:
            raise BudgetAppError("날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2026-12-25")

    def _validate_month(self, month_str: str) -> str:
        try:
            datetime.strptime(month_str, "%Y-%m")
            return month_str
        except ValueError:
            raise BudgetAppError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2026-12")

    def _validate_type(self, tx_type: str) -> str:
        if tx_type not in ("income", "expense"): #income도 expense도 아니면.
            raise BudgetAppError(f"허용되지 않는 타입입니다: {tx_type}", "income 또는 expense를 입력하세요.")

        return tx_type #tx_type 호출한 곳에 값을 반환

    def _validate_amount(self, amount_raw: str | int) -> int: #csv에서는 문자로 들어오고, 파이썬에서는 정수값으로 들어오므로 둘을 받게끔.
        try:
            amount = int(amount_raw)
        except ValueError:
            raise BudgetAppError("금액은 정수여야 합니다.", "예: 10000")
        if amount <= 0:
            raise BudgetAppError("금액은 0보다 커야 합니다.", "1 이상의 숫자를 입력하세요.")
        return amount

    def _next_id(self) ->  str:
        max_num = 0
        for tx in self.tx_repo.iter_all(): #tx에 transaction.jsonl의 행을 각각 배정해서 내보냄.
            if tx.id.startswith("TX-"): #tx가 TX로 시작하면(startswith)
                try:
                    max_num = max(max_num, int(tx.id.split("-")[1])) #tx의 id에서 -를 기준으로 쪼개어 문자열로 만들어, []의 1번 인덱스([1])인 숫자만 골라 정수로 변환. 이를 max_num과 비교하고 최댓값을 반영.
                except ValueError:
                    pass
        return f"TX-{max_num + 1:06d}" #max_num에 1을 더하고 6자리(06) 10진수(d)로 표기.

    def add_transaction(
            self, date: str, tx_type: str, category: str, amount: str | int, memo: str = "", tags: list[str] | None = None) -> Transaction:
            valid_date = self._validate_date(date)
            valid_type = self._validate_type(tx_type)
            valid_amount = self._validate_amount(amount)
            categories = self.cat_store.load()
            if category not in categories:
                raise BudgetAppError(
                    f"등록되지 않은 카테고리입니다: {category}",
                    f"사용 가능: {', '.join(categories)}",
                )
            
            tx = Transaction(
                id=self._next_id(),
                date=valid_date,
                type=valid_type,
                category=category,
                amount=valid_amount,
                memo=memo,
                tags=tags if tags is not None else [],  # None이면 빈 리스트로 저장
            )
            return self.tx_repo.append(tx)  # transactions.jsonl 파일에 새 거래 한 줄 추가

    def add_recurring_transaction(
        self,
        start_month: str,
        day: int,
        tx_type: str,
        category: str,
        amount: str | int,
        memo: str = "",
        tags: list[str] | None = None,
    ) -> RecurringTransactionRule:
        self._validate_month(start_month)
        if not 1 <= day <= 31:
            raise BudgetAppError("반복 날짜는 1부터 31 사이여야 합니다.", "예: --day 15")
        valid_type = self._validate_type(tx_type)
        valid_amount = self._validate_amount(amount)
        categories = self.cat_store.load()
        if category not in categories:
            raise BudgetAppError(
                f"등록되지 않은 카테고리입니다: {category}",
                f"사용 가능: {', '.join(categories)}",
            )

        rules = self.recurring_store.load()
        max_num = max(
            (int(rule.id.split("-")[1]) for rule in rules if rule.id.startswith("RC-")),
            default=0,
        )
        rule = RecurringTransactionRule(
            id=f"RC-{max_num + 1:06d}",
            start_month=start_month,
            day=day,
            type=valid_type,
            amount=valid_amount,
            category=category,
            memo=memo,
            tags=tags if tags is not None else [],
        )
        self.recurring_store.add(rule)
        return rule

    def list_recurring_transactions(self) -> list[RecurringTransactionRule]:
        return self.recurring_store.load()

    def delete_recurring_transaction(self, rule_id: str) -> None:
        self.recurring_store.remove(rule_id)

    def _generate_recurring_transactions(self, month: str) -> None:
        month_date = datetime.strptime(month, "%Y-%m")
        last_day = calendar.monthrange(month_date.year, month_date.month)[1]
        for rule in self.recurring_store.load():
            if month < rule.start_month:
                continue
            date_str = f"{month}-{min(rule.day, last_day):02d}"
            while True:
                transaction = Transaction(
                    id=self._next_id(),
                    date=date_str,
                    type=rule.type,
                    amount=rule.amount,
                    category=rule.category,
                    memo=rule.memo,
                    tags=rule.tags.copy(),
                    recurring_rule_id=rule.id,
                )
                try:
                    self.tx_repo.append(transaction)
                    break
                except BudgetAppError as exc:
                    if exc.message != f"거래 ID 충돌이 발생했습니다: {transaction.id}":
                        raise

    def search_transactions(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        category: str | None = None,
        tx_type: str | None = None,
        q: str | None = None,
        tag: str | None = None,
    ) -> Iterator[Transaction]: #각 항목에 값을 넣지 않으면 None; 다시말해 기봇값으로 취급하고 검색.
        if date_from:
            self._validate_date(date_from)
        if date_to:
            self._validate_date(date_to)
        if tx_type:
            self._validate_type(tx_type) #각 입력값이 올바른 값인지 확인.

        matches = (
            tx
            for tx in self.tx_repo.iter_all()
            if (not date_from or tx.date >= date_from)
            and (not date_to or tx.date <= date_to)
            and (not category or tx.category == category)
            and (not tx_type or tx.type == tx_type)
            and (
                not q
                or q.lower() in tx.memo.lower()
                or q.lower() in tx.category.lower()
            )
            and (not tag or tag in tx.tags)
        )
        yield from self.tx_repo.iter_sorted(matches)

    def update_transaction(
        self,
        tx_id: str,
        date: str | None = None,
        tx_type: str | None = None,
        category: str | None = None,
        amount: str | int | None = None,
        memo: str | None = None,
        tags: list[str] | None = None,
    ) -> Transaction:
        all_txs, source_version = self.tx_repo.read_snapshot()
        categories = self.cat_store.load()
        updated_tx: Transaction | None = None #list에 일단 값을 담고, 이후 제출한 값이 None이 아니면 이를 반영하고, 유효성 검사를 위해 미리 로드.

        for i, tx in enumerate(all_txs):
            if tx.id == tx_id:
                new_date = self._validate_date(date) if date is not None else tx.date
                new_type = self._validate_type(tx_type) if tx_type is not None else tx.type
                new_amount = self._validate_amount(amount) if amount is not None else tx.amount
                new_cat = category if category is not None else tx.category
                if new_cat not in categories:
                    raise BudgetAppError(
                        f"등록되지 않은 카테고리입니다: {new_cat}",
                        f"사용 가능: {', '.join(categories)}",
                    )
                updated_tx = Transaction(
                    id=tx.id,
                    date=new_date,
                    type=new_type,
                    amount=new_amount,
                    category=new_cat,
                    memo=memo if memo is not None else tx.memo,
                    tags=tags if tags is not None else tx.tags,
                    recurring_rule_id=tx.recurring_rule_id,
                )
                all_txs[i] = updated_tx
                break

        if updated_tx is None:
            raise BudgetAppError(f"거래 ID를 찾을 수 없습니다: {tx_id}", "list 명령으로 ID를 확인하세요.")

        self.tx_repo.replace_all(all_txs, expected_version=source_version)
        return updated_tx

    def delete_transaction(self, tx_id: str) -> None:
        all_txs, source_version = self.tx_repo.read_snapshot()
        remaining = [tx for tx in all_txs if tx.id != tx_id]
        if len(remaining) == len(all_txs):
            raise BudgetAppError(f"거래 ID를 찾을 수 없습니다: {tx_id}", "list 명령으로 ID를 확인하세요.")
        self.tx_repo.replace_all(remaining, expected_version=source_version)

    def get_summary(self, month: str, top: int = 5) -> dict[str, Any]:
        self._validate_month(month)
        self._generate_recurring_transactions(month)
        income = 0
        expense = 0
        count = 0
        cat_totals: dict[str, int] = defaultdict(int)

        for tx in self.tx_repo.iter_all():
            if not tx.date.startswith(month):
                continue
            count += 1
            if tx.type == "income":
                income += tx.amount
            else:
                expense += tx.amount
                cat_totals[tx.category] += tx.amount

        top_categories = sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)[:top]
        budget = self.budget_store.load().get(month)
        usage_pct = (expense / budget * 100) if budget else None

        return {
            "month": month,
            "count": count,
            "income": income,
            "expense": expense,
            "balance": income - expense,
            "top_categories": top_categories,
            "budget": budget,
            "usage_pct": usage_pct,
        }

    def set_budget(self, month: str, amount: str | int) -> int:
        self._validate_month(month)
        valid_amount = self._validate_amount(amount)
        budgets = self.budget_store.load()
        budgets[month] = valid_amount
        self.budget_store.save(budgets)
        return valid_amount

    def get_budget_status(self, month: str) -> dict[str, Any]:
        return self.get_summary(month)

    def add_category(self, name: str) -> list[str]:
        categories = self.cat_store.load()
        if name in categories:
            raise BudgetAppError(f"이미 존재하는 카테고리입니다: {name}", "다른 이름을 사용하세요.")
        categories.append(name)
        self.cat_store.save(categories)
        return categories

    def list_categories(self) -> list[str]:
        return self.cat_store.load()

    def delete_category(self, name: str) -> list[str]:
        categories = self.cat_store.load()
        if name not in categories:
            raise BudgetAppError(f"존재하지 않는 카테고리입니다: {name}", "category list 명령으로 확인하세요.")
        for tx in self.tx_repo.iter_all():
            if tx.category == name:
                raise BudgetAppError(
                    f"사용 중인 카테고리는 삭제할 수 없습니다: {name}",
                    "해당 거래를 수정하거나 삭제한 뒤 다시 시도하세요.",
                )
        if any(rule.category == name for rule in self.recurring_store.load()):
            raise BudgetAppError(
                f"반복 규칙에서 사용 중인 카테고리는 삭제할 수 없습니다: {name}",
                "반복 규칙을 삭제하거나 다른 카테고리로 변경한 뒤 다시 시도하세요.",
            )
        categories.remove(name)
        self.cat_store.save(categories)
        return categories

    def export_csv(
        self,
        file_path: Path,
        month: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> int:
        if month is None and (date_from is None or date_to is None):
            raise BudgetAppError(
                "내보내기 조건이 필요합니다.",
                "--month 또는 --from과 --to를 함께 지정하세요.",
            )
        if month is not None:
            self._validate_month(month)
        if date_from is not None:
            self._validate_date(date_from)
        if date_to is not None:
            self._validate_date(date_to)
        if date_from and date_to and date_from > date_to:
            raise BudgetAppError("기간이 올바르지 않습니다.", "--from은 --to보다 빠르거나 같아야 합니다.")

        count = 0
        with file_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["date", "type", "category", "amount", "memo", "tags"])
            for tx in self.tx_repo.iter_all():
                if month is not None and not tx.date.startswith(month):
                    continue
                if date_from is not None and tx.date < date_from:
                    continue
                if date_to is not None and tx.date > date_to:
                    continue
                writer.writerow([
                    tx.date,
                    tx.type,
                    tx.category,
                    tx.amount,
                    tx.memo,
                    ",".join(tx.tags),
                ])
                count += 1
        return count

    def create_backup(self) -> Path:
        backup_dir = self.tx_repo.path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_path = backup_dir / f"budget_backup_{timestamp}.zip"
        sources = [
            (self.tx_repo.path.name, self.tx_repo.read_bytes()),
            (self.cat_store.path.name, self.cat_store.path.read_bytes()),
            (self.budget_store.path.name, self.budget_store.path.read_bytes()),
            (self.recurring_store.path.name, self.recurring_store.path.read_bytes()),
        ]
        if self.tx_repo.backup_path.exists():
            sources.append(
                (self.tx_repo.backup_path.name, self.tx_repo.backup_path.read_bytes())
            )
        fd, tmp_name = tempfile.mkstemp(dir=backup_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w+b") as backup_file:
                with zipfile.ZipFile(
                    backup_file, "w", compression=zipfile.ZIP_DEFLATED
                ) as archive:
                    for name, content in sources:
                        archive.writestr(name, content)
                backup_file.flush()
                os.fsync(backup_file.fileno())
            os.replace(tmp_name, backup_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
            raise
        return backup_path

    def import_csv(self, file_path: Path) -> CsvImportResult:
        if not file_path.exists():
            raise BudgetAppError(f"파일을 찾을 수 없습니다: {file_path}", "경로를 다시 확인하세요.")
        count = 0
        errors: list[tuple[int, str]] = []
        with file_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            required = {"date", "type", "category", "amount"}
            if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
                raise BudgetAppError(
                    "CSV 헤더가 올바르지 않습니다.",
                    "필수 컬럼: date, type, category, amount (선택: memo, tags)",
                )
            for row_number, row in enumerate(reader, start=2):
                tags_raw = row.get("tags", "") or ""
                tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
                try:
                    self.add_transaction(
                        date=(row.get("date") or "").strip(),
                        tx_type=(row.get("type") or "").strip(),
                        category=(row.get("category") or "").strip(),
                        amount=(row.get("amount") or "").strip(),
                        memo=(row.get("memo") or "").strip(),
                        tags=tags,
                    )
                    count += 1
                except BudgetAppError as exc:
                    errors.append((row_number, str(exc)))
        return CsvImportResult(count, tuple(errors))