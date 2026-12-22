"""Impor data historis dari berkas Excel pemilik (tahap 6 SPEC.md).

Aturan mengikuti arahan pemilik:

- Omzet cash dan transfer harian dibaca dari lembar ``CASHatauTF``
  (kolom TANGGAL, CASH, TF); tanggal yang belum terisi dilewati.
- Jam kerja dibaca dari lembar ``GAJI`` (TANGGAL, NAMA, DATANG, PULANG);
  ``00:00`` berarti libur; kolom dan baris total diabaikan.
- Belanja dibaca dari setiap lembar berawalan ``MINGGU `` pada baris
  ``OUTCOME`` yang transaksinya bukan persis ``GAJI`` (``GAJI (ONGKOS)``
  termasuk belanja).
- Gaji dan omzet tidak diambil dari buku kas agar tidak terhitung dua kali.

Modul ini tidak pernah mengubah berkas Excel. Database hanya ditulis pada
fungsi :func:`apply_import`, yaitu setelah pemilik menekan tombol konfirmasi,
dan selalu didahului salinan cadangan.
"""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

from database import DATABASE_PATH, connect, initialize_database, save_day, save_employee
from finance import wage, worked_minutes

DEFAULT_HOURLY_RATE = 6000
CASH_SHEET = "CASHatauTF"
WAGE_SHEET = "GAJI"
WEEK_SHEET_PREFIX = "MINGGU "
WAGE_TRANSACTION = "GAJI"
LIBUR = "00:00"

_INFO = "info"
_WARNING = "warning"
INFO = _INFO
WARNING = _WARNING


def _problem(level: str, message: str) -> dict:
    return {"level": level, "message": message}


def _norm(value) -> str:
    return "" if value is None else str(value).strip().upper()


def _cell(row, index):
    if index is None or index >= len(row):
        return None
    return row[index]


def _to_date(value):
    """Ubah sel tanggal Excel menjadi ``datetime.date`` atau ``None``."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y"):
            try:
                return datetime.strptime(text, pattern).date()
            except ValueError:
                continue
    return None


def _to_time(value):
    """Ubah sel jam Excel menjadi ``"HH:MM"`` atau ``None`` bila sel kosong."""
    if value is None:
        return None
    if isinstance(value, datetime):
        value = value.time()
    if isinstance(value, time):
        return f"{value.hour:02d}:{value.minute:02d}"
    if isinstance(value, timedelta):
        minutes = int(value.total_seconds()) // 60
        return f"{(minutes // 60) % 24:02d}:{minutes % 60:02d}"
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        minutes = int(round(float(value) * 24 * 60)) % (24 * 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            parsed = time.fromisoformat(text)
        except ValueError:
            return None
        return f"{parsed.hour:02d}:{parsed.minute:02d}"
    return None


def _to_rupiah(value):
    """Bulatkan nominal Excel ke rupiah bulat terdekat (setengah ke atas)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip().replace("Rp", "").replace(" ", "")
        if not text:
            return None
        # Excel berbahasa Indonesia menulis ribuan dengan titik dan desimal dengan koma.
        if "," in text:
            text = text.replace(".", "").replace(",", ".")
        elif len(text.split(".")[-1]) == 3:
            text = text.replace(".", "")
        try:
            value = Decimal(text)
        except InvalidOperation:
            return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        except InvalidOperation:
            return None
    return None


def _sheet_rows(worksheet) -> list[list]:
    return [list(row) for row in worksheet.iter_rows(values_only=True)]


def _header(rows: list[list], required: tuple[str, ...]) -> tuple[int | None, dict[str, int] | None]:
    """Cari baris judul yang memuat seluruh kolom wajib dan petakan namanya."""
    for index, row in enumerate(rows):
        columns: dict[str, int] = {}
        for position, cell in enumerate(row):
            name = _norm(cell)
            if name and name not in columns:
                columns[name] = position
        if all(name in columns for name in required):
            return index, columns
    return None, None


