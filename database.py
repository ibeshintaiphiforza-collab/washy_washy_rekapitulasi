"""Inisialisasi penyimpanan lokal untuk aplikasi laundry."""

import sqlite3
from contextlib import closing
from pathlib import Path

DATABASE_PATH = Path(__file__).resolve().parent / "data" / "laundry.sqlite3"


def initialize_database(path: Path = DATABASE_PATH) -> None:
    """Siapkan database kosong tanpa mengubah database yang sudah ada."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS app_metadata "
            "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                hourly_rate INTEGER NOT NULL CHECK(hourly_rate >= 0),
                active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS daily_entries (
                date TEXT PRIMARY KEY, cash INTEGER NOT NULL CHECK(cash >= 0),
                transfer INTEGER NOT NULL CHECK(transfer >= 0)
            );
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY, date TEXT NOT NULL REFERENCES daily_entries(date) ON DELETE CASCADE,
                description TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount > 0)
            );
            CREATE TABLE IF NOT EXISTS shifts (
                date TEXT NOT NULL REFERENCES daily_entries(date) ON DELETE CASCADE,
                employee_id INTEGER NOT NULL REFERENCES employees(id),
                arrival TEXT, departure TEXT, hourly_rate INTEGER NOT NULL CHECK(hourly_rate >= 0),
                PRIMARY KEY(date, employee_id)
            );
        """)
        connection.execute(
            "INSERT OR REPLACE INTO app_metadata (key, value) VALUES (?, ?)",
            ("schema_version", "2"),
        )


def connect(path: Path = DATABASE_PATH) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def employees(path: Path = DATABASE_PATH) -> list[sqlite3.Row]:
    with closing(connect(path)) as connection:
        return connection.execute("SELECT * FROM employees ORDER BY name, id").fetchall()


def save_employee(name: str, rate: int, active: bool, employee_id: int | None = None,
                  path: Path = DATABASE_PATH) -> None:
    name = name.strip()
    if not name or rate < 0:
        raise ValueError("Nama wajib diisi dan tarif tidak boleh negatif.")
    with closing(connect(path)) as connection, connection:
        if employee_id is None:
            connection.execute("INSERT INTO employees (name, hourly_rate, active) VALUES (?, ?, ?)",
                               (name, rate, int(active)))
        else:
            result = connection.execute("UPDATE employees SET name=?, hourly_rate=?, active=? WHERE id=?",
                                        (name, rate, int(active), employee_id))
            if result.rowcount != 1:
                raise ValueError("Karyawan tidak ditemukan.")


def load_day(date: str, path: Path = DATABASE_PATH) -> tuple:
    with closing(connect(path)) as connection:
        entry = connection.execute("SELECT * FROM daily_entries WHERE date=?", (date,)).fetchone()
        expenses = connection.execute("SELECT description, amount FROM expenses WHERE date=? ORDER BY id", (date,)).fetchall()
        shifts = connection.execute("SELECT * FROM shifts WHERE date=?", (date,)).fetchall()
        return entry, expenses, {row['employee_id']: row for row in shifts}


def save_day(date: str, cash: int, transfer: int, expenses: list[tuple[str, int]],
             shifts: list[tuple[int, str | None, str | None, int]],
             path: Path = DATABASE_PATH) -> None:
    if cash < 0 or transfer < 0 or any(not desc.strip() or amount <= 0 for desc, amount in expenses):
        raise ValueError("Nominal omzet tidak boleh negatif; belanja membutuhkan keterangan dan nominal positif.")
    with closing(connect(path)) as connection, connection:
        connection.execute("INSERT INTO daily_entries (date, cash, transfer) VALUES (?, ?, ?) "
                           "ON CONFLICT(date) DO UPDATE SET cash=excluded.cash, transfer=excluded.transfer",
                           (date, cash, transfer))
        connection.execute("DELETE FROM expenses WHERE date=?", (date,))
        connection.executemany("INSERT INTO expenses (date, description, amount) VALUES (?, ?, ?)",
                               [(date, desc.strip(), amount) for desc, amount in expenses])
        connection.execute("DELETE FROM shifts WHERE date=?", (date,))
        connection.executemany("INSERT INTO shifts (date, employee_id, arrival, departure, hourly_rate) VALUES (?, ?, ?, ?, ?)",
                               [(date, *shift) for shift in shifts])
