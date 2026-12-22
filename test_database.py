import sqlite3
import tempfile
from contextlib import closing
import unittest
from datetime import date, datetime, time
from pathlib import Path

from openpyxl import Workbook

from database import initialize_database, load_day, save_day, save_employee, employees
from excel_import import DEFAULT_HOURLY_RATE, apply_import, build_preview, read_workbook
from finance import build_report, wage, week_start, worked_minutes


def _build_workbook(path: Path) -> None:
    """Tiru potongan kecil berkas Excel pemilik untuk pengujian impor."""
    book = Workbook()
    cash = book.active
    cash.title = "CASHatauTF"
    cash.append(["DAY", "TANGGAL", "CASH", "TF", "TOTAL"])
    cash.append([1, datetime(2026, 12, 6), 211500, 119000, 330500])
    cash.append([2, datetime(2026, 12, 7), 132500, 228000, 360500])
    cash.append([3, datetime(2026, 12, 23), None, None, None])

    wages = book.create_sheet("GAJI")
    wages.append(["DAY", "HARI", "TANGGAL", "NAMA", "DATANG", "PULANG", "JAM", "gaji", "TOTAL"])
    wages.append([1, "MINGGU", datetime(2026, 12, 6), "LULUK", time(7, 0), time(16, 30), None, 57000, 159000])
    wages.append([None, None, datetime(2026, 12, 6), "SOLEH", time(7, 0), time(16, 30), None, 57000, None])
    wages.append([None, None, datetime(2026, 12, 6), "DIAN", time(11, 0), time(18, 30), None, 45000, None])
    wages.append([None, None, datetime(2026, 12, 6), "LULUK", time(7, 0), time(16, 30), None, 57000, None])
    wages.append([2, "SENIN", datetime(2026, 12, 7), "LULUK", time(0, 0), time(0, 0), None, 0, 137100])
    wages.append([None, None, datetime(2026, 12, 7), "SOLEH", time(12, 36), time(20, 15), None, 45900, None])
    wages.append([None, None, datetime(2026, 12, 7), "DIAN", time(7, 42), time(15, 15), None, 45300, None])
    wages.append([None, None, None, "TOTAL", None, None, None, 694400, 879000])

    week = book.create_sheet("MINGGU SATU")
    week.append(["DAY", "NO", "HARI", "TANGGAL", "IN/OUT", "TRANSAKSI", "JENIS", "NOMINAL", "SALDO"])
    week.append([1, 1, "MINGGU", datetime(2026, 12, 6), "INCOME", "OMZET", "CASH", 211500, 211500])
    week.append([None, 2, "MINGGU", datetime(2026, 12, 6), "OUTCOME", "GAJI", "CASH", 159000, 52500])
    week.append([None, 3, "MINGGU", datetime(2026, 12, 6), "OUTCOME", "BELANJA", "CASH", 18000, 34500])
    week.append([2, 4, "SABTU", datetime(2026, 12, 12), "OUTCOME", "GAJI (ONGKOS)", "CASH", 200000, -165500])
    week.append([None, 5, "SABTU", datetime(2026, 12, 12), "INCOME", "OMZET", "TRANSFER", 970000, 804500])

    book.save(path)


class ExcelImportTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.folder = Path(self._directory.name)
        self.excel = self.folder / "WASHY-WASHY BALANCE.xlsx"
        _build_workbook(self.excel)
        self.database = self.folder / "laundry.sqlite3"
        initialize_database(self.database)

    def _preview(self):
        return build_preview(read_workbook(self.excel), self.database)

    def test_parses_only_the_owner_source_sheets(self):
        preview = self._preview()
        by_date = {row["date"]: row for row in preview["days"]}
        self.assertEqual(sorted(by_date), ["2026-12-06", "2026-12-07", "2026-12-12"])
        first = by_date["2026-12-06"]
        self.assertEqual((first["cash"], first["transfer"]), (211500, 119000))
        self.assertEqual(first["wage"], 159000)
        self.assertEqual([(item["description"], item["amount"]) for item in first["expenses"]], [("BELANJA", 18000)])
        saturday = by_date["2026-12-12"]
        self.assertEqual([(item["description"], item["amount"]) for item in saturday["expenses"]], [("GAJI (ONGKOS)", 200000)])
        self.assertEqual(saturday["cash"], 0)

    def test_ignores_libur_totals_and_duplicate_staff_rows(self):
        preview = self._preview()
        by_date = {row["date"]: row for row in preview["days"]}
        self.assertEqual(sorted(shift["name"] for shift in by_date["2026-12-06"]["shifts"]), ["DIAN", "LULUK", "SOLEH"])
        self.assertEqual(sorted(shift["name"] for shift in by_date["2026-12-07"]["shifts"]), ["DIAN", "SOLEH"])
        messages = " ".join(item["message"] for item in preview["problems"])
        self.assertIn("sudah tercatat", messages)
        self.assertIn("total", messages)

    def test_cash_sheet_wages_and_transfers_are_not_taken_from_the_cash_book(self):
        preview = self._preview()
        day = next(row for row in preview["days"] if row["date"] == "2026-12-06")
        self.assertEqual(day["wage"], 159000)
        self.assertEqual(day["shopping"], 18000)
        self.assertEqual(day["cash"], 211500)

    def test_blank_cash_dates_are_skipped_with_a_note(self):
        preview = self._preview()
        self.assertNotIn("2026-12-23", [row["date"] for row in preview["days"]])
        self.assertTrue(any("2026-12-23" in item["message"] for item in preview["problems"]))

    def test_apply_creates_employees_and_matches_the_owner_balance_example(self):
        parsed = read_workbook(self.excel)
        result = apply_import(parsed, path=self.database)
        self.assertEqual(sorted(result["imported"]), ["2026-12-06", "2026-12-07", "2026-12-12"])
        self.assertEqual(sorted(result["added_employees"]), ["DIAN", "LULUK", "SOLEH"])
        self.assertTrue(Path(result["backup"]).exists())
        self.assertEqual([row["hourly_rate"] for row in employees(self.database)], [DEFAULT_HOURLY_RATE] * 3)

        report = build_report(self.database)
        week = report["weeks"][0]
        first = next(day for day in week["days"] if day["date"] == "2026-12-06")
        self.assertEqual(first["wage"], 159000)
        self.assertEqual(first["shopping"], 18000)
        self.assertEqual(first["week_balance"], 34500)

    def test_reimport_skips_existing_dates_and_never_duplicates(self):
        parsed = read_workbook(self.excel)
        apply_import(parsed, path=self.database)
        again = apply_import(parsed, path=self.database)
        self.assertEqual(again["imported"], [])
        self.assertEqual(sorted(again["skipped"]), ["2026-12-06", "2026-12-07", "2026-12-12"])
        self.assertEqual(again["added_employees"], [])
        self.assertEqual(len(employees(self.database)), 3)

        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM daily_entries").fetchone()[0], 3)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM expenses").fetchone()[0], 2)

    def test_replace_option_overwrites_only_the_chosen_dates(self):
        parsed = read_workbook(self.excel)
        apply_import(parsed, path=self.database)
        save_day("2026-12-06", 1, 1, [("Manual", 5)], [], path=self.database)

        preview = build_preview(parsed, self.database)
        self.assertEqual(preview["existing_dates"], ["2026-12-06", "2026-12-07", "2026-12-12"])

        result = apply_import(parsed, replace_dates=["2026-12-06"], path=self.database)
        self.assertEqual(result["replaced"], ["2026-12-06"])
        self.assertEqual(sorted(result["skipped"]), ["2026-12-07", "2026-12-12"])
        entry, expenses, _ = load_day("2026-12-06", self.database)
        self.assertEqual(entry["cash"], 211500)
        self.assertEqual([(row["description"], row["amount"]) for row in expenses], [("BELANJA", 18000)])

    def test_excel_file_is_never_modified(self):
        before = self.excel.read_bytes()
        parsed = read_workbook(self.excel)
        build_preview(parsed, self.database)
        apply_import(parsed, path=self.database)
        self.assertEqual(self.excel.read_bytes(), before)


