"""Analisis laba usaha dan pola omzet. Hanya membaca data.

Modul ini tidak mengubah aturan perhitungan tahap 4 dan tidak menyentuh
database: seluruh angka dihitung dari hasil :func:`finance.build_report`,
kecuali daftar belanja per kategori yang dibaca langsung (hanya SELECT).

Perbedaan penting dengan buku kas:

- **Laba usaha** memakai SELURUH omzet transfer pada periode tersebut,
  termasuk transfer yang belum dibukukan pada hari Sabtu.
- **Saldo kas** di menu Rekap baru menambahkan transfer setelah minggu itu
  punya hari Sabtu.

Karena itu laba usaha dan saldo kas memang berbeda selama periode belum
mencakup hari Sabtu, dan keduanya tidak boleh dianggap angka yang sama.
"""

from __future__ import annotations

from contextlib import closing
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from database import DATABASE_PATH, connect
from expense_categories import split_category
from finance import DAY_NAMES, MONTH_NAMES, rupiah

# Urutan tampilan mengikuti minggu pembukuan: Minggu sampai Sabtu.
WEEK_ORDER = ("Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu")

MODES = ("Minggu", "Bulan", "Rentang tanggal")


def _round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _percent(part: int, whole: int) -> float | None:
    """Persentase ``part`` terhadap ``whole``; None bila pembaginya nol."""
    if not whole:
        return None
    return part / whole * 100


def percent(value: float | None) -> str:
    """Persentase satu angka desimal dengan koma, misalnya "12,4%"."""
    if value is None:
        return "—"
    text = f"{value:,.1f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return text + "%"


def revenue(day: dict) -> int:
    """Omzet satu hari: cash ditambah transfer, dibukukan maupun belum."""
    return day["cash"] + day["transfer"]


def spending(day: dict) -> int:
    """Pengeluaran satu hari: gaji ditambah belanja."""
    return day["wage"] + day["shopping"]


def all_days(report: dict) -> list[dict]:
    """Ratakan seluruh hari dari hasil :func:`finance.build_report` menjadi satu daftar berurutan."""
    return sorted(
        (day for week in report["weeks"] for day in week["days"]),
        key=lambda day: day["date"],
    )


def select_days(days: list[dict], start: date, end: date) -> list[dict]:
    """Ambil hari yang tanggalnya berada di antara ``start`` dan ``end`` (keduanya termasuk)."""
    return [day for day in days if start <= date.fromisoformat(day["date"]) <= end]


def previous_window(start: date, end: date) -> tuple[date, date]:
    """Rentang tepat sebelum ``start`` dengan jumlah hari yang sama.

    Dipakai untuk perbandingan periode sebelumnya, sehingga panjang kedua
    periode selalu sama dan perbandingannya adil.
    """
    length = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    return previous_end - timedelta(days=length - 1), previous_end


def month_bounds(value: date) -> tuple[date, date]:
    """Hari pertama dan hari terakhir pada bulan yang memuat ``value``."""
    start = value.replace(day=1)
    next_month = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return start, next_month - timedelta(days=1)


def month_label(start: date) -> str:
    """Label bulan, misalnya "Desember 2026"."""
    return f"{MONTH_NAMES[start.month - 1]} {start.year}"


def period_label(start: date, end: date) -> str:
    """Label rentang tanggal, misalnya "6 Desember 2026 – 22 Desember 2026"."""
    if start == end:
        return f"{start.day} {MONTH_NAMES[start.month - 1]} {start.year}"
    return (f"{start.day} {MONTH_NAMES[start.month - 1]} {start.year} – "
            f"{end.day} {MONTH_NAMES[end.month - 1]} {end.year}")


