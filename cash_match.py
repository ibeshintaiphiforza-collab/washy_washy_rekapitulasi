"""Tahap A - cocokkan kas: bandingkan uang fisik dengan catatan aplikasi.

Modul ini hanya membaca hasil :func:`finance.build_report`; aturan perhitungan
tahap 4 tidak diubah. Uang fisik dihitung dari empat bagian:

1. saldo berjalan menurut buku kas,
2. transfer mingguan yang sudah masuk rekening tetapi belum dibukukan,
3. gaji minggu yang belum ditandai dibayar (uangnya masih ada di laci),
4. dikurangi kasbon yang sudah diberikan tetapi belum diperhitungkan
   dalam pembayaran gaji.

Gaji dibayarkan setiap hari Minggu. Karena itu gaji minggu yang belum
ditandai dibayar masih berada di laci, sedangkan kasbon sudah keluar dari
laci lebih dahulu. Bila satu minggu ditandai sudah dibayar, gaji dan kasbon
minggu itu tidak dihitung lagi.
"""

from __future__ import annotations

from datetime import date

from finance import build_report
from payslip import kasbon_rows, payslip_rows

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


def _weeks_up_to(report: dict, up_to: str | None) -> list[dict]:
    """Minggu yang sudah berjalan sampai tanggal tertentu, hari-harinya dipotong.

    Dipakai supaya pemeriksaan tanggal lama hanya memakai data sampai tanggal
    itu saja dan tidak berubah ketika data baru masuk.
    """
    result = []
    for week in report["weeks"]:
        if up_to is not None and week["start"] > up_to:
            continue
        days = [day for day in week["days"] if up_to is None or day["date"] <= up_to]
        if not days:
            continue
        result.append({**week, "days": days})
    return result


def running_and_transfer(report: dict, up_to: str | None = None) -> tuple[int, int]:
    """Saldo berjalan dan transfer belum dibukukan sampai tanggal tertentu."""
    days = [day for week in report["weeks"] for day in week["days"]]
    if not days:
        return 0, 0
    end = up_to or days[-1]["date"]
    chosen = [day for day in days if day["date"] <= end]
    running = chosen[-1]["running"] if chosen else 0
    weeks = report["weeks"]
    last = weeks[-1]
    if last["booked"]:
        return running, 0
    return running, sum(day["transfer"] for day in last["days"] if day["date"] <= end)


def wage_parts(report: dict, people=(), kasbons=(), slips=(), up_to: str | None = None) -> dict:
    """Bagian gaji dan kasbon untuk formula cocokkan kas.

    ``unpaid_wage`` adalah gaji minggu-minggu yang belum ditandai dibayar;
    uangnya masih di laci sehingga harus ditambahkan. ``kasbon_open`` adalah
    kasbon yang sudah diberikan tetapi belum diperhitungkan dalam pembayaran
    gaji; uangnya sudah keluar dari laci sehingga harus dikurangkan.

    Sisa kasbon yang melebihi gaji terbawa ke minggu berikutnya karena
    perhitungan ini berjalan berurutan per minggu: kasbon minggu ini
    dikurangi gaji minggu ini, sisanya masih dihitung sampai ada minggu yang
    ditandai sudah dibayar dan menutupinya.
    """
    open_by_person: dict = {}
    unpaid_wage = 0
    detail = []
    for week in _weeks_up_to(report, up_to):
        saved = [row for row in slips if row["week_start"] == week["start"]]
        week_kasbon = kasbon_rows(week, list(kasbons))
        rows = payslip_rows(week, people, week_kasbon, saved)
        week_unpaid = 0
        seen = set()
        for row in rows:
            person = row["employee_id"]
            seen.add(person)
            open_by_person[person] = open_by_person.get(person, 0) + row["kasbon"]
            if row["paid"]:
                open_by_person[person] -= min(row["wage"], open_by_person[person])
            else:
                week_unpaid += row["wage"]
        for item in week_kasbon:
            person = item["employee_id"]
            if person in seen:
                continue
            open_by_person[person] = open_by_person.get(person, 0) + item["amount"]
        unpaid_wage += week_unpaid
        detail.append(
            {
                "start": week["start"],
                "end": week["end"],
                "unpaid_wage": week_unpaid,
                "kasbon": sum(item["amount"] for item in week_kasbon),
                "paid": all(row["paid"] for row in rows) if rows else False,
            }
        )
    return {
        "unpaid_wage": unpaid_wage,
        "kasbon_open": sum(open_by_person.values()),
        "weeks": detail,
    }


def components(report: dict, people=(), kasbons=(), slips=(), up_to: str | None = None) -> dict:
    """Rincian setiap bagian uang fisik yang seharusnya ada.

    Susunannya: saldo berjalan + transfer belum dibukukan + gaji belum dibayar
    − kasbon yang belum diperhitungkan. Rincian ini dipakai halaman Cocokkan
    kas supaya setiap komponen terlihat terpisah.
    """
    running, unbooked = running_and_transfer(report, up_to)
    parts = wage_parts(report, people, kasbons, slips, up_to)
    return {
        "running": running,
        "unbooked_transfer": unbooked,
        "unpaid_wage": parts["unpaid_wage"],
        "kasbon_open": parts["kasbon_open"],
        "expected": running + unbooked + parts["unpaid_wage"] - parts["kasbon_open"],
        "weeks": parts["weeks"],
    }


def expected_cash(report: dict, up_to: str | None = None, people=(), kasbons=(),
                  slips=()) -> int:
    """Uang yang seharusnya ada sampai tanggal tertentu.

    Transfer mingguan baru menambah saldo kas pada hari Sabtu, padahal uangnya
    sudah masuk rekening lebih dahulu. Gaji minggu yang belum ditandai dibayar
    masih ada di laci, sedangkan kasbon sudah keluar dari laci. Karena itu uang
    fisik dibandingkan dengan saldo berjalan ditambah transfer belum dibukukan,
    ditambah gaji yang belum dibayar, dikurangi kasbon yang belum diperhitungkan.

    Bila ``people``, ``kasbons``, dan ``slips`` tidak diisi, hanya saldo
    berjalan dan transfer yang dihitung, sehingga pemanggil yang belum punya
    data gaji tetap mendapat angka yang masuk akal.
    """
    if not people and not kasbons and not slips:
        running, unbooked = running_and_transfer(report, up_to)
        return running + unbooked
    return components(report, people, kasbons, slips, up_to)["expected"]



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
