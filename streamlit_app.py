import sqlite3
from datetime import date, time

import pandas as pd
import streamlit as st

from database import employees, initialize_database, load_day, save_day, save_employee
from excel_import import WARNING, apply_import, build_preview, read_workbook
from finance import DAY_NAMES, MONTH_NAMES, TRANSFER_UNBOOKED, build_report

st.set_page_config(page_title="Rekap laundry")
st.title("Rekap laundry")

try:
    initialize_database()
except (OSError, sqlite3.Error):
    st.error("Database lokal tidak dapat disiapkan. Periksa izin folder aplikasi.")
    st.stop()

def rupiah(amount: int) -> str:
    return f"Rp{amount:,.0f}".replace(",", ".")


def human_date(date_str: str) -> str:
    value = date.fromisoformat(date_str)
    return f"{DAY_NAMES[value.weekday()]}, {value.day} {MONTH_NAMES[value.month - 1]} {value.year}"


MENU = ["Input harian", "Pengaturan karyawan", "Rekap", "Impor Excel"]
page = st.sidebar.radio("Menu", MENU)

if page == "Rekap":
    st.header("Rekap gaji dan buku kas")
    st.caption("Tahap 4: gaji otomatis, buku kas, transfer mingguan pada Sabtu, saldo mingguan, dan saldo berjalan.")
    report = build_report()
    weeks = report["weeks"]
    if not weeks:
        st.info("Belum ada data harian. Tambahkan lewat menu Input harian.")
    else:
        total_cash = sum(day["cash"] for week in weeks for day in week["days"])
        total_wage = sum(day["wage"] for week in weeks for day in week["days"])
        total_shopping = sum(day["shopping"] for week in weeks for day in week["days"])
        columns = st.columns(4)
        columns[0].metric("Omzet cash", rupiah(total_cash))
        columns[1].metric("Total gaji", rupiah(total_wage))
        columns[2].metric("Total belanja", rupiah(total_shopping))
        columns[3].metric("Saldo berjalan", rupiah(report["running_balance"]))

        for week in weeks:
            label = f"{human_date(week['start'])} – {human_date(week['end'])}"
            title = f"Minggu {label} · saldo akhir {rupiah(week['closing'])}"
            with st.expander(title, expanded=True):
                if week["booked"]:
                    st.write(f"Transfer mingguan dibukukan pada Sabtu: **{rupiah(week['transfer'])}**.")
                else:
                    st.write(f"Belum ada Sabtu pada minggu ini; transfer **{TRANSFER_UNBOOKED}** dan belum menambah saldo kas.")
                rows = []
                for day in week["days"]:
                    note = "" if day["booked_transfer"] == 0 else f"+{rupiah(day['booked_transfer'])} transfer"
                    if day["unbooked_transfer"]:
                        note = f"{rupiah(day['unbooked_transfer'])} {TRANSFER_UNBOOKED}"
                    rows.append(
                        {
                            "Tanggal": human_date(day["date"]),
                            "Omzet cash": rupiah(day["cash"]),
                            "Transfer": rupiah(day["transfer"]),
                            "Gaji": rupiah(day["wage"]),
                            "Belanja": rupiah(day["shopping"]),
                            "Masuk": rupiah(day["income"]),
                            "Keluar": rupiah(day["expense"]),
                            "Saldo minggu": rupiah(day["week_balance"]),
                            "Saldo berjalan": rupiah(day["running"]),
                            "Keterangan": note,
                        }
                    )
                st.dataframe(rows, hide_index=True)
                for day in week["days"]:
                    if day["staff"]:
                        parts = ", ".join(
                            f"{s['name']} {s['minutes']} menit × {rupiah(s['rate'])} = {rupiah(s['wage'])}"
                            for s in day["staff"]
                        )
                        st.markdown(f"**{human_date(day['date'])}** — gaji {rupiah(day['wage'])} ({parts})")
                    else:
                        st.markdown(f"**{human_date(day['date'])}** — gaji {rupiah(day['wage'])} (tidak ada jam kerja)")
        st.caption("Impor Excel tersedia di menu Impor Excel. Ekspor Excel dan backup manual belum tersedia.")
    st.stop()

people = employees()