def summarise(days: list[dict]) -> dict:
    """Ringkas satu periode.

    Laba usaha = omzet cash + SELURUH transfer - gaji - belanja. Angka ini
    sengaja tidak memakai aturan pembukuan transfer mingguan, jadi berbeda
    dari saldo kas selama periode belum punya hari Sabtu.
    """
    cash = sum(day["cash"] for day in days)
    transfer = sum(day["transfer"] for day in days)
    omzet = cash + transfer
    wage_total = sum(day["wage"] for day in days)
    shopping = sum(day["shopping"] for day in days)
    laba = omzet - wage_total - shopping
    minutes = sum(staff["minutes"] for day in days for staff in day["staff"])
    return {
        "days": len(days),
        "first": days[0]["date"] if days else None,
        "last": days[-1]["date"] if days else None,
        "cash": cash,
        "transfer": transfer,
        "omzet": omzet,
        "wage": wage_total,
        "shopping": shopping,
        "laba": laba,
        "booked_transfer": sum(day["booked_transfer"] for day in days),
        "unbooked_transfer": sum(day["unbooked_transfer"] for day in days),
        "minutes": minutes,
        "laba_percent": _percent(laba, omzet),
        "wage_percent": _percent(wage_total, omzet),
        "shopping_percent": _percent(shopping, omzet),
        "cash_percent": _percent(cash, omzet),
        "transfer_percent": _percent(transfer, omzet),
        "revenue_per_hour": None if not minutes else _round_half_up(Decimal(omzet * 60) / Decimal(minutes)),
    }


def estimate_profit(summary: dict, routine: dict | None) -> dict:
    """Perkiraan laba setelah biaya rutin bulanan.

    Biaya rutin hanya untuk analisis: saldo kas dan buku kas tidak berubah.
    """
    total = 0 if routine is None else int(routine["total"])
    after = summary["laba"] - total
    return {
        "laba": summary["laba"],
        "routine": total,
        "after": after,
        "after_percent": _percent(after, summary["omzet"]),
    }


def _change(now: int, before: int) -> dict:
    difference = now - before
    if difference > 0:
        direction = "naik"
    elif difference < 0:
        direction = "turun"
    else:
        direction = "tetap"
    return {
        "now": now,
        "before": before,
        "difference": difference,
        "percent": None if before == 0 else difference / abs(before) * 100,
        "direction": direction,
    }


def compare(current: dict, previous: dict) -> dict | None:
    """Bandingkan dua ringkasan periode yang panjangnya sama.

    Mengembalikan None bila salah satu periode belum punya data, supaya
    aplikasi mengatakan datanya belum cukup dan tidak mengarang angka.
    """
    if not current["days"] or not previous["days"]:
        return None
    return {
        "days": current["days"],
        "laba": _change(current["laba"], previous["laba"]),
        "omzet": _change(current["omzet"], previous["omzet"]),
        "wage": _change(current["wage"], previous["wage"]),
        "shopping": _change(current["shopping"], previous["shopping"]),
    }


def weekday_averages(days: list[dict]) -> list[dict]:
    """Rata-rata omzet untuk setiap hari dalam seminggu, diurutkan Minggu sampai Sabtu."""
    buckets: dict[str, list[int]] = {}
    for day in days:
        name = DAY_NAMES[date.fromisoformat(day["date"]).weekday()]
        buckets.setdefault(name, []).append(revenue(day))
    rows = []
    for name in WEEK_ORDER:
        values = buckets.get(name, [])
        rows.append(
            {
                "name": name,
                "days": len(values),
                "total": sum(values),
                "average": None if not values else _round_half_up(Decimal(sum(values)) / Decimal(len(values))),
            }
        )
    return rows


def busiest_day(days: list[dict]) -> dict | None:
    """Hari dengan omzet terbesar; bila sama, hari yang paling awal dipilih."""
    if not days:
        return None
    return min(days, key=lambda day: (-revenue(day), day["date"]))


def quietest_day(days: list[dict]) -> dict | None:
    """Hari dengan omzet terkecil; bila sama, hari yang paling awal dipilih."""
    if not days:
        return None
    return min(days, key=lambda day: (revenue(day), day["date"]))


def loss_days(days: list[dict]) -> list[dict]:
    """Hari yang pengeluarannya (gaji + belanja) lebih besar daripada omzetnya."""
    return [day for day in days if spending(day) > revenue(day)]


def expense_rows(path: Path = DATABASE_PATH) -> list[dict]:
    """Baca seluruh baris belanja dari database. Hanya membaca, tidak mengubah apa pun."""
    with closing(connect(path)) as connection:
        rows = connection.execute("SELECT date, description, amount FROM expenses ORDER BY date, id").fetchall()
    return [{"date": row["date"], "description": row["description"], "amount": row["amount"]} for row in rows]


