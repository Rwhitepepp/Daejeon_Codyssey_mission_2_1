from dataclasses import dataclass, field, asdict #dataclass는 일종의 집합 역할, field는 
from typing import Any #여기서 Any는 형식 상관 없이 들어올 수 있다는 것.

@dataclass 
class Transaction:
   id: str
   data: str
   type: str
   amount: int
   category: str
   memo: str = ""
   tags: list[str] = field(default_factory=list)