if page == "Impor Excel":
    st.header("Impor Excel")
    st.caption(
        "Unggah berkas Excel rekap. Omzet cash dan transfer dibaca dari lembar CASHatauTF, jam kerja dari "
        "lembar GAJI, dan belanja dari lembar MINGGU. Gaji dan omzet tidak diambil dari buku kas agar tidak "
        "terhitung dua kali. Berkas Excel hanya dibaca, tidak diubah."
    )
    uploaded = st.file_uploader("Berkas Excel (.xlsx)", type=["xlsx", "xlsm"])
    if uploaded is None:
        st.info("Pilih berkas Excel untuk melihat pratinjau. Belum ada data yang disimpan.")
        st.stop()

    try:
        parsed = read_workbook(uploaded)
        preview = build_preview(parsed)
    except Exception as exc:  # noqa: BLE001 - tampilkan kegagalan baca apa adanya
        st.error(f"Berkas tidak dapat dibaca: {exc}")
        st.stop()

    st.session_state["preview"] = preview
    st.session_state["parsed"] = parsed

    if not preview["days"]:
        st.warning("Tidak ada data yang bisa diimpor dari berkas ini.")
    else:
        columns = st.columns(4)
        columns[0].metric("Hari siap impor", preview["total_days"])
        columns[1].metric("Omzet cash", rupiah(sum(row["cash"] for row in preview["days"])))
        columns[2].metric("Total gaji", rupiah(sum(row["wage"] for row in preview["days"])))
        columns[3].metric("Total belanja", rupiah(sum(row["shopping"] for row in preview["days"])))
        st.caption(
            f"Transfer harian total {rupiah(sum(row['transfer'] for row in preview['days']))}; "
            "sesuai aturan tahap 4 transfer dibukukan mingguan pada hari Sabtu."
        )

        table = []
        for row in preview["days"]:
            table.append(
                {
                    "Tanggal": human_date(row["date"]),
                    "Status": "Sudah ada" if row["exists"] else "Baru",
                    "Omzet cash": rupiah(row["cash"]),
                    "Transfer": rupiah(row["transfer"]),
                    "Gaji": rupiah(row["wage"]),
                    "Belanja": rupiah(row["shopping"]),
                    "Karyawan": row["staff"] or "—",
                    "Jumlah belanja": len(row["expenses"]),
                }
            )
        st.dataframe(table, hide_index=True)

        with st.expander("Rincian belanja per hari"):
            detail = [
                {
                    "Tanggal": human_date(row["date"]),
                    "Lembar": item["sheet"],
                    "Keterangan": item["description"],
                    "Nominal": rupiah(item["amount"]),
                }
                for row in preview["days"]
                for item in row["expenses"]
            ]
            if detail:
                st.dataframe(detail, hide_index=True)
            else:
                st.write("Tidak ada belanja pada berkas ini.")

        if preview["new_employees"]:
            st.info("Karyawan baru yang akan dibuat: " + ", ".join(preview["new_employees"]) + ".")
        else:
            st.caption("Semua nama karyawan sudah ada; tidak ada karyawan baru yang dibuat.")

        existing = [row["date"] for row in preview["days"] if row["exists"]]
        if existing:
            st.warning(
                "Tanggal berikut sudah ada di database: "
                + ", ".join(human_date(value) for value in existing)
                + ". Secara bawaan tanggal ini dilewati."
            )
            replace_choice = st.multiselect(
                "Ganti data tanggal yang sudah ada (opsional)",
                existing,
                format_func=human_date,
                help="Biarkan kosong agar tanggal lama tidak diubah. Pilih tanggal yang ingin diganti dengan data Excel.",
            )
        else:
            replace_choice = []

        problems = preview["problems"]
        warnings = [item for item in problems if item["level"] == WARNING]
        notes = [item for item in problems if item["level"] != WARNING]
        if warnings:
            st.subheader("Masalah yang ditemukan")
            for item in warnings:
                st.warning(item["message"])
        if notes:
            st.subheader("Catatan")
            for item in notes:
                st.info(item["message"])
        if not problems:
            st.success("Tidak ada masalah yang ditemukan pada berkas ini.")

        st.divider()
        st.write(
            f"Tekan tombol di bawah untuk menyimpan **{preview['total_days'] - len(existing)}** hari baru"
            + (f" dan mengganti **{len(replace_choice)}** hari lama" if replace_choice else "")
            + ". Database akan dicadangkan lebih dahulu."
        )
        if st.button("Konfirmasi dan simpan impor", type="primary"):
            try:
                result = apply_import(parsed, replace_choice)
            except Exception as exc:  # noqa: BLE001 - laporkan kegagalan simpan apa adanya
                st.error(f"Impor gagal disimpan: {exc}")
            else:
                st.success(
                    f"Impor selesai. {len(result['imported'])} hari ditambahkan, "
                    f"{len(result['replaced'])} hari diganti, {len(result['skipped'])} hari dilewati."
                )
                if result["added_employees"]:
                    st.write("Karyawan baru: " + ", ".join(result["added_employees"]) + ".")
                st.caption(f"Cadangan database: {result['backup']}")
                st.session_state.pop("preview", None)
                st.session_state.pop("parsed", None)

    st.caption("Ulangi impor dengan berkas yang sama aman: tanggal yang sudah ada dilewati sehingga data tidak berganda.")
    st.stop()