def expense_by_category(rows: list[dict]) -> list[dict]:
    """Total belanja per kategori pilihan; teks bebas masuk kategori Lainnya."""
    totals: dict[str, dict] = {}
    for row in rows:
        category, _ = split_category(row["description"])
        item = totals.setdefault(category, {"name": category, "amount": 0, "count": 0})
        item["amount"] += row["amount"]
        item["count"] += 1
    return sorted(totals.values(), key=lambda item: (-item["amount"], item["name"]))


def expenses_in_period(rows: list[dict], start: date, end: date) -> list[dict]:
    """Saring baris belanja agar hanya yang tanggalnya di dalam periode."""
    return [row for row in rows if start <= date.fromisoformat(row["date"]) <= end]


def narrative(summary: dict, comparison: dict | None, days: list[dict],
              busiest: dict | None, quietest: dict | None, losses: list[dict],
              routine: dict | None = None) -> list[str]:
    """Ringkasan singkat dalam kalimat sederhana untuk ditampilkan di bagian atas."""
    if not summary["days"]:
        return ["Belum ada data pada periode ini, jadi belum ada yang bisa dianalisis."]

    lines = [
        f"Pada periode ini ada {summary['days']} hari data dengan omzet {rupiah(summary['omzet'])} "
        f"dan pengeluaran {rupiah(summary['wage'] + summary['shopping'])} "
        f"(gaji {rupiah(summary['wage'])}, belanja {rupiah(summary['shopping'])})."
    ]
    if summary["laba"] >= 0:
        lines.append(
            f"Laba usaha {rupiah(summary['laba'])}, yaitu {percent(summary['laba_percent'])} dari omzet, "
            "jadi pemasukan masih menutup pengeluaran."
        )
    else:
        lines.append(
            f"Laba usaha {rupiah(summary['laba'])} ({percent(summary['laba_percent'])} dari omzet), "
            "jadi pengeluaran periode ini lebih besar daripada pemasukan."
        )

    if routine and routine["total"]:
        after = summary["laba"] - routine["total"]
        lines.append(
            f"Setelah diperhitungkan biaya rutin bulanan {rupiah(routine['total'])} "
            f"(sewa, air, detergen, cicilan dan sejenisnya), perkiraan laba menjadi {rupiah(after)}. "
            "Biaya rutin ini hanya perkiraan untuk analisis dan tidak mengurangi saldo kas."
        )

    if comparison is None:
        lines.append(
            "Periode pembanding sebelumnya belum punya data, jadi perbandingan naik atau turun belum bisa dihitung."
        )
    else:
        laba = comparison["laba"]
        if laba["percent"] is None:
            lines.append(
                f"Dibanding periode sebelumnya yang sama panjangnya, laba usaha {laba['direction']} "
                f"{rupiah(abs(laba['difference']))}. Persentase tidak dihitung karena laba periode sebelumnya nol."
            )
        else:
            lines.append(
                f"Dibanding periode sebelumnya yang sama panjangnya, laba usaha {laba['direction']} "
                f"{rupiah(abs(laba['difference']))} atau {percent(abs(laba['percent']))}."
            )

    if busiest is not None and quietest is not None and busiest["date"] != quietest["date"]:
        lines.append(
            f"Hari teramai {date.fromisoformat(busiest['date']).day} {MONTH_NAMES[date.fromisoformat(busiest['date']).month - 1]} "
            f"dengan omzet {rupiah(revenue(busiest))}, dan hari tersepi "
            f"{date.fromisoformat(quietest['date']).day} {MONTH_NAMES[date.fromisoformat(quietest['date']).month - 1]} "
            f"dengan omzet {rupiah(revenue(quietest))}."
        )

    if losses:
        lines.append(
            f"Ada {len(losses)} hari yang pengeluarannya lebih besar daripada omzet, "
            f"total kekurangannya {rupiah(sum(spending(day) - revenue(day) for day in losses))}."
        )
    else:
        lines.append("Tidak ada hari yang pengeluarannya melebihi omzet pada periode ini.")

    return lines
