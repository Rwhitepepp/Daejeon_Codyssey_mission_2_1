from dataclasses import dataclass, field, asdict #dataclass는 일종의 집합 역할, field는 
from typing import Any #여기서 Any는 형식 상관 없이 들어올 수 있다는 것.

@dataclass 
class Transaction:
   id: str
   date: str
   type: str
   amount: int
   category: str
   memo: str = ""
   tags: list[str] = field(default_factory=list)
   recurring_rule_id: str | None = None

   def to_dict(self) -> dict[str, Any]:
      return asdict(self) #self를 dict[문자열, Any] 형태로 변환.

   @classmethod
   def from_dict(cls, data: dict[str, Any]) -> "Transaction":
      return cls(
         id=str(data["id"]),
         date=str(data["date"]),
         type=str(data["type"]),
         amount=int(data["amount"]),
         category=str(data["category"]),
         memo=str(data.get("memo", "")),
         tags=list(data.get("tags", [])),
         recurring_rule_id=data.get("recurring_rule_id"),
      )


@dataclass
class RecurringTransactionRule:
   id: str
   start_month: str
   day: int
   type: str
   amount: int
   category: str
   memo: str = ""
   tags: list[str] = field(default_factory=list)

   def to_dict(self) -> dict[str, Any]:
      return asdict(self)

   @classmethod
   def from_dict(cls, data: dict[str, Any]) -> "RecurringTransactionRule":
      return cls(
         id=str(data["id"]),
         start_month=str(data["start_month"]),
         day=int(data["day"]),
         type=str(data["type"]),
         amount=int(data["amount"]),
         category=str(data["category"]),
         memo=str(data.get("memo", "")),
         tags=list(data.get("tags", [])),
      )

