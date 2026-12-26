import csv
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from budget_app.exceptions import BudgetAppError
from budget_app.models import Transaction
from budget_app.service import BudgetService
from budget_app.storage import CategoryStore, TransactionRepository


class TransactionRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repository = TransactionRepository(Path(self.temp_dir.name))

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_replace_all_keeps_previous_file_as_backup(self) -> None:
        transaction = Transaction(
            id="TX-000001",
            date="2026-12-01",
            type="expense",
            amount=100,
            category="food",
        )
        self.repository.append(transaction)
        previous_content = self.repository.path.read_bytes()

        self.repository.replace_all([], expected_version=hashlib.sha256(previous_content).hexdigest())

        self.assertEqual(self.repository.backup_path.read_bytes(), previous_content)
        self.assertEqual(self.repository.path.read_bytes(), b"")

    def test_replace_all_rejects_stale_snapshot(self) -> None:
        first = Transaction("TX-000001", "2026-12-01", "expense", 100, "food")
        self.repository.append(first)
        snapshot, version = self.repository.read_snapshot()
        second = Transaction("TX-000002", "2026-12-02", "expense", 200, "food")
        self.repository.append(second)

        with self.assertRaises(BudgetAppError):
            self.repository.replace_all(snapshot, expected_version=version)

        self.assertEqual(
            [transaction.id for transaction in self.repository.iter_all()],
            ["TX-000001", "TX-000002"],
        )

    def test_iter_sorted_spills_and_merges_large_input(self) -> None:
        transactions = [
            Transaction(
                id=f"TX-{index:06d}",
                date=f"2026-01-{index % 31 + 1:02d}",
                type="expense",
                amount=index,
                category="food",
            )
            for index in range(1005)
        ]

        actual = list(self.repository.iter_sorted(transactions))

        self.assertEqual(
            [(tx.date, tx.id) for tx in actual],
            sorted(((tx.date, tx.id) for tx in transactions), reverse=True),
        )


class CategoryStoreTests(unittest.TestCase):
    def test_empty_category_file_is_initialized_with_defaults(self) -> None:
        for empty_content in ("", "[]"):
            with self.subTest(content=empty_content), tempfile.TemporaryDirectory() as temp_dir:
                store = CategoryStore(Path(temp_dir))
                store.path.write_text(empty_content, encoding="utf-8")

                categories = store.load()

                self.assertEqual(categories, ["food", "transport", "rent", "salary", "etc"])
                self.assertEqual(store.load(), categories)


class CsvImportTests(unittest.TestCase):
    def test_search_returns_newest_transactions_first(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = BudgetService(Path(temp_dir))
            service.add_transaction("2026-12-01", "expense", "food", 100)
            service.add_transaction("2026-12-20", "expense", "food", 200)

            results = list(service.search_transactions())

            self.assertEqual(
                [transaction.date for transaction in results],
                ["2026-12-20", "2026-12-01"],
            )

    def test_import_continues_after_invalid_row_and_reports_row_number(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            csv_path = root / "transactions.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(["date", "type", "category", "amount"])
                writer.writerow(["2026-12-01", "expense", "food", "100"])
                writer.writerow(["invalid-date", "expense", "food", "200"])
                writer.writerow(["2026-12-03", "income", "salary", "300"])

            service = BudgetService(root)
            result = service.import_csv(csv_path)

            self.assertEqual(result.imported_count, 2)
            self.assertEqual(len(result.errors), 1)
            self.assertEqual(result.errors[0][0], 3)
            self.assertEqual(len(list(service.tx_repo.iter_all())), 2)

    def test_export_requires_and_applies_date_filter(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            service = BudgetService(root)
            service.add_transaction("2026-12-01", "expense", "food", 100)
            service.add_transaction("2027-01-01", "expense", "food", 200)
            output_path = root / "month.csv"

            count = service.export_csv(output_path, month="2026-12")

            self.assertEqual(count, 1)
            with output_path.open("r", encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual([row["date"] for row in rows], ["2026-12-01"])
            with self.assertRaises(BudgetAppError):
                service.export_csv(root / "unfiltered.csv")


class RecurringAndBackupTests(unittest.TestCase):
    def test_summary_generates_monthly_rule_once_and_clamps_to_month_end(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            service = BudgetService(root)
            rule = service.add_recurring_transaction(
                "2026-02", 31, "expense", "rent", 500
            )

            service.get_summary("2026-02")
            service.get_summary("2026-02")
            transactions = list(service.tx_repo.iter_all())

            self.assertEqual(len(transactions), 1)
            self.assertEqual(transactions[0].date, "2026-02-28")
            self.assertEqual(transactions[0].recurring_rule_id, rule.id)

    def test_backup_command_creates_timestamped_archive(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            service = BudgetService(Path(temp_dir))

            backup_path = service.create_backup()

            self.assertRegex(backup_path.name, r"^budget_backup_\d{8}_\d{6}_\d{6}\.zip$")
            with zipfile.ZipFile(backup_path) as archive:
                self.assertEqual(
                    set(archive.namelist()),
                    {
                        "transactions.jsonl",
                        "categories.json",
                        "budgets.json",
                        "recurring.json",
                    },
                )


if __name__ == "__main__":
    unittest.main()
