import os
import sqlite3
import tempfile
from contextlib import closing
from decimal import Decimal
from io import BytesIO
import unittest
from datetime import date, datetime, time
from pathlib import Path

import streamlit as st
from openpyxl import Workbook, load_workbook

from analysis import (
    all_days,
    busiest_day,
    compare,
    estimate_profit,
    expense_by_category,
    expense_rows,
    expenses_in_period,
    loss_days,
    month_bounds,
    month_label,
    narrative,
    percent,
    previous_window,
    quietest_day,
    revenue,
    select_days,
    spending,
    summarise,
    weekday_averages,
)
from auto_backup import (
    DEFAULT_FOLDER as BACKUP_FOLDER_DEFAULT,
    backup_now,
    folder_ready,
    load_settings as load_backup_settings,
    prune,
    run_auto_backup,
    save_settings as save_backup_settings,
)
from cash_match import (
    MATCH,
    SHORT,
    SURPLUS,
    compare as compare_cash,
    components as cash_components,
    expected_cash,
    history_rows,
    unbooked_transfer,
)
from database import (
    cash_counts,
    day_notes,
    delete_cash_count,
    delete_routine_cost,
    employees,
    initialize_database,
    load_day,
    save_cash_count,
    save_day,
    save_day_note,
    save_employee,
    save_routine_cost,
)
from database import PgCursor, PgRow, SCHEMA_VERSION, _translate, connect
from database import (
    POOL_TIMEOUT,
    PostgresUnreachable,
    _unreachable_message,
    close_pool,
    db_errors,
)
from day_reminder import closed_dates, missing_dates, reminder_text
from database import (
    delete_kasbon,
    delete_payslip,
    kasbons,
    payslips,
    save_kasbon,
    save_payslip,
)
from excel_import import DEFAULT_HOURLY_RATE, apply_import, build_preview, read_workbook
from expense_categories import join_category, split_category
from finance import (
    TRANSFER_UNBOOKED,
    build_report,
    human_date,
    rupiah,
    short_date,
    wage,
    wage_by_employee,
    wage_by_employees,
    wage_grand_total,
    week_label,
    week_start,
    week_summary,
    worked_minutes,
)
from payslip import (
    BELUM_DIBAYAR,
    SUDAH_DIBAYAR,
    advance_note,
    advance_summary,
    carry_at,
    carry_chain,
    kasbon_rows,
    kasbon_total,
    payslip_rows,
    slip_text,
    status_text as slip_status_text,
    totals as slip_totals,
    unpaid,
    week_bounds,
    week_dates,
)
from weekly_summary import daily_line, day_lines, week_summary_from_report, week_summary_text
from report_export import backup_database, build_workbook
from backup_download import build_backup, read_all, restore_instructions, write_sqlite
from migrasi_online import COLUMNS, TABLES, apply_import as import_local, preview, read_source
from migrasi_online import reconcile, totals as local_totals
from routine_cost import (
    already_recorded,
    covers,
    daily_rows as routine_daily_rows,
    daily_share,
    days_in_month,
    estimate as routine_estimate,
    load_costs as load_routine_costs,
    month_end,
    month_key,
    month_span,
    month_start,
    period_amount,
)


def _build_workbook(path: Path) -> None:
    """Tiru potongan kecil berkas Excel pemilik untuk pengujian impor."""
    book = Workbook()
    cash = book.active
    cash.title = "CASHatauTF"
    cash.append(["DAY", "TANGGAL", "CASH", "TF", "TOTAL"])
    cash.append([1, datetime(2026, 12, 6), 211500, 119000, 330500])
    cash.append([2, datetime(2026, 12, 7), 132500, 228000, 360500])
    cash.append([3, datetime(2026, 12, 23), None, None, None])

    wages = book.create_sheet("GAJI")
    wages.append(["DAY", "HARI", "TANGGAL", "NAMA", "DATANG", "PULANG", "JAM", "gaji", "TOTAL"])
    wages.append([1, "MINGGU", datetime(2026, 12, 6), "LULUK", time(7, 0), time(16, 30), None, 57000, 159000])
    wages.append([None, None, datetime(2026, 12, 6), "SOLEH", time(7, 0), time(16, 30), None, 57000, None])
    wages.append([None, None, datetime(2026, 12, 6), "DIAN", time(11, 0), time(18, 30), None, 45000, None])
    wages.append([None, None, datetime(2026, 12, 6), "LULUK", time(7, 0), time(16, 30), None, 57000, None])
    wages.append([2, "SENIN", datetime(2026, 12, 7), "LULUK", time(0, 0), time(0, 0), None, 0, 137100])
    wages.append([None, None, datetime(2026, 12, 7), "SOLEH", time(12, 36), time(20, 15), None, 45900, None])
    wages.append([None, None, datetime(2026, 12, 7), "DIAN", time(7, 42), time(15, 15), None, 45300, None])
    wages.append([None, None, None, "TOTAL", None, None, None, 694400, 879000])

    week = book.create_sheet("MINGGU SATU")
    week.append(["DAY", "NO", "HARI", "TANGGAL", "IN/OUT", "TRANSAKSI", "JENIS", "NOMINAL", "SALDO"])
    week.append([1, 1, "MINGGU", datetime(2026, 12, 6), "INCOME", "OMZET", "CASH", 211500, 211500])
    week.append([None, 2, "MINGGU", datetime(2026, 12, 6), "OUTCOME", "GAJI", "CASH", 159000, 52500])
    week.append([None, 3, "MINGGU", datetime(2026, 12, 6), "OUTCOME", "BELANJA", "CASH", 18000, 34500])
    week.append([2, 4, "SABTU", datetime(2026, 12, 12), "OUTCOME", "GAJI (ONGKOS)", "CASH", 200000, -165500])
    week.append([None, 5, "SABTU", datetime(2026, 12, 12), "INCOME", "OMZET", "TRANSFER", 970000, 804500])

    book.save(path)


class ExcelImportTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.folder = Path(self._directory.name)
        self.excel = self.folder / "WASHY-WASHY BALANCE.xlsx"
        _build_workbook(self.excel)
        self.database = self.folder / "laundry.sqlite3"
        initialize_database(self.database)

    def _preview(self):
        return build_preview(read_workbook(self.excel), self.database)

    def test_parses_only_the_owner_source_sheets(self):
        preview = self._preview()
        by_date = {row["date"]: row for row in preview["days"]}
        self.assertEqual(sorted(by_date), ["2026-12-06", "2026-12-07", "2026-12-12"])
        first = by_date["2026-12-06"]
        self.assertEqual((first["cash"], first["transfer"]), (211500, 119000))
        self.assertEqual(first["wage"], 159000)
        self.assertEqual([(item["description"], item["amount"]) for item in first["expenses"]], [("BELANJA", 18000)])
        saturday = by_date["2026-12-12"]
        self.assertEqual([(item["description"], item["amount"]) for item in saturday["expenses"]], [("GAJI (ONGKOS)", 200000)])
        self.assertEqual(saturday["cash"], 0)

    def test_ignores_libur_totals_and_duplicate_staff_rows(self):
        preview = self._preview()
        by_date = {row["date"]: row for row in preview["days"]}
        self.assertEqual(sorted(shift["name"] for shift in by_date["2026-12-06"]["shifts"]), ["DIAN", "LULUK", "SOLEH"])
        self.assertEqual(sorted(shift["name"] for shift in by_date["2026-12-07"]["shifts"]), ["DIAN", "SOLEH"])
        messages = " ".join(item["message"] for item in preview["problems"])
        self.assertIn("sudah tercatat", messages)
        self.assertIn("total", messages)

    def test_cash_sheet_wages_and_transfers_are_not_taken_from_the_cash_book(self):
        preview = self._preview()
        day = next(row for row in preview["days"] if row["date"] == "2026-12-06")
        self.assertEqual(day["wage"], 159000)
        self.assertEqual(day["shopping"], 18000)
        self.assertEqual(day["cash"], 211500)

    def test_blank_cash_dates_are_skipped_with_a_note(self):
        preview = self._preview()
        self.assertNotIn("2026-12-23", [row["date"] for row in preview["days"]])
        self.assertTrue(any("2026-12-23" in item["message"] for item in preview["problems"]))

    def test_apply_creates_employees_and_matches_the_owner_balance_example(self):
        parsed = read_workbook(self.excel)
        result = apply_import(parsed, path=self.database)
        self.assertEqual(sorted(result["imported"]), ["2026-12-06", "2026-12-07", "2026-12-12"])
        self.assertEqual(sorted(result["added_employees"]), ["DIAN", "LULUK", "SOLEH"])
        self.assertTrue(Path(result["backup"]).exists())
        self.assertEqual([row["hourly_rate"] for row in employees(self.database)], [DEFAULT_HOURLY_RATE] * 3)

        report = build_report(self.database)
        week = report["weeks"][0]
        first = next(day for day in week["days"] if day["date"] == "2026-12-06")
        self.assertEqual(first["wage"], 159000)
        self.assertEqual(first["shopping"], 18000)
        self.assertEqual(first["week_balance"], 34500)

    def test_reimport_skips_existing_dates_and_never_duplicates(self):
        parsed = read_workbook(self.excel)
        apply_import(parsed, path=self.database)
        again = apply_import(parsed, path=self.database)
        self.assertEqual(again["imported"], [])
        self.assertEqual(sorted(again["skipped"]), ["2026-12-06", "2026-12-07", "2026-12-12"])
        self.assertEqual(again["added_employees"], [])
        self.assertEqual(len(employees(self.database)), 3)

        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM daily_entries").fetchone()[0], 3)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM expenses").fetchone()[0], 2)

    def test_replace_option_overwrites_only_the_chosen_dates(self):
        parsed = read_workbook(self.excel)
        apply_import(parsed, path=self.database)
        save_day("2026-12-06", 1, 1, [("Manual", 5)], [], path=self.database)

        preview = build_preview(parsed, self.database)
        self.assertEqual(preview["existing_dates"], ["2026-12-06", "2026-12-07", "2026-12-12"])

        result = apply_import(parsed, replace_dates=["2026-12-06"], path=self.database)
        self.assertEqual(result["replaced"], ["2026-12-06"])
        self.assertEqual(sorted(result["skipped"]), ["2026-12-07", "2026-12-12"])
        entry, expenses, _ = load_day("2026-12-06", self.database)
        self.assertEqual(entry["cash"], 211500)
        self.assertEqual([(row["description"], row["amount"]) for row in expenses], [("BELANJA", 18000)])

    def test_excel_file_is_never_modified(self):
        before = self.excel.read_bytes()
        parsed = read_workbook(self.excel)
        build_preview(parsed, self.database)
        apply_import(parsed, path=self.database)
        self.assertEqual(self.excel.read_bytes(), before)


