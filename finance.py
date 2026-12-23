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


def rupiah(amount: int) -> str:
    """Format rupiah dengan titik sebagai pemisah ribuan; tanda minus ditulis sebelum Rp."""
    if amount < 0:
        return f"-Rp{-amount:,.0f}".replace(",", ".")
    return f"Rp{amount:,.0f}".replace(",", ".")


def human_date(value: str) -> str:
    """Tanggal panjang berbahasa Indonesia, misalnya "Minggu, 6 Desember 2026"."""
    day = date.fromisoformat(value)
    return f"{DAY_NAMES[day.weekday()]}, {day.day} {MONTH_NAMES[day.month - 1]} {day.year}"


def short_date(value: str) -> str:
    """Tanggal ringkas untuk sumbu grafik, misalnya "6 Des"."""
    day = date.fromisoformat(value)
    return f"{day.day} {MONTH_NAMES[day.month - 1][:3]}"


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
            {"employee_id": shift["employee_id"], "name": names.get(shift["employee_id"], "?"),
             "minutes": minutes, "rate": shift["hourly_rate"], "wage": amount}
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


def week_label(week: dict) -> str:
    """Label minggu pembukuan, misalnya "6 Desember 2026 – 12 Desember 2026"."""
    start = date.fromisoformat(week["start"])
    end = date.fromisoformat(week["end"])
    return (f"{start.day} {MONTH_NAMES[start.month - 1]} {start.year} – "
            f"{end.day} {MONTH_NAMES[end.month - 1]} {end.year}")


def week_summary(week: dict) -> dict:
    """Ringkasan satu minggu: omzet, gaji, belanja, saldo, dan transfer belum dibukukan."""
    days = week["days"]
    booked = week["booked"]
    return {
        "cash": sum(day["cash"] for day in days),
        "transfer": week["transfer"],
        "booked_transfer": week["transfer"] if booked else 0,
        "unbooked_transfer": 0 if booked else week["transfer"],
        "wage": sum(day["wage"] for day in days),
        "shopping": sum(day["shopping"] for day in days),
        "income": sum(day["income"] for day in days),
        "expense": sum(day["expense"] for day in days),
        "closing": week["closing"],
        "running": week["running"],
        "booked": booked,
    }


def wage_by_employee(week: dict) -> list[dict]:
    """Total menit kerja dan gaji tiap karyawan dalam satu minggu."""
    totals: dict[str, dict] = {}
    for day in week["days"]:
        for staff in day["staff"]:
            item = totals.setdefault(
                staff["name"],
                {"name": staff["name"], "minutes": 0, "wage": 0, "days": 0,
                 "employee_id": staff.get("employee_id")},
            )
            item["minutes"] += staff["minutes"]
            item["wage"] += staff["wage"]
            item["days"] += 1
    return sorted(totals.values(), key=lambda item: (-item["wage"], item["name"]))


def wage_by_employees(weeks: list[dict]) -> list[dict]:
    """Gabungkan :func:`wage_by_employee` menjadi satu baris per karyawan untuk seluruh periode.

    Fungsi ini hanya menjumlahkan hasil perhitungan tahap 4; tidak ada aturan
    gaji yang diubah.
    """
    totals: dict[str, dict] = {}
    for week in weeks:
        for item in wage_by_employee(week):
            row = totals.setdefault(item["name"], {"name": item["name"], "minutes": 0, "wage": 0, "days": 0})
            row["minutes"] += item["minutes"]
            row["wage"] += item["wage"]
            row["days"] += item["days"]
    return sorted(totals.values(), key=lambda item: (-item["wage"], item["name"]))


def wage_grand_total(rows: list[dict]) -> dict:
    """Jumlahkan baris gaji per karyawan menjadi satu baris TOTAL."""
    return {
        "name": "TOTAL",
        "minutes": sum(row["minutes"] for row in rows),
        "wage": sum(row["wage"] for row in rows),
        "days": sum(row["days"] for row in rows),
    }
