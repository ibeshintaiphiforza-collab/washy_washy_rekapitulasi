"""Biaya rutin bulanan: sewa, air, detergen, cicilan.

Modul ini **tidak mengubah saldo kas** dan tidak menyentuh aturan perhitungan
tahap 4. Biaya rutin hanya dipakai untuk memperkirakan laba di menu Analisis:
nominal bulanan dibagi rata ke setiap hari pada bulan itu, lalu dikalikan
jumlah hari pada periode yang sedang dilihat.

Supaya tidak dihitung dua kali, biaya rutin yang sudah tercatat di Belanja
pada periode yang sama otomatis dilewati dan diberi keterangan.
"""

from __future__ import annotations

from contextlib import closing
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from database import DATABASE_PATH, connect
from expense_categories import split_category

# Pilihan cepat pada formulir; pemilik tetap boleh mengetik nama sendiri.
SUGGESTIONS = ("Sewa", "Air", "Detergen", "Cicilan", "Listrik", "Internet")

STATUS_AKTIF = "dihitung"
STATUS_DOBEL = "sudah ada di Belanja"
STATUS_MATI = "tidak aktif"


def _round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def month_key(value: date) -> str:
    """Kunci bulan dalam bentuk ``YYYY-MM``."""
    return f"{value.year:04d}-{value.month:02d}"


def month_start(key: str) -> date:
    """Hari pertama pada bulan ``YYYY-MM``."""
    year, month = key.split("-")
    return date(int(year), int(month), 1)


def month_end(key: str) -> date:
    """Hari terakhir pada bulan ``YYYY-MM``."""
    start = month_start(key)
    next_month = (start.replace(year=start.year + 1, month=1) if start.month == 12
                  else start.replace(month=start.month + 1))
    return next_month - timedelta(days=1)


def days_in_month(key: str) -> int:
    """Jumlah hari pada bulan ``YYYY-MM``."""
    return month_end(key).day


def month_span(start_key: str, end_key: str | None) -> list[str]:
    """Semua bulan dari ``start_key`` sampai ``end_key`` (keduanya termasuk).

    ``end_key`` kosong berarti biaya rutin berlaku terus tanpa batas akhir.
    """
    if not end_key:
        return []
    months: list[str] = []
    cursor = month_start(start_key)
    last = month_start(end_key)
    while cursor <= last:
        months.append(month_key(cursor))
        cursor = (cursor.replace(year=cursor.year + 1, month=1) if cursor.month == 12
                  else cursor.replace(month=cursor.month + 1))
    return months


def in_window(cost: dict, key: str) -> bool:
    """Apakah bulan ``key`` masuk rentang berlaku biaya rutin (tanpa melihat aktif)."""
    if key < cost["start_month"]:
        return False
    end = cost.get("end_month") or ""
    return not end or key <= end


def covers(cost: dict, key: str) -> bool:
    """Apakah biaya rutin ``cost`` dihitung pada bulan ``key``."""
    return bool(cost.get("active", True)) and in_window(cost, key)


def daily_share(amount: int, key: str) -> Decimal:
    """Bagian satu hari dari biaya bulanan pada bulan ``key``."""
    return Decimal(amount) / Decimal(days_in_month(key))


def period_amount(cost: dict, start: date, end: date) -> Decimal:
    """Bagian biaya rutin untuk periode ``start``–``end`` (keduanya termasuk).

    Dihitung per bulan supaya pembagiannya tepat, lalu dijumlahkan. Status
    aktif atau tidaknya biaya ditentukan di :func:`estimate`, bukan di sini.
    """
    total = Decimal(0)
    cursor = start
    while cursor <= end:
        key = month_key(cursor)
        if in_window(cost, key):
            last_of_month = month_end(key)
            stop = min(end, last_of_month)
            count = (stop - cursor).days + 1
            total += daily_share(cost["amount"], key) * count
            cursor = stop + timedelta(days=1)
        else:
            cursor = month_end(key) + timedelta(days=1)
    return total


def load_costs(path: Path = DATABASE_PATH) -> list[dict]:
    """Baca seluruh biaya rutin, diurutkan menurut nama."""
    with closing(connect(path)) as connection:
        rows = connection.execute(
            "SELECT * FROM routine_costs ORDER BY name, id"
        ).fetchall()
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "amount": row["amount"],
            "start_month": row["start_month"],
            "end_month": row["end_month"] or "",
            "active": bool(row["active"]),
            "note": row["note"],
        }
        for row in rows
    ]


def _expense_names(rows: list[dict]) -> list[str]:
    """Ambil nama yang bisa dipakai untuk mencocokkan biaya rutin.

    Keterangan belanja dipecah menjadi pilihan kategori dan teks bebas, supaya
    "Belanja (listrik)" tetap dikenali sebagai listrik.
    """
    names: list[str] = []
    for row in rows:
        text = (row.get("description") or "").strip()
        if not text:
            continue
        category, custom = split_category(text)
        names.append(text.casefold())
        names.append(category.casefold())
        if custom:
            names.append(custom.casefold())
    return names


def already_recorded(cost: dict, expense_rows: list[dict]) -> bool:
    """Apakah biaya rutin ini sudah tercatat di Belanja pada periode yang sama."""
    needle = cost["name"].strip().casefold()
    if not needle:
        return False
    for name in _expense_names(expense_rows):
        if needle == name or needle in name or name in needle:
            return True
    return False


def estimate(costs: list[dict], expense_rows: list[dict], start: date, end: date) -> dict:
    """Perkiraan biaya rutin untuk satu periode.

    Mengembalikan rincian per biaya beserta total yang dipakai untuk
    memperkirakan laba. Biaya yang sudah tercatat di Belanja tidak dijumlahkan
    supaya tidak dihitung dua kali; alasannya ikut dikembalikan agar bisa
    ditampilkan apa adanya.
    """
    details = []
    total = Decimal(0)
    skipped = Decimal(0)
    for cost in costs:
        amount = period_amount(cost, start, end)
        if amount <= 0:
            continue
        if not cost["active"]:
            status = STATUS_MATI
        elif already_recorded(cost, expense_rows):
            status = STATUS_DOBEL
        else:
            status = STATUS_AKTIF
        counted = status == STATUS_AKTIF
        if counted:
            total += amount
        else:
            skipped += amount
        per_day = 0
        for key in sorted({month_key(start), month_key(end)}):
            if in_window(cost, key):
                per_day = _round_half_up(daily_share(cost["amount"], key))
                break
        details.append(
            {
                "id": cost["id"],
                "name": cost["name"],
                "monthly": cost["amount"],
                "amount": _round_half_up(amount),
                "per_day": per_day,
                "status": status,
                "counted": counted,
                "note": cost["note"],
            }
        )
    return {
        "details": details,
        "total": _round_half_up(total),
        "skipped": _round_half_up(skipped),
        "days": (end - start).days + 1,
    }


def daily_rows(costs: list[dict], expense_rows: list[dict], start: date, end: date) -> list[dict]:
    """Bagian biaya rutin untuk setiap hari pada periode."""
    counted = [
        cost for cost in costs
        if cost["active"] and not already_recorded(cost, expense_rows)
    ]
    rows = []
    cursor = start
    while cursor <= end:
        amount = sum((period_amount(cost, cursor, cursor) for cost in counted), Decimal(0))
        rows.append({"date": cursor.isoformat(), "amount": _round_half_up(amount)})
        cursor += timedelta(days=1)
    return rows
