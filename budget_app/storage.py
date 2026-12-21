import json
import os
import tempfile
from pathlib import Path
from typing import Iterable, Iterator

from .exceptions import BudgetAppError
from .models import Transaction


DEFAULT_CATEGORIES = ["food", "transport", "rent", "salary", "etc"]


def _resolve_path(value: Path, file_name: str) -> Path:
    path = Path(value)
    if path.suffix in (".json", ".jsonl"):
        return path
    return path / file_name


def _atomic_json_write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            json.dump(data, target, ensure_ascii=False, indent=2)
            target.flush()
            os.fsync(target.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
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
                    try:
                        yield Transaction.from_dict(json.loads(raw))
                    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                        raise BudgetAppError(
                            f"{self.path.name}의 {line_number}번째 줄이 올바르지 않습니다.",
                            "데이터를 백업한 뒤 JSONL 형식을 확인하거나 파일을 복구하세요.",
                        ) from exc
        except UnicodeDecodeError as exc:
            raise BudgetAppError(
                f"{self.path.name}의 문자 인코딩을 읽을 수 없습니다.",
                "파일을 UTF-8로 저장하고 다시 실행하세요.",
            ) from exc

    def append(self, tx: Transaction) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as target:
            target.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n")

    def replace_all(self, transactions: Iterable[Transaction]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path: Path | None = None
        try:
            fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            tmp_path = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as target:
                for tx in transactions:
                    target.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n")
                target.flush()
                os.fsync(target.fileno())
            os.replace(tmp_path, self.path)
        except Exception:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink()
            raise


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
        if not isinstance(data, list):
            raise BudgetAppError(
                f"{self.path.name}의 형식이 올바르지 않습니다.",
                '["food", "transport"] 형식의 JSON 배열을 사용하세요.',
            )
        return [str(item) for item in data]

    def save(self, categories: list[str]) -> None:
        _atomic_json_write(self.path, categories)


class BudgetStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = _resolve_path(data_dir, "budgets.json")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save({})

    def load(self) -> dict[str, dict[str, int]]:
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

    def save(self, budgets: dict[str, dict[str, int]]) -> None:
        _atomic_json_write(self.path, budgets)
