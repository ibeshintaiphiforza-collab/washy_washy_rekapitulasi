"""Ekspor rekap ke Excel dan pencadangan database (tahap 7 SPEC.md).

Modul ini hanya membaca data yang sudah dihitung oleh :mod:`finance`; aturan
perhitungan tahap 4 tidak diubah. Berkas Excel dibuat di memori dan diunduh
pengguna, jadi tidak ada berkas Excel milik pemilik yang disentuh.

Pencadangan database memakai fungsi yang sama dengan impor Excel
(:func:`excel_import.backup_database`) supaya letak dan penamaannya konsisten.
"""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from excel_import import backup_database
from finance import TRANSFER_UNBOOKED, human_date, wage_by_employee, week_label, week_summary

RUPIAH_FORMAT = "#,##0"
_HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")
_HEADER_FONT = Font(bold=True)

__all__ = [
    "backup_database",
    "build_workbook",
    "daily_rows",
    "employee_rows",
    "summary_rows",
    "transfer_note",
]

DAILY_HEADERS = (
    "Tanggal", "Hari", "Omzet cash", "Transfer", "Transfer dibukukan", "Gaji",
    "Belanja", "Masuk", "Keluar", "Saldo minggu", "Saldo berjalan", "Keterangan",
)
SUMMARY_HEADERS = (
    "Minggu", "Mulai", "Selesai", "Omzet cash", "Transfer", "Transfer dibukukan",
    "Transfer belum dibukukan", "Gaji", "Belanja", "Saldo minggu", "Saldo berjalan",
)
EMPLOYEE_HEADERS = ("Minggu", "Karyawan", "Hari kerja", "Menit kerja", "Gaji")


def transfer_note(week: dict, day: dict) -> str:
    """Keterangan transfer: dibukukan hanya pada Sabtu, belum dibukukan bila Sabtu belum ada."""
    if not week["booked"]:
        return TRANSFER_UNBOOKED
    if day["booked_transfer"]:
        return "transfer mingguan dibukukan"
    if day["transfer"]:
        return "dibukukan pada Sabtu"
    return ""


def daily_rows(weeks: list[dict]) -> list[dict]:
    """Baris rincian harian untuk seluruh minggu yang dipilih."""
    rows = []
    for week in weeks:
        label = week_label(week)
        for day in week["days"]:
            rows.append(
                {
                    "Tanggal": day["date"],
                    "Hari": human_date(day["date"]).split(",")[0],
                    "Omzet cash": day["cash"],
                    "Transfer": day["transfer"],
                    "Transfer dibukukan": day["booked_transfer"],
                    "Gaji": day["wage"],
                    "Belanja": day["shopping"],
                    "Masuk": day["income"],
                    "Keluar": day["expense"],
                    "Saldo minggu": day["week_balance"],
                    "Saldo berjalan": day["running"],
                    "Keterangan": transfer_note(week, day),
                    "_minggu": label,
                }
            )
    return rows


def summary_rows(weeks: list[dict]) -> list[dict]:
    """Ringkasan satu baris per minggu."""
    rows = []
    for week in weeks:
        summary = week_summary(week)
        rows.append(
            {
                "Minggu": week_label(week),
                "Mulai": week["start"],
                "Selesai": week["end"],
                "Omzet cash": summary["cash"],
                "Transfer": summary["transfer"],
                "Transfer dibukukan": summary["booked_transfer"],
                "Transfer belum dibukukan": summary["unbooked_transfer"],
                "Gaji": summary["wage"],
                "Belanja": summary["shopping"],
                "Saldo minggu": summary["closing"],
                "Saldo berjalan": summary["running"],
            }
        )
    return rows


def employee_rows(weeks: list[dict]) -> list[dict]:
    """Gaji per karyawan untuk setiap minggu yang dipilih."""
    rows = []
    for week in weeks:
        label = week_label(week)
        for item in wage_by_employee(week):
            rows.append(
                {
                    "Minggu": label,
                    "Karyawan": item["name"],
                    "Hari kerja": item["days"],
                    "Menit kerja": item["minutes"],
                    "Gaji": item["wage"],
                }
            )
    return rows


def _write_sheet(sheet, headers: tuple[str, ...], rows: list[dict]) -> None:
    sheet.append(list(headers))
    for cell in sheet[1]:
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
    for row in rows:
        sheet.append([row.get(header) for header in headers])
    money_columns = {"Omzet cash", "Transfer", "Transfer dibukukan", "Gaji", "Belanja",
                     "Masuk", "Keluar", "Saldo minggu", "Saldo berjalan",
                     "Transfer belum dibukukan"}
    for index, header in enumerate(headers, start=1):
        letter = get_column_letter(index)
        longest = max([len(str(header))] + [len(str(row.get(header, ""))) for row in rows] or [0])
        sheet.column_dimensions[letter].width = min(max(longest + 2, 10), 32)
        if header in money_columns:
            for cell in sheet[letter][1:]:
                cell.number_format = RUPIAH_FORMAT
    sheet.freeze_panes = "A2"


def build_workbook(weeks: list[dict], title: str = "Rekap laundry") -> bytes:
    """Bangun berkas Excel berisi ringkasan, rincian harian, dan gaji karyawan."""
    book = Workbook()
    summary = book.active
    summary.title = "Ringkasan mingguan"
    _write_sheet(summary, SUMMARY_HEADERS, summary_rows(weeks))

    daily = book.create_sheet("Rincian harian")
    _write_sheet(daily, DAILY_HEADERS, daily_rows(weeks))

    staff = book.create_sheet("Gaji per karyawan")
    _write_sheet(staff, EMPLOYEE_HEADERS, employee_rows(weeks))

    info = book.create_sheet("Keterangan")
    info["A1"] = title
    info["A1"].font = Font(bold=True, size=14)
    info["A3"] = "Isi berkas"
    info["A3"].font = _HEADER_FONT
    info["A4"] = "Ringkasan mingguan: omzet, gaji, belanja, saldo minggu, saldo berjalan."
    info["A5"] = "Rincian harian: data per tanggal beserta saldo minggu dan saldo berjalan."
    info["A6"] = "Gaji per karyawan: total hari kerja, menit kerja, dan gaji tiap karyawan."
    info["A8"] = "Catatan"
    info["A8"].font = _HEADER_FONT
    info["A9"] = "Transfer mingguan dibukukan pada hari Sabtu sesuai aturan tahap 4."
    info["A10"] = "Saldo mingguan mulai dari nol setiap minggu; saldo berjalan mulai Rp0 pada 6 Desember 2026."
    info["A11"] = "Angka pada berkas ini hanya hasil salinan; database aplikasi tetap sumber utama."
    info.column_dimensions["A"].width = 100

    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()
