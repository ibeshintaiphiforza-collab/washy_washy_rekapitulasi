import sqlite3
import tempfile
from contextlib import closing
import unittest
from datetime import date
from pathlib import Path

from database import initialize_database, load_day, save_day, save_employee, employees
from finance import build_report, wage, week_start, worked_minutes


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
