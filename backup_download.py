"""Backup versi online: satu berkas berisi seluruh data, siap diunduh.

Versi lokal menyimpan backup otomatis ke folder Google Drive. Di Streamlit
Community Cloud tidak ada folder seperti itu, jadi penggantinya adalah tombol
unduh: satu berkas berisi semua tabel, lengkap dengan cara memulihkannya.

Berkas dibuat dalam bentuk SQLite supaya bisa dibaca tanpa alat tambahan dan
bisa langsung dipakai oleh aplikasi versi lokal.
"""

from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from database import DATABASE_PATH, SCHEMA_VERSION, _initialize_sqlite, backend_name, connect
from migrasi_online import COLUMNS, TABLES, totals


def read_all(path: Path = DATABASE_PATH) -> dict[str, list[tuple]]:
    """Ambil seluruh isi database yang sedang dipakai aplikasi."""
    rows: dict[str, list[tuple]] = {}
    with closing(connect(path)) as connection:
        for table in TABLES:
            columns = COLUMNS[table]
            query = f"SELECT {', '.join(columns)} FROM {table}"
            rows[table] = [tuple(row) for row in connection.execute(query)]
    return rows


def write_sqlite(rows: dict[str, list[tuple]], target: Path) -> None:
    """Tulis data yang sudah dibaca menjadi satu berkas SQLite."""
    target = Path(target)
    if target.exists():
        target.unlink()
    _initialize_sqlite(target)
    with closing(sqlite3.connect(target)) as connection, connection:
        for table in TABLES:
            columns = COLUMNS[table]
            names = ", ".join(columns)
            marks = ", ".join("?" for _ in columns)
            connection.executemany(
                f"INSERT INTO {table} ({names}) VALUES ({marks})",
                rows.get(table, []),
            )
        for key, value in (
            ("schema_version", SCHEMA_VERSION),
            ("backup_created_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ):
            connection.execute(
                "INSERT OR REPLACE INTO app_metadata (key, value) VALUES (?, ?)",
                (key, value),
            )


def build_backup(path: Path = DATABASE_PATH) -> tuple[bytes, str, dict]:
    """Buat berkas backup lengkap. Kembalikan (isi, nama berkas, ringkasan)."""
    rows = read_all(path)
    handle = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
    handle.close()
    target = Path(handle.name)
    try:
        write_sqlite(rows, target)
        data = target.read_bytes()
    finally:
        try:
            target.unlink()
        except OSError:
            pass
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    summary = totals(rows)
    summary["ukuran"] = len(data)
    summary["backend"] = backend_name()
    return data, f"washy-washy-backup-{stamp}.sqlite3", summary


def restore_instructions() -> str:
    """Langkah memulihkan berkas backup, ditampilkan di aplikasi."""
    return (
        "**Cara memulihkan dari berkas backup**\n\n"
        "1. Simpan berkas `washy-washy-backup-YYYYMMDD-HHMMSS.sqlite3` di tempat yang aman, "
        "sebaiknya di dua tempat berbeda (misalnya Google Drive dan flashdisk).\n"
        "2. Untuk memakai data itu di komputer: tutup aplikasi lokal lebih dahulu, lalu buka folder "
        "`data` di dalam folder aplikasi.\n"
        "3. Ganti nama `laundry.sqlite3` menjadi `laundry-lama.sqlite3` sebagai simpanan, supaya "
        "data sekarang tidak hilang.\n"
        "4. Salin berkas backup yang diunduh ke folder `data`, lalu ubah namanya menjadi `laundry.sqlite3`.\n"
        "5. Jalankan ulang aplikasi lokal; data kembali seperti saat backup dibuat.\n\n"
        "Untuk memasukkan kembali data itu ke versi online, buka menu **Impor data lokal**, unggah "
        "berkas backup tadi, periksa pratinjaunya, lalu simpan.\n\n"
        "Berkas ini berisi seluruh data usaha, jadi jangan dibagikan ke orang lain."
    )