def _parse_cash(worksheet, days: dict, empty_cash_dates: set, problems: list) -> None:
    rows = _sheet_rows(worksheet)
    start, columns = _header(rows, ("TANGGAL", "CASH", "TF"))
    if start is None:
        problems.append(_problem(_WARNING, f"Lembar {CASH_SHEET} tidak memiliki kolom TANGGAL, CASH, dan TF."))
        return
    for number, row in enumerate(rows[start + 1:], start=start + 2):
        if not any(_norm(cell) for cell in row):
            continue
        value = _to_date(_cell(row, columns["TANGGAL"]))
        if value is None:
            problems.append(_problem(_WARNING, f"Baris {number} di {CASH_SHEET} dilewati: tanggal tidak terbaca."))
            continue
        iso = value.isoformat()
        cash = _to_rupiah(_cell(row, columns["CASH"]))
        transfer = _to_rupiah(_cell(row, columns["TF"]))
        if cash is None and transfer is None:
            empty_cash_dates.add(iso)
            continue
        record = days.setdefault(iso, {"date": iso, "cash": 0, "transfer": 0, "shifts": [], "expenses": []})
        record["cash"] = cash or 0
        record["transfer"] = transfer or 0


def _parse_wages(worksheet, days: dict, problems: list) -> None:
    rows = _sheet_rows(worksheet)
    start, columns = _header(rows, ("TANGGAL", "NAMA", "DATANG", "PULANG"))
    if start is None:
        problems.append(_problem(_WARNING, f"Lembar {WAGE_SHEET} tidak memiliki kolom TANGGAL, NAMA, DATANG, dan PULANG."))
        return
    ignored = 0
    seen: dict[tuple[str, str], int] = {}
    for number, row in enumerate(rows[start + 1:], start=start + 2):
        if not any(_norm(cell) for cell in row):
            continue
        name = str(_cell(row, columns["NAMA"]) or "").strip()
        value = _to_date(_cell(row, columns["TANGGAL"]))
        if not name or _norm(name) == "TOTAL" or value is None:
            ignored += 1
            continue
        iso = value.isoformat()
        arrival = _to_time(_cell(row, columns["DATANG"]))
        departure = _to_time(_cell(row, columns["PULANG"]))
        if arrival in (None, LIBUR) and departure in (None, LIBUR):
            continue
        if arrival in (None, LIBUR) or departure in (None, LIBUR):
            problems.append(
                _problem(_WARNING, f"Baris {number} di {WAGE_SHEET} ({name}, {iso}) dilewati: jam datang dan pulang tidak lengkap.")
            )
            continue
        key = (iso, name.casefold())
        if key in seen:
            problems.append(
                _problem(_WARNING, f"Baris {number} di {WAGE_SHEET} dilewati: {name} sudah tercatat pada {iso} (baris {seen[key]}).")
            )
            continue
        seen[key] = number
        record = days.setdefault(iso, {"date": iso, "cash": 0, "transfer": 0, "shifts": [], "expenses": []})
        record["shifts"].append(
            {
                "name": name,
                "arrival": arrival,
                "departure": departure,
                "excel_wage": _to_rupiah(_cell(row, columns["GAJI"])) if "GAJI" in columns else None,
            }
        )
    if ignored:
        problems.append(_problem(_INFO, f"{ignored} baris total atau tanpa nama di {WAGE_SHEET} diabaikan."))


