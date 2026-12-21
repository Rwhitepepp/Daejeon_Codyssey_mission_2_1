import csv
import inspect
import tempfile
import unittest
from pathlib import Path

from budget_app.cli import build_parser
from budget_app.exceptions import BudgetAppError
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

        self.service.set_budget("2026-02", 4000)
        summary = self.service.get_summary("2026-02")
        self.assertEqual(summary["budget"], 4000)
        self.assertEqual(summary["usage_percent"], 125.0)
        self.assertTrue(summary["over_budget"])
        with self.assertRaisesRegex(BudgetAppError, "사용 중"):
            self.service.remove_category("snack")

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
            writer.writerow({
                "date": "invalid-date",
                "type": "expense",
                "category": "food",
                "amount": "500",
                "memo": "skip this",
                "tags": "",
            })

        result = self.service.import_csv(csv_path)
        self.assertEqual(result.processed, 1)
        self.assertEqual(result.skipped, 1)
        self.assertEqual(
            self.service.export_csv(export_path, month="2026-03"),
            1,
        )
        with export_path.open("r", encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(rows[0]["amount"], "7000")

    def test_list_and_search_are_generators(self) -> None:
        first = self.service.add_transaction("2026-01-15", "expense", "food", 1500)
        second = self.service.add_transaction("2026-01-16", "expense", "food", 2500)
        self.assertTrue(inspect.isgenerator(self.service.iter_list()))
        self.assertTrue(inspect.isgenerator(self.service.iter_search(category="food")))
        self.assertEqual(
            [transaction.id for transaction in self.service.iter_list(2)],
            [second.id, first.id],
        )

    def test_missing_transaction_is_reported(self) -> None:
        with self.assertRaisesRegex(BudgetAppError, "없는 데이터"):
            self.service.delete_transaction("TX-999999")
        with self.assertRaisesRegex(BudgetAppError, "없는 데이터"):
            self.service.update_transaction("TX-999999", amount=100)

    def test_empty_month_summary(self) -> None:
        summary = self.service.get_summary("2026-12")
        self.assertEqual(summary["count"], 0)
        self.assertEqual(summary["income"], 0)
        self.assertEqual(summary["expense"], 0)

    def test_global_and_command_data_dir_options(self) -> None:
        parser = build_parser()
        global_args = parser.parse_args([
            "--data-dir", "custom-data", "budget", "set",
            "--month", "2026-01", "--amount", "1000",
        ])
        command_args = parser.parse_args([
            "budget", "set", "--month", "2026-01", "--amount", "1000",
            "--data-dir", "custom-data",
        ])
        self.assertEqual(global_args.data_dir, "custom-data")
        self.assertEqual(command_args.data_dir, "custom-data")


if __name__ == "__main__":
    unittest.main()
