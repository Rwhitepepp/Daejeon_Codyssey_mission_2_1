import tempfile
import unittest
import csv
from pathlib import Path

from budget_app.models import Transaction
from budget_app.service import BudgetService


class BudgetServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.service = BudgetService(Path(self.temp_dir.name))

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_add_update_delete_and_summary(self) -> None:
        tx = self.service.add_transaction(
            "2026-01-15", "expense", "food", "15000", "lunch", ["meal"]
        )
        self.assertEqual(tx.id, "TX-000001")

        updated = self.service.update_transaction(tx.id, amount="18000", memo="저녁")
        self.assertEqual(updated.amount, 18000)

        summary = self.service.get_summary("2026-01")
        self.assertEqual(summary["count"], 1)
        self.assertEqual(summary["expense"], 18000)

        self.service.delete_transaction(tx.id)
        self.assertEqual(list(self.service.tx_repo.iter_all()), [])

    def test_category_and_budget(self) -> None:
        self.service.add_category("snack")
        tx = self.service.add_transaction("2026-02-01", "expense", "snack", 5000)
        self.assertEqual(tx.category, "snack")

        self.service.set_budget("2026-02", "snack", 4000)
        statuses = self.service.get_budget_status("2026-02")
        self.assertEqual(statuses[0]["remaining"], -1000)
        self.assertEqual(statuses[0]["percent"], 125.0)

    def test_csv_import_export(self) -> None:
        csv_path = Path(self.temp_dir.name) / "input.csv"
        export_path = Path(self.temp_dir.name) / "output.csv"
        with csv_path.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(
                target,
                fieldnames=["date", "type", "category", "amount", "memo", "tags"],
            )
            writer.writeheader()
            writer.writerow({
                "date": "2026-03-01",
                "type": "expense",
                "category": "food",
                "amount": "7000",
                "memo": "카페",
                "tags": "coffee,snack",
            })

        self.assertEqual(self.service.import_csv(csv_path), 1)
        self.assertEqual(self.service.export_csv(export_path), 1)
        with export_path.open("r", encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(rows[0]["amount"], "7000")


if __name__ == "__main__":
    unittest.main()