def _parse_week_sheet(worksheet, sheet_name: str, days: dict, problems: list) -> None:
    rows = _sheet_rows(worksheet)
    start, columns = _header(rows, ("TANGGAL", "IN/OUT", "TRANSAKSI", "NOMINAL"))
    if start is None:
        problems.append(_problem(_WARNING, f"Lembar {sheet_name} tidak memiliki kolom TANGGAL, IN/OUT, TRANSAKSI, dan NOMINAL."))
        return
    skipped_wages = 0
    for number, row in enumerate(rows[start + 1:], start=start + 2):
        if not any(_norm(cell) for cell in row):
            continue
        if _norm(_cell(row, columns["IN/OUT"])) != "OUTCOME":
            continue
        description = str(_cell(row, columns["TRANSAKSI"]) or "").strip()
        if _norm(description) == WAGE_TRANSACTION:
            skipped_wages += 1
            continue
        value = _to_date(_cell(row, columns["TANGGAL"]))
        if value is None:
            problems.append(_problem(_WARNING, f"Baris {number} di {sheet_name} dilewati: tanggal tidak terbaca."))
            continue
        amount = _to_rupiah(_cell(row, columns["NOMINAL"]))
        if amount is None or amount <= 0:
            problems.append(
                _problem(_WARNING, f"Baris {number} di {sheet_name} ({description}) dilewati: nominal belanja tidak positif.")
            )
            continue
        iso = value.isoformat()
        record = days.setdefault(iso, {"date": iso, "cash": 0, "transfer": 0, "shifts": [], "expenses": []})
        record["expenses"].append({"description": description or "BELANJA", "amount": amount, "sheet": sheet_name})
    if skipped_wages:
        problems.append(_problem(_INFO, f"{skipped_wages} baris GAJI di {sheet_name} tidak diimpor karena gaji dihitung dari jam kerja."))


def read_workbook(source) -> dict:
    """Baca berkas Excel dan kembalikan data mentah per tanggal tanpa menulis database."""
    workbook = load_workbook(source, data_only=True)
    problems: list[dict] = []
    days: dict[str, dict] = {}
    empty_cash_dates: set[str] = set()
    sheets = {"cash": CASH_SHEET in workbook.sheetnames, "wage": WAGE_SHEET in workbook.sheetnames, "weeks": []}

    if sheets["cash"]:
        _parse_cash(workbook[CASH_SHEET], days, empty_cash_dates, problems)
    else:
        problems.append(_problem(_WARNING, f"Lembar {CASH_SHEET} tidak ditemukan; omzet harian tidak diimpor."))

    if sheets["wage"]:
        _parse_wages(workbook[WAGE_SHEET], days, problems)
    else:
        problems.append(_problem(_WARNING, f"Lembar {WAGE_SHEET} tidak ditemukan; jam kerja tidak diimpor."))

    for name in workbook.sheetnames:
        if _norm(name).startswith(WEEK_SHEET_PREFIX):
            sheets["weeks"].append(name)
            _parse_week_sheet(workbook[name], name, days, problems)
    if not sheets["weeks"]:
        problems.append(_problem(_WARNING, f"Tidak ada lembar berawalan {WEEK_SHEET_PREFIX.strip()!r}; belanja tidak diimpor."))

    for iso in sorted(empty_cash_dates):
        if iso in days:
            problems.append(_problem(_WARNING, f"{iso}: ada jam kerja atau belanja, tetapi omzet cash dan transfer belum terisi."))
        else:
            problems.append(_problem(_INFO, f"{iso}: dilewati karena omzet cash dan transfer belum terisi."))

    return {"days": days, "problems": problems, "sheets": sheets, "empty_cash_dates": empty_cash_dates}


def _load_existing(path) -> tuple[dict[str, dict], set[str]]:
    path = Path(path)
    if not path.exists():
        return {}, set()
    with closing(connect(path)) as connection:
        people = {
            row["name"].strip().casefold(): {"id": row["id"], "name": row["name"], "hourly_rate": row["hourly_rate"]}
            for row in connection.execute("SELECT id, name, hourly_rate FROM employees")
        }
        dates = {row["date"] for row in connection.execute("SELECT date FROM daily_entries")}
    return people, dates


