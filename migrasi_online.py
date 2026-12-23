"""Pindahkan data dari berkas SQLite lokal ke database online (Postgres).

Data dipindahkan apa adanya, termasuk nomor id-nya, supaya seluruh
perhitungan (gaji, buku kas, saldo berjalan) menghasilkan angka yang sama
seperti di komputer. Sebelum menulis, aplikasi menampilkan pratinjau: berapa
baris yang baru dan berapa yang sudah ada. Penulisan memakai "sudah ada ->
lewati", jadi menekan tombol impor dua kali tidak akan menggandakan data.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from database import DATABASE_PATH, connect, is_postgres, upsert_metadata

# Urutan ini penting: tabel induk didahulukan supaya hubungan antar tabel
# (omzet harian -> belanja, karyawan -> absensi) tidak terputus.
TABLES = (
    "employees",
    "daily_entries",
    "expenses",
    "shifts",
    "cash_counts",
    "day_notes",
    "routine_costs",
    "payslips",
    "kasbon",
)

COLUMNS = {
    "employees": ("id", "name", "hourly_rate", "active"),
    "daily_entries": ("date", "cash", "transfer"),
    "expenses": ("id", "date", "description", "amount"),
    "shifts": ("date", "employee_id", "arrival", "departure", "hourly_rate"),
    "cash_counts": ("id", "date", "drawer", "bank", "expected", "note", "recorded_at"),
    "day_notes": ("date", "closed", "note"),
    "routine_costs": ("id", "name", "amount", "start_month", "end_month", "active", "note"),
    "payslips": ("id", "week_start", "employee_id", "amount", "paid_at", "note"),
    "kasbon": ("id", "date", "employee_id", "amount", "note", "recorded_at"),
}

LABELS = {
    "employees": "Karyawan",
    "daily_entries": "Omzet harian",
    "expenses": "Belanja",
    "shifts": "Absensi karyawan",
    "cash_counts": "Riwayat cocokkan kas",
    "day_notes": "Catatan tanggal",
    "routine_costs": "Biaya rutin",
    "payslips": "Slip gaji",
    "kasbon": "Kasbon",
}

# Tabel yang kunci utamanya berupa tanggal, bukan nomor urut.
DATE_KEYS = {
    "daily_entries": ("date",),
    "day_notes": ("date",),
    "shifts": ("date", "employee_id"),
    "payslips": ("week_start", "employee_id"),
}


class ImportError_(Exception):
    """Berkas yang diunggah tidak bisa dibaca."""


def read_source(path: Path | str) -> dict[str, list[tuple]]:
    """Baca seluruh isi berkas SQLite lokal tanpa mengubahnya."""
    path = Path(path)
    if not path.exists():
        raise ImportError_(f"Berkas tidak ditemukan: {path}")
    rows: dict[str, list[tuple]] = {}
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as source:
            source.row_factory = sqlite3.Row
            existing = {
                row["name"]
                for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            for table in TABLES:
                if table not in existing:
                    rows[table] = []
                    continue
                columns = COLUMNS[table]
                query = f"SELECT {', '.join(columns)} FROM {table}"
                rows[table] = [tuple(row) for row in source.execute(query)]
    except sqlite3.Error as exc:
        raise ImportError_(f"Berkas bukan database aplikasi yang bisa dibaca: {exc}") from exc
    return rows


def _keys(table: str, columns: tuple, row: tuple) -> tuple:
    """Ambil kunci baris untuk memeriksa apakah data sudah ada."""
    if table in DATE_KEYS:
        wanted = DATE_KEYS[table]
    else:
        wanted = ("id",)
    return tuple(row[columns.index(name)] for name in wanted)


def preview(rows: dict[str, list[tuple]], path: Path = DATABASE_PATH) -> list[dict]:
    """Bandingkan data lokal dengan isi database online, tanpa menulis apa pun."""
    result: list[dict] = []
    with closing(connect(path)) as connection:
        for table in TABLES:
            columns = COLUMNS[table]
            try:
                found = connection.execute(f"SELECT {', '.join(columns)} FROM {table}").fetchall()
            except Exception:
                found = []
            present = {_keys(table, columns, tuple(row)) for row in found}
            source_rows = rows.get(table, [])
            fresh = sum(1 for row in source_rows if _keys(table, columns, row) not in present)
            result.append(
                {
                    "table": table,
                    "label": LABELS[table],
                    "local": len(source_rows),
                    "online": len(found),
                    "new": fresh,
                    "skipped": len(source_rows) - fresh,
                }
            )
    return result


def totals(rows: dict[str, list[tuple]]) -> dict:
    """Angka ringkas dari berkas lokal, untuk pembanding setelah impor."""
    entries = rows.get("daily_entries", [])
    expenses = rows.get("expenses", [])
    shifts = rows.get("shifts", [])
    return {
        "hari": len(entries),
        "omzet_cash": sum(row[1] for row in entries),
        "omzet_transfer": sum(row[2] for row in entries),
        "belanja": sum(row[3] for row in expenses),
        "absensi": len(shifts),
        "karyawan": len(rows.get("employees", [])),
    }


def apply_import(rows: dict[str, list[tuple]], path: Path = DATABASE_PATH) -> dict:
    """Salin data ke database online; baris yang sudah ada dilewati.

    Nomor id asli dipertahankan supaya slip gaji dan kasbon tetap menunjuk
    karyawan yang benar, dan pemanggilan berikutnya tidak menggandakan data.
    """
    if not is_postgres():
        raise ImportError_("Impor hanya dipakai pada aplikasi versi online (Postgres).")
    report = {"inserted": {}, "skipped": {}}
    with closing(connect(path)) as connection, connection:
        for table in TABLES:
            columns = COLUMNS[table]
            names = ", ".join(columns)
            marks = ", ".join("?" for _ in columns)
            inserted = 0
            skipped = 0
            for row in rows.get(table, []):
                cursor = connection.execute(
                    f"INSERT INTO {table} ({names}) VALUES ({marks}) ON CONFLICT DO NOTHING",
                    tuple(row),
                )
                if cursor.rowcount == 1:
                    inserted += 1
                else:
                    skipped += 1
            report["inserted"][table] = inserted
            report["skipped"][table] = skipped
        # Urutan nomor urut diselaraskan lagi supaya baris baru sesudah impor
        # tidak bertabrakan dengan id yang sudah dipakai data lokal. Nilai
        # berikutnya disetel ke max+1 dengan is_called=false, sehingga tabel
        # yang masih kosong tetap memakai id 1 (bukan 2).
        for table in TABLES:
            if table in DATE_KEYS:
                continue
            connection.execute(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
            )
        upsert_metadata(connection, "imported_from_local", "1")
    return report


def reconcile(rows: dict[str, list[tuple]], path: Path = DATABASE_PATH) -> list[dict]:
    """Bandingkan angka ringkas berkas lokal dengan database online."""
    local = totals(rows)
    with closing(connect(path)) as connection:
        online = {
            "hari": connection.execute("SELECT COUNT(*) FROM daily_entries").fetchone()[0],
            "omzet_cash": connection.execute("SELECT COALESCE(SUM(cash), 0) FROM daily_entries").fetchone()[0],
            "omzet_transfer": connection.execute("SELECT COALESCE(SUM(transfer), 0) FROM daily_entries").fetchone()[0],
            "belanja": connection.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses").fetchone()[0],
            "absensi": connection.execute("SELECT COUNT(*) FROM shifts").fetchone()[0],
            "karyawan": connection.execute("SELECT COUNT(*) FROM employees").fetchone()[0],
        }
    labels = {
        "hari": "Jumlah hari data",
        "omzet_cash": "Omzet cash",
        "omzet_transfer": "Omzet transfer",
        "belanja": "Total belanja",
        "absensi": "Jumlah absensi",
        "karyawan": "Jumlah karyawan",
    }
    return [
        {
            "label": labels[key],
            "local": local[key],
            "online": online[key],
            "match": local[key] == online[key],
        }
        for key in labels
    ]
