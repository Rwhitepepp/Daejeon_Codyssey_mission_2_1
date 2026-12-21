import csv
import os
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from .exceptions import BudgetAppError
from .models import ImportResult, Transaction
from .storage import BudgetStore, CategoryStore, TransactionRepository


CSV_FIELDS = ["date", "type", "category", "amount", "memo", "tags"]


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
                f"날짜 형식이 올바르지 않습니다: {date_str}",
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
                f"월 형식이 올바르지 않습니다: {month}",
                "YYYY-MM 형식으로 입력하세요. 예: 2026-01",
            ) from exc

    def _validate_type(self, tx_type: str) -> str:
        if tx_type not in ("income", "expense"):
            raise BudgetAppError(
                f"허용되지 않은 거래 유형입니다: {tx_type}",
                "income 또는 expense를 입력하세요.",
            )
        return tx_type

    def _validate_amount(self, amount_raw: str | int) -> int:
        try:
            amount = int(amount_raw)
        except (TypeError, ValueError) as exc:
            raise BudgetAppError(
                f"금액이 정수가 아닙니다: {amount_raw}",
                "1 이상의 정수를 입력하세요. 예: 15000",
            ) from exc
        if amount <= 0:
            raise BudgetAppError(
                "금액은 양수여야 합니다.",
                "1 이상의 정수를 입력하세요.",
            )
        return amount

    def _validate_category(self, category: str) -> str:
        category = category.strip()
        categories = self.cat_store.load()
        if not category or category not in categories:
            raise BudgetAppError(
                f"등록되지 않은 카테고리입니다: {category or '(빈 값)'}",
                f"사용 가능: {', '.join(categories)}",
            )
        return category

    def _next_id_number(self) -> int:
        max_number = 0
        for transaction in self.tx_repo.iter_all():
            if transaction.id.startswith("TX-"):
                try:
                    max_number = max(max_number, int(transaction.id[3:]))
                except ValueError:
                    continue
        return max_number + 1

    def _make_id(self, number: int) -> str:
        return f"TX-{number:06d}"

    def add_transaction(
        self,
        date: str,
        tx_type: str,
        category: str,
        amount: str | int,
        memo: str = "",
        tags: list[str] | None = None,
    ) -> Transaction:
        transaction = Transaction(
            id=self._make_id(self._next_id_number()),
            date=self._validate_date(date),
            type=self._validate_type(tx_type),
            amount=self._validate_amount(amount),
            category=self._validate_category(category),
            memo=memo.strip(),
            tags=[tag.strip() for tag in (tags or []) if tag.strip()],
        )
        self.tx_repo.append(transaction)
        return transaction

    def iter_list(self, limit: int | None = None) -> Iterator[Transaction]:
        if limit is not None and limit < 1:
            raise BudgetAppError(
                "목록 건수는 1 이상이어야 합니다.",
                "--limit에 1 이상의 정수를 입력하세요.",
            )
        for transaction in self.tx_repo.iter_recent(limit):
            yield transaction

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
        if date_from and date_to and date_from > date_to:
            raise BudgetAppError(
                "검색 시작일이 종료일보다 늦습니다.",
                "--from 날짜가 --to 날짜보다 앞서거나 같도록 지정하세요.",
            )
        if tx_type:
            tx_type = self._validate_type(tx_type)
        query_lower = query.casefold() if query else None
        for transaction in self.tx_repo.iter_all():
            if date_from and transaction.date < date_from:
                continue
            if date_to and transaction.date > date_to:
                continue
            if category and transaction.category != category:
                continue
            if tx_type and transaction.type != tx_type:
                continue
            searchable = f"{transaction.memo} {transaction.category}".casefold()
            if query_lower and query_lower not in searchable:
                continue
            if tag and tag not in transaction.tags:
                continue
            yield transaction

    def get_summary(self, month: str, top: int = 5) -> dict[str, Any]:
        month = self._validate_month(month)
        if top < 1:
            raise BudgetAppError(
                "TOP N은 1 이상이어야 합니다.",
                "--top에 1 이상의 정수를 입력하세요.",
            )

        income = 0
        expense = 0
        count = 0
        expenses_by_category: dict[str, int] = defaultdict(int)
        for transaction in self.tx_repo.iter_all():
            if transaction.date.startswith(month):
                count += 1
                if transaction.type == "income":
                    income += transaction.amount
                else:
                    expense += transaction.amount
                    expenses_by_category[transaction.category] += transaction.amount

        raw_budget = self.budget_store.load().get(month)
        if isinstance(raw_budget, dict):
            budget = sum(int(value) for value in raw_budget.values())
        elif raw_budget is None:
            budget = None
        else:
            try:
                budget = int(raw_budget)
            except (TypeError, ValueError) as exc:
                raise BudgetAppError(
                    f"{month} 예산 데이터가 올바르지 않습니다.",
                    "budgets.json의 월별 예산을 양의 정수로 수정하세요.",
                ) from exc
            if budget <= 0:
                raise BudgetAppError(
                    f"{month} 예산 데이터가 올바르지 않습니다.",
                    "budgets.json의 월별 예산은 양의 정수여야 합니다.",
                )

        usage_percent = round(expense * 100 / budget, 1) if budget else None
        top_categories = sorted(
            expenses_by_category.items(),
            key=lambda item: (-item[1], item[0].casefold()),
        )[:top]
        return {
            "month": month,
            "count": count,
            "income": income,
            "expense": expense,
            "balance": income - expense,
            "budget": budget,
            "usage_percent": usage_percent,
            "over_budget": budget is not None and expense > budget,
            "top_categories": top_categories,
        }

    def set_budget(self, month: str, amount: str | int) -> int:
        month = self._validate_month(month)
        budget = self._validate_amount(amount)
        budgets = self.budget_store.load()
        budgets[month] = budget
        self.budget_store.save(budgets)
        return budget

    def add_category(self, name: str) -> None:
        name = name.strip()
        if not name:
            raise BudgetAppError("카테고리명이 비어 있습니다.", "카테고리명을 입력하세요.")
        categories = self.cat_store.load()
        if name in categories:
            raise BudgetAppError(
                f"이미 등록된 카테고리입니다: {name}",
                "category list로 기존 카테고리를 확인하세요.",
            )
        categories.append(name)
        self.cat_store.save(categories)

    def remove_category(self, name: str) -> None:
        categories = self.cat_store.load()
        if name not in categories:
            raise BudgetAppError(
                f"등록되지 않은 카테고리입니다: {name}",
                "category list로 기존 카테고리를 확인하세요.",
            )
        if any(transaction.category == name for transaction in self.tx_repo.iter_all()):
            raise BudgetAppError(
                f"거래 내역에서 사용 중인 카테고리는 삭제할 수 없습니다: {name}",
                "해당 거래의 카테고리를 먼저 변경하거나 거래를 삭제하세요.",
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
        tags: str | list[str] | None = None,
    ) -> Transaction:
        if not any(transaction.id == tx_id for transaction in self.tx_repo.iter_all()):
            raise BudgetAppError(
                f"없는 데이터입니다. 거래 ID를 찾을 수 없습니다: {tx_id}",
                "list 명령으로 올바른 거래 ID를 확인하세요.",
            )

        updated: Transaction | None = None

        def updated_transactions() -> Iterator[Transaction]:
            nonlocal updated
            for transaction in self.tx_repo.iter_all():
                if transaction.id != tx_id:
                    yield transaction
                    continue
                transaction.date = self._validate_date(date) if date is not None else transaction.date
                transaction.type = self._validate_type(tx_type) if tx_type is not None else transaction.type
                transaction.category = (
                    self._validate_category(category) if category is not None else transaction.category
                )
                transaction.amount = (
                    self._validate_amount(amount) if amount is not None else transaction.amount
                )
                if memo is not None:
                    transaction.memo = memo
                if tags is not None:
                    tag_values = tags.split(",") if isinstance(tags, str) else tags
                    transaction.tags = [tag.strip() for tag in tag_values if tag.strip()]
                updated = transaction
                yield transaction

        self.tx_repo.replace_all(updated_transactions())
        if updated is None:
            raise BudgetAppError(
                f"없는 데이터입니다. 거래 ID를 찾을 수 없습니다: {tx_id}",
                "list 명령으로 올바른 거래 ID를 확인하세요.",
            )
        return updated

    def delete_transaction(self, tx_id: str) -> None:
        if not any(transaction.id == tx_id for transaction in self.tx_repo.iter_all()):
            raise BudgetAppError(
                f"없는 데이터입니다. 거래 ID를 찾을 수 없습니다: {tx_id}",
                "list 명령으로 올바른 거래 ID를 확인하세요.",
            )

        self.tx_repo.replace_all(
            transaction
            for transaction in self.tx_repo.iter_all()
            if transaction.id != tx_id
        )

    def import_csv(self, file_path: Path) -> ImportResult:
        path = Path(file_path)
        if not path.is_file():
            raise BudgetAppError(
                f"CSV 파일을 찾을 수 없습니다: {path}",
                "파일 경로와 이름을 확인하세요.",
            )

        imported: list[Transaction] = []
        skipped = 0
        next_number = self._next_id_number()
        available_categories = set(self.cat_store.load())
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as source:
                reader = csv.DictReader(source)
                if reader.fieldnames != CSV_FIELDS:
                    raise BudgetAppError(
                        "CSV 헤더가 고정 스키마와 일치하지 않습니다.",
                        f"헤더는 {','.join(CSV_FIELDS)} 순서로 작성하세요.",
                    )
                for row in reader:
                    try:
                        if None in row or any(row.get(field) is None for field in CSV_FIELDS):
                            raise ValueError("CSV row has missing or extra columns")
                        transaction = Transaction(
                            id=self._make_id(next_number),
                            date=self._validate_date(row["date"].strip()),
                            type=self._validate_type(row["type"].strip()),
                            category=row["category"].strip(),
                            amount=self._validate_amount(row["amount"].strip()),
                            memo=row["memo"].strip(),
                            tags=[
                                tag.strip()
                                for tag in row["tags"].split(",")
                                if tag.strip()
                            ],
                        )
                        if transaction.category not in available_categories:
                            raise BudgetAppError(
                                f"등록되지 않은 카테고리입니다: {transaction.category}",
                                "category list로 사용 가능한 카테고리를 확인하세요.",
                            )
                    except (BudgetAppError, TypeError, ValueError):
                        skipped += 1
                        continue
                    imported.append(transaction)
                    next_number += 1
        except UnicodeDecodeError as exc:
            raise BudgetAppError(
                "CSV 파일의 문자 인코딩을 읽을 수 없습니다.",
                "파일을 UTF-8 인코딩으로 저장한 뒤 다시 시도하세요.",
            ) from exc
        except csv.Error as exc:
            raise BudgetAppError(
                f"CSV 파일을 해석할 수 없습니다: {exc}",
                "쉼표, 따옴표, 열 개수가 올바른 CSV인지 확인하세요.",
            ) from exc

        for transaction in imported:
            self.tx_repo.append(transaction)
        return ImportResult(processed=len(imported), skipped=skipped)

    def export_csv(
        self,
        file_path: Path,
        month: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> int:
        if month:
            month = self._validate_month(month)
            transactions = (
                transaction
                for transaction in self.tx_repo.iter_all()
                if transaction.date.startswith(month)
            )
        else:
            if not date_from or not date_to:
                raise BudgetAppError(
                    "CSV 내보내기 조건이 필요합니다.",
                    "--month 또는 --from과 --to를 모두 지정하세요.",
                )
            date_from = self._validate_date(date_from)
            date_to = self._validate_date(date_to)
            if date_from > date_to:
                raise BudgetAppError(
                    "내보내기 시작일이 종료일보다 늦습니다.",
                    "--from 날짜가 --to 날짜보다 앞서거나 같도록 지정하세요.",
                )
            transactions = (
                transaction
                for transaction in self.tx_repo.iter_all()
                if date_from <= transaction.date <= date_to
            )

        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        count = 0

        def write_csv(target: Any) -> None:
            nonlocal count
            writer = csv.DictWriter(target, fieldnames=CSV_FIELDS)
            writer.writeheader()
            for transaction in transactions:
                writer.writerow({
                    "date": transaction.date,
                    "type": transaction.type,
                    "category": transaction.category,
                    "amount": transaction.amount,
                    "memo": transaction.memo,
                    "tags": ",".join(transaction.tags),
                })
                count += 1

        fd, temporary_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as target:
                write_csv(target)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary_path, path)
        except Exception:
            if temporary_path.exists():
                temporary_path.unlink()
            raise
        return count

    def create_backup(self) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = self.data_dir / "backups" / timestamp
        backup_dir.mkdir(parents=True, exist_ok=False)
        for store in (self.tx_repo, self.cat_store, self.budget_store):
            source = store.path
            destination = backup_dir / source.name
            destination.write_bytes(source.read_bytes())
        return backup_dir
