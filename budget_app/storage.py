import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, TextIO

from .exceptions import BudgetAppError
from .models import Transaction


DEFAULT_CATEGORIES = ["food", "transport", "rent", "salary", "etc"]


def _resolve_path(value: Path, file_name: str) -> Path:
    path = Path(value)
    if path.suffix in (".json", ".jsonl"):
        return path
    return path / file_name


def _atomic_write(path: Path, writer: Callable[[TextIO], None]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as temporary_file:
            writer(temporary_file)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise


class TransactionRepository:
    def __init__(self, data_dir: Path) -> None:
        self.path = _resolve_path(data_dir, "transactions.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def iter_all(self) -> Iterator[Transaction]:
        try:
            with self.path.open("r", encoding="utf-8") as source:
                for line_number, line in enumerate(source, start=1):
                    raw = line.strip()
                    if not raw:
                        continue
                    yield self._parse_record(raw, f"{line_number}번째 줄")
        except UnicodeDecodeError as exc:
            raise BudgetAppError(
                f"{self.path.name}의 문자 인코딩을 읽을 수 없습니다.",
                "파일을 UTF-8로 저장하고 다시 실행하세요.",
            ) from exc

    def iter_recent(self, limit: int | None = None) -> Iterator[Transaction]:
        if limit is not None and limit < 1:
            return
        emitted = 0
        pending = b""
        position = self.path.stat().st_size
        with self.path.open("rb") as source:
            while position > 0:
                block_start = max(0, position - 8192)
                source.seek(block_start)
                block = source.read(position - block_start)
                position = block_start
                lines = (block + pending).split(b"\n")
                pending = lines[0]
                for raw in reversed(lines[1:]):
                    if not raw.strip():
                        continue
                    try:
                        text = raw.decode("utf-8").strip()
                    except UnicodeDecodeError as exc:
                        raise BudgetAppError(
                            f"{self.path.name}의 문자 인코딩을 읽을 수 없습니다.",
                            "파일을 UTF-8로 저장하고 다시 실행하세요.",
                        ) from exc
                    yield self._parse_record(text, "최근 거래")
                    emitted += 1
                    if limit is not None and emitted >= limit:
                        return
        if pending.strip():
            try:
                text = pending.decode("utf-8").strip()
            except UnicodeDecodeError as exc:
                raise BudgetAppError(
                    f"{self.path.name}의 문자 인코딩을 읽을 수 없습니다.",
                    "파일을 UTF-8로 저장하고 다시 실행하세요.",
                ) from exc
            yield self._parse_record(text, "첫 번째 줄")

    def _parse_record(self, raw: str, location: str) -> Transaction:
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("transaction must be a JSON object")
            return Transaction.from_dict(data)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise BudgetAppError(
                f"{self.path.name}의 {location}이 올바르지 않습니다.",
                "데이터를 백업한 뒤 JSONL 형식을 확인하거나 파일을 복구하세요.",
            ) from exc

    def append(self, transaction: Transaction) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as target:
            target.write(json.dumps(transaction.to_dict(), ensure_ascii=False) + "\n")

    def replace_all(self, transactions: Iterable[Transaction]) -> None:
        def write_transactions(target: Any) -> None:
            for transaction in transactions:
                target.write(json.dumps(transaction.to_dict(), ensure_ascii=False) + "\n")

        _atomic_write(self.path, write_transactions)


class CategoryStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = _resolve_path(data_dir, "categories.json")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save(DEFAULT_CATEGORIES)

    def load(self) -> list[str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise BudgetAppError(
                f"{self.path.name}을 읽을 수 없습니다.",
                "UTF-8의 JSON 배열 형식인지 확인하세요.",
            ) from exc
        if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
            raise BudgetAppError(
                f"{self.path.name}의 형식이 올바르지 않습니다.",
                '["food", "transport"] 형식의 문자열 JSON 배열을 사용하세요.',
            )
        return data

    def save(self, categories: list[str]) -> None:
        _atomic_write(
            self.path,
            lambda target: json.dump(categories, target, ensure_ascii=False, indent=2),
        )


class BudgetStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = _resolve_path(data_dir, "budgets.json")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save({})

    def load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise BudgetAppError(
                f"{self.path.name}을 읽을 수 없습니다.",
                "UTF-8의 JSON 객체 형식인지 확인하세요.",
            ) from exc
        if not isinstance(data, dict):
            raise BudgetAppError(
                f"{self.path.name}의 형식이 올바르지 않습니다.",
                "예산 데이터를 JSON 객체로 저장하세요.",
            )
        return data

    def save(self, budgets: dict[str, Any]) -> None:
        _atomic_write(
            self.path,
            lambda target: json.dump(budgets, target, ensure_ascii=False, indent=2),
        )
