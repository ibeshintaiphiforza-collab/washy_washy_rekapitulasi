"""Tahap A - backup otomatis ke folder Google Drive pilihan pemilik.

Backup dijalankan setiap kali data harian disimpan. Kegagalan backup tidak
pernah membatalkan penyimpanan: fungsi di sini selalu mengembalikan hasil
berupa keterangan, bukan melempar kesalahan, supaya data tetap tersimpan dan
aplikasi hanya menampilkan peringatan.
"""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from database import DATABASE_PATH, connect

DEFAULT_FOLDER = Path("G:/My Drive/Washy Washy Backup")
DEFAULT_KEEP = 30
KEY_ENABLED = "auto_backup_enabled"
KEY_FOLDER = "auto_backup_folder"
KEY_KEEP = "auto_backup_keep"


def _setting(connection, key: str) -> str | None:
    row = connection.execute("SELECT value FROM app_metadata WHERE key=?", (key,)).fetchone()
    return None if row is None else row["value"]


def load_settings(path: Path = DATABASE_PATH) -> dict:
    """Baca pengaturan backup otomatis dari database aplikasi."""
    with closing(connect(path)) as connection:
        enabled = _setting(connection, KEY_ENABLED)
        folder = _setting(connection, KEY_FOLDER)
        keep = _setting(connection, KEY_KEEP)
    try:
        keep_value = int(keep) if keep else DEFAULT_KEEP
    except ValueError:
        keep_value = DEFAULT_KEEP
    return {
        "enabled": (enabled or "1") == "1",
        "folder": Path(folder) if folder else DEFAULT_FOLDER,
        "keep": max(1, keep_value),
    }


def save_settings(enabled: bool, folder: Path | str, keep: int = DEFAULT_KEEP,
                  path: Path = DATABASE_PATH) -> None:
    """Simpan pengaturan backup otomatis; folder boleh belum ada."""
    if keep < 1:
        raise ValueError("Jumlah backup yang disimpan minimal 1.")
    with closing(connect(path)) as connection, connection:
        connection.executemany(
            "INSERT OR REPLACE INTO app_metadata (key, value) VALUES (?, ?)",
            [
                (KEY_ENABLED, "1" if enabled else "0"),
                (KEY_FOLDER, str(folder)),
                (KEY_KEEP, str(int(keep))),
            ],
        )


def folder_ready(folder: Path) -> tuple[bool, str]:
    """Periksa apakah folder backup ada dan bisa ditulisi.

    Folder backup dibuat otomatis bila letak induknya sudah ada, sehingga
    pemilik cukup memilih folder induk di Google Drive.
    """
    folder = Path(folder)
    if not folder.exists():
        parent = folder.parent
        if not parent.exists():
            return False, f"Folder belum ada: {folder}"
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return False, f"Folder tidak dapat dibuat: {exc}"
    if not folder.is_dir():
        return False, f"Bukan sebuah folder: {folder}"
    try:
        probe = folder / ".washy-tulis"
        probe.write_text("uji", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return False, f"Folder tidak dapat ditulisi: {exc}"
    return True, "Folder siap dipakai."


def prune(folder: Path, keep: int = DEFAULT_KEEP) -> list[Path]:
    """Hapus backup terlama sehingga hanya `keep` berkas terbaru yang tersisa."""
    folder = Path(folder)
    files = sorted(folder.glob("laundry-*.sqlite3"), key=lambda item: item.name)
    removed = []
    for old in files[: max(0, len(files) - keep)]:
        try:
            old.unlink()
            removed.append(old)
        except OSError:
            pass
    return removed


def backup_now(database: Path = DATABASE_PATH, folder: Path | str = DEFAULT_FOLDER,
               keep: int = DEFAULT_KEEP) -> Path:
    """Salin database ke folder backup dan rapikan berkas lama."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = folder / f"laundry-{stamp}.sqlite3"
    counter = 1
    while target.exists():
        target = folder / f"laundry-{stamp}-{counter}.sqlite3"
        counter += 1
    if not Path(database).exists():
        # Belum ada database: buat salinan kosong supaya pengaturan tetap terbaca.
        sqlite3.connect(target).close()
    else:
        shutil.copy2(database, target)
    prune(folder, keep)
    return target


def run_auto_backup(database: Path = DATABASE_PATH) -> tuple[bool, str]:
    """Jalankan backup otomatis bila diaktifkan.

    Mengembalikan (berhasil, pesan). Kesalahan apa pun ditangkap dan
    dilaporkan sebagai pesan, jadi penyimpanan data tidak pernah gagal
    karena masalah backup.
    """
    try:
        settings = load_settings(database)
    except (OSError, sqlite3.Error) as exc:
        return False, f"Pengaturan backup tidak terbaca: {exc}"
    if not settings["enabled"]:
        return False, "Backup otomatis sedang dimatikan."
    ready, reason = folder_ready(settings["folder"])
    if not ready:
        return False, f"Backup otomatis dilewati. {reason} Data tetap tersimpan."
    try:
        target = backup_now(database, settings["folder"], settings["keep"])
    except (OSError, sqlite3.Error) as exc:
        return False, f"Backup otomatis gagal: {exc}. Data tetap tersimpan."
    return True, f"Backup otomatis tersimpan: {target.name}"
