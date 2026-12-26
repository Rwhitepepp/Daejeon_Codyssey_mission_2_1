import heapq
import hashlib
import json
import os
import platform
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Iterable, Iterator
from .exceptions import BudgetAppError
from .models import RecurringTransactionRule, Transaction

DEFAULT_CATEGORIES = ["food", "transport", "rent", "salary", "etc"] #기본 카테고리 지정


@contextmanager
def _exclusive_file_lock(path: Path) -> Generator[None, None, None]:
    lock_path = path.with_suffix(path.suffix + ".lock")
    with lock_path.open("a+b") as lock_file:
        if platform.system() == "Windows":
            import msvcrt

            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"\0")
                lock_file.flush()

            deadline = time.monotonic() + 10
            while True:
                lock_file.seek(0)
                try:
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"저장 파일 잠금 시간 초과: {path}")
                    time.sleep(0.05)
            try:
                yield
            finally:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            deadline = time.monotonic() + 10
            while True:
                try:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"저장 파일 잠금 시간 초과: {path}")
                    time.sleep(0.05)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


class TransactionRepository:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "transactions.jsonl" #self의 path를 data_dir(ectory)의 transactions로 설정
        self.backup_path = self.path.with_suffix(self.path.suffix + ".bak")
        self.path.parent.mkdir(parents=True, exist_ok=True) #self.path의 parent인 상위 폴더(data)를 만드는 코드. transaction이 들어갈 폴더를 만드는 것.
        if not self.path.exists(): #self의 path인 transaction이 존재하지 않을 시.
            self.path.touch() #self의 path인 transaction을 만들 것.

    def iter_all(self) -> Iterator[Transaction]: #self 파일을 한줄씩 Transaction 객체로 넘기는 함수. Iterator는 요청마다 앞에서 하나씩 꺼냄.
        with self.path.open("r", encoding="utf-8") as f: #self의 path 파일을 읽기 모드(r)로 하여 utf-8으로 인코딩해 열 것.
            for line in f: #열어둔 파일(f)를 Iterator로 넘김. 다시말해 파일을 윗줄부터 하나씩 Transaction 객체로 넘겨줌.
                raw = line.strip() #f에서 Iterator로 꺼낸 각 줄(line)에 있는 엔터(\n)를 strip으로 제거하여 raw에게 배정함.
                if not raw: #엔터만 있는 줄은 strip을 통해 공백이 됨. 그러한 경우 공백은 False가 됨. 따라서 if now raw: 라는 건, raw가 거짓(false)이 아닐 때 즉, 공백이 아닐 때라는 의미.
                    continue #for 반복문(여기서는 for line in f)로 돌아가 반복.
                yield Transaction.from_dict(json.loads(raw)) #raw를 json 문법으로(json) 읽어(loads) Transaction 형식에 맞게(Transaction.from_dict) 대응하는 곳에 내보냄(yield)

    def read_snapshot(self) -> tuple[list[Transaction], str]:
        content = self.read_bytes()
        transactions = [
            Transaction.from_dict(json.loads(line))
            for line in content.decode("utf-8").splitlines()
            if line.strip()
        ]
        return transactions, hashlib.sha256(content).hexdigest()

    def read_bytes(self) -> bytes:
        with _exclusive_file_lock(self.path):
            return self.path.read_bytes()

    def iter_sorted(
        self,
        transactions: Iterable[Transaction] | None = None,
        reverse: bool = True,
    ) -> Iterator[Transaction]:
        def sort_key(transaction: Transaction) -> tuple[str, str]:
            return transaction.date, transaction.id

        source = self.iter_all() if transactions is None else transactions
        chunk_size = 1000

        with tempfile.TemporaryDirectory(dir=self.path.parent, prefix=".sort-") as temp_dir:
            chunks: list[Transaction] = []
            chunk_paths: list[Path] = []

            def write_chunk() -> None:
                chunks.sort(key=sort_key, reverse=reverse)
                chunk_path = Path(temp_dir) / f"{len(chunk_paths):06d}.jsonl"
                with chunk_path.open("w", encoding="utf-8") as chunk_file:
                    for transaction in chunks:
                        chunk_file.write(
                            json.dumps(transaction.to_dict(), ensure_ascii=False) + "\n"
                        )
                chunk_paths.append(chunk_path)
                chunks.clear()

            for transaction in source:
                chunks.append(transaction)
                if len(chunks) >= chunk_size:
                    write_chunk()

            if not chunk_paths:
                yield from sorted(chunks, key=sort_key, reverse=reverse)
                return
            if chunks:
                write_chunk()

            iterators = [self._iter_chunk(path) for path in chunk_paths]
            try:
                yield from heapq.merge(
                    *iterators, key=sort_key, reverse=reverse
                )
            finally:
                for iterator in iterators:
                    iterator.close()

    @staticmethod
    def _iter_chunk(path: Path) -> Generator[Transaction, None, None]:
        with path.open("r", encoding="utf-8") as chunk_file:
            for line in chunk_file:
                if line.strip():
                    yield Transaction.from_dict(json.loads(line))

    def append(self, tx: Transaction) -> Transaction: #tx라는 변수의 정의역을 Transaction으로 지정.
        with _exclusive_file_lock(self.path):
            for existing in self.iter_all():
                if (
                    tx.recurring_rule_id is not None
                    and existing.recurring_rule_id == tx.recurring_rule_id
                    and existing.date[:7] == tx.date[:7]
                ):
                    return existing
                if existing.id == tx.id:
                    raise BudgetAppError(
                        f"거래 ID 충돌이 발생했습니다: {tx.id}",
                        "다시 시도하여 새 ID를 발급받으세요.",
                    )
            with self.path.open("a", encoding="utf-8") as f: #이건 뭐 위에서도 쓴거니.
                f.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n") #tx를 dict로 변환(to_dict)한 뒤, json 문자열(str)로 변환(json.dumps)하고 파일 f에 작성(f.write). ascii는 True이면 유니코드로 저장, False면 원 형태로 저장.
        return tx

    def replace_all(
        self,
        transactions: Iterator[Transaction] | list[Transaction],
        expected_version: str | None = None,
    ) -> None: #transactions라는 변수의 정의역을 Transaction의 한 줄(Iterator)또는 전체(list)로 지정.
        with _exclusive_file_lock(self.path):
            current_content = self.path.read_bytes()
            current_version = hashlib.sha256(current_content).hexdigest()
            if expected_version is not None and current_version != expected_version:
                raise BudgetAppError(
                    "다른 작업에서 거래 데이터가 변경되어 저장하지 않았습니다.",
                    "최신 데이터를 다시 불러온 뒤 수정 작업을 반복하세요.",
                )

            fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp") #tempfile.mkstemp로 파일을 만들고, 경로를 self의 부모 폴더로, 확장자(suffix)는 tmp로 지정. 파일의 고윳값을 fd로, 생성 파일의 경로를 tmp_name이라는 변수에 저장.
            backup_tmp_name: str | None = None
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as tmp_file: #컴퓨터 os이 지정한 파일 고윳값을 파이썬에서 접근할 수 있는 형태로 열어(fdopen) 그 파일을 tmp_file이라고 지정.
                    for tx in transactions:
                        tmp_file.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n") #tx를 dict로 변환 후 json 문자열로 tmp_file에 저장.
                    tmp_file.flush()
                    os.fsync(tmp_file.fileno())

                backup_fd, backup_tmp_name = tempfile.mkstemp(
                    dir=self.path.parent, suffix=".bak.tmp"
                )
                with os.fdopen(backup_fd, "wb") as backup_tmp:
                    backup_tmp.write(current_content)
                    backup_tmp.flush()
                    os.fsync(backup_tmp.fileno())
                os.replace(backup_tmp_name, self.backup_path)
                backup_tmp_name = None
                os.replace(tmp_name, self.path) #self의 파일 자리에 tmp_file로 바꿔치기함.
            except Exception: #에러 발생 시
                if os.path.exists(tmp_name): #tmp_file의 경로(tmp_name)에 실제로 파일이 존재하면. 
                    os.remove(tmp_name) #tmp_file을 제거.(tmp_name에 맞는 경로에 있는 파일 제거.)
                if backup_tmp_name and os.path.exists(backup_tmp_name):
                    os.remove(backup_tmp_name)
                raise #발생한 에러를 알림.

class CategoryStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "categories.json" #파일을 data 폴더의 categories.json으로 지정.
        self.path.parent.mkdir(parents=True, exist_ok=True) #self.path의 부모 폴더인 data 폴더를 만듦.
        if not self.path.exists(): #self.path 파일이 존재하지 않을 때.
            self.save(DEFAULT_CATEGORIES) #DEFAULT_CATEGORIES로 categories.json 파일을 만듦.

    def load(self) -> list[str]:
        content = self.path.read_text(encoding="utf-8")
        categories = json.loads(content) if content.strip() else []
        if not isinstance(categories, list):
            raise BudgetAppError(
                "카테고리 파일 형식이 올바르지 않습니다.",
                "categories.json을 JSON 문자열 목록으로 확인하세요.",
            )
        if not categories:
            categories = DEFAULT_CATEGORIES.copy()
            self.save(categories)
        return categories #self의 파일(여기서는 categories)의 내용을 문자열로 읽어와 list로 변환하고 호출자에게 반환.

    def save(self, categories: list[str]) -> None:
        self.path.write_text(
            json.dumps(categories, ensure_ascii=False, indent=2), encoding="utf-8") #self 파일에 categories를 json 문자열로 변환하고 저장.

class BudgetStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "budgets.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.save({}) #내용 없으면 빈 dic의 파일 생성.
            
    def load(self) -> dict[str, int]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, budgets: dict[str, int]) -> None:
        self.path.write_text(
            json.dumps(budgets, ensure_ascii=False, indent=2), encoding="utf-8"
        )


class RecurringStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "recurring.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("[]", encoding="utf-8")

    def _load_unlocked(self) -> list[RecurringTransactionRule]:
        raw_rules = json.loads(self.path.read_text(encoding="utf-8"))
        return [RecurringTransactionRule.from_dict(raw) for raw in raw_rules]

    def load(self) -> list[RecurringTransactionRule]:
        with _exclusive_file_lock(self.path):
            return self._load_unlocked()

    def _save_unlocked(self, rules: list[RecurringTransactionRule]) -> None:
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                json.dump(
                    [rule.to_dict() for rule in rules],
                    tmp_file,
                    ensure_ascii=False,
                    indent=2,
                )
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
            raise

    def add(self, rule: RecurringTransactionRule) -> None:
        with _exclusive_file_lock(self.path):
            rules = self._load_unlocked()
            if any(existing.id == rule.id for existing in rules):
                raise BudgetAppError(
                    f"반복 규칙 ID 충돌이 발생했습니다: {rule.id}",
                    "다시 시도하세요.",
                )
            rules.append(rule)
            self._save_unlocked(rules)

    def remove(self, rule_id: str) -> None:
        with _exclusive_file_lock(self.path):
            rules = self._load_unlocked()
            remaining = [rule for rule in rules if rule.id != rule_id]
            if len(remaining) == len(rules):
                raise BudgetAppError(
                    f"반복 규칙 ID를 찾을 수 없습니다: {rule_id}",
                    "recurring list 명령으로 ID를 확인하세요.",
                )
            self._save_unlocked(remaining)
    


