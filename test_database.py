import sqlite3
import tempfile
from contextlib import closing
import unittest
from pathlib import Path

from database import initialize_database, load_day, save_day, save_employee, employees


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