class FinanceTests(unittest.TestCase):
    def test_worked_minutes_handles_overnight_shift(self):
        self.assertEqual(worked_minutes("09:00", "17:00"), 480)
        self.assertEqual(worked_minutes("22:00", "06:00"), 480)
        self.assertEqual(worked_minutes(None, None), 0)

    def test_wage_rounds_to_nearest_rupiah(self):
        self.assertEqual(wage(480, 6000), 48000)
        self.assertEqual(wage(30, 6000), 3000)

    def test_week_start_is_sunday(self):
        self.assertEqual(week_start(date(2026, 12, 6)).isoformat(), "2026-12-06")
        self.assertEqual(week_start(date(2026, 12, 12)).isoformat(), "2026-12-06")

    def test_six_december_balance_matches_owner_example(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.sqlite3"
            initialize_database(path)
            save_employee("Ani", 19875, True, path=path)
            person = employees(path)[0]
            save_day("2026-12-06", 211500, 0, [], [(person['id'], "08:00", "16:00", 19875)], path)
            report = build_report(path)
            week = report["weeks"][0]
            day = week["days"][0]
            self.assertEqual(day["wage"], 159000)
            self.assertEqual(day["cash"], 211500)
            self.assertEqual(day["shopping"], 0)
            self.assertEqual(day["week_balance"], 52500)
            self.assertEqual(day["running"], 52500)
            self.assertEqual(report["running_balance"], 52500)


class DatabaseTests(unittest.TestCase):
    def test_initialization_is_repeatable_and_preserves_existing_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data" / "laundry.sqlite3"
            initialize_database(path)
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute(
                    "INSERT INTO app_metadata (key, value) VALUES (?, ?)",
                    ("test", "tersimpan"),
                )
            initialize_database(path)
            with closing(sqlite3.connect(path)) as connection:
                values = dict(connection.execute("SELECT key, value FROM app_metadata"))
            self.assertEqual(values, {"schema_version": "2", "test": "tersimpan"})

    def test_daily_entry_retains_rate_and_replaces_expenses(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.sqlite3"
            initialize_database(path)
            save_employee("Ani", 6000, True, path=path)
            person = employees(path)[0]
            save_day("2026-12-06", 10000, 2000, [("Sabun", 3000)], [(person['id'], "09:00", "17:00", person['hourly_rate'])], path)
            save_employee("Ani baru", 7000, False, person['id'], path)
            entry, expenses, shifts = load_day("2026-12-06", path)
            self.assertEqual((entry['cash'], entry['transfer']), (10000, 2000))
            self.assertEqual(shifts[person['id']]['hourly_rate'], 6000)
            save_day("2026-12-06", 11000, 2000, [("Pewangi", 4000)], [(person['id'], None, None, shifts[person['id']]['hourly_rate'])], path)
            entry, expenses, shifts = load_day("2026-12-06", path)
            self.assertEqual([(row['description'], row['amount']) for row in expenses], [("Pewangi", 4000)])
            self.assertEqual(shifts[person['id']]['hourly_rate'], 6000)
            self.assertIsNone(shifts[person['id']]['arrival'])
            self.assertEqual(employees(path)[0]['name'], "Ani baru")


if __name__ == "__main__":
    unittest.main()
