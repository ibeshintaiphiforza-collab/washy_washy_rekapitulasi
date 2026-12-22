"""Perhitungan tahap 4: gaji, buku kas, transfer mingguan, dan saldo.

Aturan mengikuti SPEC.md: gaji = jam kerja x tarif per jam dibulatkan ke
rupiah terdekat; omzet cash dicatat harian; omzet transfer dicatat sebagai
satu total mingguan pada hari Sabtu; minggu berjalan Minggu sampai Sabtu;
saldo mingguan mulai dari nol tiap minggu; saldo berjalan mulai Rp0 pada
6 Desember 2026.
"""

from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from database import DATABASE_PATH, connect

FIRST_DAY = date(2026, 12, 6)
TRANSFER_UNBOOKED = "Transfer belum dibukukan"
DAY_NAMES = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
MONTH_NAMES = (
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)


def week_start(value: date) -> date:
    """Tanggal Minggu yang memulai minggu pembukuan (Minggu-Sabtu)."""
    return value - timedelta(days=(value.weekday() + 1) % 7)


def worked_minutes(arrival: str | None, departure: str | None) -> int:
    """Menit kerja dari jam datang dan pulang; jam pulang lebih awal berarti lembur lintas hari."""
    if not arrival or not departure:
        return 0
    start = datetime.strptime(arrival, "%H:%M")
    end = datetime.strptime(departure, "%H:%M")
    minutes = int((end - start).total_seconds() // 60)
    return minutes + 24 * 60 if minutes < 0 else minutes


def wage(minutes: int, rate: int) -> int:
    """Gaji dari menit kerja dan tarif per jam, dibulatkan ke rupiah terdekat (setengah ke atas)."""
    return int((Decimal(minutes * rate) / Decimal(60)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _load(path: Path):
    with closing(connect(path)) as connection:
        entries = {
            row["date"]: row
            for row in connection.execute("SELECT date, cash, transfer FROM daily_entries")
        }
        expense_totals = {
            row["date"]: row["total"]
            for row in connection.execute("SELECT date, SUM(amount) AS total FROM expenses GROUP BY date")
        }
        shift_rows = connection.execute(
            "SELECT date, employee_id, arrival, departure, hourly_rate FROM shifts ORDER BY date, employee_id"
        ).fetchall()
        names = {row["id"]: row["name"] for row in connection.execute("SELECT id, name FROM employees")}
    return entries, expense_totals, shift_rows, names


def build_report(path: Path = DATABASE_PATH) -> dict:
    """Susun rekap harian, mingguan, dan saldo berjalan dari data tersimpan."""
    entries, expense_totals, shift_rows, names = _load(path)

    days: dict[str, dict] = {}
    for date_str, row in entries.items():
        days[date_str] = {
            "date": date_str,
            "cash": row["cash"],
            "transfer": row["transfer"],
            "wage": 0,
            "shopping": expense_totals.get(date_str, 0),
            "staff": [],
        }
    for shift in shift_rows:
        day = days.get(shift["date"])
        if day is None:
            continue
        minutes = worked_minutes(shift["arrival"], shift["departure"])
        amount = wage(minutes, shift["hourly_rate"])
        day["wage"] += amount
        day["staff"].append(
            {"name": names.get(shift["employee_id"], "?"), "minutes": minutes,
             "rate": shift["hourly_rate"], "wage": amount}
        )

    weeks: list[dict] = []
    running = 0
    if days:
        first_week = week_start(date.fromisoformat(min(days)))
        last_week = week_start(date.fromisoformat(max(days)))
        cursor = first_week
        while cursor <= last_week:
            week_dates = sorted(d for d in days if week_start(date.fromisoformat(d)) == cursor)
            week_transfer = sum(days[d]["transfer"] for d in week_dates)
            booked = any(date.fromisoformat(d).weekday() == 5 for d in week_dates)
            week_balance = 0
            day_rows = []
            for d in week_dates:
                day = days[d]
                is_saturday = date.fromisoformat(d).weekday() == 5
                booked_transfer = week_transfer if is_saturday else 0
                income = day["cash"] + booked_transfer
                expense = day["wage"] + day["shopping"]
                week_balance += income - expense
                running += income - expense
                day_rows.append(
                    {
                        "date": d,
                        "cash": day["cash"],
                        "transfer": day["transfer"],
                        "booked_transfer": booked_transfer,
                        "unbooked_transfer": 0 if is_saturday else day["transfer"],
                        "wage": day["wage"],
                        "shopping": day["shopping"],
                        "income": income,
                        "expense": expense,
                        "week_balance": week_balance,
                        "running": running,
                        "staff": day["staff"],
                    }
                )
            weeks.append(
                {
                    "start": cursor.isoformat(),
                    "end": (cursor + timedelta(days=6)).isoformat(),
                    "days": day_rows,
                    "transfer": week_transfer,
                    "booked": booked,
                    "closing": week_balance,
                    "running": running,
                }
            )
            cursor += timedelta(days=7)

    return {"weeks": weeks, "running_balance": running}
