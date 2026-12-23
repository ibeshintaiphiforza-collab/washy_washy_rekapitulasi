"""Tahap C - slip gaji mingguan, tanda sudah dibayar, dan kasbon.

Gaji mingguan sudah dihitung oleh :mod:`finance` sebagai pengeluaran pada
buku kas. Modul ini hanya menyusun bukti pembayaran per karyawan dan
mengurangi kasbon dari gaji yang diserahkan. Karena itu tidak ada angka
tahap 4 yang diubah dan saldo kas tidak pernah berkurang dua kali: gaji
tetap sekali sebagai pengeluaran, kasbon hanya memotong jumlah yang
diserahkan ke karyawan pada minggu itu.
"""

from __future__ import annotations

from datetime import date, timedelta

from finance import DAY_NAMES, MONTH_NAMES, human_date, rupiah, wage_by_employee

BELUM_DIBAYAR = "Belum dibayar"
SUDAH_DIBAYAR = "Sudah dibayar"
TANPA_KASBON = "Tidak ada kasbon"


def week_bounds(week: dict) -> tuple[str, str]:
    """Tanggal awal dan akhir minggu pembukuan (Minggu sampai Sabtu)."""
    return week["start"], week["end"]


def week_dates(week: dict) -> list[str]:
    """Semua tanggal pada minggu pembukuan, termasuk hari yang belum terisi."""
    start = date.fromisoformat(week["start"])
    return [(start + timedelta(days=offset)).isoformat() for offset in range(7)]


def kasbon_rows(week: dict, rows) -> list[dict]:
    """Kasbon yang tanggalnya jatuh pada minggu pembukuan ini."""
    start, end = week_bounds(week)
    result = []
    for row in rows:
        if start <= row["date"] <= end:
            result.append(
                {
                    "id": row["id"],
                    "date": row["date"],
                    "employee_id": row["employee_id"],
                    "amount": int(row["amount"]),
                    "note": row["note"],
                    "label": human_date(row["date"]),
                }
            )
    return sorted(result, key=lambda item: (item["date"], item["id"]))


def kasbon_total(employee_id: int, rows: list[dict]) -> int:
    """Jumlah kasbon seorang karyawan pada satu minggu."""
    return sum(item["amount"] for item in rows if item["employee_id"] == employee_id)


def payslip_rows(week: dict, people, kasbons: list[dict], saved,
                 carry_in: dict | None = None) -> list[dict]:
    """Susun satu baris slip gaji per karyawan yang punya jam kerja pada minggu ini.

    ``wage`` adalah gaji bruto dari perhitungan tahap 4, ``kasbon`` adalah uang
    yang sudah diambil lebih dahulu pada minggu ini, dan ``net`` adalah uang
    yang masih diserahkan ke karyawan. ``carry_in`` adalah sisa kasbon minggu
    sebelumnya yang belum terpotong gaji; sisa itu ikut dipotong di minggu ini
    sehingga kasbon yang melebihi gaji benar-benar terbawa ke minggu
    berikutnya, bukan hanya ditampilkan. ``net`` tidak pernah negatif, dan
    kelebihannya keluar sebagai ``carry_out``.
    """
    carried = carry_in or {}
    names = {row["id"]: row["name"] for row in people}
    paid = {row["employee_id"]: row for row in saved}
    result = []
    for item in wage_by_employee(week):
        employee_id = item.get("employee_id")
        if employee_id is None:
            employee_id = next((key for key, name in names.items() if name == item["name"]), None)
        advance = kasbon_total(employee_id, kasbons) if employee_id is not None else 0
        brought = int(carried.get(employee_id, 0)) if employee_id is not None else 0
        owed = advance + brought
        slip = paid.get(employee_id)
        net = max(item["wage"] - owed, 0)
        result.append(
            {
                "employee_id": employee_id,
                "name": item["name"],
                "days": item["days"],
                "minutes": item["minutes"],
                "wage": item["wage"],
                "kasbon": advance,
                "carry_in": brought,
                "carry_out": max(owed - item["wage"], 0),
                "deducted": min(owed, item["wage"]),
                "net": net,
                "status": SUDAH_DIBAYAR if slip is not None else BELUM_DIBAYAR,
                "paid": slip is not None,
                "paid_at": slip["paid_at"] if slip is not None else "",
                "amount_saved": int(slip["amount"]) if slip is not None else None,
                "note": slip["note"] if slip is not None else "",
                "advance_note": advance_note(advance, brought),
            }
        )
    return result


def advance_note(advance: int, carried: int = 0) -> str:
    """Keterangan singkat asal potongan kasbon pada satu baris slip."""
    if not advance and not carried:
        return TANPA_KASBON
    if advance and carried:
        return "Ada kasbon minggu ini dan sisa minggu lalu"
    if carried:
        return "Sisa kasbon minggu lalu"
    return "Ada kasbon minggu ini"


