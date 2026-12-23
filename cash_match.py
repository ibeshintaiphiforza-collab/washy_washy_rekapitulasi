"""Tahap A - cocokkan kas: bandingkan uang fisik dengan catatan aplikasi.

Modul ini hanya membaca hasil :func:`finance.build_report`; aturan perhitungan
tahap 4 tidak diubah. Uang fisik dihitung sebagai saldo berjalan ditambah
transfer mingguan yang belum dibukukan, karena transfer itu sudah masuk ke
rekening tetapi belum dihitung sebagai saldo oleh buku kas.
"""

from __future__ import annotations

from datetime import date

from finance import build_report

MATCH = "cocok"
SURPLUS = "lebih"
SHORT = "kurang"


def unbooked_transfer(report: dict) -> int:
    """Transfer minggu terakhir yang belum dibukukan (belum ada Sabtu-nya)."""
    weeks = report["weeks"]
    if not weeks:
        return 0
    last = weeks[-1]
    return 0 if last["booked"] else last["transfer"]


def expected_cash(report: dict, up_to: str | None = None) -> int:
    """Uang yang seharusnya ada sampai tanggal tertentu: saldo berjalan + transfer belum dibukukan.

    Transfer mingguan baru menambah saldo kas pada hari Sabtu, padahal uangnya
    sudah masuk rekening lebih dahulu. Karena itu uang fisik dibandingkan dengan
    saldo berjalan ditambah transfer minggu berjalan yang sudah diterima tetapi
    belum dibukukan. Bila ``up_to`` diisi, hanya transfer sampai tanggal itu
    yang dihitung, sehingga pemeriksaan tanggal lama tetap masuk akal.
    """
    days = [day for week in report["weeks"] for day in week["days"]]
    if not days:
        return 0
    end = up_to or days[-1]["date"]
    chosen = [day for day in days if day["date"] <= end]
    running = chosen[-1]["running"] if chosen else 0
    weeks = report["weeks"]
    last = weeks[-1]
    if last["booked"]:
        return running
    return running + sum(day["transfer"] for day in last["days"] if day["date"] <= end)


def compare(drawer: int, bank: int, expected: int) -> dict:
    """Bandingkan uang fisik dengan angka aplikasi dan tentukan selisihnya."""
    total = int(drawer) + int(bank)
    difference = total - int(expected)
    if difference == 0:
        status = MATCH
    elif difference > 0:
        status = SURPLUS
    else:
        status = SHORT
    return {
        "drawer": int(drawer),
        "bank": int(bank),
        "total": total,
        "expected": int(expected),
        "difference": difference,
        "status": status,
    }


def status_text(result: dict) -> str:
    """Kalimat singkat untuk hasil pencocokan."""
    if result["status"] == MATCH:
        return "Uang fisik sama dengan catatan aplikasi."
    if result["status"] == SURPLUS:
        return "Uang fisik lebih banyak dari catatan aplikasi."
    return "Uang fisik lebih sedikit dari catatan aplikasi."


def history_rows(rows) -> list[dict]:
    """Ubah riwayat pemeriksaan kas menjadi baris siap tampil.

    Angka pembanding memakai ``expected`` yang tersimpan saat pemeriksaan
    dilakukan, supaya riwayat lama tidak berubah ketika data baru masuk.
    """
    from finance import human_date, rupiah

    labels = {MATCH: "Cocok", SURPLUS: "Lebih", SHORT: "Kurang"}
    result = []
    for row in rows:
        outcome = compare(row["drawer"], row["bank"], row["expected"])
        result.append(
            {
                "Tanggal": human_date(row["date"]),
                "Dicatat": row["recorded_at"],
                "Uang di laci": rupiah(row["drawer"]),
                "Uang di rekening": rupiah(row["bank"]),
                "Jumlah uang": rupiah(row["drawer"] + row["bank"]),
                "Menurut aplikasi": rupiah(row["expected"]),
                "Selisih": rupiah(outcome["difference"]),
                "Keadaan": labels[outcome["status"]],
                "Catatan": row["note"],
            }
        )
    return result


def today() -> str:
    return date.today().isoformat()