if page == "Pengaturan karyawan":
    st.header("Pengaturan karyawan")
    options = {row["id"]: f'{row["name"]} (#{row["id"]})' for row in people}
    selected = st.selectbox("Karyawan", [None, *options], format_func=lambda x: options.get(x, "Tambah karyawan"))
    person = next((row for row in people if row["id"] == selected), None)
    with st.form("employee"):
        name = st.text_input("Nama", value=person["name"] if person else "")
        rate = st.number_input("Tarif per jam (Rp)", min_value=0, step=100, value=person["hourly_rate"] if person else 6000)
        active = st.checkbox("Karyawan aktif", value=bool(person["active"]) if person else True)
        if st.form_submit_button("Simpan karyawan"):
            try:
                save_employee(name, rate, active, selected)
                st.success("Karyawan tersimpan.")
                st.rerun()
            except (ValueError, sqlite3.Error) as exc:
                st.error(f"Tidak dapat menyimpan: {exc}")
    st.caption("Nonaktifkan karyawan yang keluar; riwayat tetap tersimpan. Perubahan tarif hanya berlaku untuk catatan baru.")
else:
    st.header("Input harian")
    day = st.date_input("Tanggal", value=max(date.today(), date(2026, 12, 6)), min_value=date(2026, 12, 6))
    date_key = day.isoformat()
    entry, saved_expenses, saved_shifts = load_day(date_key)
    if entry:
        st.info("Data tanggal ini sudah ada. Menyimpan akan mengganti data tanggal ini.")
    visible_people = [p for p in people if p["active"] or p["id"] in saved_shifts]
    with st.form(f"daily-{date_key}"):
        cash = st.number_input("Omzet cash (Rp)", min_value=0, step=1000, value=entry["cash"] if entry else 0)
        transfer = st.number_input("Omzet transfer (Rp)", min_value=0, step=1000, value=entry["transfer"] if entry else 0)
        st.subheader("Belanja")
        expense_data = pd.DataFrame({"description": pd.Series([row['description'] for row in saved_expenses], dtype="string"),
                                     "amount": pd.Series([row['amount'] for row in saved_expenses], dtype="Int64")})
        edited = st.data_editor(expense_data, num_rows="dynamic", hide_index=True, key=f"expenses-{date_key}",
                                column_config={"description": "Keterangan", "amount": st.column_config.NumberColumn("Nominal (Rp)", min_value=1, step=1, format="%d")}, alt="Daftar belanja")
        st.subheader("Jam kerja")
        st.caption("Isi HH:MM. Kosong atau 00:00 untuk kedua jam berarti libur; isi keduanya jika bekerja.")
        shift_inputs = []
        for person in visible_people:
            old = saved_shifts.get(person["id"])
            label = person["name"] + (" (nonaktif)" if not person["active"] else "")
            st.markdown(f"**{label}**")
            arrival = st.text_input(f"Jam datang — {label}", value=old["arrival"] or "" if old else "", key=f"in-{date_key}-{person['id']}")
            departure = st.text_input(f"Jam pulang — {label}", value=old["departure"] or "" if old else "", key=f"out-{date_key}-{person['id']}")
            shift_inputs.append((person, old, arrival.strip(), departure.strip()))
        overnight = st.checkbox("Saya mengonfirmasi jam pulang yang lebih awal berarti shift melewati tengah malam")
        submitted = st.form_submit_button("Simpan data harian")
    if submitted:
        try:
            expense_rows = []
            for _, row in edited.iterrows():
                description = "" if pd.isna(row["description"]) else str(row["description"]).strip()
                amount = row["amount"]
                if not description and pd.isna(amount):
                    continue
                if not description or pd.isna(amount) or amount <= 0 or int(amount) != amount:
                    raise ValueError("Setiap belanja harus memiliki keterangan dan nominal rupiah bulat positif.")
                expense_rows.append((description, int(amount)))
            shifts = []
            for person, old, arrival, departure in shift_inputs:
                arrival = "" if arrival in ("", "00:00") else arrival
                departure = "" if departure in ("", "00:00") else departure
                if bool(arrival) != bool(departure):
                    raise ValueError(f"{person['name']}: isi kedua jam atau kosongkan keduanya untuk libur.")
                if arrival:
                    try:
                        start, end = time.fromisoformat(arrival), time.fromisoformat(departure)
                        if len(arrival) != 5 or len(departure) != 5:
                            raise ValueError
                    except ValueError:
                        raise ValueError(f"{person['name']}: gunakan format jam HH:MM yang valid.") from None
                    if end < start and not overnight:
                        raise ValueError(f"{person['name']}: konfirmasi shift melewati tengah malam.")
                shifts.append((person["id"], arrival or None, departure or None, old["hourly_rate"] if old else person["hourly_rate"]))
            save_day(date_key, cash, transfer, expense_rows, shifts)
            st.success("Data harian tersimpan.")
        except (ValueError, sqlite3.Error) as exc:
            st.error(f"Data tidak disimpan: {exc}")
    st.caption("Perhitungan gaji dan buku kas tersedia di menu Rekap. Impor, ekspor, dan backup belum tersedia.")