def build_preview(parsed: dict, path=DATABASE_PATH) -> dict:
    """Susun pratinjau impor: gaji yang dihitung, status tanggal, dan daftar masalah."""
    people, existing_dates = _load_existing(path)
    problems = list(parsed["problems"])
    rows = []
    new_employees: list[str] = []
    mismatch = 0

    for iso in sorted(parsed["days"]):
        raw = parsed["days"][iso]
        shifts = []
        wage_total = 0
        for shift in raw["shifts"]:
            key = shift["name"].casefold()
            person = people.get(key)
            if person is None and shift["name"] not in new_employees:
                new_employees.append(shift["name"])
            rate = person["hourly_rate"] if person else DEFAULT_HOURLY_RATE
            minutes = worked_minutes(shift["arrival"], shift["departure"])
            amount = wage(minutes, rate)
            wage_total += amount
            if shift["excel_wage"] is not None and shift["excel_wage"] != amount:
                mismatch += 1
                problems.append(
                    _problem(
                        _WARNING,
                        f"{iso} {shift['name']}: gaji Excel {shift['excel_wage']} berbeda dengan perhitungan aplikasi {amount}.",
                    )
                )
            shifts.append({**shift, "rate": rate, "minutes": minutes, "wage": amount})

        shopping = sum(item["amount"] for item in raw["expenses"])
        rows.append(
            {
                "date": iso,
                "cash": raw["cash"],
                "transfer": raw["transfer"],
                "shifts": shifts,
                "expenses": raw["expenses"],
                "wage": wage_total,
                "shopping": shopping,
                "staff": ", ".join(shift["name"] for shift in shifts),
                "exists": iso in existing_dates,
            }
        )

    if mismatch:
        problems.append(_problem(_INFO, f"{mismatch} catatan gaji berbeda dari Excel; periksa tarif karyawan bila perlu."))

    return {
        "days": rows,
        "problems": problems,
        "new_employees": new_employees,
        "existing_dates": [row["date"] for row in rows if row["exists"]],
        "total_days": len(rows),
    }


def _backup(path: Path, backup_root=None) -> Path:
    """Salin database sebelum diubah; kembalikan lokasi salinan."""
    folder = Path(backup_root) if backup_root else path.parent / "backup"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = folder / f"{path.stem}-{stamp}.sqlite3"
    counter = 1
    while target.exists():
        target = folder / f"{path.stem}-{stamp}-{counter}.sqlite3"
        counter += 1
    shutil.copy2(path, target)
    return target


def apply_import(parsed: dict, replace_dates=(), path=DATABASE_PATH, backup_root=None) -> dict:
    """Simpan hasil impor. Tanggal lama dilewati kecuali diminta diganti."""
    path = Path(path)
    initialize_database(path)
    backup = _backup(path, backup_root)
    replace = {str(value) for value in replace_dates}
    people, existing_dates = _load_existing(path)

    added_employees = []
    seen = set(people)
    for row in sorted(parsed["days"].values(), key=lambda item: item["date"]):
        for shift in row["shifts"]:
            key = shift["name"].casefold()
            if key in seen:
                continue
            seen.add(key)
            save_employee(shift["name"], DEFAULT_HOURLY_RATE, True, path=path)
            added_employees.append(shift["name"])
    if added_employees:
        people, _ = _load_existing(path)

    imported, replaced, skipped = [], [], []
    for row in sorted(parsed["days"].values(), key=lambda item: item["date"]):
        iso = row["date"]
        if iso in existing_dates and iso not in replace:
            skipped.append(iso)
            continue
        shifts = []
        for shift in row["shifts"]:
            person = people.get(shift["name"].casefold())
            if person is None:
                continue
            shifts.append((person["id"], shift["arrival"], shift["departure"], person["hourly_rate"]))
        expenses = [(item["description"], item["amount"]) for item in row["expenses"]]
        save_day(iso, row["cash"], row["transfer"], expenses, shifts, path)
        (replaced if iso in existing_dates else imported).append(iso)

    return {
        "backup": str(backup),
        "imported": imported,
        "replaced": replaced,
        "skipped": skipped,
        "added_employees": added_employees,
    }


def backup_database(path=DATABASE_PATH, backup_root=None) -> Path:
    """Buat salinan cadangan database tanpa mengubah isinya."""
    path = Path(path)
    if not path.exists():
        initialize_database(path)
    return _backup(path, backup_root)


__all__ = [
    "DEFAULT_HOURLY_RATE",
    "apply_import",
    "backup_database",
    "build_preview",
    "read_workbook",
]
