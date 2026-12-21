from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Transaction:
    id: str
    date: str
    type: str
    amount: int
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Transaction":
        raw_tags = data.get("tags", [])
        if not isinstance(raw_tags, list):
            raise ValueError("tags must be a list")
        try:
            amount = int(data["amount"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid transaction amount") from exc
        return cls(
            id=str(data["id"]),
            date=str(data["date"]),
            type=str(data["type"]),
            amount=amount,
            category=str(data["category"]),
            memo=str(data.get("memo", "")),
            tags=[str(tag) for tag in raw_tags],
        )


@dataclass(frozen=True)
class ImportResult:
    processed: int
    skipped: int