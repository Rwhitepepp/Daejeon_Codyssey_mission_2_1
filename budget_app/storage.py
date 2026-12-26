import json, os, tempfile
from pathlib import Path
from typing import Iterator
from .models import Transaction

DEFAULT_CATEGORIES = ["food", "transport", "rent", "salary", "etc"] #기본 카테고리 지정

class TransactionRepository:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "transactions.jsonl" #self의 path를 data_dir(ectory)의 transactions로 설정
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

    def append(self, tx: Transaction) -> None: #tx라는 변수의 정의역을 Transaction으로 지정.
        with self.path.open("a", encoding="utf-8") as f: #이건 뭐 위에서도 쓴거니.
            f.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n") #tx를 dict로 변환(to_dict)한 뒤, json 문자열(str)로 변환(json.dumps)하고 파일 f에 작성(f.write). ascii는 True이면 유니코드로 저장, False면 원 형태로 저장.

    def replace_all(self, transactions: Iterator[Transaction] | list[Transaction]) -> None: #transactions라는 변수의 정의역을 Transaction의 한 줄(Iterator)또는 전체(list)로 지정.
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp") #tempfile.mkstemp로 파일을 만들고, 경로를 self의 부모 폴더로, 확장자(suffix)는 tmp로 지정. 파일의 고윳값을 fd로, 생성 파일의 경로를 tmp_name이라는 변수에 저장.
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file: #컴퓨터 os이 지정한 파일 고윳값을 파이썬에서 접근할 수 있는 형태로 열어(fdopen) 그 파일을 tmp_file이라고 지정.
                for tx in transactions:
                    tmp_file.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n") #tx를 dict로 변환 후 json 문자열로 tmp_file에 저장.
            os.replace(tmp_name, self.path) #self의 파일 자리에 tmp_file로 바꿔치기함.
        except Exception: #에러 발생 시
            if os.path.exists(tmp_name): #tmp_file의 경로(tmp_name)에 실제로 파일이 존재하면. 
                os.remove(tmp_name) #tmp_file을 제거.(tmp_name에 맞는 경로에 있는 파일 제거.)
            raise #발생한 에러를 알림.

class CategoryStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "categories.json" #파일을 data 폴더의 categories.json으로 지정.
        self.path.parent.mkdir(parents=True, exist_ok=True) #self.path의 부모 폴더인 data 폴더를 만듦.
        if not self.path.exists(): #self.path 파일이 존재하지 않을 때.
            self.save(DEFAULT_CATEGORIES) #DEFAULT_CATEGORIES로 categories.json 파일을 만듦.

    def load(self) -> list[str]:
        return json.loads(self.path.read_text(encoding="utf-8")) #self의 파일(여기서는 categories)의 내용을 문자열로 읽어와 list로 변환하고 호출자에게 반환.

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
    


