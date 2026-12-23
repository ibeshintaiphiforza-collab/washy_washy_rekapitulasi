"""Tahap C - ringkasan mingguan siap disalin ke WhatsApp.

Modul ini hanya menyusun teks dari hasil :func:`finance.build_report` dan
:mod:`payslip`; tidak ada aturan perhitungan tahap 4 yang diubah dan tidak
ada data yang ditulis ke database. Teks dibuat polos tanpa tanda bintang
supaya tampil rapi saat ditempel di WhatsApp.
"""

from __future__ import annotations

from datetime import date

from finance import MONTH_NAMES, human_date, rupiah, week_summary
from payslip import carry_chain, totals as slip_totals

JUDUL = "WASHY WASHY LAUNDRY"


def _month(value: date) -> str:
    return MONTH_NAMES[value.month - 1]


def _line(label: str, value: str) -> str:
    return f"{label}: {value}"


def week_summary_text(week: dict, slips: list[dict] | None = None,
                      carry_in: dict | None = None) -> str:
    """Ringkasan satu minggu pembukuan dalam bentuk teks siap kirim.

    Bagian gaji hanya menyebut gaji mingguan dan sisa setelah kasbon; angka
    gaji tetap satu kali seperti pada buku kas, jadi tidak ada pengurangan
    berganda. ``carry_in`` adalah sisa kasbon minggu sebelumnya yang ikut
    dipotong minggu ini, supaya pembaca tahu sisa itu benar-benar terbawa.
    """
    summary = week_summary(week)
    start = date.fromisoformat(week["start"])
    end = date.fromisoformat(week["end"])
    lines = [
        JUDUL,
        f"Rekap mingguan {start.day} {_month(start)} – {end.day} {_month(end)}",
        "",
        _line("Omzet cash", rupiah(summary["cash"])),
        _line("Omzet transfer", rupiah(summary["transfer"])),
        _line("Total omzet", rupiah(summary["cash"] + summary["transfer"])),
        _line("Gaji", rupiah(summary["wage"])),
        _line("Belanja", rupiah(summary["shopping"])),
        _line("Saldo minggu", rupiah(summary["closing"])),
        _line("Saldo berjalan", rupiah(summary["running"])),
    ]
    if summary["booked"]:
        lines.append(_line("Transfer", f"{rupiah(summary['transfer'])} (dibukukan Sabtu)"))
    elif summary["transfer"]:
        lines.append(_line("Transfer", f"{rupiah(summary['transfer'])} (belum dibukukan)"))
    if week["days"]:
        lines.append(_line("Hari dengan data", f"{len(week['days'])} hari"))

    if slips:
        lines.append("")
        lines.append("Gaji per karyawan")
        for row in slips:
            if row["kasbon"] or row["carry_in"]:
                detail = []
                if row["kasbon"]:
                    detail.append(f"kasbon {rupiah(row['kasbon'])}")
                if row["carry_in"]:
                    detail.append(f"sisa minggu lalu {rupiah(row['carry_in'])}")
                lines.append(
                    f"- {row['name']}: {rupiah(row['wage'])} "
                    f"({', '.join(detail)}, diterima {rupiah(row['net'])}) "
                    f"– {row['status']}"
                )
            else:
                lines.append(f"- {row['name']}: {rupiah(row['wage'])} – {row['status']}")
        total = slip_totals(slips)
        lines.append(_line("Total diterima karyawan", rupiah(total["net"])))
        if total["carry_out"]:
            lines.append(
                _line("Sisa kasbon melebihi gaji (dipotong minggu berikutnya)",
                      rupiah(total["carry_out"]))
            )

    lines.append("")
    lines.append("Dibuat otomatis oleh aplikasi Washy Washy Laundry.")
    return "\n".join(lines)


def week_summary_from_report(report: dict, week_start: str, people, kasbons,
                             slips) -> str:
    """Ringkasan satu minggu yang dipilih dari hasil :func:`finance.build_report`.

    Sisa kasbon minggu sebelumnya ikut diperhitungkan lewat
    :func:`payslip.carry_chain`, supaya angka yang tertulis sama dengan
    halaman Slip gaji. Mengembalikan teks kosong bila minggu tersebut tidak
    ada, supaya pemanggil dapat menampilkan pesan yang jelas tanpa mengarang
    angka.
    """
    week = next((item for item in report["weeks"] if item["start"] == week_start), None)
    if week is None:
        return ""
    chain = carry_chain(report["weeks"], people, list(kasbons), list(slips))
    entry = next(item for item in chain if item["week"]["start"] == week_start)
    return week_summary_text(week, entry["rows"])


def daily_line(day: dict) -> str:
    """Satu baris singkat untuk satu tanggal, dipakai pada ringkasan panjang."""
    return (f"{human_date(day['date'])}: masuk {rupiah(day['income'])}, "
            f"keluar {rupiah(day['expense'])}, saldo {rupiah(day['running'])}")


def day_lines(week: dict) -> list[str]:
    """Baris rincian harian satu minggu untuk ringkasan panjang."""
    return [daily_line(day) for day in week["days"]]
