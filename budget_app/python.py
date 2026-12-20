import json
from typing import Iterable, Iterator
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Transaction:
    id: str #아이디는 글자이기에.
    amount: int #양은 숫자이며 정수값이므로.
    category: str #카테고리, 즉 종류이므로 글자로.

    def to_dict(self) -> dict: #self를 입력값으로 가지고 dict를 반환하는 to_dict 함수 정의.
        return {
            "id": self.id,
            "amount": self.amount,
            "category": self.category,
        } #각 id, amount, category에 self.~ 라는 대응하는 값을 저장.

    @classmethod
    def from_dict(cls, data: dict) -> "Transaction": #cls(class)를 보고 그에 맞는 값을 찾아 Transaction에 옳겨 놓음.
        return cls(
            id=str(data["id"]),
            amount=int(data["amount"]),
            category=str(data["category"]),
        )

class TransactionRepository:
    def __init__(self, path: Path) -> None: #self와 path(변수):Path(경로)를 확인하고 대응시키고 매개변수로 저장.
        self.path = path

    def append(self, tx: Transaction) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            line = json.dumps(tx.to_dict(), ensure_ascii=False)
            f.write(line + "\n") #C언어에서만 쓰는게 아니네.
        

    def iter_all(self) -> Iterator[Transaction]:
        if not self.path.exists(): 
            return
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                yield Transaction.from_dict(data)

    def replace_all(self, transactions: Iterable[Transaction]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.path.parent, 
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            for tx in transactions:
                line = json.dumps(tx.to_dict(), ensure_ascii=False)
                tmp.write(line + "\n")
        os.replace(tmp_path, self.path)

        
                