def carry_chain(weeks, people, all_kasbons, all_slips) -> list[dict]:
    """Slip gaji semua minggu berurutan, sudah memperhitungkan kasbon terbawa.

    Setiap minggu dihitung memakai sisa kasbon minggu sebelumnya, lalu sisa
    barunya diteruskan ke minggu berikutnya. Dengan begitu kasbon yang melebihi
    gaji benar-benar terpotong pada minggu-minggu berikutnya.
    """
    carry: dict = {}
    result = []
    for week in weeks:
        saved = [row for row in all_slips if row["week_start"] == week["start"]]
        rows = payslip_rows(week, people, kasbon_rows(week, all_kasbons), saved, carry)
        carry = {
            row["employee_id"]: row["carry_out"]
            for row in rows
            if row["employee_id"] is not None and row["carry_out"]
        }
        result.append({"week": week, "rows": rows, "carry_out": dict(carry)})
    return result


def carry_at(chain: list[dict], week_start: str) -> dict:
    """Sisa kasbon yang masuk ke satu minggu tertentu."""
    for entry in chain:
        if entry["week"]["start"] == week_start:
            return {row["employee_id"]: row["carry_in"] for row in entry["rows"]
                    if row["employee_id"] is not None and row["carry_in"]}
    return {}


def totals(rows: list[dict]) -> dict:
    """Jumlahkan slip gaji minggu ini, termasuk sisa kasbon setelah gaji."""
    wage = sum(row["wage"] for row in rows)
    advance = sum(row["kasbon"] for row in rows)
    return {
        "name": "TOTAL",
        "days": sum(row["days"] for row in rows),
        "minutes": sum(row["minutes"] for row in rows),
        "wage": wage,
        "kasbon": advance,
        "carry_in": sum(row["carry_in"] for row in rows),
        "carry_out": sum(row["carry_out"] for row in rows),
        "net": sum(row["net"] for row in rows),
        "paid_count": sum(1 for row in rows if row["paid"]),
        "rows": len(rows),
        "remaining_advance": sum(row["carry_out"] for row in rows),
    }


def unpaid(rows: list[dict]) -> list[dict]:
    """Baris slip gaji yang belum ditandai dibayar."""
    return [row for row in rows if not row["paid"]]


def status_text(rows: list[dict]) -> str:
    """Kalimat singkat keadaan pembayaran gaji satu minggu."""
    if not rows:
        return "Belum ada jam kerja tercatat pada minggu ini."
    done = sum(1 for row in rows if row["paid"])
    if done == len(rows):
        return f"Semua gaji minggu ini sudah ditandai dibayar ({done} karyawan)."
    return (f"Baru {done} dari {len(rows)} karyawan yang ditandai dibayar. "
            "Gaji dibayarkan setiap hari Minggu.")


def advance_summary(rows) -> list[dict]:
    """Rekap kasbon per karyawan untuk ditampilkan di halaman slip gaji."""
    totals_by_person: dict[int, dict] = {}
    for row in rows:
        item = totals_by_person.setdefault(
            row["employee_id"],
            {"employee_id": row["employee_id"], "count": 0, "amount": 0, "last": ""},
        )
        item["count"] += 1
        item["amount"] += int(row["amount"])
        item["last"] = max(item["last"], row["date"])
    return sorted(totals_by_person.values(), key=lambda item: -item["amount"])


def period_label(week: dict) -> str:
    """Label minggu untuk slip gaji, misalnya "Minggu, 6 Desember 2026 – Sabtu, 12 Desember 2026"."""
    start = date.fromisoformat(week["start"])
    end = date.fromisoformat(week["end"])
    return (f"{DAY_NAMES[start.weekday()]}, {start.day} {MONTH_NAMES[start.month - 1]} {start.year} – "
            f"{DAY_NAMES[end.weekday()]}, {end.day} {MONTH_NAMES[end.month - 1]} {end.year}")


def slip_text(week: dict, row: dict) -> str:
    """Isi satu slip gaji sebagai teks sederhana siap disalin atau dicetak."""
    lines = [
        "SLIP GAJI MINGGUAN",
        "Washy Washy Laundry",
        f"Periode: {period_label(week)}",
        "",
        f"Nama       : {row['name']}",
        f"Hari kerja : {row['days']} hari",
        f"Jam kerja  : {row['minutes'] // 60} jam {row['minutes'] % 60} menit",
        "",
        f"Gaji       : {rupiah(row['wage'])}",
    ]
    if row["kasbon"]:
        lines.append(f"Kasbon     : -{rupiah(row['kasbon'])}")
    lines.append(f"Diterima   : {rupiah(row['net'])}")
    lines.append("")
    lines.append(f"Status     : {row['status']}")
    if row["paid_at"]:
        lines.append(f"Dibayar    : {row['paid_at']}")
    if row["note"]:
        lines.append(f"Catatan    : {row['note']}")
    return "\n".join(lines)
