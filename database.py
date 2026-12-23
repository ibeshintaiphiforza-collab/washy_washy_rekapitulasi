"""Inisialisasi penyimpanan lokal untuk aplikasi laundry."""

import sqlite3
from contextlib import closing
from datetime import datetime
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
        # Tahap A: tabel tambahan. Semua memakai CREATE TABLE IF NOT EXISTS,
        # jadi database lama tetap aman dan tidak ada tabel lama yang diubah.
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS cash_counts (
                id INTEGER PRIMARY KEY,
                date TEXT NOT NULL,
                drawer INTEGER NOT NULL CHECK(drawer >= 0),
                bank INTEGER NOT NULL CHECK(bank >= 0),
                expected INTEGER NOT NULL DEFAULT 0,
                note TEXT NOT NULL DEFAULT '',
                recorded_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS day_notes (
                date TEXT PRIMARY KEY,
                closed INTEGER NOT NULL DEFAULT 0 CHECK(closed IN (0, 1)),
                note TEXT NOT NULL DEFAULT ''
            );
        """)
        # Tahap B: biaya rutin bulanan. Hanya dipakai untuk perkiraan laba di
        # menu Analisis, tidak pernah mengurangi saldo kas.
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS routine_costs (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK(amount > 0),
                start_month TEXT NOT NULL,
                end_month TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1)),
                note TEXT NOT NULL DEFAULT ''
            );
        """)
        # Tahap C: slip gaji mingguan dan kasbon. Keduanya hanya catatan
        # pembayaran; gaji sudah dihitung sebagai pengeluaran oleh finance,
        # jadi tabel ini tidak pernah menambah atau mengurangi saldo kas.
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS payslips (
                id INTEGER PRIMARY KEY,
                week_start TEXT NOT NULL,
                employee_id INTEGER NOT NULL REFERENCES employees(id),
                amount INTEGER NOT NULL CHECK(amount >= 0),
                paid_at TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                UNIQUE(week_start, employee_id)
            );
            CREATE TABLE IF NOT EXISTS kasbon (
                id INTEGER PRIMARY KEY,
                date TEXT NOT NULL,
                employee_id INTEGER NOT NULL REFERENCES employees(id),
                amount INTEGER NOT NULL CHECK(amount > 0),
                note TEXT NOT NULL DEFAULT '',
                recorded_at TEXT NOT NULL
            );
        """)
        connection.execute(
            "INSERT OR REPLACE INTO app_metadata (key, value) VALUES (?, ?)",
            ("schema_version", "5"),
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


def save_cash_count(date: str, drawer: int, bank: int, expected: int, note: str = "",
                    path: Path = DATABASE_PATH, recorded_at: str | None = None) -> int:
    """Simpan satu pemeriksaan uang fisik; riwayat lama tidak pernah dihapus."""
    if drawer < 0 or bank < 0:
        raise ValueError("Uang di laci dan di rekening tidak boleh negatif.")
    stamp = recorded_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(connect(path)) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO cash_counts (date, drawer, bank, expected, note, recorded_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (date, int(drawer), int(bank), int(expected), note.strip(), stamp),
        )
        return int(cursor.lastrowid)


def cash_counts(path: Path = DATABASE_PATH, limit: int | None = None) -> list[sqlite3.Row]:
    """Riwayat pemeriksaan kas, terbaru lebih dulu."""
    query = "SELECT * FROM cash_counts ORDER BY recorded_at DESC, id DESC"
    if limit is not None:
        query += f" LIMIT {int(limit)}"
    with closing(connect(path)) as connection:
        return connection.execute(query).fetchall()


def delete_cash_count(count_id: int, path: Path = DATABASE_PATH) -> None:
    """Hapus satu baris riwayat pemeriksaan kas yang salah isi."""
    with closing(connect(path)) as connection, connection:
        result = connection.execute("DELETE FROM cash_counts WHERE id=?", (int(count_id),))
        if result.rowcount != 1:
            raise ValueError("Riwayat pemeriksaan kas tidak ditemukan.")


def day_notes(path: Path = DATABASE_PATH) -> dict[str, dict]:
    """Catatan per tanggal: penanda toko libur dan keterangan singkat."""
    with closing(connect(path)) as connection:
        return {
            row["date"]: {"closed": bool(row["closed"]), "note": row["note"]}
            for row in connection.execute("SELECT date, closed, note FROM day_notes")
        }


def save_day_note(date: str, closed: bool, note: str = "", path: Path = DATABASE_PATH) -> None:
    """Tandai satu tanggal sebagai libur atau beri keterangan tanpa mengubah omzet."""
    with closing(connect(path)) as connection, connection:
        connection.execute(
            "INSERT INTO day_notes (date, closed, note) VALUES (?, ?, ?) "
            "ON CONFLICT(date) DO UPDATE SET closed=excluded.closed, note=excluded.note",
            (date, int(bool(closed)), note.strip()),
        )


def save_routine_cost(name: str, amount: int, start_month: str, end_month: str = "",
                      active: bool = True, note: str = "", cost_id: int | None = None,
                      path: Path = DATABASE_PATH) -> int:
    """Simpan satu biaya rutin bulanan.

    Biaya rutin tidak pernah menyentuh tabel omzet maupun saldo kas; hanya
    menjadi bahan perkiraan laba di menu Analisis.
    """
    name = name.strip()
    start_month = (start_month or "").strip()
    end_month = (end_month or "").strip()
    if not name:
        raise ValueError("Nama biaya rutin wajib diisi.")
    if amount <= 0:
        raise ValueError("Nominal biaya rutin harus lebih besar dari nol.")
    if len(start_month) != 7 or start_month[4] != "-":
        raise ValueError("Bulan mulai harus dalam bentuk YYYY-MM.")
    if end_month and (len(end_month) != 7 or end_month[4] != "-"):
        raise ValueError("Bulan selesai harus dalam bentuk YYYY-MM.")
    if end_month and end_month < start_month:
        raise ValueError("Bulan selesai tidak boleh lebih awal daripada bulan mulai.")
    with closing(connect(path)) as connection, connection:
        if cost_id is None:
            cursor = connection.execute(
                "INSERT INTO routine_costs (name, amount, start_month, end_month, active, note) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (name, int(amount), start_month, end_month, int(bool(active)), note.strip()),
            )
            return int(cursor.lastrowid)
        result = connection.execute(
            "UPDATE routine_costs SET name=?, amount=?, start_month=?, end_month=?, active=?, note=? WHERE id=?",
            (name, int(amount), start_month, end_month, int(bool(active)), note.strip(), int(cost_id)),
        )
        if result.rowcount != 1:
            raise ValueError("Biaya rutin tidak ditemukan.")
        return int(cost_id)


def delete_routine_cost(cost_id: int, path: Path = DATABASE_PATH) -> None:
    """Hapus satu biaya rutin; data harian dan saldo tidak ikut berubah."""
    with closing(connect(path)) as connection, connection:
        result = connection.execute("DELETE FROM routine_costs WHERE id=?", (int(cost_id),))
        if result.rowcount != 1:
            raise ValueError("Biaya rutin tidak ditemukan.")


def payslips(path: Path = DATABASE_PATH, week_start: str | None = None) -> list[sqlite3.Row]:
    """Catatan slip gaji mingguan, bila perlu hanya untuk satu minggu."""
    query = "SELECT * FROM payslips"
    params: tuple = ()
    if week_start is not None:
        query += " WHERE week_start=?"
        params = (week_start,)
    query += " ORDER BY week_start, employee_id"
    with closing(connect(path)) as connection:
        return connection.execute(query, params).fetchall()


def save_payslip(week_start: str, employee_id: int, amount: int, note: str = "",
                 path: Path = DATABASE_PATH, paid_at: str | None = None) -> int:
    """Catat bahwa gaji satu karyawan untuk satu minggu sudah dibayarkan.

    Catatan ini hanya bukti pembayaran. Gaji sudah menjadi pengeluaran pada
    perhitungan tahap 4, jadi menyimpan slip tidak mengubah saldo kas sama
    sekali; satu karyawan hanya punya satu slip per minggu.
    """
    week_start = (week_start or "").strip()
    if len(week_start) != 10 or week_start[4] != "-" or week_start[7] != "-":
        raise ValueError("Tanggal awal minggu harus dalam bentuk YYYY-MM-DD.")
    if amount < 0:
        raise ValueError("Nominal slip gaji tidak boleh negatif.")
    stamp = paid_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(connect(path)) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO payslips (week_start, employee_id, amount, paid_at, note) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(week_start, employee_id) DO UPDATE SET "
            "amount=excluded.amount, paid_at=excluded.paid_at, note=excluded.note",
            (week_start, int(employee_id), int(amount), stamp, note.strip()),
        )
        return int(cursor.lastrowid or 0)


def delete_payslip(week_start: str, employee_id: int, path: Path = DATABASE_PATH) -> None:
    """Batalkan tanda sudah dibayar untuk satu karyawan pada satu minggu."""
    with closing(connect(path)) as connection, connection:
        result = connection.execute(
            "DELETE FROM payslips WHERE week_start=? AND employee_id=?",
            (week_start, int(employee_id)),
        )
        if result.rowcount != 1:
            raise ValueError("Slip gaji tidak ditemukan.")


def kasbons(path: Path = DATABASE_PATH, limit: int | None = None) -> list[sqlite3.Row]:
    """Riwayat kasbon, terbaru lebih dulu."""
    query = "SELECT * FROM kasbon ORDER BY date DESC, id DESC"
    if limit is not None:
        query += f" LIMIT {int(limit)}"
    with closing(connect(path)) as connection:
        return connection.execute(query).fetchall()


def save_kasbon(date_str: str, employee_id: int, amount: int, note: str = "",
                path: Path = DATABASE_PATH, recorded_at: str | None = None) -> int:
    """Catat kasbon karyawan.

    Kasbon adalah uang yang diambil lebih dahulu. Pencatatannya hanya untuk
    pengingat pemotongan gaji, jadi saldo kas tidak ikut berubah di sini.
    """
    date_str = (date_str or "").strip()
    if len(date_str) != 10 or date_str[4] != "-" or date_str[7] != "-":
        raise ValueError("Tanggal kasbon harus dalam bentuk YYYY-MM-DD.")
    if amount <= 0:
        raise ValueError("Nominal kasbon harus lebih besar dari nol.")
    stamp = recorded_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(connect(path)) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO kasbon (date, employee_id, amount, note, recorded_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (date_str, int(employee_id), int(amount), note.strip(), stamp),
        )
        return int(cursor.lastrowid)


def delete_kasbon(kasbon_id: int, path: Path = DATABASE_PATH) -> None:
    """Hapus satu catatan kasbon yang salah isi."""
    with closing(connect(path)) as connection, connection:
        result = connection.execute("DELETE FROM kasbon WHERE id=?", (int(kasbon_id),))
        if result.rowcount != 1:
            raise ValueError("Kasbon tidak ditemukan.")