class FinanceTests(unittest.TestCase):
    def test_worked_minutes_handles_overnight_shift(self):
        self.assertEqual(worked_minutes("09:00", "17:00"), 480)
        self.assertEqual(worked_minutes("22:00", "06:00"), 480)
        self.assertEqual(worked_minutes(None, None), 0)

    def test_wage_rounds_to_nearest_rupiah(self):
        self.assertEqual(wage(480, 6000), 48000)
        self.assertEqual(wage(30, 6000), 3000)

    def test_week_start_is_sunday(self):
        self.assertEqual(week_start(date(2026, 12, 6)).isoformat(), "2026-12-06")
        self.assertEqual(week_start(date(2026, 12, 12)).isoformat(), "2026-12-06")

    def test_six_december_balance_matches_owner_example(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.sqlite3"
            initialize_database(path)
            save_employee("Ani", 19875, True, path=path)
            person = employees(path)[0]
            save_day("2026-12-06", 211500, 0, [], [(person['id'], "08:00", "16:00", 19875)], path)
            report = build_report(path)
            week = report["weeks"][0]
            day = week["days"][0]
            self.assertEqual(day["wage"], 159000)
            self.assertEqual(day["cash"], 211500)
            self.assertEqual(day["shopping"], 0)
            self.assertEqual(day["week_balance"], 52500)
            self.assertEqual(day["running"], 52500)
            self.assertEqual(report["running_balance"], 52500)


class DatabaseTests(unittest.TestCase):
    def test_initialization_is_repeatable_and_preserves_existing_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data" / "laundry.sqlite3"
            initialize_database(path)
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute(
                    "INSERT INTO app_metadata (key, value) VALUES (?, ?)",
                    ("test", "tersimpan"),
                )
            initialize_database(path)
            with closing(sqlite3.connect(path)) as connection:
                values = dict(connection.execute("SELECT key, value FROM app_metadata"))
            self.assertEqual(values, {"schema_version": "5", "test": "tersimpan"})

    def test_daily_entry_retains_rate_and_replaces_expenses(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.sqlite3"
            initialize_database(path)
            save_employee("Ani", 6000, True, path=path)
            person = employees(path)[0]
            save_day("2026-12-06", 10000, 2000, [("Sabun", 3000)], [(person['id'], "09:00", "17:00", person['hourly_rate'])], path)
            save_employee("Ani baru", 7000, False, person['id'], path)
            entry, expenses, shifts = load_day("2026-12-06", path)
            self.assertEqual((entry['cash'], entry['transfer']), (10000, 2000))
            self.assertEqual(shifts[person['id']]['hourly_rate'], 6000)
            save_day("2026-12-06", 11000, 2000, [("Pewangi", 4000)], [(person['id'], None, None, shifts[person['id']]['hourly_rate'])], path)
            entry, expenses, shifts = load_day("2026-12-06", path)
            self.assertEqual([(row['description'], row['amount']) for row in expenses], [("Pewangi", 4000)])
            self.assertEqual(shifts[person['id']]['hourly_rate'], 6000)
            self.assertIsNone(shifts[person['id']]['arrival'])
            self.assertEqual(employees(path)[0]['name'], "Ani baru")


class WeeklyViewTests(unittest.TestCase):
    """Tahap 5: ringkasan minggu, gaji per karyawan, dan format rupiah."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)
        save_employee("Ani", 6000, True, path=self.path)
        save_employee("Budi", 12000, True, path=self.path)
        people = {row["name"]: row["id"] for row in employees(self.path)}
        save_day("2026-12-06", 211500, 50000, [("Sabun", 20000)],
                 [(people["Ani"], "08:00", "16:00", 6000)], self.path)
        save_day("2026-12-07", 100000, 25000, [],
                 [(people["Ani"], "08:00", "12:00", 6000), (people["Budi"], "08:00", "16:00", 12000)], self.path)

    def test_week_summary_reports_totals_and_unbooked_transfer(self):
        week = build_report(self.path)["weeks"][0]
        summary = week_summary(week)
        self.assertEqual(summary["cash"], 311500)
        self.assertEqual(summary["transfer"], 75000)
        self.assertEqual(summary["wage"], 168000)
        self.assertEqual(summary["shopping"], 20000)
        self.assertEqual(summary["income"], 311500)
        self.assertEqual(summary["expense"], 188000)
        self.assertEqual(summary["unbooked_transfer"], 75000)
        self.assertEqual(summary["booked_transfer"], 0)
        self.assertEqual(summary["closing"], 123500)
        self.assertFalse(summary["booked"])

    def test_week_summary_books_transfer_once_saturday_exists(self):
        save_day("2026-12-12", 0, 0, [], [], self.path)
        week = build_report(self.path)["weeks"][0]
        summary = week_summary(week)
        self.assertTrue(summary["booked"])
        self.assertEqual(summary["unbooked_transfer"], 0)
        self.assertEqual(summary["booked_transfer"], 75000)
        self.assertEqual(summary["closing"], 198500)

    def test_wage_by_employee_totals_days_minutes_and_pay(self):
        week = build_report(self.path)["weeks"][0]
        rows = wage_by_employee(week)
        self.assertEqual([row["name"] for row in rows], ["Budi", "Ani"])
        self.assertEqual(rows[0], {"name": "Budi", "minutes": 480, "wage": 96000, "days": 1,
                                   "employee_id": rows[0]["employee_id"]})
        self.assertEqual(rows[1], {"name": "Ani", "minutes": 720, "wage": 72000, "days": 2,
                                   "employee_id": rows[1]["employee_id"]})

    def test_rupiah_and_date_helpers_use_indonesian_format(self):
        self.assertEqual(rupiah(1536100), "Rp1.536.100")
        self.assertEqual(rupiah(0), "Rp0")
        self.assertEqual(human_date("2026-12-06"), "Minggu, 6 Desember 2026")
        self.assertEqual(short_date("2026-12-06"), "6 Des")
        self.assertEqual(week_label({"start": "2026-12-06", "end": "2026-12-12"}),
                         "6 Desember 2026 – 12 Desember 2026")

    def test_rupiah_puts_minus_before_the_currency_symbol(self):
        self.assertEqual(rupiah(-146500), "-Rp146.500")
        self.assertEqual(rupiah(-1000), "-Rp1.000")
        self.assertEqual(rupiah(-1536100), "-Rp1.536.100")

    def test_wage_by_employees_merges_weeks_into_one_row_per_person(self):
        save_day("2026-12-13", 50000, 0, [], [(employees(self.path)[0]["id"], "08:00", "10:00", 6000)], self.path)
        weeks = build_report(self.path)["weeks"]
        self.assertEqual(len(weeks), 2)
        rows = wage_by_employees(weeks)
        self.assertEqual([row["name"] for row in rows], ["Budi", "Ani"])
        self.assertEqual(rows[0], {"name": "Budi", "minutes": 480, "wage": 96000, "days": 1})
        self.assertEqual(rows[1], {"name": "Ani", "minutes": 840, "wage": 84000, "days": 3})
        total = wage_grand_total(rows)
        self.assertEqual(total, {"name": "TOTAL", "minutes": 1320, "wage": 180000, "days": 4})

    def test_wage_grand_total_of_empty_period_is_zero(self):
        self.assertEqual(wage_grand_total([]), {"name": "TOTAL", "minutes": 0, "wage": 0, "days": 0})


class ExpenseCategoryTests(unittest.TestCase):
    """Permudah input belanja: pilihan keterangan tetap satu teks di database."""

    def test_known_and_imported_descriptions_map_to_a_choice(self):
        self.assertEqual(split_category("Belanja"), ("Belanja", ""))
        self.assertEqual(split_category("BELANJA (ROKOK)"), ("Rokok", ""))
        self.assertEqual(split_category("Gaji (Ongkos)"), ("Gaji (Ongkos)", ""))
        self.assertEqual(split_category("  listrik "), ("Listrik", ""))

    def test_unknown_description_stays_visible_through_lainnya(self):
        self.assertEqual(split_category("Sabun dan pewangi"), ("Lainnya", "Sabun dan pewangi"))
        self.assertEqual(split_category(""), ("Lainnya", ""))

    def test_join_keeps_fixed_choices_and_custom_text(self):
        self.assertEqual(join_category("Makan", "diabaikan"), "Makan")
        self.assertEqual(join_category("Lainnya", "  Sabun  "), "Sabun")
        self.assertEqual(join_category("Lainnya", ""), "")

    def test_custom_expense_survives_a_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.sqlite3"
            initialize_database(path)
            save_employee("Ani", 6000, True, path=path)
            description = join_category("Lainnya", "Sabun dan pewangi")
            save_day("2026-12-06", 211500, 0, [(description, 45000)], [], path)
            _, expenses, _ = load_day("2026-12-06", path)
            self.assertEqual(split_category(expenses[0]["description"]), ("Lainnya", "Sabun dan pewangi"))
            self.assertEqual(expenses[0]["amount"], 45000)


class ExportTests(unittest.TestCase):
    """Tahap 7: unduhan Excel dan backup manual."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.folder = Path(self._directory.name)
        self.path = self.folder / "data" / "laundry.sqlite3"
        initialize_database(self.path)
        save_employee("Ani", 6000, True, path=self.path)
        person = employees(self.path)[0]
        save_day("2026-12-06", 211500, 119000, [("Sabun", 20000)],
                 [(person["id"], "08:00", "16:00", 6000)], self.path)
        save_day("2026-12-12", 117500, 126000, [], [], self.path)

    def _load(self, weeks):
        return load_workbook(BytesIO(build_workbook(weeks)), data_only=True)

    def test_workbook_contains_the_three_data_sheets(self):
        weeks = build_report(self.path)["weeks"]
        book = self._load(weeks)
        self.assertEqual(book.sheetnames,
                         ["Ringkasan mingguan", "Rincian harian", "Gaji per karyawan", "Keterangan"])
        summary = book["Ringkasan mingguan"]
        self.assertEqual([cell.value for cell in summary[1]][:4],
                         ["Minggu", "Mulai", "Selesai", "Omzet cash"])
        self.assertEqual(summary["D2"].value, 329000)
        self.assertEqual(summary["H2"].value, 48000)
        self.assertEqual(summary["I2"].value, 20000)
        self.assertEqual(summary["J2"].value, 506000)
        self.assertEqual(summary["F2"].value, 245000)
        self.assertEqual(summary["G2"].value, 0)

    def test_daily_and_employee_sheets_match_the_report(self):
        weeks = build_report(self.path)["weeks"]
        book = self._load(weeks)
        daily = book["Rincian harian"]
        self.assertEqual(daily["A2"].value, "2026-12-06")
        self.assertEqual(daily["B2"].value, "Minggu")
        self.assertEqual(daily["C2"].value, 211500)
        self.assertEqual(daily["F2"].value, 48000)
        self.assertEqual(daily["E2"].value, 0)
        self.assertEqual(daily["L2"].value, "dibukukan pada Sabtu")
        self.assertEqual(daily["L3"].value, "transfer mingguan dibukukan")
        staff = book["Gaji per karyawan"]
        self.assertEqual([cell.value for cell in staff[2]][:3], ["6 Desember 2026 – 12 Desember 2026", "Ani", 1])

    def test_export_can_be_limited_to_one_week(self):
        weeks = build_report(self.path)["weeks"]
        book = self._load(weeks[:1])
        self.assertEqual(book["Ringkasan mingguan"].max_row, 2)
        self.assertEqual(book["Rincian harian"].max_row, 3)

    def test_manual_backup_copies_the_database_without_changing_it(self):
        before = self.path.read_bytes()
        target = backup_database(self.path)
        self.assertTrue(target.exists())
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(target.parent, self.path.parent / "backup")
        second = backup_database(self.path)
        self.assertNotEqual(second, target)

    def test_backup_creates_a_missing_database(self):
        missing = self.folder / "baru" / "laundry.sqlite3"
        target = backup_database(missing)
        self.assertTrue(missing.exists())
        self.assertTrue(target.exists())
        with closing(sqlite3.connect(target)) as connection:
            self.assertEqual(
                connection.execute("SELECT value FROM app_metadata WHERE key='schema_version'").fetchone()[0],
                "5",
            )


class AnalysisTests(unittest.TestCase):
    """Menu Analisis: hanya membaca data, tanpa mengubah aturan perhitungan."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)
        save_employee("Ani", 6000, True, path=self.path)
        self.ani = employees(self.path)[0]["id"]
        # Minggu pertama: 6-12 Desember 2026 (Minggu sampai Sabtu), sudah punya Sabtu.
        save_day("2026-12-06", 211500, 119000, [("Belanja", 18000)],
                 [(self.ani, "08:00", "16:00", 6000)], self.path)
        save_day("2026-12-07", 132500, 228000, [],
                 [(self.ani, "08:00", "12:00", 6000)], self.path)
        save_day("2026-12-12", 117500, 126000, [], [], self.path)
        # Minggu kedua: 13-19 Desember 2026.
        save_day("2026-12-13", 100000, 15000, [], [], self.path)
        save_day("2026-12-14", 10000, 0, [("Makan", 20000)],
                 [(self.ani, "08:00", "16:00", 6000)], self.path)
        save_day("2026-12-19", 50000, 10000, [("Rokok", 5000)],
                 [(self.ani, "08:00", "10:00", 6000)], self.path)

    def _days(self, start: str, end: str) -> list[dict]:
        return select_days(all_days(build_report(self.path)), date.fromisoformat(start), date.fromisoformat(end))

    def test_laba_uses_every_transfer_including_the_ones_the_cash_book_holds_back(self):
        summary = summarise(self._days("2026-12-06", "2026-12-12"))
        self.assertEqual(summary["days"], 3)
        self.assertEqual(summary["cash"], 461500)
        self.assertEqual(summary["transfer"], 473000)
        self.assertEqual(summary["omzet"], 934500)
        self.assertEqual(summary["wage"], 72000)
        self.assertEqual(summary["shopping"], 18000)
        self.assertEqual(summary["laba"], 844500)

        partial = summarise(self._days("2026-12-13", "2026-12-18"))
        self.assertEqual(partial["unbooked_transfer"], 15000)
        self.assertEqual(partial["booked_transfer"], 0)
        self.assertEqual(partial["omzet"], 125000)
        self.assertEqual(partial["laba"], 57000)
        week = next(week for week in build_report(self.path)["weeks"] if week["start"] == "2026-12-13")
        self.assertEqual(week_summary(week)["booked_transfer"], 25000)
        self.assertEqual(week_summary(week)["unbooked_transfer"], 0)

    def test_empty_period_has_no_percentages_and_no_invented_numbers(self):
        summary = summarise([])
        self.assertEqual(summary["days"], 0)
        self.assertEqual((summary["omzet"], summary["laba"]), (0, 0))
        self.assertIsNone(summary["laba_percent"])
        self.assertIsNone(summary["wage_percent"])
        self.assertIsNone(summary["revenue_per_hour"])
        self.assertEqual(percent(None), "—")

    def test_percent_uses_indonesian_decimal_comma(self):
        self.assertEqual(percent(12.4), "12,4%")
        self.assertEqual(percent(0), "0,0%")
        self.assertEqual(percent(-88.158), "-88,2%")

    def test_previous_window_has_exactly_the_same_number_of_days(self):
        self.assertEqual(
            previous_window(date(2026, 12, 13), date(2026, 12, 19)),
            (date(2026, 12, 6), date(2026, 12, 12)),
        )
        self.assertEqual(
            previous_window(date(2026, 12, 6), date(2026, 12, 12)),
            (date(2026, 11, 29), date(2026, 12, 5)),
        )

    def test_comparison_reports_rupiah_and_percent_change(self):
        current = summarise(self._days("2026-12-13", "2026-12-19"))
        previous = summarise(self._days("2026-12-06", "2026-12-12"))
        comparison = compare(current, previous)
        self.assertEqual(comparison["days"], 3)
        self.assertEqual(comparison["laba"]["now"], 100000)
        self.assertEqual(comparison["laba"]["before"], 844500)
        self.assertEqual(comparison["laba"]["difference"], -744500)
        self.assertEqual(comparison["laba"]["direction"], "turun")
        self.assertEqual(percent(comparison["laba"]["percent"]), "-88,2%")
        self.assertEqual(comparison["omzet"]["direction"], "turun")
        self.assertEqual(comparison["wage"]["direction"], "turun")

    def test_comparison_is_none_when_the_previous_period_has_no_data(self):
        current = summarise(self._days("2026-12-06", "2026-12-12"))
        previous = summarise(self._days("2026-11-29", "2026-12-05"))
        self.assertEqual(previous["days"], 0)
        self.assertIsNone(compare(current, previous))
        self.assertIsNone(compare(summarise([]), previous))

    def test_comparison_percent_is_none_when_the_previous_value_is_zero(self):
        current = {"days": 1, "laba": 5000, "omzet": 5000, "wage": 0, "shopping": 0}
        previous = {"days": 1, "laba": 0, "omzet": 0, "wage": 0, "shopping": 0}
        comparison = compare(current, previous)
        self.assertEqual(comparison["laba"]["difference"], 5000)
        self.assertEqual(comparison["laba"]["direction"], "naik")
        self.assertIsNone(comparison["laba"]["percent"])
        self.assertEqual(percent(comparison["laba"]["percent"]), "—")

    def test_weekday_average_covers_sunday_to_saturday_and_finds_busiest_and_quietest(self):
        days = self._days("2026-12-13", "2026-12-19")
        rows = weekday_averages(days)
        self.assertEqual([row["name"] for row in rows],
                         ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"])
        by_name = {row["name"]: row for row in rows}
        self.assertEqual((by_name["Minggu"]["days"], by_name["Minggu"]["average"]), (1, 115000))
        self.assertEqual((by_name["Senin"]["days"], by_name["Senin"]["average"]), (1, 10000))
        self.assertEqual((by_name["Rabu"]["days"], by_name["Rabu"]["average"]), (0, None))
        self.assertEqual((by_name["Sabtu"]["days"], by_name["Sabtu"]["average"]), (1, 60000))
        self.assertEqual(busiest_day(days)["date"], "2026-12-13")
        self.assertEqual(quietest_day(days)["date"], "2026-12-14")
        self.assertEqual(summarise(days)["days"], 3)

    def test_busiest_and_quietest_are_none_for_an_empty_period(self):
        self.assertIsNone(busiest_day([]))
        self.assertIsNone(quietest_day([]))

    def test_loss_days_list_days_whose_spending_beats_revenue(self):
        days = self._days("2026-12-13", "2026-12-19")
        losses = loss_days(days)
        self.assertEqual([day["date"] for day in losses], ["2026-12-14"])
        self.assertEqual(revenue(losses[0]), 10000)
        self.assertEqual(spending(losses[0]), 68000)
        self.assertEqual(spending(losses[0]) - revenue(losses[0]), 58000)
        self.assertEqual(loss_days(self._days("2026-12-06", "2026-12-12")), [])

    def test_cash_and_transfer_share_add_up_to_one_hundred_percent(self):
        summary = summarise(self._days("2026-12-13", "2026-12-19"))
        self.assertAlmostEqual(summary["cash_percent"] + summary["transfer_percent"], 100.0)
        self.assertEqual(percent(summary["cash_percent"]), "86,5%")
        self.assertEqual(percent(summary["transfer_percent"]), "13,5%")

    def test_wage_share_and_revenue_per_worked_hour(self):
        summary = summarise(self._days("2026-12-13", "2026-12-19"))
        self.assertEqual(summary["wage_percent"], 60000 / 185000 * 100)
        self.assertEqual(summary["minutes"], 600)
        self.assertEqual(summary["revenue_per_hour"], 18500)

    def test_revenue_per_hour_is_none_without_recorded_hours(self):
        summary = summarise(self._days("2026-12-13", "2026-12-13"))
        self.assertEqual(summary["omzet"], 115000)
        self.assertEqual(summary["minutes"], 0)
        self.assertIsNone(summary["revenue_per_hour"])

    def test_expenses_are_grouped_per_category(self):
        rows = expense_rows(self.path)
        self.assertEqual(len(rows), 3)
        categories = expense_by_category(rows)
        self.assertEqual([row["name"] for row in categories], ["Makan", "Belanja", "Rokok"])
        self.assertEqual([row["amount"] for row in categories], [20000, 18000, 5000])
        self.assertEqual(sum(row["count"] for row in categories), 3)

    def test_imported_expense_labels_map_to_their_category(self):
        save_day("2026-12-15", 5000, 0, [("BELANJA (LISTRIK)", 100000)], [], self.path)
        categories = expense_by_category(expense_rows(self.path))
        self.assertEqual([row["name"] for row in categories], ["Listrik", "Makan", "Belanja", "Rokok"])
        self.assertEqual(categories[0]["amount"], 100000)

    def test_period_expense_filter_and_month_bounds(self):
        rows = expense_rows(self.path)
        chosen = expenses_in_period(rows, date(2026, 12, 13), date(2026, 12, 19))
        self.assertEqual([row["description"] for row in chosen], ["Makan", "Rokok"])
        self.assertEqual(month_bounds(date(2026, 12, 15)), (date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(month_label(date(2026, 12, 1)), "Desember 2026")

    def test_analysis_only_reads_the_database(self):
        before = self.path.read_bytes()
        days = self._days("2026-12-06", "2026-12-19")
        summarise(days)
        loss_days(days)
        weekday_averages(days)
        expense_by_category(expense_rows(self.path))
        self.assertEqual(self.path.read_bytes(), before)

    def test_narrative_explains_when_the_comparison_is_not_possible(self):
        days = self._days("2026-12-06", "2026-12-12")
        summary = summarise(days)
        lines = narrative(summary, None, days, busiest_day(days), quietest_day(days), loss_days(days))
        self.assertTrue(any("belum punya data" in line for line in lines))
        self.assertTrue(any("Laba usaha" in line for line in lines))
        self.assertTrue(any("hari data" in line for line in lines))
        self.assertTrue(any("pengeluarannya melebihi omzet" in line for line in lines))

    def test_narrative_says_so_when_there_is_no_data_at_all(self):
        lines = narrative(summarise([]), None, [], None, None, [])
        self.assertEqual(len(lines), 1)
        self.assertIn("Belum ada data", lines[0])


class StageACashMatchTests(unittest.TestCase):
    """Tahap A fitur 1: pencocokan kas dengan uang fisik."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)
        save_employee("Ani", 6000, True, path=self.path)
        people = {row["name"]: row["id"] for row in employees(self.path)}
        # Sabtu sudah ada, jadi transfer minggu ini sudah dibukukan.
        save_day("2026-12-06", 211500, 119000, [("Belanja", 18000)],
                 [(people["Ani"], "07:00", "16:30", 6000)], self.path)
        save_day("2026-12-12", 100000, 970000, [], [], self.path)

    def test_expected_cash_adds_the_unbooked_transfer(self):
        report = build_report(self.path)
        self.assertEqual(unbooked_transfer(report), 0)
        self.assertEqual(expected_cash(report), report["running_balance"])
        # Tanpa hari Sabtu, transfer minggu berjalan belum masuk saldo kas.
        save_day("2026-12-13", 50000, 300000, [], [], self.path)
        report = build_report(self.path)
        self.assertEqual(unbooked_transfer(report), 300000)
        self.assertEqual(expected_cash(report), report["running_balance"] + 300000)

    def test_expected_cash_can_be_limited_to_an_earlier_date(self):
        report = build_report(self.path)
        self.assertEqual(expected_cash(report, "2026-12-06"), report["weeks"][0]["days"][0]["running"])

    def test_earlier_date_only_counts_transfer_received_by_then(self):
        save_day("2026-12-13", 50000, 300000, [], [], self.path)
        save_day("2026-12-14", 20000, 200000, [], [], self.path)
        report = build_report(self.path)
        day_13 = report["weeks"][-1]["days"][0]["running"]
        self.assertEqual(expected_cash(report, "2026-12-13"), day_13 + 300000)
        self.assertEqual(expected_cash(report), report["running_balance"] + 500000)

    def test_compare_reports_match_surplus_and_shortage(self):
        self.assertEqual(compare_cash(100000, 50000, 150000)["status"], MATCH)
        self.assertEqual(compare_cash(100000, 60000, 150000)["status"], SURPLUS)
        self.assertEqual(compare_cash(100000, 40000, 150000)["status"], SHORT)
        self.assertEqual(compare_cash(100000, 40000, 150000)["difference"], -10000)

    def test_saved_history_keeps_its_own_comparison_figure(self):
        report = build_report(self.path)
        expected = expected_cash(report)
        save_cash_count("2026-12-12", 100000, 50000, expected, "cek pertama", self.path)
        save_cash_count("2026-12-12", 90000, 50000, expected, "cek kedua", self.path)
        rows = cash_counts(self.path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["note"], "cek kedua")
        shown = history_rows(rows)
        self.assertEqual(shown[0]["Selisih"], rupiah(140000 - expected))
        self.assertEqual(shown[0]["Keadaan"], "Kurang")
        self.assertEqual(shown[0]["Uang di laci"], "Rp90.000")

    def test_history_is_not_rewritten_when_new_data_arrives(self):
        report = build_report(self.path)
        expected = expected_cash(report)
        save_cash_count("2026-12-12", 100000, 50000, expected, "", self.path)
        save_day("2026-12-13", 50000, 0, [], [], self.path)
        rows = cash_counts(self.path)
        self.assertEqual(history_rows(rows)[0]["Menurut aplikasi"], rupiah(expected))

    def test_negative_amounts_are_rejected(self):
        with self.assertRaises(ValueError):
            save_cash_count("2026-12-12", -1, 0, 0, "", self.path)

    def test_deleting_a_history_row_removes_only_that_row(self):
        save_cash_count("2026-12-12", 100000, 50000, 150000, "salah isi", self.path)
        save_cash_count("2026-12-12", 90000, 50000, 140000, "benar", self.path)
        rows = cash_counts(self.path)
        delete_cash_count(rows[0]["id"], self.path)
        left = cash_counts(self.path)
        self.assertEqual([row["note"] for row in left], ["salah isi"])
        with self.assertRaises(ValueError):
            delete_cash_count(9999, self.path)


class StageAAutoBackupTests(unittest.TestCase):
    """Tahap A fitur 2: backup otomatis tanpa membatalkan penyimpanan."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.folder = Path(self._directory.name)
        self.path = self.folder / "laundry.sqlite3"
        self.drive = self.folder / "Washy Washy Backup"
        initialize_database(self.path)

    def test_default_settings_point_to_the_chosen_google_drive_folder(self):
        settings = load_backup_settings(self.path)
        self.assertTrue(settings["enabled"])
        self.assertEqual(settings["folder"], BACKUP_FOLDER_DEFAULT)
        self.assertEqual(settings["keep"], 30)

    def test_settings_round_trip(self):
        save_backup_settings(False, self.drive, 5, self.path)
        settings = load_backup_settings(self.path)
        self.assertFalse(settings["enabled"])
        self.assertEqual(settings["folder"], self.drive)
        self.assertEqual(settings["keep"], 5)
        with self.assertRaises(ValueError):
            save_backup_settings(True, self.drive, 0, self.path)

    def test_backup_copies_the_database_and_creates_the_folder(self):
        target = backup_now(self.path, self.drive)
        self.assertTrue(target.exists())
        self.assertEqual(target.parent, self.drive)
        with closing(sqlite3.connect(target)) as connection:
            self.assertEqual(dict(connection.execute("SELECT key, value FROM app_metadata"))["schema_version"], "5")

    def test_backup_keeps_only_the_newest_files(self):
        self.drive.mkdir(parents=True, exist_ok=True)
        for index in range(5):
            (self.drive / f"laundry-2026120{index}-000000.sqlite3").write_bytes(b"x")
        removed = prune(self.drive, 3)
        self.assertEqual(len(removed), 2)
        self.assertEqual(len(list(self.drive.glob("laundry-*.sqlite3"))), 3)

    def test_missing_folder_is_reported_without_raising(self):
        missing = self.folder / "belum-ada" / "backup"
        save_backup_settings(True, missing, 30, self.path)
        ok, message = run_auto_backup(self.path)
        self.assertFalse(ok)
        self.assertIn("Data tetap tersimpan", message)
        self.assertFalse(missing.exists())

    def test_disabled_backup_does_nothing(self):
        save_backup_settings(False, self.drive, 30, self.path)
        ok, message = run_auto_backup(self.path)
        self.assertFalse(ok)
        self.assertIn("dimatikan", message)
        self.assertFalse(self.drive.exists())

    def test_successful_backup_lands_in_the_chosen_folder(self):
        save_backup_settings(True, self.drive, 30, self.path)
        ok, message = run_auto_backup(self.path)
        self.assertTrue(ok)
        self.assertIn("laundry-", message)
        self.assertEqual(len(list(self.drive.glob("laundry-*.sqlite3"))), 1)

    def test_folder_ready_creates_the_folder_and_detects_a_broken_path(self):
        ready, _ = folder_ready(self.folder / "belum-ada" / "backup")
        self.assertFalse(ready)
        ready, reason = folder_ready(self.drive)
        self.assertTrue(ready, reason)
        self.assertTrue(self.drive.is_dir())


class StageAReminderTests(unittest.TestCase):
    """Tahap A fitur 3: pengingat tanggal dan penanda toko libur."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)
        save_day("2026-12-06", 10000, 0, [], [], self.path)

    def test_only_unfilled_dates_are_remembered(self):
        rows = missing_dates(date(2026, 12, 9), self.path)
        self.assertEqual([row["date"] for row in rows], ["2026-12-07", "2026-12-08", "2026-12-09"])
        self.assertEqual(rows[0]["day"], "Senin")
        self.assertIn("7 Desember 2026", rows[0]["label"])

    def test_a_closed_day_is_no_longer_a_reminder(self):
        save_day_note("2026-12-07", True, "toko tutup", self.path)
        rows = missing_dates(date(2026, 12, 9), self.path)
        self.assertEqual([row["date"] for row in rows], ["2026-12-08", "2026-12-09"])
        self.assertEqual(closed_dates(self.path)[0]["date"], "2026-12-07")
        self.assertEqual(closed_dates(self.path)[0]["note"], "toko tutup")

    def test_reopening_a_day_brings_the_reminder_back(self):
        save_day_note("2026-12-07", True, "", self.path)
        save_day_note("2026-12-07", False, "", self.path)
        self.assertEqual([row["date"] for row in missing_dates(date(2026, 12, 7), self.path)], ["2026-12-07"])
        self.assertEqual(closed_dates(self.path), [])

    def test_dates_before_the_first_day_are_ignored(self):
        self.assertEqual(missing_dates(date(2026, 12, 5), self.path), [])

    def test_reminder_text_summarises_the_count(self):
        self.assertEqual(reminder_text([]), "Semua tanggal sudah terisi.")
        rows = missing_dates(date(2026, 12, 9), self.path)
        self.assertIn("3 tanggal", reminder_text(rows))
        self.assertIn("1 tanggal", reminder_text(rows[:1]))


class StageASchemaTests(unittest.TestCase):
    """Tahap A: tabel baru tidak mengubah tabel lama."""

    def test_new_tables_are_added_without_touching_old_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.sqlite3"
            initialize_database(path)
            save_employee("Ani", 6000, True, path=path)
            save_day("2026-12-06", 10000, 0, [("Sabun", 3000)], [], path)
            initialize_database(path)
            with closing(sqlite3.connect(path)) as connection:
                tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                version = dict(connection.execute("SELECT key, value FROM app_metadata"))["schema_version"]
                entries = connection.execute("SELECT COUNT(*) FROM daily_entries").fetchone()[0]
                expenses = connection.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
            self.assertTrue({"cash_counts", "day_notes", "routine_costs", "payslips", "kasbon"} <= tables)
            self.assertEqual(version, "5")
            self.assertEqual((entries, expenses), (1, 1))

    def test_old_database_without_the_new_tables_still_upgrades(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.sqlite3"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.executescript(
                    "CREATE TABLE app_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);"
                    "CREATE TABLE daily_entries (date TEXT PRIMARY KEY, cash INTEGER NOT NULL, transfer INTEGER NOT NULL);"
                    "INSERT INTO app_metadata VALUES ('schema_version', '2');"
                    "INSERT INTO daily_entries VALUES ('2026-12-06', 1000, 0);"
                )
            initialize_database(path)
            with closing(sqlite3.connect(path)) as connection:
                tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                version = dict(connection.execute("SELECT key, value FROM app_metadata"))["schema_version"]
                cash = connection.execute("SELECT cash FROM daily_entries").fetchone()[0]
            self.assertTrue({"cash_counts", "day_notes", "routine_costs", "payslips", "kasbon"} <= tables)
            self.assertEqual(version, "5")
            self.assertEqual(cash, 1000)


class StageBRoutineCostTests(unittest.TestCase):
    """Tahap B fitur 4: biaya rutin bulanan dibagi per hari untuk perkiraan laba."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)

    def test_month_helpers(self):
        self.assertEqual(month_key(date(2026, 12, 22)), "2026-12")
        self.assertEqual(month_start("2026-12"), date(2026, 12, 1))
        self.assertEqual(month_end("2026-12"), date(2026, 12, 31))
        self.assertEqual(month_end("2026-02"), date(2026, 2, 28))
        self.assertEqual(days_in_month("2026-12"), 31)
        self.assertEqual(days_in_month("2028-02"), 29)
        self.assertEqual(month_span("2026-11", "2027-02"), ["2026-11", "2026-12", "2027-01", "2027-02"])
        self.assertEqual(month_span("2026-12", ""), [])

    def test_daily_share_uses_the_days_of_that_month(self):
        self.assertEqual(daily_share(310000, "2026-12"), Decimal(10000))
        self.assertEqual(daily_share(310000, "2026-11"), Decimal(310000) / Decimal(30))

    def test_active_window_is_respected(self):
        cost = {"name": "Sewa", "amount": 310000, "start_month": "2026-12", "end_month": "", "active": True}
        self.assertTrue(covers(cost, "2026-12"))
        self.assertTrue(covers(cost, "2027-05"))
        self.assertFalse(covers(cost, "2026-11"))
        ended = dict(cost, end_month="2027-01")
        self.assertTrue(covers(ended, "2027-01"))
        self.assertFalse(covers(ended, "2027-02"))
        self.assertFalse(covers(dict(cost, active=False), "2026-12"))

    def test_period_amount_is_clipped_to_the_period_and_the_month(self):
        cost = {"name": "Sewa", "amount": 310000, "start_month": "2026-12", "end_month": "", "active": True}
        self.assertEqual(period_amount(cost, date(2026, 12, 1), date(2026, 12, 31)), Decimal(310000))
        self.assertEqual(period_amount(cost, date(2026, 12, 1), date(2026, 12, 10)), Decimal(100000))
        self.assertEqual(period_amount(cost, date(2026, 12, 25), date(2026, 12, 31)), Decimal(70000))
        self.assertEqual(period_amount(cost, date(2026, 11, 1), date(2026, 11, 30)), Decimal(0))

    def test_period_amount_spans_two_months(self):
        cost = {"name": "Sewa", "amount": 310000, "start_month": "2026-12", "end_month": "", "active": True}
        total = period_amount(cost, date(2026, 12, 29), date(2027, 1, 3))
        self.assertEqual(total, Decimal(30000) + Decimal(310000) / Decimal(31) * 3)

    def test_estimate_separates_counted_and_skipped(self):
        save_routine_cost("Sewa", 310000, "2026-12", path=self.path)
        save_routine_cost("Detergen", 62000, "2026-12", path=self.path)
        costs = load_routine_costs(self.path)
        result = routine_estimate(costs, [], date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(result["total"], 372000)
        self.assertEqual(result["skipped"], 0)
        self.assertEqual(result["days"], 31)
        self.assertEqual([item["name"] for item in result["details"]], ["Detergen", "Sewa"])
        self.assertTrue(all(item["counted"] for item in result["details"]))

    def test_estimate_reports_a_daily_share(self):
        save_routine_cost("Sewa", 310000, "2026-12", path=self.path)
        result = routine_estimate(load_routine_costs(self.path), [], date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(result["details"][0]["per_day"], 10000)

    def test_cost_already_recorded_in_belanja_is_skipped(self):
        save_routine_cost("Sewa", 310000, "2026-12", path=self.path)
        rows = [{"date": "2026-12-05", "description": "Sewa tempat", "amount": 310000}]
        costs = load_routine_costs(self.path)
        self.assertTrue(already_recorded(costs[0], rows))
        result = routine_estimate(costs, rows, date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["skipped"], 310000)
        self.assertEqual(result["details"][0]["status"], "sudah ada di Belanja")
        self.assertFalse(result["details"][0]["counted"])

    def test_listrik_alias_in_belanja_prevents_double_counting(self):
        save_routine_cost("Listrik", 155000, "2026-12", path=self.path)
        rows = [{"date": "2026-12-03", "description": "Belanja (listrik)", "amount": 155000}]
        result = routine_estimate(load_routine_costs(self.path), rows, date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["skipped"], 155000)

    def test_unrelated_belanja_does_not_skip_a_cost(self):
        save_routine_cost("Sewa", 310000, "2026-12", path=self.path)
        rows = [{"date": "2026-12-03", "description": "Belanja (makan)", "amount": 50000}]
        result = routine_estimate(load_routine_costs(self.path), rows, date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(result["total"], 310000)
        self.assertEqual(result["skipped"], 0)

    def test_inactive_cost_is_listed_but_not_counted(self):
        save_routine_cost("Cicilan", 300000, "2026-12", active=False, path=self.path)
        result = routine_estimate(load_routine_costs(self.path), [], date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["skipped"], 300000)
        self.assertEqual(result["details"][0]["status"], "tidak aktif")

    def test_cost_outside_the_period_is_not_listed(self):
        save_routine_cost("Sewa", 310000, "2026-11", end_month="2026-11", path=self.path)
        result = routine_estimate(load_routine_costs(self.path), [], date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(result["details"], [])
        self.assertEqual(result["total"], 0)

    def test_daily_rows_divide_each_day(self):
        save_routine_cost("Sewa", 310000, "2026-12", path=self.path)
        rows = routine_daily_rows(load_routine_costs(self.path), [], date(2026, 12, 1), date(2026, 12, 3))
        self.assertEqual(rows, [
            {"date": "2026-12-01", "amount": 10000},
            {"date": "2026-12-02", "amount": 10000},
            {"date": "2026-12-03", "amount": 10000},
        ])

    def test_estimate_profit_subtracts_the_routine_costs(self):
        summary = {"laba": 2207100, "omzet": 5994000}
        routine = {"total": 372000}
        profit = estimate_profit(summary, routine)
        self.assertEqual(profit["laba"], 2207100)
        self.assertEqual(profit["routine"], 372000)
        self.assertEqual(profit["after"], 1835100)
        self.assertEqual(profit["after_percent"], 1835100 / 5994000 * 100)
        self.assertEqual(estimate_profit(summary, None)["after"], 2207100)

    def test_narrative_mentions_the_routine_estimate(self):
        summary = {"days": 1, "omzet": 100000, "wage": 0, "shopping": 0, "laba": 100000,
                   "laba_percent": 100.0}
        plain = narrative(summary, None, [], None, None, [])
        self.assertFalse(any("biaya rutin" in line for line in plain))
        lines = narrative(summary, None, [], None, None, [], {"total": 40000})
        self.assertTrue(any("biaya rutin" in line and "Rp60.000" in line for line in lines))

    def test_saving_and_deleting_a_cost(self):
        cost_id = save_routine_cost("Sewa", 310000, "2026-12", "2027-01", True, "dibayar tiap tanggal 5",
                                    path=self.path)
        costs = load_routine_costs(self.path)
        self.assertEqual(len(costs), 1)
        self.assertEqual((costs[0]["name"], costs[0]["amount"]), ("Sewa", 310000))
        self.assertEqual((costs[0]["start_month"], costs[0]["end_month"]), ("2026-12", "2027-01"))
        self.assertEqual(costs[0]["note"], "dibayar tiap tanggal 5")
        self.assertTrue(costs[0]["active"])
        save_routine_cost("Sewa tempat", 400000, "2026-12", "", False, "", cost_id, path=self.path)
        costs = load_routine_costs(self.path)
        self.assertEqual(len(costs), 1)
        self.assertEqual((costs[0]["name"], costs[0]["amount"]), ("Sewa tempat", 400000))
        self.assertFalse(costs[0]["active"])
        delete_routine_cost(cost_id, self.path)
        self.assertEqual(load_routine_costs(self.path), [])

    def test_invalid_costs_are_rejected(self):
        with self.assertRaises(ValueError):
            save_routine_cost("  ", 1000, "2026-12", path=self.path)
        with self.assertRaises(ValueError):
            save_routine_cost("Sewa", 0, "2026-12", path=self.path)
        with self.assertRaises(ValueError):
            save_routine_cost("Sewa", 1000, "12-2026", path=self.path)
        with self.assertRaises(ValueError):
            save_routine_cost("Sewa", 1000, "2026-12", "2026-11", path=self.path)
        with self.assertRaises(ValueError):
            delete_routine_cost(999, self.path)
        with self.assertRaises(ValueError):
            save_routine_cost("Sewa", 1000, "2026-12", cost_id=999, path=self.path)

    def test_routine_costs_do_not_change_the_running_balance(self):
        person = save_employee("Ani", 6000, True, path=self.path)
        person = employees(self.path)[0]["id"]
        save_day("2026-12-06", 100000, 50000, [("Sabun", 3000)],
                 [(person, "08:00", "16:00", 6000)], self.path)
        before = build_report(self.path)["running_balance"]
        save_routine_cost("Sewa", 3100000, "2026-12", path=self.path)
        routine_estimate(load_routine_costs(self.path), expense_rows(self.path),
                         date(2026, 12, 1), date(2026, 12, 31))
        after = build_report(self.path)["running_balance"]
        self.assertEqual(before, after)
        self.assertEqual(before, 100000 + 0 - 3000 - 48000)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM expenses").fetchone()[0], 1)


class StageCPayslipTests(unittest.TestCase):
    """Tahap C fitur 5: slip gaji mingguan, tanda sudah dibayar, dan kasbon."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)
        save_employee("LULUK", 6000, True, path=self.path)
        save_employee("SOLEH", 6000, True, path=self.path)
        self.luluk = employees(self.path)[0]["id"]
        self.soleh = employees(self.path)[1]["id"]
        self.people = employees(self.path)

    def _week(self):
        """Minggu 6–12 Desember dengan dua karyawan bekerja."""
        save_day("2026-12-06", 200000, 0, [], [(self.luluk, "08:00", "16:00", 6000)], self.path)
        save_day("2026-12-07", 150000, 0, [], [(self.soleh, "08:00", "16:00", 6000)], self.path)
        return build_report(self.path)["weeks"][0]

    def test_week_helpers(self):
        week = self._week()
        self.assertEqual(week_bounds(week), ("2026-12-06", "2026-12-12"))
        dates = week_dates(week)
        self.assertEqual(len(dates), 7)
        self.assertEqual(dates[0], "2026-12-06")
        self.assertEqual(dates[-1], "2026-12-12")

    def test_a_payslip_is_made_for_each_employee_with_hours(self):
        week = self._week()
        rows = payslip_rows(week, self.people, [], [])
        self.assertEqual([row["name"] for row in rows], ["LULUK", "SOLEH"])
        self.assertEqual(rows[0]["wage"], 48000)
        self.assertEqual(rows[0]["net"], 48000)
        self.assertEqual(rows[0]["kasbon"], 0)
        self.assertEqual(rows[0]["status"], BELUM_DIBAYAR)
        self.assertFalse(rows[0]["paid"])

    def test_marking_as_paid_keeps_the_wage_the_same(self):
        week = self._week()
        before = build_report(self.path)["running_balance"]
        save_payslip("2026-12-06", self.luluk, 48000, "dibayar tunai", path=self.path,
                     paid_at="2026-12-06 20:00:00")
        after = build_report(self.path)["running_balance"]
        self.assertEqual(before, after)
        rows = payslip_rows(week, self.people, [], payslips(self.path))
        luluk = next(row for row in rows if row["name"] == "LULUK")
        self.assertTrue(luluk["paid"])
        self.assertEqual(luluk["status"], SUDAH_DIBAYAR)
        self.assertEqual(luluk["paid_at"], "2026-12-06 20:00:00")
        self.assertEqual(luluk["note"], "dibayar tunai")
        self.assertEqual(luluk["wage"], 48000)

    def test_one_slip_per_employee_per_week(self):
        save_payslip("2026-12-06", self.luluk, 48000, path=self.path)
        save_payslip("2026-12-06", self.luluk, 50000, "diperbaiki", path=self.path)
        rows = payslips(self.path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 50000)
        self.assertEqual(rows[0]["note"], "diperbaiki")

    def test_deleting_a_slip_returns_the_row_to_unpaid(self):
        save_payslip("2026-12-06", self.luluk, 48000, path=self.path)
        delete_payslip("2026-12-06", self.luluk, self.path)
        self.assertEqual(payslips(self.path), [])
        with self.assertRaises(ValueError):
            delete_payslip("2026-12-06", self.luluk, self.path)

    def test_kasbon_is_deducted_once_from_the_payment_only(self):
        week = self._week()
        save_kasbon("2026-12-07", self.luluk, 20000, "buat sekolah", path=self.path)
        rows = payslip_rows(week, self.people, kasbons(self.path), [])
        luluk = next(row for row in rows if row["name"] == "LULUK")
        self.assertEqual(luluk["wage"], 48000)
        self.assertEqual(luluk["kasbon"], 20000)
        self.assertEqual(luluk["net"], 28000)
        total = slip_totals(rows)
        self.assertEqual(total["wage"], 96000)
        self.assertEqual(total["kasbon"], 20000)
        self.assertEqual(total["net"], 76000)
        self.assertEqual(total["remaining_advance"], 0)

    def test_kasbon_does_not_change_the_running_balance(self):
        self._week()
        before = build_report(self.path)["running_balance"]
        save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        save_payslip("2026-12-06", self.luluk, 48000, path=self.path)
        after = build_report(self.path)["running_balance"]
        self.assertEqual(before, after)

    def test_kasbon_bigger_than_the_wage_never_makes_a_negative_payment(self):
        week = self._week()
        save_kasbon("2026-12-07", self.luluk, 100000, path=self.path)
        rows = payslip_rows(week, self.people, kasbons(self.path), [])
        luluk = next(row for row in rows if row["name"] == "LULUK")
        self.assertEqual(luluk["net"], 0)
        total = slip_totals(rows)
        self.assertEqual(total["remaining_advance"], 52000)

    def test_only_kasbon_inside_the_week_are_used(self):
        week = self._week()
        save_kasbon("2026-12-05", self.luluk, 10000, path=self.path)
        save_kasbon("2026-12-13", self.luluk, 30000, path=self.path)
        inside = kasbon_rows(week, kasbons(self.path))
        self.assertEqual(inside, [])
        self.assertEqual(kasbon_total(self.luluk, inside), 0)
        save_kasbon("2026-12-09", self.luluk, 15000, path=self.path)
        inside = kasbon_rows(week, kasbons(self.path))
        self.assertEqual([item["amount"] for item in inside], [15000])
        self.assertEqual(kasbon_total(self.luluk, inside), 15000)

    def test_kasbon_of_another_employee_is_not_deducted(self):
        week = self._week()
        save_kasbon("2026-12-07", self.soleh, 20000, path=self.path)
        rows = payslip_rows(week, self.people, kasbons(self.path), [])
        luluk = next(row for row in rows if row["name"] == "LULUK")
        self.assertEqual(luluk["kasbon"], 0)
        self.assertEqual(luluk["net"], 48000)

    def test_unpaid_lists_only_the_rows_left(self):
        week = self._week()
        rows = payslip_rows(week, self.people, [], [])
        self.assertEqual(len(unpaid(rows)), 2)
        save_payslip("2026-12-06", self.luluk, 48000, path=self.path)
        rows = payslip_rows(week, self.people, [], payslips(self.path))
        self.assertEqual([row["name"] for row in unpaid(rows)], ["SOLEH"])
        self.assertIn("1 dari 2", slip_status_text(rows))
        save_payslip("2026-12-06", self.soleh, 48000, path=self.path)
        rows = payslip_rows(week, self.people, [], payslips(self.path))
        self.assertTrue(slip_status_text(rows).startswith("Semua gaji"))

    def test_status_text_for_an_empty_week(self):
        week = build_report(self.path)["weeks"] if build_report(self.path)["weeks"] else None
        self.assertIsNone(week)
        self.assertIn("Belum ada jam kerja", slip_status_text([]))

    def test_slip_text_contains_the_payment_lines(self):
        week = self._week()
        save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        save_payslip("2026-12-06", self.luluk, 28000, path=self.path)
        rows = payslip_rows(week, self.people, kasbons(self.path), payslips(self.path))
        text = slip_text(week, rows[0])
        self.assertIn("SLIP GAJI MINGGUAN", text)
        self.assertIn("LULUK", text)
        self.assertIn("Rp48.000", text)
        self.assertIn("-Rp20.000", text)
        self.assertIn("Rp28.000", text)
        self.assertIn("Sudah dibayar", text)
        self.assertIn("8 jam 0 menit", text)

    def test_advance_summary_totals_each_employee(self):
        save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        save_kasbon("2026-12-08", self.luluk, 5000, path=self.path)
        save_kasbon("2026-12-09", self.soleh, 12000, path=self.path)
        summary = advance_summary(kasbons(self.path))
        self.assertEqual(summary[0]["employee_id"], self.luluk)
        self.assertEqual(summary[0]["amount"], 25000)
        self.assertEqual(summary[0]["count"], 2)
        self.assertEqual(summary[0]["last"], "2026-12-08")
        self.assertEqual(summary[1]["amount"], 12000)

    def test_deleting_a_kasbon(self):
        kasbon_id = save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        delete_kasbon(kasbon_id, self.path)
        self.assertEqual(kasbons(self.path), [])
        with self.assertRaises(ValueError):
            delete_kasbon(kasbon_id, self.path)

    def test_invalid_payslip_and_kasbon_are_rejected(self):
        with self.assertRaises(ValueError):
            save_payslip("06-12-2026", self.luluk, 48000, path=self.path)
        with self.assertRaises(ValueError):
            save_payslip("2026-12-06", self.luluk, -1, path=self.path)
        with self.assertRaises(ValueError):
            save_kasbon("2026-12-07", self.luluk, 0, path=self.path)
        with self.assertRaises(ValueError):
            save_kasbon("07/12/2026", self.luluk, 1000, path=self.path)

    def test_schema_version_is_five(self):
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT value FROM app_metadata WHERE key='schema_version'").fetchone()
            self.assertEqual(row[0], "5")
            tables = {item[0] for item in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("payslips", tables)
            self.assertIn("kasbon", tables)


class StageCWeeklySummaryTests(unittest.TestCase):
    """Tahap C fitur 6: ringkasan mingguan siap disalin ke WhatsApp."""

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)
        save_employee("LULUK", 6000, True, path=self.path)
        self.luluk = employees(self.path)[0]["id"]
        self.people = employees(self.path)
        save_day("2026-12-06", 200000, 50000, [("Sabun", 10000)],
                 [(self.luluk, "08:00", "16:00", 6000)], self.path)

    def _week(self):
        return build_report(self.path)["weeks"][0]

    def test_summary_has_the_main_numbers(self):
        week = self._week()
        text = week_summary_text(week)
        self.assertIn("WASHY WASHY LAUNDRY", text)
        self.assertIn("Rekap mingguan 6 Desember – 12 Desember", text)
        self.assertIn("Omzet cash: Rp200.000", text)
        self.assertIn("Omzet transfer: Rp50.000", text)
        self.assertIn("Total omzet: Rp250.000", text)
        self.assertIn("Gaji: Rp48.000", text)
        self.assertIn("Belanja: Rp10.000", text)
        self.assertIn("Saldo minggu: Rp142.000", text)
        self.assertIn("Saldo berjalan: Rp142.000", text)
        self.assertIn("belum dibukukan", text)

    def test_summary_has_no_markdown_marks(self):
        text = week_summary_text(self._week())
        self.assertNotIn("**", text)
        self.assertNotIn("|", text)

    def test_summary_lists_the_employees_and_their_status(self):
        week = self._week()
        rows = payslip_rows(week, self.people, [], [])
        text = week_summary_text(week, rows)
        self.assertIn("Gaji per karyawan", text)
        self.assertIn("- LULUK: Rp48.000 – Belum dibayar", text)
        self.assertIn("Total diterima karyawan: Rp48.000", text)

    def test_summary_shows_a_kasbon_deduction(self):
        week = self._week()
        save_kasbon("2026-12-06", self.luluk, 20000, path=self.path)
        rows = payslip_rows(week, self.people, kasbons(self.path), [])
        text = week_summary_text(week, rows)
        self.assertIn("kasbon Rp20.000", text)
        self.assertIn("diterima Rp28.000", text)
        self.assertIn("Total diterima karyawan: Rp28.000", text)

    def test_summary_from_report_finds_the_week(self):
        report = build_report(self.path)
        text = week_summary_from_report(report, "2026-12-06", self.people, [], [])
        self.assertIn("Total omzet: Rp250.000", text)
        self.assertEqual(week_summary_from_report(report, "2026-11-01", self.people, [], []), "")

    def test_summary_marks_a_booked_transfer(self):
        save_day("2026-12-12", 0, 300000, [], [], self.path)
        week = build_report(self.path)["weeks"][0]
        self.assertTrue(week["booked"])
        text = week_summary_text(week)
        self.assertIn("(dibukukan Sabtu)", text)
        self.assertNotIn("belum dibukukan", text)

    def test_daily_lines(self):
        week = self._week()
        lines = day_lines(week)
        self.assertEqual(len(lines), 1)
        self.assertIn("masuk Rp200.000", lines[0])
        self.assertIn("keluar Rp58.000", lines[0])
        self.assertEqual(daily_line(week["days"][0]), lines[0])

    def test_summary_does_not_change_the_database(self):
        before = build_report(self.path)["running_balance"]
        week_summary_text(self._week())
        self.assertEqual(build_report(self.path)["running_balance"], before)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM daily_entries").fetchone()[0], 1)


class CocokkanKasFixTests(unittest.TestCase):
    """Perbaikan cocokkan kas: gaji belum dibayar ditambah, kasbon dikurangi.

    Gaji dibayarkan setiap hari Minggu. Gaji sudah menjadi pengeluaran pada
    buku kas sejak jam kerjanya dicatat, jadi selama minggunya belum ditandai
    dibayar uangnya masih ada di laci dan harus ditambahkan. Kasbon sudah
    keluar dari laci lebih dahulu dan belum pernah masuk buku kas, jadi harus
    dikurangkan. Sisa kasbon yang melebihi gaji terbawa ke minggu berikutnya.
    """

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.path = Path(self._directory.name) / "data.sqlite3"
        initialize_database(self.path)
        save_employee("LULUK", 6000, True, path=self.path)
        self.luluk = employees(self.path)[0]["id"]
        self.people = employees(self.path)

    def _week_one(self):
        """Minggu 6–12 Desember: LULUK bekerja 8 jam sehari, gaji Rp48.000."""
        save_day("2026-12-06", 200000, 0, [], [(self.luluk, "08:00", "16:00", 6000)], self.path)

    def _week_two(self):
        """Minggu 13–19 Desember: LULUK bekerja 8 jam sehari, gaji Rp48.000."""
        save_day("2026-12-13", 100000, 0, [], [(self.luluk, "08:00", "16:00", 6000)], self.path)

    def test_unpaid_wage_is_added_to_the_expected_cash(self):
        self._week_one()
        report = build_report(self.path)
        parts = cash_components(report, self.people, [], [])
        self.assertEqual(parts["running"], report["running_balance"])
        self.assertEqual(parts["unpaid_wage"], 48000)
        self.assertEqual(parts["kasbon_open"], 0)
        self.assertEqual(parts["expected"], report["running_balance"] + 48000)

    def test_paid_week_is_no_longer_added(self):
        self._week_one()
        save_payslip("2026-12-06", self.luluk, 48000, path=self.path)
        report = build_report(self.path)
        parts = cash_components(report, self.people, [], payslips(self.path))
        self.assertEqual(parts["unpaid_wage"], 0)
        self.assertEqual(parts["expected"], report["running_balance"])

    def test_kasbon_already_given_is_subtracted(self):
        self._week_one()
        save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        report = build_report(self.path)
        parts = cash_components(report, self.people, kasbons(self.path), [])
        self.assertEqual(parts["kasbon_open"], 20000)
        self.assertEqual(parts["unpaid_wage"], 48000)
        self.assertEqual(parts["expected"], report["running_balance"] + 48000 - 20000)

    def test_kasbon_can_never_be_subtracted_twice(self):
        self._week_one()
        save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        save_payslip("2026-12-06", self.luluk, 28000, path=self.path)
        report = build_report(self.path)
        parts = cash_components(report, self.people, kasbons(self.path), payslips(self.path))
        # Gaji sudah diserahkan: gaji tidak ditambah lagi dan kasbon sudah
        # terpotong di dalamnya, jadi keduanya tidak lagi memengaruhi.
        self.assertEqual(parts["unpaid_wage"], 0)
        self.assertEqual(parts["kasbon_open"], 0)
        self.assertEqual(parts["expected"], report["running_balance"])

    def test_expected_cash_uses_the_new_components_when_data_is_given(self):
        self._week_one()
        save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        report = build_report(self.path)
        self.assertEqual(
            expected_cash(report, None, self.people, kasbons(self.path), []),
            cash_components(report, self.people, kasbons(self.path), [])["expected"],
        )

    def test_expected_cash_keeps_the_old_behaviour_without_wage_data(self):
        self._week_one()
        report = build_report(self.path)
        self.assertEqual(expected_cash(report), report["running_balance"])

    def test_unpaid_wage_of_several_weeks_is_summed(self):
        self._week_one()
        self._week_two()
        report = build_report(self.path)
        parts = cash_components(report, self.people, [], [])
        self.assertEqual(parts["unpaid_wage"], 96000)
        self.assertEqual(len(parts["weeks"]), 2)

    def test_carry_chain_moves_the_leftover_into_the_next_week(self):
        self._week_one()
        self._week_two()
        save_kasbon("2026-12-07", self.luluk, 100000, path=self.path)
        report = build_report(self.path)
        chain = carry_chain(report["weeks"], self.people, kasbons(self.path), [])
        first = chain[0]["rows"][0]
        second = chain[1]["rows"][0]
        self.assertEqual(first["wage"], 48000)
        self.assertEqual(first["carry_in"], 0)
        self.assertEqual(first["net"], 0)
        self.assertEqual(first["carry_out"], 52000)
        self.assertEqual(second["carry_in"], 52000)
        self.assertEqual(second["net"], 0)
        self.assertEqual(second["carry_out"], 4000)

    def test_carry_at_returns_the_leftover_for_one_week(self):
        self._week_one()
        self._week_two()
        save_kasbon("2026-12-07", self.luluk, 100000, path=self.path)
        report = build_report(self.path)
        chain = carry_chain(report["weeks"], self.people, kasbons(self.path), [])
        self.assertEqual(carry_at(chain, "2026-12-06"), {})
        self.assertEqual(carry_at(chain, "2026-12-13"), {self.luluk: 52000})
        self.assertEqual(carry_at(chain, "2026-11-01"), {})

    def test_the_leftover_is_really_deducted_not_just_shown(self):
        self._week_one()
        self._week_two()
        save_kasbon("2026-12-07", self.luluk, 60000, path=self.path)
        report = build_report(self.path)
        chain = carry_chain(report["weeks"], self.people, kasbons(self.path), [])
        first, second = chain[0]["rows"][0], chain[1]["rows"][0]
        self.assertEqual(first["net"], 0)
        self.assertEqual(first["carry_out"], 12000)
        self.assertEqual(second["carry_in"], 12000)
        self.assertEqual(second["deducted"], 12000)
        self.assertEqual(second["net"], 36000)

    def test_a_paid_week_stops_the_wage_but_keeps_the_uncovered_kasbon(self):
        self._week_one()
        self._week_two()
        save_kasbon("2026-12-07", self.luluk, 100000, path=self.path)
        save_payslip("2026-12-06", self.luluk, 0, path=self.path)
        report = build_report(self.path)
        parts = cash_components(report, self.people, kasbons(self.path), payslips(self.path))
        # Minggu pertama sudah diserahkan: gajinya tidak ditambah lagi dan
        # kasbonnya tidak dikurangi lagi. Yang masih terutang hanyalah sisa
        # kasbon Rp52.000 yang belum tertutup gaji, ditambah gaji minggu kedua.
        self.assertEqual(parts["unpaid_wage"], 48000)
        self.assertEqual(parts["kasbon_open"], 52000)
        self.assertEqual(parts["expected"], report["running_balance"] + 48000 - 52000)

    def test_a_paid_week_gives_the_same_figure_as_an_unpaid_one(self):
        self._week_one()
        save_kasbon("2026-12-07", self.luluk, 100000, path=self.path)
        report = build_report(self.path)
        before = cash_components(report, self.people, kasbons(self.path), [])["expected"]
        save_payslip("2026-12-06", self.luluk, 0, path=self.path)
        report = build_report(self.path)
        after = cash_components(report, self.people, kasbons(self.path), payslips(self.path))["expected"]
        # Gaji yang diserahkan hanya sebesar sisa setelah kasbon, jadi uang di
        # laci tidak berubah: yang tadinya ditambah sebagai gaji belum dibayar
        # berubah menjadi kasbon yang belum tertutup.
        self.assertEqual(before, after)

    def test_carry_chain_ignores_employees_without_leftover(self):
        self._week_one()
        self._week_two()
        save_kasbon("2026-12-07", self.luluk, 20000, path=self.path)
        report = build_report(self.path)
        chain = carry_chain(report["weeks"], self.people, kasbons(self.path), [])
        self.assertEqual(chain[0]["carry_out"], {})
        self.assertEqual(chain[1]["rows"][0]["carry_in"], 0)

    def test_carry_chain_does_not_change_the_running_balance(self):
        self._week_one()
        self._week_two()
        save_kasbon("2026-12-07", self.luluk, 100000, path=self.path)
        before = build_report(self.path)["running_balance"]
        carry_chain(build_report(self.path)["weeks"], self.people, kasbons(self.path), [])
        self.assertEqual(build_report(self.path)["running_balance"], before)

    def test_advance_note_describes_the_origin_of_the_deduction(self):
        self.assertEqual(advance_note(0, 0), "Tidak ada kasbon")
        self.assertEqual(advance_note(20000, 0), "Ada kasbon minggu ini")
        self.assertEqual(advance_note(0, 15000), "Sisa kasbon minggu lalu")
        self.assertEqual(advance_note(20000, 15000), "Ada kasbon minggu ini dan sisa minggu lalu")

    def test_components_can_be_limited_to_an_earlier_date(self):
        self._week_one()
        self._week_two()
        report = build_report(self.path)
        parts = cash_components(report, self.people, [], [], "2026-12-06")
        self.assertEqual(parts["unpaid_wage"], 48000)
        self.assertEqual(parts["expected"], parts["running"] + 48000)
        self.assertEqual(len(parts["weeks"]), 1)

    def test_summary_text_mentions_the_carry_over(self):
        self._week_one()
        self._week_two()
        save_kasbon("2026-12-07", self.luluk, 100000, path=self.path)
        report = build_report(self.path)
        text = week_summary_from_report(report, "2026-12-13", self.people,
                                        kasbons(self.path), [])
        self.assertIn("sisa minggu lalu Rp52.000", text)
        self.assertIn("dipotong minggu berikutnya", text)

    def test_schema_version_unchanged_by_this_fix(self):
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT value FROM app_metadata WHERE key='schema_version'").fetchone()
            self.assertEqual(row[0], "5")


class PgWrapperTests(unittest.TestCase):
    """Pembungkus Postgres: penanda nilai, nama kolom, dan pembacaan baris.

    Aplikasi lokal memakai SQLite, versi online memakai Postgres. Seluruh
    modul perhitungan menulis SQL gaya SQLite (`?` sebagai penanda nilai dan
    `row["nama"]` untuk membaca kolom). Pembungkus di `database.py` yang
    menyamakan keduanya, jadi bagian ini diuji tanpa perlu server Postgres.
    """

    def test_question_marks_become_percent_s_placeholders(self):
            self.assertEqual(
                _translate("SELECT * FROM t WHERE a=? AND b=?"),
                "SELECT * FROM t WHERE a=%s AND b=%s",
            )

    def test_percent_signs_are_escaped_so_like_patterns_stay_intact(self):
            self.assertEqual(_translate("SELECT * FROM t WHERE name LIKE '100%'"),
                             "SELECT * FROM t WHERE name LIKE '100%%'")

    def test_a_row_can_be_read_by_column_name_and_by_number(self):
            row = PgRow((1, "LULUK", 12000), ("id", "name", "hourly_rate"))
            self.assertEqual(row["name"], "LULUK")
            self.assertEqual(row["hourly_rate"], 12000)
            self.assertEqual(row[0], 1)
            self.assertEqual(tuple(row), (1, "LULUK", 12000))

    def test_a_row_can_be_turned_into_a_dictionary_like_sqlite_rows(self):
            row = PgRow((1, "LULUK"), ("id", "name"))
            self.assertEqual(dict(row), {"id": 1, "name": "LULUK"})
            self.assertEqual(row.keys(), ("id", "name"))
            self.assertEqual(len(row), 2)

    def test_an_unknown_column_name_raises_key_error_like_sqlite(self):
            row = PgRow((1,), ("id",))
            with self.assertRaises(KeyError):
                row["tidak-ada"]

    def test_the_cursor_exposes_lastrowid_as_none_to_catch_missed_places(self):
            self.assertIsNone(PgCursor(None).lastrowid)

    def test_schema_version_is_unchanged_by_the_online_work(self):
            self.assertEqual(SCHEMA_VERSION, "5")


class BackupDownloadTests(unittest.TestCase):
    """Versi online mengganti backup folder G: dengan berkas yang diunduh."""

    def setUp(self):
            self._directory = tempfile.TemporaryDirectory()
            self.addCleanup(self._directory.cleanup)
            self.path = Path(self._directory.name) / "data.sqlite3"
            initialize_database(self.path)
            save_employee("LULUK", 6000, True, path=self.path)
            self.luluk = employees(self.path)[0]["id"]
            save_day("2026-12-06", 200000, 50000, [("Deterjen", 18000)],
                     [(self.luluk, "08:00", "16:00", 6000)], self.path)

    def test_read_all_returns_every_table(self):
            rows = read_all(self.path)
            self.assertEqual(set(rows), set(TABLES))
            self.assertEqual(len(rows["employees"]), 1)
            self.assertEqual(len(rows["daily_entries"]), 1)
            self.assertEqual(len(rows["expenses"]), 1)
            self.assertEqual(len(rows["shifts"]), 1)

    def test_build_backup_returns_a_readable_database_file(self):
            data, name, summary = build_backup(self.path)
            self.assertTrue(data.startswith(b"SQLite format 3"))
            self.assertTrue(name.startswith("washy-washy-backup-"))
            self.assertTrue(name.endswith(".sqlite3"))
            self.assertEqual(summary["hari"], 1)
            self.assertEqual(summary["omzet_cash"], 200000)
            self.assertEqual(summary["belanja"], 18000)
            self.assertEqual(summary["ukuran"], len(data))

    def test_the_downloaded_file_can_be_opened_again(self):
            data, _, _ = build_backup(self.path)
            target = Path(self._directory.name) / "unduhan.sqlite3"
            target.write_bytes(data)
            with closing(sqlite3.connect(target)) as connection:
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM daily_entries").fetchone()[0], 1)
                self.assertEqual(
                    connection.execute("SELECT name FROM employees").fetchone()[0], "LULUK")
                version = dict(connection.execute("SELECT key, value FROM app_metadata"))
                self.assertEqual(version["schema_version"], "5")

    def test_the_backup_does_not_change_the_source_database(self):
            before = read_all(self.path)
            build_backup(self.path)
            self.assertEqual(read_all(self.path), before)

    def test_restore_instructions_mention_both_routes(self):
            text = restore_instructions()
            self.assertIn("laundry.sqlite3", text)
            self.assertIn("Impor data lokal", text)


class MigrationPreviewTests(unittest.TestCase):
    """Pratinjau impor: mana yang baru, mana yang sudah ada, tanpa menulis."""

    def setUp(self):
            self._directory = tempfile.TemporaryDirectory()
            self.addCleanup(self._directory.cleanup)
            self.source = Path(self._directory.name) / "lokal.sqlite3"
            self.target = Path(self._directory.name) / "online.sqlite3"
            initialize_database(self.source)
            initialize_database(self.target)
            save_employee("LULUK", 6000, True, path=self.source)
            self.luluk = employees(self.source)[0]["id"]
            save_day("2026-12-06", 200000, 50000, [("Deterjen", 18000)],
                     [(self.luluk, "08:00", "16:00", 6000)], self.source)

    def test_read_source_reads_every_table_including_the_empty_ones(self):
            rows = read_source(self.source)
            self.assertEqual(set(rows), set(TABLES))
            self.assertEqual(len(rows["employees"]), 1)
            self.assertEqual(len(rows["shifts"]), 1)
            self.assertEqual(rows["kasbon"], [])

    def test_read_source_rejects_a_file_that_is_not_a_database(self):
            broken = Path(self._directory.name) / "bukan.sqlite3"
            broken.write_text("halo", encoding="utf-8")
            with self.assertRaises(Exception):
                read_source(broken)

    def test_read_source_leaves_the_original_file_untouched(self):
            before = self.source.read_bytes()
            read_source(self.source)
            self.assertEqual(self.source.read_bytes(), before)

    def test_preview_counts_everything_as_new_on_an_empty_database(self):
            rows = read_source(self.source)
            checks = {row["table"]: row for row in preview(rows, self.target)}
            self.assertEqual(checks["employees"]["new"], 1)
            self.assertEqual(checks["daily_entries"]["new"], 1)
            self.assertEqual(checks["expenses"]["new"], 1)
            self.assertEqual(checks["shifts"]["new"], 1)
            self.assertEqual(checks["kasbon"]["new"], 0)

    def test_preview_writes_nothing(self):
            rows = read_source(self.source)
            preview(rows, self.target)
            with closing(sqlite3.connect(self.target)) as connection:
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM employees").fetchone()[0], 0)

    def test_totals_summarise_the_local_file(self):
            summary = local_totals(read_source(self.source))
            self.assertEqual(summary["hari"], 1)
            self.assertEqual(summary["omzet_cash"], 200000)
            self.assertEqual(summary["omzet_transfer"], 50000)
            self.assertEqual(summary["belanja"], 18000)
            self.assertEqual(summary["absensi"], 1)
            self.assertEqual(summary["karyawan"], 1)

    def test_reconcile_matches_when_the_target_already_holds_the_same_data(self):
            rows = read_source(self.source)
            write_sqlite(rows, self.target)
            checks = {row["label"]: row for row in reconcile(rows, self.target)}
            self.assertTrue(all(row["match"] for row in checks.values()))
            self.assertEqual(checks["Omzet cash"]["online"], 200000)

    def test_reconcile_reports_a_difference_when_the_target_is_empty(self):
            rows = read_source(self.source)
            checks = {row["label"]: row for row in reconcile(rows, self.target)}
            self.assertFalse(checks["Jumlah hari data"]["match"])
            self.assertEqual(checks["Jumlah hari data"]["online"], 0)

    def test_import_refuses_to_run_on_the_local_sqlite_backend(self):
            rows = read_source(self.source)
            with self.assertRaises(Exception):
                import_local(rows, self.target)


class AuthGateTests(unittest.TestCase):
    """Kata sandi: wajib di versi online, otomatis dilewati di lokal."""

    def setUp(self):
            import auth

            self.auth = auth
            self.addCleanup(self.auth.logout)
            self.addCleanup(setattr, self.auth, "configured_password", self.auth.configured_password)
            self.addCleanup(self.auth.logout)

    def _password(self, value):
            self.auth.configured_password = lambda: value
            self.auth.logout()

    def test_no_password_configured_means_no_gate_at_all(self):
            self._password(None)
            self.assertFalse(self.auth.login_required())
            self.assertTrue(self.auth.check_password("apa saja"))

    def test_a_password_configured_means_data_stays_locked(self):
            self._password("rahasia")
            self.assertTrue(self.auth.login_required())
            self.assertFalse(self.auth.session_active())

    def test_the_wrong_password_does_not_open_the_session(self):
            self._password("rahasia")
            self.assertFalse(self.auth.check_password("salah"))
            self.assertFalse(self.auth.session_active())

    def test_the_right_password_opens_the_session(self):
            self._password("rahasia")
            self.assertTrue(self.auth.check_password("rahasia"))
            self.assertTrue(self.auth.session_active())

    def test_the_session_expires_after_sixty_minutes(self):
            self._password("rahasia")
            self.auth.check_password("rahasia")
            started = st.session_state[self.auth._KEY_TIME]
            self.assertTrue(self.auth.session_active(now=started + 59 * 60))
            self.assertFalse(self.auth.session_active(now=started + 61 * 60))

    def test_logging_out_locks_the_data_again(self):
            self._password("rahasia")
            self.auth.check_password("rahasia")
            self.auth.logout()
            self.assertFalse(self.auth.session_active())

    def test_five_wrong_attempts_start_a_five_minute_cooldown(self):
            self._password("rahasia")
            for _ in range(self.auth.MAX_ATTEMPTS):
                self.auth.check_password("salah")
            self.assertGreater(self.auth.cooldown_left(), 0)
            self.assertFalse(self.auth.check_password("rahasia"))
            self.assertFalse(self.auth.session_active())

    def test_the_password_is_compared_without_leaking_its_length(self):
            source = Path(__file__).with_name("auth.py").read_text(encoding="utf-8")
            self.assertIn("hmac.compare_digest", source)


OLD_SCHEMA_SQL = """
    CREATE TABLE app_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE employees (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        hourly_rate INTEGER NOT NULL CHECK(hourly_rate >= 0),
        active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1))
    );
    CREATE TABLE daily_entries (
        date TEXT PRIMARY KEY, cash INTEGER NOT NULL CHECK(cash >= 0),
        transfer INTEGER NOT NULL CHECK(transfer >= 0)
    );
    CREATE TABLE expenses (
        id INTEGER PRIMARY KEY,
        date TEXT NOT NULL REFERENCES daily_entries(date) ON DELETE CASCADE,
        description TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount > 0)
    );
    CREATE TABLE shifts (
        date TEXT NOT NULL REFERENCES daily_entries(date) ON DELETE CASCADE,
        employee_id INTEGER NOT NULL REFERENCES employees(id),
        arrival TEXT, departure TEXT,
        hourly_rate INTEGER NOT NULL CHECK(hourly_rate >= 0),
        PRIMARY KEY(date, employee_id)
    );
    INSERT INTO app_metadata (key, value) VALUES ('schema_version', '2');
    INSERT INTO employees (id, name, hourly_rate, active)
        VALUES (1, 'LULUK', 12000, 1), (2, 'SOLEH', 12000, 1);
    INSERT INTO daily_entries (date, cash, transfer)
        VALUES ('2026-12-06', 1374000, 970000), ('2026-12-07', 900000, 400000);
    INSERT INTO expenses (id, date, description, amount)
        VALUES (1, '2026-12-06', 'Deterjen', 200000);
    INSERT INTO shifts (date, employee_id, arrival, departure, hourly_rate)
        VALUES ('2026-12-06', 1, '08:00', '17:00', 12000);
"""


class OldSchemaImportTests(unittest.TestCase):
    """Backup dari versi lama (skema 2) tetap bisa dibaca tanpa diubah.

    Pemilik punya berkas backup dari sebelum tahap A, B, dan C. Berkas itu
    belum punya tabel slip gaji, kasbon, biaya rutin, dan riwayat kas, jadi
    pembacanya harus tahan terhadap tabel yang belum ada.
    """

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.old = Path(self._directory.name) / "lama.sqlite3"
        with closing(sqlite3.connect(self.old)) as connection, connection:
            connection.executescript(OLD_SCHEMA_SQL)

    def test_every_table_is_read_and_the_missing_ones_come_back_empty(self):
        rows = read_source(self.old)
        self.assertEqual(set(rows), set(TABLES))
        self.assertEqual(len(rows["employees"]), 2)
        self.assertEqual(len(rows["daily_entries"]), 2)
        self.assertEqual(rows["payslips"], [])
        self.assertEqual(rows["kasbon"], [])
        self.assertEqual(rows["routine_costs"], [])
        self.assertEqual(rows["cash_counts"], [])

    def test_the_old_file_is_never_written_to(self):
        before = self.old.read_bytes()
        read_source(self.old)
        self.assertEqual(self.old.read_bytes(), before)

    def test_the_old_file_still_produces_the_same_report_as_before(self):
        report = build_report(self.old)
        summary = week_summary(report["weeks"][0])
        self.assertEqual(summary["cash"], 2274000)
        self.assertEqual(summary["wage"], 108000)
        self.assertEqual(summary["shopping"], 200000)
        self.assertEqual(summary["expense"], 308000)
        # Minggu ini belum lengkap (baru Minggu dan Senin), jadi transfernya
        # masih ditahan sebagai "belum dibukukan" dan belum menambah saldo.
        self.assertEqual(summary["booked_transfer"], 0)
        self.assertEqual(summary["unbooked_transfer"], 1370000)
        self.assertEqual(summary["closing"], 1966000)
        self.assertEqual(report["running_balance"], 1966000)

    def test_an_old_file_can_be_copied_into_a_new_database_shape(self):
        rows = read_source(self.old)
        target = Path(self._directory.name) / "baru.sqlite3"
        initialize_database(target)
        write_sqlite(rows, target)
        self.assertTrue(all(row["match"] for row in reconcile(rows, target)))


@unittest.skipUnless(
    os.environ.get("WASHY_TEST_DATABASE_URL"),
    "butuh Postgres sungguhan; setel WASHY_TEST_DATABASE_URL untuk menjalankannya",
)
class PostgresBackendTests(unittest.TestCase):
    """Uji langsung ke Postgres sungguhan: simpan, ubah, hapus, dan impor.

    Dilewati pada pengujian biasa. Jalankan dengan menyalakan Postgres lebih
    dahulu, lalu:
        set WASHY_TEST_DATABASE_URL=postgresql://.../postgres
        python -m unittest test_database.PostgresBackendTests -v
    """

    @classmethod
    def setUpClass(cls):
        cls._saved_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = os.environ["WASHY_TEST_DATABASE_URL"]

    @classmethod
    def tearDownClass(cls):
        if cls._saved_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._saved_url

    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        initialize_database()
        with closing(connect()) as connection, connection:
            for table in reversed(TABLES):
                connection.execute(f"DELETE FROM {table}")

    def test_saving_and_editing_a_day_replaces_the_old_rows(self):
        save_employee("LULUK", 12000, True)
        employee_id = employees()[0]["id"]
        save_day("2026-12-06", 100000, 50000, [("Deterjen", 25000), ("Listrik", 15000)],
                 [(employee_id, "08:00", "17:00", 12000)])
        entry, expenses_, shifts_ = load_day("2026-12-06")
        self.assertEqual((entry["cash"], entry["transfer"]), (100000, 50000))
        self.assertEqual(len(expenses_), 2)
        save_day("2026-12-06", 120000, 60000, [("Deterjen", 30000)],
                 [(employee_id, "08:00", "16:00", 12000)])
        entry, expenses_, shifts_ = load_day("2026-12-06")
        self.assertEqual((entry["cash"], entry["transfer"]), (120000, 60000))
        self.assertEqual(len(expenses_), 1)
        self.assertEqual(len(shifts_), 1)

    def test_the_identity_sequence_continues_after_a_row_is_deleted(self):
        first = save_cash_count("2026-12-06", 1, 2, 3, "pertama")
        delete_cash_count(first)
        self.assertEqual(save_cash_count("2026-12-07", 1, 2, 3, "kedua"), first + 1)

    def test_importing_twice_never_doubles_the_data(self):
        source = Path(self._directory.name) / "lokal.sqlite3"
        saved = os.environ.pop("DATABASE_URL")
        try:
            initialize_database(source)
            save_employee("LULUK", 12000, True, path=source)
            save_day("2026-12-06", 100000, 50000, [("Deterjen", 25000)],
                     [(1, "08:00", "17:00", 12000)], source)
        finally:
            os.environ["DATABASE_URL"] = saved
        rows = read_source(source)
        self.assertEqual(sum(import_local(rows)["inserted"].values()), 4)
        self.assertEqual(sum(import_local(rows)["inserted"].values()), 0)
        self.assertTrue(all(row["match"] for row in reconcile(rows)))

    def test_a_table_left_empty_by_the_import_starts_numbering_at_one(self):
        source = Path(self._directory.name) / "lokal.sqlite3"
        saved = os.environ.pop("DATABASE_URL")
        try:
            initialize_database(source)
            save_employee("LULUK", 12000, True, path=source)
        finally:
            os.environ["DATABASE_URL"] = saved
        import_local(read_source(source))
        self.assertEqual(save_cash_count("2026-12-06", 1, 2, 3, "pertama"), 1)

    def test_a_table_filled_by_the_import_continues_after_the_highest_id(self):
        source = Path(self._directory.name) / "lokal.sqlite3"
        saved = os.environ.pop("DATABASE_URL")
        try:
            initialize_database(source)
            save_employee("LULUK", 12000, True, path=source)
            save_employee("SOLEH", 12000, True, path=source)
        finally:
            os.environ["DATABASE_URL"] = saved
        import_local(read_source(source))
        save_employee("DIAN", 10000, True)
        ids = sorted(row["id"] for row in employees())
        self.assertEqual(ids, [1, 2, 3])

    def test_the_report_on_postgres_matches_the_report_on_sqlite(self):
        source = Path(self._directory.name) / "lokal.sqlite3"
        saved = os.environ.pop("DATABASE_URL")
        try:
            initialize_database(source)
            save_employee("LULUK", 12000, True, path=source)
            save_day("2026-12-06", 1374000, 970000, [("Deterjen", 200000)],
                     [(1, "08:00", "17:00", 12000)], source)
            save_day("2026-12-07", 900000, 400000, [], [], source)
            sqlite_report = build_report(source)
        finally:
            os.environ["DATABASE_URL"] = saved
        import_local(read_source(source))
        postgres_report = build_report()
        self.assertEqual(sqlite_report["running_balance"], postgres_report["running_balance"])
        for index, week in enumerate(sqlite_report["weeks"]):
            self.assertEqual(
                week_summary(week),
                week_summary(postgres_report["weeks"][index]),
            )


if __name__ == "__main__":
    unittest.main()


class UnreachableDatabaseTests(unittest.TestCase):
    """Pesan kesalahan saat database online tidak dapat dihubungi.

    Sebelumnya kolam sambungan hanya melaporkan "tidak dapat mengambil
    sambungan" tanpa sebab, sehingga pemilik aplikasi tidak tahu apa yang
    harus diperiksa. Uji ini memastikan pesannya menyebut sebab dan langkah
    pemeriksaannya, tanpa perlu Postgres sungguhan.
    """

    def test_pool_timeout_is_a_short_wait(self):
        self.assertLessEqual(POOL_TIMEOUT, 20)

    def test_unreachable_error_is_caught_as_a_database_error(self):
        self.assertTrue(issubclass(PostgresUnreachable, OSError))
        try:
            import psycopg
        except ImportError:
            # Tanpa psycopg, aplikasi memang memakai SQLite; cukup OSError.
            self.assertEqual(db_errors(), (sqlite3.Error,))
            return
        self.assertTrue(issubclass(PostgresUnreachable, psycopg.Error))
        self.assertTrue(issubclass(PostgresUnreachable, db_errors()))

    def test_message_mentions_supabase_pause_when_server_does_not_answer(self):
        import database

        saved = database._connection_failure_reason
        database._connection_failure_reason = lambda url: "connection timeout expired"
        self.addCleanup(setattr, database, "_connection_failure_reason", saved)
        message = _unreachable_message("postgresql://x@y/z")
        self.assertIn("Paused", message)
        self.assertIn("Restore", message)
        self.assertIn("connection timeout expired", message)
        self.assertIn("4", message)

    def test_message_mentions_wrong_password(self):
        import database

        saved = database._connection_failure_reason
        database._connection_failure_reason = lambda url: (
            'password authentication failed for user "postgres"'
        )
        self.addCleanup(setattr, database, "_connection_failure_reason", saved)
        message = _unreachable_message("postgresql://x@y/z")
        self.assertIn("Kata sandi", message)
        self.assertIn("Secrets", message)

    def test_message_mentions_unknown_host(self):
        import database

        saved = database._connection_failure_reason
        database._connection_failure_reason = lambda url: (
            "failed to resolve host 'db.xyz.supabase.co': getaddrinfo failed"
        )
        self.addCleanup(setattr, database, "_connection_failure_reason", saved)
        message = _unreachable_message("postgresql://x@y/z")
        self.assertIn("Nama server tidak ditemukan", message)

    def test_message_still_useful_without_any_detail(self):
        import database

        saved = database._connection_failure_reason
        database._connection_failure_reason = lambda url: ""
        self.addCleanup(setattr, database, "_connection_failure_reason", saved)
        message = _unreachable_message("postgresql://x@y/z")
        self.assertIn("tidak dapat dihubungi", message)

    def test_failure_message_never_leaks_the_password(self):
        import database

        message = _unreachable_message("postgresql://postgres:rahasia123@y/z")
        self.assertNotIn("rahasia123", message)

    def test_close_pool_is_safe_when_no_pool_exists(self):
        close_pool()
        close_pool()
