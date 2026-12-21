import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .exceptions import BudgetAppError
from .models import Transaction
from .storage import BudgetStore, CategoryStore, TransactionRepository


class BudgetService:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.tx_repo = TransactionRepository(self.data_dir)
        self.cat_store = CategoryStore(self.data_dir)
        self.budget_store = BudgetStore(self.data_dir)

    def _validate_date(self, date_str: str) -> str:
        try:
            value = datetime.strptime(date_str, "%Y-%m-%d")
            if value.strftime("%Y-%m-%d") != date_str:
                raise ValueError
            return date_str
        except ValueError as exc:
            raise BudgetAppError(
                "날짜 형식이 올바르지 않습니다.",
                "YYYY-MM-DD 형식으로 입력하세요. 예: 2026-01-15",
            ) from exc

    def _validate_month(self, month: str) -> str:
        try:
            value = datetime.strptime(month, "%Y-%m")
            if value.strftime("%Y-%m") != month:
                raise ValueError
            return month
        except ValueError as exc:
            raise BudgetAppError(
                "월 형식이 올바르지 않습니다.",
                "YYYY-MM 형식으로 입력하세요. 예: 2026-01",
            ) from exc

    def _validate_type(self, tx_type: str) -> str:
        if tx_type not in ("income", "expense"):
            raise BudgetAppError(
                f"허용되지 않은 타입입니다: {tx_type}",
                "income 또는 expense를 입력하세요.",
            )
        return tx_type

    def _validate_amount(self, amount_raw: str | int) -> int:
        try:
            amount = int(amount_raw)
        except (TypeError, ValueError) as exc:
            raise BudgetAppError(
                "금액은 정수여야 합니다.",
                "예: 15000",
            ) from exc
        if amount <= 0:
            raise BudgetAppError(
                "금액은 양수여야 합니다.",
                "1 이상의 정수를 입력하세요.",
            )
        return amount

    def _validate_category(self, category: str) -> str:
        category = category.strip()
        if not category:
            raise BudgetAppError("카테고리가 비어 있습니다.", "카테고리명을 입력하세요.")
        if category not in self.cat_store.load():
            raise BudgetAppError(
                f"등록되지 않은 카테고리입니다: {category}",
                f"사용 가능: {', '.join(self.cat_store.load())}",
            )
        return category

    def _next_id(self) -> str:
        max_num = 0
        for tx in self.tx_repo.iter_all():
            if tx.id.startswith("TX-"):
                try:
                    max_num = max(max_num, int(tx.id.split("-", 1)[1]))
                except ValueError:
                    pass
        return f"TX-{max_num + 1:06d}"

    def add_transaction(
        self,
        date: str,
        tx_type: str,
        category: str,
        amount: str | int,
        memo: str = "",
        tags: list[str] | None = None,
    ) -> Transaction:
        tx = Transaction(
            id=self._next_id(),
            date=self._validate_date(date),
            type=self._validate_type(tx_type),
            amount=self._validate_amount(amount),
            category=self._validate_category(category),
            memo=memo.strip(),
            tags=[tag.strip() for tag in (tags or []) if tag.strip()],
        )
        self.tx_repo.append(tx)
        return tx

    def iter_search(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        category: str | None = None,
        tx_type: str | None = None,
        query: str | None = None,
        tag: str | None = None,
    ) -> Iterator[Transaction]:
        if date_from:
            date_from = self._validate_date(date_from)
        if date_to:
            date_to = self._validate_date(date_to)
        if tx_type:
            tx_type = self._validate_type(tx_type)
        query_lower = query.lower() if query else None
        for tx in self.tx_repo.iter_all():
            if date_from and tx.date < date_from:
                continue
            if date_to and tx.date > date_to:
                continue
            if category and tx.category != category:
                continue
            if tx_type and tx.type != tx_type:
                continue
            if query_lower and query_lower not in f"{tx.memo} {tx.category}".lower():
                continue
            if tag and tag not in tx.tags:
                continue
            yield tx

    def get_summary(self, month: str, top: int = 5) -> dict[str, object]:
        month = self._validate_month(month)
        if top < 1:
            raise BudgetAppError("TOP N은 1 이상이어야 합니다.", "--top에 1 이상의 정수를 입력하세요.")
        income = 0
        expense = 0
        count = 0
        expense_categories: dict[str, int] = defaultdict(int)
        for tx in self.tx_repo.iter_all():
            if tx.date.startswith(month):
                count += 1
                if tx.type == "income":
                    income += tx.amount
                else:
                    expense += tx.amount
                    expense_categories[tx.category] += tx.amount
        top_categories = sorted(expense_categories.items(), key=lambda item: (-item[1], item[0]))[:top]
        return {
            "count": count,
            "income": income,
            "expense": expense,
            "balance": income - expense,
            "top_categories": top_categories,
        }

    def set_budget(self, month: str, category: str, amount: str | int) -> None:
        month = self._validate_month(month)
        category = self._validate_category(category)
        amount = self._validate_amount(amount)
        budgets = self.budget_store.load()
        budgets.setdefault(month, {})[category] = amount
        self.budget_store.save(budgets)

    def get_budget_status(self, month: str) -> list[dict[str, int | str]]:
        month = self._validate_month(month)
        spent: dict[str, int] = defaultdict(int)
        for tx in self.tx_repo.iter_all():
            if tx.date.startswith(month) and tx.type == "expense":
                spent[tx.category] += tx.amount
        budgets = self.budget_store.load().get(month, {})
        result: list[dict[str, int | str]] = []
        for category, limit in sorted(budgets.items()):
            used = spent.get(category, 0)
            limit_int = int(limit)
            result.append({
                "category": category,
                "limit": limit_int,
                "used": used,
                "remaining": limit_int - used,
                "percent": round((used * 100) / limit_int, 1),
            })
        return result

    def add_category(self, name: str) -> None:
        name = name.strip()
        if not name:
            raise BudgetAppError("카테고리명이 비어 있습니다.", "카테고리명을 입력하세요.")
        categories = self.cat_store.load()
        if name in categories:
            raise BudgetAppError(
                f"이미 등록된 카테고리입니다: {name}",
                "category list로 목록을 확인하세요.",
            )
        categories.append(name)
        self.cat_store.save(categories)

    def delete_category(self, name: str) -> None:
        categories = self.cat_store.load()
        if name not in categories:
            raise BudgetAppError(
                f"등록되지 않은 카테고리입니다: {name}",
                "category list로 목록을 확인하세요.",
            )
        if any(tx.category == name for tx in self.tx_repo.iter_all()):
            raise BudgetAppError(
                f"거래 내역이 사용 중인 카테고리는 삭제할 수 없습니다: {name}",
                "먼저 update 또는 delete로 해당 거래를 변경하세요.",
            )
        categories.remove(name)
        self.cat_store.save(categories)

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
        updated: Transaction | None = None
        transactions: list[Transaction] = []
        found = False
        for tx in self.tx_repo.iter_all():
            if tx.id == tx_id:
                found = True
                tx.date = self._validate_date(date) if date is not None else tx.date
                tx.type = self._validate_type(tx_type) if tx_type is not None else tx.type
                tx.category = self._validate_category(category) if category is not None else tx.category
                tx.amount = self._validate_amount(amount) if amount is not None else tx.amount
                if memo is not None:
                    tx.memo = memo
                if tags is not None:
                    tx.tags = [tag.strip() for tag in tags if tag.strip()]
                updated = tx
            transactions.append(tx)
        if not found or updated is None:
            raise BudgetAppError(
                f"거래 내역을 찾을 수 없습니다: {tx_id}",
                "list로 ID를 확인하세요.",
            )
        self.tx_repo.replace_all(transactions)
        return updated

    def delete_transaction(self, tx_id: str) -> None:
        transactions = list(self.tx_repo.iter_all())
        remaining = [tx for tx in transactions if tx.id != tx_id]
        if len(remaining) == len(transactions):
            raise BudgetAppError(
                f"거래 내역을 찾을 수 없습니다: {tx_id}",
                "list로 ID를 확인하세요.",
            )
        self.tx_repo.replace_all(remaining)

    def import_csv(self, file_path: Path) -> int:
        path = Path(file_path)
        if not path.exists():
            raise BudgetAppError(
                f"CSV 파일을 찾을 수 없습니다: {path}",
                "경로와 파일명을 확인하세요.",
            )
        imported: list[Transaction] = []
        try:
            with path.open("r", encoding="utf-8", newline="") as source:
                reader = csv.DictReader(source)
                required = {"date", "type", "category", "amount"}
                if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
                    raise BudgetAppError(
                        "CSV 헤더가 올바르지 않습니다.",
                        "date,type,category,amount를 포함한 고정 스키마를 사용하세요.",
                    )
                for row_number, row in enumerate(reader, start=2):
                    tx = Transaction(
                        id="",
                        date=self._validate_date((row.get("date") or "").strip()),
                        type=self._validate_type((row.get("type") or "").strip()),
                        amount=self._validate_amount(row.get("amount") or ""),
                        category=self._validate_category((row.get("category") or "").strip()),
                        memo=(row.get("memo") or "").strip(),
                        tags=[tag.strip() for tag in (row.get("tags") or "").split(",") if tag.strip()],
                    )
                    imported.append(tx)
        except UnicodeDecodeError as exc:
            raise BudgetAppError(
                "CSV 파일의 문자 인코딩을 읽을 수 없습니다.",
                "파일을 UTF-8로 저장하고 다시 시도하세요.",
            ) from exc
        for tx in imported:
            tx.id = self._next_id()
            self.tx_repo.append(tx)
        return len(imported)

    def export_csv(self, file_path: Path) -> int:
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        exported = 0
        try:
            with path.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(
                    target,
                    fieldnames=["date", "type", "category", "amount", "memo", "tags"],
                )
                writer.writeheader()
                for tx in self.tx_repo.iter_all():
                    writer.writerow({
                        "date": tx.date,
                        "type": tx.type,
                        "category": tx.category,
                        "amount": tx.amount,
                        "memo": tx.memo,
                        "tags": ",".join(tx.tags),
                    })
                    exported += 1
        except UnicodeEncodeError as exc:
            raise BudgetAppError(
                "CSV 파일을 UTF-8로 저장할 수 없습니다.",
                "다른 파일 경로를 사용하거나 인코딩을 확인하세요.",
            ) from exc
        return exported