"""Tahap A - pengingat tanggal yang belum diisi.

Modul ini hanya memeriksa tanggal mana yang belum punya catatan harian.
Tanggal yang ditandai "toko libur" tidak lagi dianggap tertinggal.
"""

from __future__ import annotations

from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from database import DATABASE_PATH, connect, day_notes
from finance import DAY_NAMES, FIRST_DAY, MONTH_NAMES


def recorded_dates(path: Path = DATABASE_PATH) -> set[str]:
    """Semua tanggal yang sudah punya catatan harian."""
    with closing(connect(path)) as connection:
        return {row["date"] for row in connection.execute("SELECT date FROM daily_entries")}


def missing_dates(until: date | None = None, path: Path = DATABASE_PATH) -> list[dict]:
    """Tanggal sejak 6 Desember 2026 yang belum diisi dan belum ditandai libur."""
    end = until or date.today()
    if end < FIRST_DAY:
        return []
    filled = recorded_dates(path)
    notes = day_notes(path)
    result = []
    cursor = FIRST_DAY
    while cursor <= end:
        key = cursor.isoformat()
        if key not in filled and not notes.get(key, {}).get("closed"):
            result.append(
                {
                    "date": key,
                    "day": DAY_NAMES[cursor.weekday()],
                    "label": f"{DAY_NAMES[cursor.weekday()]}, {cursor.day} "
                             f"{MONTH_NAMES[cursor.month - 1]} {cursor.year}",
                    "note": notes.get(key, {}).get("note", ""),
                }
            )
        cursor += timedelta(days=1)
    return result


def closed_dates(path: Path = DATABASE_PATH) -> list[dict]:
    """Tanggal yang ditandai pemilik sebagai hari toko libur."""
    notes = day_notes(path)
    result = []
    for key in sorted(notes):
        if notes[key]["closed"]:
            day = date.fromisoformat(key)
            result.append(
                {
                    "date": key,
                    "day": DAY_NAMES[day.weekday()],
                    "label": f"{DAY_NAMES[day.weekday()]}, {day.day} "
                             f"{MONTH_NAMES[day.month - 1]} {day.year}",
                    "note": notes[key]["note"],
                }
            )
    return result


def reminder_text(rows: list[dict]) -> str:
    """Kalimat pengingat singkat untuk ditampilkan di halaman depan."""
    if not rows:
        return "Semua tanggal sudah terisi."
    if len(rows) == 1:
        return f"Ada 1 tanggal yang belum diisi: {rows[0]['label']}."
    return f"Ada {len(rows)} tanggal yang belum diisi, terbaru {rows[-1]['label']}."
