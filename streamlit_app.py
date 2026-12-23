import tempfile
from datetime import date, time, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from analysis import (
    MODES as ANALYSIS_MODES,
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
    period_label,
    previous_window,
    quietest_day,
    revenue,
    select_days,
    spending,
    summarise,
    weekday_averages,
)
from database import DATABASE_PATH, DB_ERROR, backend_name, is_postgres, employees, initialize_database, load_day, save_day, save_employee
from database import cash_counts, delete_cash_count, save_cash_count, save_day_note
from database import delete_routine_cost, save_routine_cost
from excel_import import WARNING, apply_import, build_preview, read_workbook
from expense_categories import CHOICES as BELANJA_CHOICES, CUSTOM as BELANJA_CUSTOM
from expense_categories import join_category, split_category
from finance import (
    TRANSFER_UNBOOKED,
    build_report,
    human_date,
    rupiah,
    short_date,
    wage_by_employees,
    wage_grand_total,
    week_label,
    week_summary,
)
from report_export import backup_database, build_workbook, transfer_note
from auto_backup import (
    DEFAULT_FOLDER as BACKUP_FOLDER_DEFAULT,
    folder_ready,
    load_settings as load_backup_settings,
    run_auto_backup,
    save_settings as save_backup_settings,
)
from cash_match import compare as compare_cash, components as cash_components
from cash_match import expected_cash, history_rows, status_text, unbooked_transfer
from day_reminder import closed_dates, missing_dates, reminder_text
from database import delete_kasbon, delete_payslip, kasbons, payslips, save_kasbon, save_payslip
from payslip import (
    advance_summary as kasbon_summary,
    carry_at,
    carry_chain,
    kasbon_rows,
    payslip_rows,
    slip_text,
    status_text as slip_status_text,
    totals as slip_totals,
    week_bounds,
)
from weekly_summary import day_lines as summary_day_lines
from weekly_summary import week_summary_from_report
from auth import logout, require_login, session_active
from backup_download import build_backup, restore_instructions
from migrasi_online import apply_import as apply_online_import
from migrasi_online import preview as preview_online, read_source, reconcile
from routine_cost import (
    SUGGESTIONS as ROUTINE_SUGGESTIONS,
    daily_rows as routine_daily_rows,
    estimate as routine_estimate,
    load_costs as load_routine_costs,
    month_end,
    month_key,
    month_start,
)

st.set_page_config(
    page_title="Washy Washy Laundry",
    page_icon=":material/local_laundry_service:",
    layout="wide",
)

MENU = [
    ("Rekap", ":material/insights:"),
    ("Analisis", ":material/query_stats:"),
    ("Slip gaji", ":material/receipt_long:"),
    ("Cocokkan kas", ":material/account_balance_wallet:"),
    ("Biaya rutin", ":material/event_repeat:"),
    ("Input harian", ":material/edit_note:"),
    ("Karyawan", ":material/group:"),
    ("Impor Excel", ":material/upload_file:"),
    ("Ekspor & backup", ":material/download:"),
    ("Pengingat", ":material/notifications_active:"),
]

# Menu tambahan yang hanya muncul di versi online.
ONLINE_MENU = [
    ("Unduh backup", ":material/cloud_download:"),
    ("Impor data lokal", ":material/database_upload:"),
]

APP_CSS = """
/* Latar gelap biru tua dengan dua sorotan cyan dan ungu. */
.stApp {
  background:
    radial-gradient(1100px 520px at 10% -10%, rgba(34, 211, 238, 0.16), transparent 62%),
    radial-gradient(900px 480px at 95% 2%, rgba(167, 139, 250, 0.15), transparent 60%),
    #070C1B;
}
.stAppHeader { background: transparent; }

/* Tombol menu besar di sidebar. */
.st-key-nav button {
  width: 100%;
  justify-content: flex-start;
  text-align: left;
  gap: 0.6rem;
  min-height: 3rem;
  padding: 0.6rem 0.9rem;
  font-size: 1rem;
  font-weight: 600;
  border-radius: 12px;
  border: 1px solid rgba(148, 163, 184, 0.22);
  background: rgba(21, 31, 60, 0.6);
  color: #DCE6FF;
  box-shadow: none;
}
.st-key-nav button:hover {
  border-color: rgba(34, 211, 238, 0.6);
  background: rgba(28, 41, 78, 0.85);
  color: #FFFFFF;
}
/* Menu aktif menyala dengan aksen cyan dan ungu. */
.st-key-nav [class*="st-key-nav-on-"] button {
  background: linear-gradient(90deg, rgba(34, 211, 238, 0.34), rgba(167, 139, 250, 0.3));
  border-color: rgba(34, 211, 238, 0.9);
  color: #FFFFFF;
  box-shadow: 0 0 0 1px rgba(34, 211, 238, 0.4), 0 0 20px rgba(34, 211, 238, 0.35);
}

/* Kartu angka bercahaya. */
[class*="st-key-card-"] {
  border: 1px solid rgba(56, 189, 248, 0.28);
  border-radius: 16px;
  background: linear-gradient(160deg, rgba(21, 31, 60, 0.95), rgba(11, 18, 38, 0.9));
  box-shadow: 0 0 22px rgba(34, 211, 238, 0.14), inset 0 1px 0 rgba(255, 255, 255, 0.04);
  padding: 0.85rem 1rem;
}
[class*="st-key-card-"] p { margin-bottom: 0; }

/* Saldo berjalan dibuat paling menonjol. */
[class*="st-key-card-"][class*="-hero"] {
  border-color: rgba(34, 211, 238, 0.75);
  background: linear-gradient(120deg, rgba(34, 211, 238, 0.22), rgba(167, 139, 250, 0.2) 55%, rgba(11, 18, 38, 0.95));
  box-shadow: 0 0 34px rgba(34, 211, 238, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.06);
  padding: 1.1rem 1.3rem;
}
.ww-hero-label {
  margin: 0 0 0.2rem 0;
  font-size: 0.95rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #A5F3FC;
}
.ww-hero-value {
  margin: 0;
  font-size: 2.6rem;
  font-weight: 800;
  line-height: 1.15;
  color: #FFFFFF;
  text-shadow: 0 0 22px rgba(34, 211, 238, 0.45);
}

/* Kelompok isian pada halaman input. */
[class*="st-key-group-"] {
  border: 1px solid rgba(148, 163, 184, 0.22);
  border-radius: 16px;
  background: rgba(17, 26, 51, 0.55);
  padding: 0.9rem 1.1rem 0.4rem 1.1rem;
}

/* Tombol simpan besar dan jelas. */
.st-key-save-daily button {
  min-height: 3.2rem;
  font-size: 1.1rem;
  font-weight: 700;
}

/* Ukuran teks nyaman pada layar kecil. */
@media (max-width: 900px) {
  .ww-hero-value { font-size: 2rem; }
}
"""

st.html("<style>" + APP_CSS + "</style>")

# Pintu masuk versi online: kata sandi diperiksa lebih dahulu, sebelum
# database dan data apa pun disentuh.
require_login()

try:
    initialize_database()
except (OSError, DB_ERROR) as exc:
    detail = " ".join(str(exc).split())
    if detail:
        st.error(f"Database tidak dapat disiapkan. {detail}")
    else:
        st.error(
            "Database tidak dapat disiapkan. Periksa izin folder aplikasi "
            "atau alamat database online."
        )
    st.stop()

st.title("Washy Washy Laundry")


def _slug(text: str) -> str:
    """Ubah judul menjadi bagian nama kelas CSS yang aman."""
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in text)
    return "-".join(part for part in cleaned.split("-") if part)


def _go(target: str) -> None:
    st.session_state["page"] = target


if "page" not in st.session_state:
    st.session_state["page"] = "Rekap"

with st.sidebar:
    st.caption("MENU")
    with st.container(key="nav"):
        for _name, _icon in MENU:
            _active = st.session_state["page"] == _name
            st.button(
                _name,
                key=f"nav-{'on' if _active else 'off'}-{_slug(_name)}",
                icon=_icon,
                type="primary" if _active else "secondary",
                on_click=_go,
                args=(_name,),
                width="stretch",
            )
        if is_postgres():
            for _name, _icon in ONLINE_MENU:
                _active = st.session_state["page"] == _name
                st.button(
                    _name,
                    key=f"nav-{'on' if _active else 'off'}-{_slug(_name)}",
                    icon=_icon,
                    type="primary" if _active else "secondary",
                    on_click=_go,
                    args=(_name,),
                    width="stretch",
                )
    if session_active():
        st.divider()
        st.caption(f"Database: {backend_name()}")
        if st.button("Keluar", icon=":material/logout:", width="stretch"):
            logout()
            st.rerun()

page = st.session_state["page"]


def _metric_card(label: str, value: str, *, hero: bool = False, columns=None) -> None:
    """Tampilkan satu angka dalam kartu bercahaya."""
    target = columns if columns is not None else st
    with target.container(key=f"card-{_slug(label)}" + ("-hero" if hero else "")):
        if hero:
            st.html(
                f'<p class="ww-hero-label">{label}</p><p class="ww-hero-value">{value}</p>'
            )
        else:
            st.metric(label, value, border=False)


def _metrics(items: list[tuple[str, str]], columns: int = 4) -> None:
    """Tampilkan deretan kartu angka; sisanya dirapikan dalam baris berikutnya."""
    row = st.columns(columns)
    for index, (label, value) in enumerate(items):
        _metric_card(label, value, columns=row[index % columns])


def _hours(minutes: int) -> str:
    """Tampilkan menit kerja sebagai jam dan menit."""
    return f"{minutes // 60} jam {minutes % 60} menit"


def _daily_frame(week: dict) -> list[dict]:
    rows = []
    for day in week["days"]:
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
                "Keterangan": transfer_note(week, day),
            }
        )
    return rows


def _chart(weeks: list[dict]) -> None:
    """Grafik batang interaktif omzet masuk dibanding pengeluaran per hari."""
    records = [
        {
            "Tanggal": short_date(day["date"]),
            "Omzet cash": day["cash"],
            "Transfer": day["transfer"],
            "Gaji": day["wage"],
            "Belanja": day["shopping"],
        }
        for week in weeks
        for day in week["days"]
    ]
    if not records:
        return
    frame = pd.DataFrame(records).set_index("Tanggal")
    spec = {
        "title": {"show": False},
        "color": ["#22D3EE", "#A78BFA", "#FB7185", "#FBBF24"],
        "tooltip": {
            "trigger": "axis",
            "backgroundColor": "rgba(11, 18, 38, 0.95)",
            "borderColor": "#24314F",
            "textStyle": {"color": "#E8EEFF"},
            "formatter": "{b}<br/>{a}: Rp {c}",
        },
        "legend": {"top": 0, "textStyle": {"color": "#CBD5E1"}},
        "grid": {"left": 12, "right": 16, "top": 48, "bottom": 8, "containLabel": True},
        "xAxis": {
            "type": "category",
            "data": [str(value) for value in frame.index],
            "axisLabel": {"color": "#94A3B8"},
            "axisLine": {"lineStyle": {"color": "#24314F"}},
        },
        "yAxis": {
            "type": "value",
            "name": "Rupiah",
            "nameTextStyle": {"color": "#94A3B8"},
            "axisLabel": {"color": "#94A3B8"},
            "splitLine": {"lineStyle": {"color": "rgba(36, 49, 79, 0.6)"}},
        },
        "series": [
            {
                "name": column,
                "type": "bar",
                "data": [int(value) for value in frame[column]],
                "emphasis": {"focus": "series"},
            }
            for column in frame.columns
        ],
    }
    st.echarts_chart(spec, height=360, key="chart-omzet")
    st.caption("Omzet cash dan transfer sebagai pemasukan; gaji dan belanja sebagai pengeluaran.")


if page == "Rekap":
    st.header("Rekap gaji dan buku kas")
    st.caption(
        "Gaji otomatis, buku kas, transfer mingguan pada Sabtu, saldo mingguan, dan saldo berjalan. "
        "Pilih satu minggu untuk melihat rinciannya."
    )
    reminder = missing_dates()
    if reminder:
        cols = st.columns([5, 1])
        with cols[0]:
            st.warning("⏰ " + reminder_text(reminder) + " Buka menu Pengingat untuk menandai toko libur.")
        with cols[1]:
            st.button(
                "Pengingat",
                icon=":material/notifications_active:",
                on_click=_go,
                args=("Pengingat",),
                width="stretch",
            )
    report = build_report()
    weeks = report["weeks"]
    if not weeks:
        st.info("Belum ada data harian. Tambahkan lewat menu Input harian atau Impor Excel.")
        st.stop()

    labels = {week["start"]: week_label(week) for week in weeks}
    choice = st.selectbox(
        "Minggu (Minggu–Sabtu)",
        ["semua", *labels],
        format_func=lambda value: "Semua minggu" if value == "semua" else labels[value],
    )
    chosen = weeks if choice == "semua" else [week for week in weeks if week["start"] == choice]

    cash = sum(day["cash"] for week in chosen for day in week["days"])
    transfer = sum(week["transfer"] for week in chosen)
    wage_total = sum(day["wage"] for week in chosen for day in week["days"])
    shopping = sum(day["shopping"] for week in chosen for day in week["days"])
    unbooked = sum(week_summary(week)["unbooked_transfer"] for week in chosen)
    closing = sum(week["closing"] for week in chosen)
    running = chosen[-1]["running"]

    _metric_card("Saldo berjalan", rupiah(running), hero=True)
    st.write("")
    _metrics(
        [
            ("Omzet cash", rupiah(cash)),
            ("Omzet transfer", rupiah(transfer)),
            ("Total gaji", rupiah(wage_total)),
            ("Total belanja", rupiah(shopping)),
            ("Saldo minggu", rupiah(closing)),
            ("Transfer belum dibukukan", rupiah(unbooked) if unbooked else "—"),
        ],
        columns=3,
    )
    if choice == "semua":
        st.caption(f"Saldo berjalan pada data terakhir ({human_date(chosen[-1]['days'][-1]['date'])}): **{rupiah(running)}**.")
    else:
        week = chosen[0]
        if week["booked"]:
            st.caption(f"Transfer mingguan **{rupiah(week['transfer'])}** dibukukan pada hari Sabtu.")
        else:
            st.caption(f"Belum ada hari Sabtu pada minggu ini, jadi transfer **{TRANSFER_UNBOOKED}** dan belum menambah saldo kas.")
        st.caption(f"Saldo akhir minggu **{rupiah(week['closing'])}**; saldo berjalan **{rupiah(week['running'])}**.")

    st.subheader("Tabel harian")
    st.dataframe(_daily_frame(week) if choice != "semua" else [row for week in chosen for row in _daily_frame(week)], hide_index=True)

    st.subheader("Gaji per karyawan")
    staff = wage_by_employees(chosen)
    if staff:
        staff_rows = [
            {
                "Karyawan": item["name"],
                "Hari kerja": item["days"],
                "Jam kerja": _hours(item["minutes"]),
                "Gaji": rupiah(item["wage"]),
            }
            for item in [*staff, wage_grand_total(staff)]
        ]
        st.dataframe(staff_rows, hide_index=True)
    else:
        st.write("Belum ada jam kerja tercatat pada periode ini.")

    st.subheader("Omzet dibanding pengeluaran")
    _chart(chosen)

    if choice != "semua":
        with st.expander("Rincian gaji harian"):
            for day in week["days"]:
                if day["staff"]:
                    parts = ", ".join(
                        f"{s['name']} {s['minutes']} menit × {rupiah(s['rate'])} = {rupiah(s['wage'])}"
                        for s in day["staff"]
                    )
                    st.markdown(f"**{human_date(day['date'])}** — gaji {rupiah(day['wage'])} ({parts})")
                else:
                    st.markdown(f"**{human_date(day['date'])}** — gaji {rupiah(day['wage'])} (tidak ada jam kerja)")

    st.caption("Butuh berkas Excel? Gunakan menu Ekspor & backup.")
    st.stop()


if page == "Cocokkan kas":
    st.header("Cocokkan kas")
    st.caption(
        "Isi uang yang benar-benar ada di laci dan di rekening laundry, lalu bandingkan dengan "
        "catatan aplikasi. Menu ini hanya memeriksa; tidak ada perhitungan yang diubah."
    )

    report = build_report()
    if not report["weeks"]:
        st.info("Belum ada data harian. Isi data lewat menu Input harian atau Impor Excel terlebih dahulu.")
        st.stop()

    people = employees()
    all_kasbon = kasbons()
    all_slips = payslips()
    chain = carry_chain(report["weeks"], people, all_kasbon, all_slips)

    last_date = report["weeks"][-1]["days"][-1]["date"]
    parts = cash_components(report, people, all_kasbon, all_slips)
    expected = parts["expected"]

    _metric_card("Menurut aplikasi", rupiah(expected), hero=True)
    st.write("")
    _metrics(
        [
            ("Saldo berjalan", rupiah(parts["running"])),
            ("Transfer belum dibukukan", rupiah(parts["unbooked_transfer"]) if parts["unbooked_transfer"] else "—"),
            ("Tanggal data terakhir", human_date(last_date)),
        ],
        columns=3,
    )

    st.subheader("Rincian uang fisik yang seharusnya ada")
    st.caption(
        "Gaji dibayarkan setiap hari Minggu. Karena itu gaji minggu yang belum ditandai dibayar masih "
        "berada di laci, sedangkan kasbon sudah keluar dari laci lebih dahulu."
    )
    st.dataframe(
        [
            {
                "Bagian": "Saldo berjalan menurut buku kas",
                "Nominal": rupiah(parts["running"]),
                "Cara": "ditambah",
            },
            {
                "Bagian": "Transfer sudah masuk rekening, belum dibukukan",
                "Nominal": rupiah(parts["unbooked_transfer"]),
                "Cara": "ditambah",
            },
            {
                "Bagian": "Gaji minggu yang belum ditandai dibayar",
                "Nominal": rupiah(parts["unpaid_wage"]),
                "Cara": "ditambah",
            },
            {
                "Bagian": "Kasbon sudah diberikan, belum diperhitungkan",
                "Nominal": rupiah(parts["kasbon_open"]),
                "Cara": "dikurangi",
            },
            {
                "Bagian": "Uang fisik yang seharusnya ada",
                "Nominal": rupiah(expected),
                "Cara": "hasil",
            },
        ],
        hide_index=True,
    )
    if parts["unbooked_transfer"]:
        st.caption(
            f"Transfer **{rupiah(parts['unbooked_transfer'])}** sudah masuk rekening tetapi belum "
            "dibukukan karena minggunya belum mencapai hari Sabtu, jadi ikut diperhitungkan di sini."
        )
    if parts["unpaid_wage"]:
        st.info(
            f"Ada **{rupiah(parts['unpaid_wage'])}** gaji yang belum ditandai dibayar. Uang itu masih "
            "dianggap ada di laci. Tandai minggunya sudah dibayar di menu **Slip gaji** setelah gaji "
            "benar-benar diserahkan."
        )
    if parts["kasbon_open"]:
        st.warning(
            f"Ada **{rupiah(parts['kasbon_open'])}** kasbon yang sudah diberikan tetapi belum "
            "diperhitungkan dalam pembayaran gaji, jadi uangnya dianggap sudah keluar dari laci. "
            "Kasbon yang melebihi gaji terbawa ke minggu berikutnya."
        )

    with st.expander("Keadaan gaji tiap minggu"):
        week_names = {week["start"]: week_label(week) for week in report["weeks"]}
        st.dataframe(
            [
                {
                    "Minggu": week_names.get(entry["start"], entry["start"]),
                    "Gaji belum dibayar": rupiah(entry["unpaid_wage"]),
                    "Kasbon minggu itu": rupiah(entry["kasbon"]),
                    "Keadaan": "Sudah dibayar semua" if entry["paid"] else "Belum lunas",
                }
                for entry in parts["weeks"]
            ],
            hide_index=True,
        )
        st.caption(
            "Minggu yang sudah ditandai dibayar tidak menambah maupun mengurangi angka di atas, "
            "karena gaji dan kasbonnya sudah benar-benar keluar dari laci."
        )

    st.divider()
    st.subheader("1. Isi uang yang ada")
    with st.form("cash-count"):
        check_date = st.date_input(
            "Tanggal pemeriksaan",
            value=date.fromisoformat(last_date),
            min_value=date(2026, 12, 6),
            key="cash-date",
        )
        left, right = st.columns(2)
        with left:
            drawer = st.number_input("Uang di laci (Rp)", min_value=0, step=1000, value=0, key="cash-drawer")
        with right:
            bank = st.number_input("Uang di rekening laundry (Rp)", min_value=0, step=1000, value=0, key="cash-bank")
        note = st.text_input("Catatan (opsional)", placeholder="Contoh: uang dipakai belanja sabun", key="cash-note")
        saved = st.form_submit_button("Hitung dan simpan", type="primary", icon=":material/save:", width="stretch")

    if saved:
        try:
            day_expected = cash_components(
                report, people, all_kasbon, all_slips, check_date.isoformat()
            )["expected"]
            snapshot = compare_cash(drawer, bank, day_expected)
            save_cash_count(
                check_date.isoformat(), drawer, bank, snapshot["expected"], note
            )
            st.session_state["cash-result"] = snapshot
            st.session_state["cash-result-date"] = check_date.isoformat()
            st.success("Pemeriksaan kas tersimpan di riwayat.")
        except (ValueError, DB_ERROR) as exc:
            st.error(f"Tidak dapat menyimpan: {exc}")

    if "cash-result" in st.session_state:
        result = st.session_state["cash-result"]
        st.write("")
        st.subheader("2. Hasil pencocokan")
        _metric_card("Selisih", rupiah(result["difference"]), hero=True)
        st.write("")
        _metrics(
            [
                ("Uang di laci", rupiah(result["drawer"])),
                ("Uang di rekening", rupiah(result["bank"])),
                ("Jumlah uang", rupiah(result["total"])),
                ("Menurut aplikasi", rupiah(result["expected"])),
            ]
        )
        if result["status"] == "cocok":
            st.success(status_text(result))
        elif result["status"] == "lebih":
            st.warning(status_text(result) + " Periksa apakah ada pemasukan yang belum dicatat.")
        else:
            st.error(status_text(result) + " Periksa apakah ada pengeluaran yang belum dicatat.")
        st.caption(
            "Selisih positif berarti uang fisik lebih banyak dari catatan; selisih negatif berarti "
            "uang fisik lebih sedikit."
        )

    st.divider()
    st.subheader("3. Riwayat pemeriksaan")
    rows = cash_counts()
    if not rows:
        st.write("Belum ada riwayat pemeriksaan kas.")
    else:
        st.dataframe(history_rows(rows), hide_index=True)
        with st.expander("Hapus satu baris riwayat yang salah isi"):
            options = {
                row["id"]: f'#{row["id"]} — {human_date(row["date"])} — dicatat {row["recorded_at"]}'
                for row in rows
            }
            chosen = st.selectbox(
                "Pilih riwayat", [None, *options], format_func=lambda value: options.get(value, "Pilih riwayat")
            )
            if st.button("Hapus riwayat ini", disabled=chosen is None):
                try:
                    delete_cash_count(chosen)
                    st.success("Riwayat dihapus.")
                    st.rerun()
                except (ValueError, DB_ERROR) as exc:
                    st.error(f"Tidak dapat menghapus: {exc}")
    st.caption("Riwayat lama tidak pernah dihapus otomatis; setiap pemeriksaan disimpan sebagai baris baru.")
    st.stop()


if page == "Biaya rutin":
    st.header("Biaya rutin bulanan")
    st.caption(
        "Sewa, air, detergen, cicilan, dan biaya sejenis yang dibayar per bulan. "
        "Nominalnya dibagi rata ke setiap hari pada bulan itu, lalu dipakai untuk **perkiraan laba** "
        "di menu Analisis. Biaya rutin **tidak mengurangi saldo kas** dan tidak mengubah buku kas."
    )

    costs = load_routine_costs()
    all_expenses = expense_rows()

    with st.expander("Tambah biaya rutin baru", expanded=not costs):
        with st.form("routine-new"):
            name = st.text_input(
                "Nama biaya",
                placeholder="Contoh: Sewa tempat",
                help="Pilihan cepat: " + ", ".join(ROUTINE_SUGGESTIONS),
            )
            amount = st.number_input("Nominal per bulan (Rp)", min_value=1, step=10000, value=500000)
            start_month = st.text_input("Mulai berlaku (YYYY-MM)", value=month_key(date.today()))
            end_month = st.text_input("Selesai (YYYY-MM, kosongkan bila terus berjalan)", value="")
            note = st.text_input("Catatan (opsional)", placeholder="Contoh: dibayar tiap tanggal 5")
            if st.form_submit_button("Tambah biaya rutin", type="primary"):
                try:
                    save_routine_cost(name, int(amount), start_month, end_month, True, note)
                    st.success("Biaya rutin ditambahkan.")
                    st.rerun()
                except (ValueError, DB_ERROR) as exc:
                    st.error(f"Tidak dapat menyimpan: {exc}")

    if not costs:
        st.info(
            "Belum ada biaya rutin. Selama belum ada, perkiraan laba di menu Analisis tetap memakai "
            "belanja yang sudah tercatat saja."
        )
        st.stop()

    today = date.today()
    st.subheader("1. Perkiraan untuk bulan ini")
    this_month = month_key(today)
    month_start_date = month_start(this_month)
    month_end_date = month_end(this_month)
    month_estimate = routine_estimate(costs, all_expenses, month_start_date, month_end_date)
    _metrics(
        [
            ("Jumlah hari bulan ini", f"{month_estimate['days']} hari"),
            ("Dipakai untuk perkiraan", rupiah(month_estimate["total"])),
            ("Dilewati (sudah di Belanja)", rupiah(month_estimate["skipped"])),
        ],
        columns=3,
    )
    st.caption(f"Perhitungan untuk bulan {this_month}.")

    st.subheader("2. Rincian biaya rutin")
    detail_rows = []
    for cost in costs:
        share = routine_estimate([cost], all_expenses, month_start_date, month_end_date)
        item = share["details"][0] if share["details"] else None
        detail_rows.append(
            {
                "Nama": cost["name"],
                "Per bulan": rupiah(cost["amount"]),
                "Per hari": rupiah(item["per_day"]) if item else "—",
                "Mulai": cost["start_month"],
                "Selesai": cost["end_month"] or "terus berjalan",
                "Status": "aktif" if cost["active"] else "nonaktif",
                "Catatan": cost["note"],
            }
        )
    st.dataframe(detail_rows, hide_index=True)

    st.subheader("3. Cegah dobel dengan Belanja")
    st.caption(
        "Bila nama biaya rutin sudah muncul di belanja pada periode yang sama, biaya itu otomatis "
        "dilewati supaya tidak dihitung dua kali. Contoh: sewa yang sudah dicatat di Belanja tidak "
        "ditambahkan lagi dari daftar biaya rutin."
    )
    doubled = [item for item in month_estimate["details"] if item["status"] == "sudah ada di Belanja"]
    if doubled:
        st.warning(
            "Dilewati bulan ini: "
            + ", ".join(f'{item["name"]} ({rupiah(item["amount"])})' for item in doubled)
        )
    else:
        st.success("Tidak ada biaya rutin yang bentrok dengan catatan Belanja bulan ini.")

    st.subheader("4. Ubah atau hapus")
    options = {cost["id"]: f'{cost["name"]} — {rupiah(cost["amount"])} per bulan' for cost in costs}
    chosen = st.selectbox("Pilih biaya rutin", [None, *options], format_func=lambda v: options.get(v, "Pilih biaya rutin"))
    person = next((cost for cost in costs if cost["id"] == chosen), None)
    if person is not None:
        with st.form("routine-edit"):
            edit_name = st.text_input("Nama biaya", value=person["name"])
            edit_amount = st.number_input(
                "Nominal per bulan (Rp)", min_value=1, step=10000, value=int(person["amount"])
            )
            edit_start = st.text_input("Mulai berlaku (YYYY-MM)", value=person["start_month"])
            edit_end = st.text_input("Selesai (YYYY-MM)", value=person["end_month"])
            edit_active = st.checkbox("Aktif dihitung", value=person["active"])
            edit_note = st.text_input("Catatan", value=person["note"])
            cols = st.columns(2)
            with cols[0]:
                save_clicked = st.form_submit_button("Simpan perubahan", type="primary", width="stretch")
            with cols[1]:
                delete_clicked = st.form_submit_button("Hapus biaya ini", width="stretch")
        if save_clicked:
            try:
                save_routine_cost(edit_name, int(edit_amount), edit_start, edit_end, edit_active,
                                  edit_note, person["id"])
                st.success("Biaya rutin diperbarui.")
                st.rerun()
            except (ValueError, DB_ERROR) as exc:
                st.error(f"Tidak dapat menyimpan: {exc}")
        if delete_clicked:
            try:
                delete_routine_cost(person["id"])
                st.success("Biaya rutin dihapus.")
                st.rerun()
            except (ValueError, DB_ERROR) as exc:
                st.error(f"Tidak dapat menghapus: {exc}")

    st.subheader("5. Bagian per hari")
    st.caption("Bagian biaya rutin untuk setiap hari pada bulan ini, dipakai Analisis sebagai perkiraan.")
    daily = routine_daily_rows(costs, all_expenses, month_start_date, month_end_date)
    st.dataframe(
        [
            {"Tanggal": human_date(row["date"]), "Biaya rutin per hari": rupiah(row["amount"])}
            for row in daily
        ],
        hide_index=True,
    )
    st.caption(
        "Biaya rutin tidak pernah masuk ke tabel omzet, belanja, atau buku kas. "
        "Menu Rekap dan saldo berjalan tetap sama seperti sebelumnya."
    )
    st.stop()


def _analysis_chart(days: list[dict]) -> None:
    """Grafik batang interaktif omzet dan pengeluaran harian pada periode analisis."""
    if not days:
        return
    labels = [short_date(day["date"]) for day in days]
    spec = {
        "title": {"show": False},
        "color": ["#22D3EE", "#A78BFA", "#FB7185"],
        "tooltip": {
            "trigger": "axis",
            "backgroundColor": "rgba(11, 18, 38, 0.95)",
            "borderColor": "#24314F",
            "textStyle": {"color": "#E8EEFF"},
            "formatter": "{b}<br/>{a}: Rp {c}",
        },
        "legend": {"top": 0, "textStyle": {"color": "#CBD5E1"}},
        "grid": {"left": 12, "right": 16, "top": 48, "bottom": 8, "containLabel": True},
        "xAxis": {
            "type": "category",
            "data": labels,
            "axisLabel": {"color": "#94A3B8"},
            "axisLine": {"lineStyle": {"color": "#24314F"}},
        },
        "yAxis": {
            "type": "value",
            "name": "Rupiah",
            "nameTextStyle": {"color": "#94A3B8"},
            "axisLabel": {"color": "#94A3B8"},
            "splitLine": {"lineStyle": {"color": "rgba(36, 49, 79, 0.6)"}},
        },
        "series": [
            {"name": "Omzet", "type": "bar", "data": [revenue(day) for day in days],
             "emphasis": {"focus": "series"}},
            {"name": "Gaji", "type": "bar", "data": [day["wage"] for day in days],
             "emphasis": {"focus": "series"}},
            {"name": "Belanja", "type": "bar", "data": [day["shopping"] for day in days],
             "emphasis": {"focus": "series"}},
        ],
    }
    st.echarts_chart(spec, height=360, key="chart-analisis")


if page == "Analisis":
    st.header("Analisis usaha")
    st.caption(
        "Hanya membaca data yang sudah ada. Aturan perhitungan dan isi database tidak diubah."
    )
    report = build_report()
    days = all_days(report)
    if not days:
        st.info("Belum ada data harian. Tambahkan lewat menu Input harian atau Impor Excel.")
        st.stop()

    st.session_state.setdefault("analisis-mode", ANALYSIS_MODES[0])
    mode = st.radio("Pilih periode", ANALYSIS_MODES, key="analisis-mode", horizontal=True)

    first_day = date.fromisoformat(days[0]["date"])
    last_day = date.fromisoformat(days[-1]["date"])
    if mode == "Minggu":
        starts = {week["start"]: week_label(week) for week in report["weeks"]}
        chosen_start = st.selectbox(
            "Minggu (Minggu–Sabtu)",
            list(starts),
            format_func=lambda value: starts[value],
            key="analisis-week",
        )
        start = date.fromisoformat(chosen_start)
        end = start + timedelta(days=6)
    elif mode == "Bulan":
        months = []
        cursor = first_day.replace(day=1)
        while cursor <= last_day:
            months.append(cursor)
            cursor = cursor.replace(year=cursor.year + 1, month=1) if cursor.month == 12 else cursor.replace(month=cursor.month + 1)
        chosen_month = st.selectbox(
            "Bulan",
            months,
            format_func=month_label,
            key="analisis-month",
        )
        start, end = month_bounds(chosen_month)
    else:
        picked = st.date_input(
            "Rentang tanggal",
            value=(first_day, last_day),
            min_value=first_day,
            max_value=last_day,
            key="analisis-range",
        )
        if isinstance(picked, (tuple, list)) and len(picked) == 2:
            start, end = picked
        else:
            start = end = picked

    selected = select_days(days, start, end)
    summary = summarise(selected)
    st.markdown(f"**Periode: {period_label(start, end)}**")

    prev_start, prev_end = previous_window(start, end)
    previous_summary = summarise(select_days(days, prev_start, prev_end))
    comparison = compare(summary, previous_summary)
    busiest = busiest_day(selected)
    quietest = quietest_day(selected)
    losses = loss_days(selected)
    period_expenses = expenses_in_period(expense_rows(), start, end)
    routine = routine_estimate(load_routine_costs(), period_expenses, start, end)

    st.subheader("Ringkasan")
    for line in narrative(summary, comparison, selected, busiest, quietest, losses, routine):
        st.markdown(f"- {line}")

    if not selected:
        st.warning(
            "Tidak ada data pada periode ini. Pilih periode lain; belum ada angka yang bisa dianalisis."
        )
        st.stop()

    _metric_card("Laba usaha", rupiah(summary["laba"]), hero=True)
    st.write("")
    _metrics(
        [
            ("Omzet", rupiah(summary["omzet"])),
            ("Omzet cash", rupiah(summary["cash"])),
            ("Omzet transfer", rupiah(summary["transfer"])),
            ("Gaji", rupiah(summary["wage"])),
            ("Belanja", rupiah(summary["shopping"])),
            ("Laba atas omzet", percent(summary["laba_percent"])),
        ],
        columns=3,
    )

    st.subheader("Laba usaha dibanding saldo kas")
    st.caption(
        "Laba usaha memakai **seluruh** omzet transfer pada periode ini, termasuk transfer yang belum "
        "dibukukan pada hari Sabtu. Saldo kas di menu Rekap baru menambahkan transfer setelah minggu itu "
        "punya hari Sabtu, jadi kedua angka ini memang berbeda dan tidak boleh dianggap sama."
    )
    st.caption(
        f"Pada periode ini transfer yang sudah dibukukan {rupiah(summary['booked_transfer'])} dan yang "
        f"belum dibukukan {rupiah(summary['unbooked_transfer'])}."
    )

    st.subheader("Perkiraan laba setelah biaya rutin bulanan")
    st.caption(
        "Sewa, air, detergen, dan cicilan dibagi rata per hari pada bulan berjalan, lalu dijumlahkan "
        "untuk periode ini. Ini **hanya perkiraan untuk analisis** dan **tidak mengurangi saldo kas**; "
        "saldo berjalan di menu Rekap tetap mengikuti aturan pembukuan tahap 4."
    )
    if not routine["details"]:
        st.info(
            "Belum ada biaya rutin yang berlaku pada periode ini. Isi daftarnya di menu Biaya rutin "
            "bila ingin perkiraan laba yang lebih lengkap."
        )
    else:
        profit = estimate_profit(summary, routine)
        _metrics(
            [
                ("Laba usaha (tanpa biaya rutin)", rupiah(profit["laba"])),
                ("Biaya rutin periode ini", rupiah(profit["routine"])),
                ("Perkiraan laba setelah biaya rutin", rupiah(profit["after"])),
                ("Perkiraan laba atas omzet", percent(profit["after_percent"])),
            ],
            columns=2,
        )
        st.dataframe(
            [
                {
                    "Biaya rutin": item["name"],
                    "Per bulan": rupiah(item["monthly"]),
                    "Bagian periode ini": rupiah(item["amount"]),
                    "Perhitungan": item["status"],
                }
                for item in routine["details"]
            ],
            hide_index=True,
        )
        if routine["skipped"]:
            st.warning(
                f"{rupiah(routine['skipped'])} dari biaya rutin dilewati karena sudah tercatat di Belanja "
                "pada periode yang sama, supaya tidak dihitung dua kali."
            )
        st.caption(
            "Biaya rutin tidak pernah ditambahkan ke tabel belanja atau buku kas, jadi saldo tidak berubah."
        )

    st.subheader("Perbandingan dengan periode sebelumnya")
    st.caption(
        f"Pembanding: {period_label(prev_start, prev_end)} "
        f"({previous_summary['days']} hari data, sama panjangnya dengan periode ini)."
    )
    if comparison is None:
        st.info(
            "Data periode pembanding belum cukup, jadi perbandingan naik atau turun belum bisa dihitung. "
            "Tidak ada angka prediksi yang dibuat."
        )
    else:
        rows = []
        for key, label in (("laba", "Laba usaha"), ("omzet", "Omzet"), ("wage", "Gaji"), ("shopping", "Belanja")):
            item = comparison[key]
            rows.append(
                {
                    "Ukuran": label,
                    "Periode ini": rupiah(item["now"]),
                    "Sebelumnya": rupiah(item["before"]),
                    "Selisih": rupiah(item["difference"]),
                    "Persen": percent(item["percent"]),
                    "Arah": item["direction"],
                }
            )
        st.dataframe(rows, hide_index=True)

    st.subheader("Rata-rata omzet per hari")
    averages = weekday_averages(selected)
    st.dataframe(
        [
            {
                "Hari": row["name"],
                "Jumlah hari": row["days"],
                "Total omzet": rupiah(row["total"]),
                "Rata-rata omzet": "—" if row["average"] is None else rupiah(row["average"]),
            }
            for row in averages
        ],
        hide_index=True,
    )
    if busiest is not None and quietest is not None:
        columns = st.columns(2)
        columns[0].metric("Hari teramai", human_date(busiest["date"]), rupiah(revenue(busiest)), border=True)
        columns[1].metric("Hari tersepi", human_date(quietest["date"]), rupiah(revenue(quietest)), border=True)
    st.caption(f"Periode ini memuat {summary['days']} hari data.")

    st.subheader("Belanja per kategori")
    categories = expense_by_category(period_expenses)
    if categories:
        st.dataframe(
            [
                {"Kategori": row["name"], "Jumlah catatan": row["count"], "Total": rupiah(row["amount"])}
                for row in categories
            ],
            hide_index=True,
        )
        st.caption(f"Total belanja periode ini {rupiah(sum(row['amount'] for row in categories))}.")
    else:
        st.write("Belum ada belanja tercatat pada periode ini.")

    st.subheader("Porsi cash dan transfer")
    if summary["omzet"]:
        st.dataframe(
            [
                {"Sumber": "Cash", "Nominal": rupiah(summary["cash"]), "Porsi": percent(summary["cash_percent"])},
                {"Sumber": "Transfer", "Nominal": rupiah(summary["transfer"]), "Porsi": percent(summary["transfer_percent"])},
            ],
            hide_index=True,
        )
    else:
        st.write("Belum ada omzet pada periode ini, jadi porsinya belum bisa dihitung.")

    st.subheader("Gaji dan jam kerja")
    _metrics(
        [
            ("Gaji atas omzet", percent(summary["wage_percent"])),
            ("Belanja atas omzet", percent(summary["shopping_percent"])),
            ("Jam kerja", _hours(summary["minutes"])),
            ("Omzet per jam kerja", "—" if summary["revenue_per_hour"] is None else rupiah(summary["revenue_per_hour"])),
        ],
        columns=2,
    )
    if summary["revenue_per_hour"] is None:
        st.caption("Belum ada jam kerja tercatat pada periode ini, jadi omzet per jam kerja belum bisa dihitung.")
    else:
        st.caption(
            f"Omzet {rupiah(summary['omzet'])} dibagi {_hours(summary['minutes'])} jam kerja tercatat "
            "pada hari-hari yang ada datanya."
        )

    st.subheader("Hari dengan pengeluaran melebihi omzet")
    if losses:
        st.dataframe(
            [
                {
                    "Tanggal": human_date(day["date"]),
                    "Omzet": rupiah(revenue(day)),
                    "Gaji": rupiah(day["wage"]),
                    "Belanja": rupiah(day["shopping"]),
                    "Kekurangan": rupiah(spending(day) - revenue(day)),
                }
                for day in losses
            ],
            hide_index=True,
        )
    else:
        st.write("Tidak ada hari yang pengeluarannya melebihi omzet pada periode ini.")

    st.subheader("Omzet dan pengeluaran harian")
    _analysis_chart(selected)

    st.caption(
        "Analisis ini hanya membaca data. Angka pada menu Rekap tetap mengikuti aturan pembukuan tahap 4."
    )
    st.stop()


people = employees()

if page == "Slip gaji":
    st.header("Slip gaji mingguan")
    st.caption(
        "Slip gaji per karyawan untuk satu minggu pembukuan (Minggu–Sabtu). Gaji dibayarkan setiap hari "
        "Minggu. Halaman ini hanya **mencatat bukti pembayaran dan kasbon**: gaji sudah menjadi "
        "pengeluaran pada buku kas, jadi menandai sudah dibayar atau menambah kasbon **tidak mengubah "
        "saldo** dan tidak mengurangi saldo dua kali."
    )

    report = build_report()
    weeks = report["weeks"]
    if not weeks:
        st.info("Belum ada data harian. Isi lewat menu Input harian atau Impor Excel terlebih dahulu.")
        st.stop()

    labels = {week["start"]: week_label(week) for week in weeks}
    default_week = weeks[-1]["start"]
    chosen_start = st.selectbox(
        "Minggu (Minggu–Sabtu)",
        [week["start"] for week in weeks],
        index=len(weeks) - 1,
        format_func=lambda value: labels[value],
        key="slip-week",
    )
    week = next(item for item in weeks if item["start"] == chosen_start)

    all_kasbon = kasbons()
    week_kasbon = kasbon_rows(week, all_kasbon)
    all_slips = payslips()
    chain = carry_chain(weeks, people, all_kasbon, all_slips)
    carried = carry_at(chain, chosen_start)
    rows = next(entry["rows"] for entry in chain if entry["week"]["start"] == chosen_start)
    total = slip_totals(rows)

    st.write("")
    _metric_card("Diterima karyawan minggu ini", rupiah(total["net"]), hero=True)
    st.write("")
    _metrics(
        [
            ("Total gaji", rupiah(total["wage"])),
            ("Kasbon minggu ini", rupiah(total["kasbon"])),
            ("Dibayar", f'{total["paid_count"]} dari {total["rows"]} karyawan'),
            ("Gaji minggu", labels[chosen_start]),
        ]
    )
    if total["carry_in"]:
        st.info(
            f"Ada **{rupiah(total['carry_in'])}** sisa kasbon minggu sebelumnya yang ikut dipotong "
            "pada minggu ini, jadi kasbon yang melebihi gaji benar-benar terbawa ke minggu berikutnya."
        )
    if total["carry_out"]:
        st.warning(
            f'Sisa kasbon {rupiah(total["carry_out"])} masih melebihi gaji minggu ini. '
            "Sisanya otomatis dipotong pada minggu berikutnya."
        )

    if rows:
        st.success(slip_status_text(rows))
    else:
        st.info(slip_status_text(rows))

    st.divider()
    st.subheader("1. Tabel slip gaji")
    if not rows:
        st.write("Belum ada jam kerja tercatat pada minggu ini.")
    else:
        table = [
            {
                "Karyawan": item["name"],
                "Hari kerja": item["days"],
                "Jam kerja": _hours(item["minutes"]),
                "Gaji": rupiah(item["wage"]),
                "Kasbon minggu ini": rupiah(item["kasbon"]) if item["kasbon"] else "—",
                "Sisa minggu lalu": rupiah(item["carry_in"]) if item["carry_in"] else "—",
                "Diterima": rupiah(item["net"]),
                "Status": item["status"],
                "Dibayar pada": item["paid_at"] or "—",
                "Catatan": item["note"] or "—",
            }
            for item in rows
        ]
        table.append(
            {
                "Karyawan": "TOTAL",
                "Hari kerja": total["days"],
                "Jam kerja": _hours(total["minutes"]),
                "Gaji": rupiah(total["wage"]),
                "Kasbon minggu ini": rupiah(total["kasbon"]) if total["kasbon"] else "—",
                "Sisa minggu lalu": rupiah(total["carry_in"]) if total["carry_in"] else "—",
                "Diterima": rupiah(total["net"]),
                "Status": f'{total["paid_count"]} dari {total["rows"]} dibayar',
                "Dibayar pada": "—",
                "Catatan": "—",
            }
        )
        st.dataframe(table, hide_index=True)
        if total["carry_out"]:
            st.caption(
                f'Sisa kasbon yang belum terpotong: **{rupiah(total["carry_out"])}**. Sisa ini otomatis '
                "ikut dipotong pada minggu berikutnya."
            )

    st.divider()
    st.subheader("2. Tandai gaji sudah dibayar")
    if not rows:
        st.write("Belum ada karyawan yang bisa ditandai pada minggu ini.")
    else:
        outstanding = [item for item in rows if not item["paid"]]
        if outstanding:
            st.caption(
                "Menandai satu minggu berguna untuk minggu-minggu lama yang gajinya sudah diserahkan "
                "sebelum aplikasi ini dipakai. Tanda ini **tidak pernah otomatis**: hanya tersimpan "
                "setelah Anda menekan tombolnya. Setelah ditandai, gaji dan kasbon minggu itu tidak "
                "lagi dihitung di menu Cocokkan kas."
            )
            if st.button(
                f'Tandai satu minggu ini sudah dibayar ({len(outstanding)} karyawan, '
                f'{rupiah(sum(item["net"] for item in outstanding))})',
                type="primary",
                icon=":material/done_all:",
                width="stretch",
                key="slip-week-paid",
            ):
                try:
                    for item in outstanding:
                        save_payslip(chosen_start, item["employee_id"], item["net"])
                    st.success(f'Gaji minggu {labels[chosen_start]} ditandai sudah dibayar.')
                    st.rerun()
                except (ValueError, DB_ERROR) as exc:
                    st.error(f"Tidak dapat menyimpan: {exc}")
        else:
            st.caption("Semua karyawan pada minggu ini sudah ditandai dibayar.")
            if st.button(
                f"Batalkan tanda dibayar seluruh minggu ini ({len(rows)} karyawan)",
                icon=":material/undo:",
                width="stretch",
                key="slip-week-unpaid",
            ):
                try:
                    for item in rows:
                        delete_payslip(chosen_start, item["employee_id"])
                    st.success(f'Tanda dibayar minggu {labels[chosen_start]} dibatalkan.')
                    st.rerun()
                except (ValueError, DB_ERROR) as exc:
                    st.error(f"Tidak dapat menghapus: {exc}")

        st.divider()
        options = {item["employee_id"]: item for item in rows if item["employee_id"] is not None}
        picked = st.selectbox(
            "Pilih karyawan",
            [None, *options],
            format_func=lambda value: (
                "Pilih karyawan" if value is None
                else f'{options[value]["name"]} — {rupiah(options[value]["net"])} ({options[value]["status"]})'
            ),
            key="slip-pick",
        )
        if picked is not None:
            item = options[picked]
            note = st.text_input(
                "Catatan pembayaran (opsional)",
                value=item["note"],
                placeholder="Contoh: dibayar tunai hari Minggu",
                key="slip-note",
            )
            left, right = st.columns(2)
            with left:
                if st.button(
                    "Tandai sudah dibayar",
                    type="primary",
                    icon=":material/task_alt:",
                    width="stretch",
                    disabled=item["paid"],
                ):
                    try:
                        save_payslip(chosen_start, picked, item["net"], note)
                        st.success(f'Gaji {item["name"]} ditandai sudah dibayar.')
                        st.rerun()
                    except (ValueError, DB_ERROR) as exc:
                        st.error(f"Tidak dapat menyimpan: {exc}")
            with right:
                if st.button(
                    "Batalkan tanda dibayar",
                    icon=":material/undo:",
                    width="stretch",
                    disabled=not item["paid"],
                ):
                    try:
                        delete_payslip(chosen_start, picked)
                        st.success(f'Tanda dibayar {item["name"]} dibatalkan.')
                        st.rerun()
                    except (ValueError, DB_ERROR) as exc:
                        st.error(f"Tidak dapat menghapus: {exc}")
            st.caption(
                f'Nominal yang dicatat: **{rupiah(item["net"])}**'
                + (f' (gaji {rupiah(item["wage"])} − kasbon {rupiah(item["kasbon"])})' if item["kasbon"] else "")
                + ". Menandai dibayar hanya menyimpan bukti, tidak mengubah saldo kas."
            )

    st.divider()
    st.subheader("3. Kasbon karyawan")
    st.caption(
        "Kasbon adalah uang yang diambil karyawan lebih dahulu. Nominalnya dipotong dari gaji minggu "
        "tempat tanggal kasbon berada. Kasbon tidak dicatat sebagai pengeluaran, jadi saldo kas tidak "
        "berkurang dua kali."
    )
    with st.form("kasbon-new"):
        left, middle, right = st.columns(3)
        with left:
            kasbon_date = st.date_input(
                "Tanggal kasbon",
                value=date.fromisoformat(week["start"]),
                min_value=date(2026, 12, 6),
                key="kasbon-date",
            )
        with middle:
            kasbon_person = st.selectbox(
                "Karyawan",
                [row["id"] for row in people],
                format_func=lambda value: next(
                    (row["name"] for row in people if row["id"] == value), str(value)
                ),
                key="kasbon-person",
            )
        with right:
            kasbon_amount = st.number_input(
                "Nominal (Rp)", min_value=1, step=10000, value=50000, key="kasbon-amount"
            )
        kasbon_note = st.text_input(
            "Keterangan (opsional)", placeholder="Contoh: buat sekolah anak", key="kasbon-note"
        )
        if st.form_submit_button("Tambah kasbon", type="primary", icon=":material/add:", width="stretch"):
            try:
                save_kasbon(kasbon_date.isoformat(), kasbon_person, int(kasbon_amount), kasbon_note)
                st.success("Kasbon dicatat.")
                st.rerun()
            except (ValueError, DB_ERROR) as exc:
                st.error(f"Tidak dapat menyimpan: {exc}")

    if week_kasbon:
        st.markdown(f"**Kasbon pada minggu ini ({labels[chosen_start]})**")
        st.dataframe(
            [
                {
                    "Tanggal": item["label"],
                    "Karyawan": next(
                        (row["name"] for row in people if row["id"] == item["employee_id"]),
                        f'#{item["employee_id"]}',
                    ),
                    "Nominal": rupiah(item["amount"]),
                    "Keterangan": item["note"] or "—",
                }
                for item in week_kasbon
            ],
            hide_index=True,
        )
    else:
        st.write("Tidak ada kasbon pada minggu ini.")

    if all_kasbon:
        with st.expander("Riwayat kasbon dan hapus yang salah isi"):
            st.dataframe(
                [
                    {
                        "Tanggal": human_date(row["date"]),
                        "Karyawan": next(
                            (person["name"] for person in people if person["id"] == row["employee_id"]),
                            f'#{row["employee_id"]}',
                        ),
                        "Nominal": rupiah(row["amount"]),
                        "Keterangan": row["note"] or "—",
                        "Dicatat": row["recorded_at"],
                    }
                    for row in all_kasbon
                ],
                hide_index=True,
            )
            removal = st.selectbox(
                "Pilih kasbon yang ingin dihapus",
                [None, *[row["id"] for row in all_kasbon]],
                format_func=lambda value: (
                    "Pilih kasbon" if value is None
                    else next(
                        (
                            f'{human_date(row["date"])} — '
                            f'{next((p["name"] for p in people if p["id"] == row["employee_id"]), "?")} — '
                            f"{rupiah(row['amount'])}"
                            for row in all_kasbon if row["id"] == value
                        ),
                        str(value),
                    )
                ),
                key="kasbon-delete",
            )
            if st.button("Hapus kasbon ini", disabled=removal is None, icon=":material/delete:"):
                try:
                    delete_kasbon(removal)
                    st.success("Kasbon dihapus.")
                    st.rerun()
                except (ValueError, DB_ERROR) as exc:
                    st.error(f"Tidak dapat menghapus: {exc}")

            summary = kasbon_summary(all_kasbon)
            if summary:
                st.markdown("**Total kasbon per karyawan (semua tanggal)**")
                st.dataframe(
                    [
                        {
                            "Karyawan": next(
                                (person["name"] for person in people if person["id"] == item["employee_id"]),
                                f'#{item["employee_id"]}',
                            ),
                            "Jumlah kasbon": item["count"],
                            "Total": rupiah(item["amount"]),
                            "Terakhir": human_date(item["last"]),
                        }
                        for item in summary
                    ],
                    hide_index=True,
                )

    st.divider()
    st.subheader("4. Slip siap disalin atau dicetak")
    if not rows:
        st.write("Belum ada slip untuk minggu ini.")
    else:
        picked_slip = st.selectbox(
            "Pilih slip",
            [item["employee_id"] for item in rows if item["employee_id"] is not None],
            format_func=lambda value: next(
                (item["name"] for item in rows if item["employee_id"] == value), str(value)
            ),
            key="slip-print",
        )
        slip_row = next(item for item in rows if item["employee_id"] == picked_slip)
        text = slip_text(week, slip_row)
        st.code(text, language=None)
        st.download_button(
            f'Unduh slip {slip_row["name"]}.txt',
            data=text.encode("utf-8"),
            file_name=f'slip-{chosen_start}-{slip_row["name"].lower()}.txt',
            mime="text/plain",
        )

    st.divider()
    st.subheader("5. Ringkasan siap kirim ke WhatsApp")
    st.caption(
        "Teks di bawah sudah rapi untuk ditempel ke WhatsApp. Angkanya sama dengan menu Rekap; "
        "tidak ada perhitungan baru."
    )
    summary_text = week_summary_from_report(
        report, chosen_start, people, all_kasbon, all_slips
    )
    if not summary_text:
        st.info("Belum ada data untuk minggu ini.")
    else:
        st.text_area("Ringkasan mingguan", value=summary_text, height=300, key="wa-text")
        left, right = st.columns(2)
        with left:
            st.download_button(
                "Unduh ringkasan (.txt)",
                data=summary_text.encode("utf-8"),
                file_name=f"ringkasan-{chosen_start}.txt",
                mime="text/plain",
                width="stretch",
            )
        with right:
            with st.popover("Rincian harian", width="stretch"):
                lines = summary_day_lines(week)
                if lines:
                    st.code("\n".join(lines), language=None)
                else:
                    st.write("Belum ada hari dengan data pada minggu ini.")

    st.caption(
        "Slip dan kasbon hanya catatan pembayaran. Perhitungan gaji, buku kas, dan saldo berjalan "
        "tetap mengikuti aturan tahap 4."
    )
    st.stop()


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

if page == "Pengingat":
    st.header("Pengingat dan backup otomatis")
    st.caption(
        "Periksa tanggal yang belum diisi, tandai hari toko libur, dan atur backup otomatis "
        "ke folder Google Drive pilihan Anda."
    )

    st.subheader("1. Tanggal yang belum diisi")
    reminder = missing_dates()
    if not reminder:
        st.success("Semua tanggal sejak 6 Desember 2026 sampai hari ini sudah terisi atau ditandai libur.")
    else:
        st.warning(reminder_text(reminder))
        st.dataframe(
            [{"Tanggal": row["label"], "Hari": row["day"], "Catatan": row["note"]} for row in reminder],
            hide_index=True,
        )
        with st.expander("Tandai satu tanggal sebagai toko libur"):
            options = {row["date"]: row["label"] for row in reminder}
            picked = st.selectbox(
                "Tanggal", [None, *options], format_func=lambda value: options.get(value, "Pilih tanggal"),
                key="closed-pick",
            )
            closed_note = st.text_input("Catatan libur (opsional)", key="closed-note", placeholder="Contoh: tutup karena listrik mati")
            if st.button("Tandai toko libur", disabled=picked is None):
                try:
                    save_day_note(picked, True, closed_note)
                    st.success(f"{options[picked]} ditandai libur dan tidak lagi dihitung sebagai tanggal tertinggal.")
                    st.rerun()
                except DB_ERROR as exc:
                    st.error(f"Tidak dapat menyimpan: {exc}")

    closed = closed_dates()
    if closed:
        st.caption("Tanggal yang sudah ditandai libur")
        st.dataframe(
            [{"Tanggal": row["label"], "Catatan": row["note"]} for row in closed],
            hide_index=True,
        )
        with st.expander("Batalkan tanda libur"):
            options = {row["date"]: row["label"] for row in closed}
            picked = st.selectbox(
                "Tanggal", [None, *options], format_func=lambda value: options.get(value, "Pilih tanggal"),
                key="reopen-pick",
            )
            if st.button("Buka kembali tanggal ini", disabled=picked is None):
                try:
                    save_day_note(picked, False, "")
                    st.success("Tanda libur dibatalkan; tanggal ini kembali diingatkan bila masih kosong.")
                    st.rerun()
                except DB_ERROR as exc:
                    st.error(f"Tidak dapat menyimpan: {exc}")

    st.divider()
    if is_postgres():
        st.subheader("2. Backup")
        st.caption(
            "Versi online tidak menyimpan backup ke folder Google Drive. Sebagai gantinya, "
            "buka menu **Unduh backup** untuk mengunduh satu berkas berisi seluruh data."
        )
        st.info("Buka menu **Unduh backup** di sidebar untuk menyimpan salinan data ke komputer Anda.")
        st.caption(f"Database aplikasi: {backend_name()}")
        st.stop()

    st.subheader("2. Backup otomatis")
    settings = load_backup_settings()
    st.caption(
        "Backup dibuat setiap kali Anda menekan Simpan data harian. Bila folder tidak tersedia, "
        "data tetap tersimpan dan muncul peringatan."
    )
    ready, reason = folder_ready(settings["folder"])
    with st.form("backup-settings"):
        enabled = st.checkbox("Aktifkan backup otomatis", value=settings["enabled"])
        folder = st.text_input("Folder tujuan backup", value=str(settings["folder"]))
        keep = st.number_input(
            "Jumlah backup yang disimpan", min_value=1, max_value=365, step=1, value=int(settings["keep"])
        )
        if st.form_submit_button("Simpan pengaturan backup", type="primary", icon=":material/save:"):
            try:
                save_backup_settings(enabled, folder, int(keep))
                st.success("Pengaturan backup tersimpan.")
                st.rerun()
            except ValueError as exc:
                st.error(f"Pengaturan tidak disimpan: {exc}")

    if ready:
        st.success(f"Folder backup siap dipakai: {settings['folder']}")
    else:
        st.warning(
            f"{reason} Periksa apakah Google Drive sedang aktif, lalu perbaiki alamat foldernya di atas. "
            f"Contoh alamat standar: {BACKUP_FOLDER_DEFAULT}"
        )

    if st.button("Buat backup sekarang", icon=":material/cloud_upload:"):
        ok, message = run_auto_backup()
        if ok:
            st.success(message)
        else:
            st.warning(message)

    with st.expander("Cara memulihkan dari folder backup"):
        st.markdown(
            f"1. Tutup aplikasi supaya tidak ada data yang sedang ditulis.\n"
            f"2. Buka folder backup, misalnya `{settings['folder']}`.\n"
            "3. Pilih berkas `laundry-YYYYMMDD-HHMMSS.sqlite3` sesuai waktu yang diinginkan.\n"
            f"4. Salin berkas itu ke folder `data` di dalam folder aplikasi, "
            f"lalu ubah namanya menjadi `laundry.sqlite3` (simpan dulu berkas lama bila perlu).\n"
            "5. Jalankan ulang aplikasi; data kembali seperti saat backup dibuat.\n\n"
            f"Folder ini menyimpan maksimal {settings['keep']} backup terbaru; berkas terlama "
            "dihapus otomatis saat backup baru dibuat."
        )
    st.caption(f"Database aplikasi: {DATABASE_PATH}")
    st.stop()

if page == "Ekspor & backup":
    st.header("Ekspor dan backup")
    st.caption(
        "Unduh rekap sebagai berkas Excel, atau buat cadangan database manual. "
        "Berkas Excel dibuat baru untuk diunduh; berkas Excel asli tidak diubah."
    )

    st.subheader("1. Unduh rekap ke Excel")
    report = build_report()
    weeks = report["weeks"]
    if not weeks:
        st.info("Belum ada data untuk diekspor. Tambahkan data harian atau impor Excel terlebih dahulu.")
    else:
        labels = {week["start"]: week_label(week) for week in weeks}
        choice = st.selectbox(
            "Pilih isi berkas",
            ["semua", *labels],
            format_func=lambda value: "Semua data" if value == "semua" else f"Minggu {labels[value]}",
            key="export-week",
        )
        chosen = weeks if choice == "semua" else [week for week in weeks if week["start"] == choice]
        cash = sum(day["cash"] for week in chosen for day in week["days"])
        wage_total = sum(day["wage"] for week in chosen for day in week["days"])
        shopping = sum(day["shopping"] for week in chosen for day in week["days"])
        _metrics(
            [
                ("Jumlah hari", f"{sum(len(week['days']) for week in chosen)}"),
                ("Omzet cash", rupiah(cash)),
                ("Total gaji", rupiah(wage_total)),
                ("Total belanja", rupiah(shopping)),
            ]
        )
        title = "Rekap laundry semua data" if choice == "semua" else f"Rekap laundry minggu {labels[choice]}"
        name = "rekap-laundry-semua.xlsx" if choice == "semua" else f"rekap-laundry-{choice}.xlsx"
        st.download_button(
            "Unduh rekap Excel",
            data=build_workbook(chosen, title=title),
            file_name=name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
        )
        st.caption("Berkas berisi lembar Ringkasan mingguan, Rincian harian, Gaji per karyawan, dan Keterangan.")

    st.divider()
    st.subheader("2. Backup database manual")
    st.caption(
        f"Database aplikasi: {DATABASE_PATH}. Cadangan disimpan di subfolder backup "
        "di sebelah database, dengan nama laundry-YYYYMMDD-HHMMSS.sqlite3."
    )
    if st.button("Buat backup sekarang"):
        try:
            target = backup_database()
        except OSError as exc:
            st.error(f"Backup gagal dibuat: {exc}")
        else:
            st.success(f"Backup dibuat: {target}")
            st.session_state["last-backup"] = str(target)
    if "last-backup" in st.session_state:
        st.info(f"Backup terakhir: {st.session_state['last-backup']}")
    with st.expander("Cara memulihkan backup"):
        st.markdown(
            "1. Tutup aplikasi supaya tidak ada data yang sedang ditulis.\n"
            "2. Buka folder `data` di dalam folder aplikasi.\n"
            "3. Ganti nama `laundry.sqlite3` menjadi `laundry-lama.sqlite3` sebagai simpanan.\n"
            "4. Salin berkas cadangan dari folder `data/backup` ke folder `data`, "
            "lalu ubah namanya menjadi `laundry.sqlite3`.\n"
            "5. Jalankan ulang aplikasi; data akan kembali seperti saat backup dibuat.\n\n"
            "Catatan: impor Excel juga membuat backup otomatis sebelum menyimpan, "
            "jadi cadangan lama tetap tersedia bila perlu kembali ke kondisi sebelumnya."
        )
    st.stop()

if page == "Unduh backup":
    st.header("Unduh backup lengkap")
    st.caption(
        "Unduh satu berkas berisi seluruh data usaha. Berkas ini bisa dipakai untuk memulihkan "
        "data kapan saja, jadi simpanlah di dua tempat berbeda."
    )
    st.info(
        "Versi online tidak menyimpan backup otomatis ke folder Google Drive. "
        "Gunakan tombol di bawah ini secara berkala, misalnya setiap akhir minggu."
    )
    if st.button("Siapkan berkas backup", type="primary", icon=":material/cloud_download:"):
        with st.spinner("Menyiapkan berkas backup..."):
            try:
                data, name, summary = build_backup()
            except Exception as exc:
                st.error(f"Backup gagal dibuat: {exc}")
            else:
                st.session_state["backup-data"] = data
                st.session_state["backup-name"] = name
                st.session_state["backup-summary"] = summary
    if "backup-data" in st.session_state:
        summary = st.session_state["backup-summary"]
        _metrics(
            [
                ("Jumlah hari data", f"{summary['hari']}"),
                ("Omzet cash", rupiah(summary["omzet_cash"])),
                ("Total belanja", rupiah(summary["belanja"])),
                ("Ukuran berkas", f"{summary['ukuran'] / 1024:.0f} KB"),
            ]
        )
        st.download_button(
            "Unduh berkas backup",
            data=st.session_state["backup-data"],
            file_name=st.session_state["backup-name"],
            mime="application/octet-stream",
            type="primary",
            icon=":material/download:",
        )
        st.caption(
            "Isi berkas: seluruh karyawan, omzet harian, belanja, absensi, slip gaji, kasbon, "
            "biaya rutin, riwayat cocokkan kas, dan catatan tanggal."
        )
    with st.expander("Cara memulihkan dari berkas backup", expanded=True):
        st.markdown(restore_instructions())
    st.stop()

if page == "Impor data lokal":
    st.header("Impor data lokal")
    st.caption(
        "Pindahkan data dari komputer ke versi online. Berkas yang diunggah adalah hasil "
        "backup aplikasi lokal, yaitu berkas `laundry-YYYYMMDD-HHMMSS.sqlite3` atau "
        "`laundry.sqlite3`."
    )
    st.info(
        "Langkahnya: unggah berkas, periksa pratinjau berapa baris yang akan masuk, "
        "lalu simpan. Data yang sudah ada tidak akan digandakan."
    )
    uploaded = st.file_uploader("Berkas database lokal", type=["sqlite3", "sqlite", "db"])
    if uploaded is not None:
        try:
            payload = uploaded.getvalue()
        except Exception as exc:
            payload = None
            st.error(f"Berkas tidak dapat dibaca: {exc}")
        if payload:
            handle = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
            try:
                handle.write(payload)
                handle.close()
                rows = read_source(Path(handle.name))
            except Exception as exc:
                rows = None
                st.error(f"Berkas bukan database aplikasi: {exc}")
            finally:
                try:
                    handle.close()
                except Exception:
                    pass
                try:
                    Path(handle.name).unlink()
                except OSError:
                    pass
            if rows is not None:
                st.session_state["import-rows"] = rows

    rows = st.session_state.get("import-rows")
    if rows is not None:
        st.divider()
        st.subheader("1. Pratinjau")
        try:
            checks = preview_online(rows)
        except Exception as exc:
            checks = None
            st.error(f"Tidak dapat membaca isi database online: {exc}")
        if checks:
            st.dataframe(
                [
                    {
                        "Data": row["label"],
                        "Di berkas": row["local"],
                        "Sudah ada online": row["online"],
                        "Akan ditambahkan": row["new"],
                        "Dilewati": row["skipped"],
                    }
                    for row in checks
                ],
                hide_index=True,
            )
            akan = sum(row["new"] for row in checks)
            if akan == 0:
                st.success("Semua data di berkas ini sudah ada di versi online. Tidak ada yang perlu ditambahkan.")
            else:
                st.warning(f"Akan ditambahkan {akan} baris baru. Data yang sudah ada tidak diubah.")
                st.divider()
                st.subheader("2. Simpan ke versi online")
                confirm = st.checkbox(
                    "Saya sudah memeriksa pratinjau di atas dan ingin menyimpan data ini.",
                    key="import-confirm",
                )
                if st.button("Simpan data", type="primary", disabled=not confirm, icon=":material/save:"):
                    try:
                        with st.spinner("Menyimpan data..."):
                            result = apply_online_import(rows)
                    except Exception as exc:
                        st.error(f"Data tidak tersimpan: {exc}")
                    else:
                        masuk = sum(result["inserted"].values())
                        st.success(f"Selesai. {masuk} baris baru tersimpan.")
                        st.session_state["import-source"] = rows
                        st.session_state.pop("import-rows", None)
                        st.rerun()
        if st.button("Batalkan berkas ini"):
            st.session_state.pop("import-rows", None)
            st.rerun()

    sumber = st.session_state.get("import-source")
    if sumber is not None:
        st.divider()
        st.subheader("2. Pencocokan angka")
        st.caption(
            "Angka versi online dibandingkan dengan berkas lokal yang diunggah. "
            "Semua baris sebaiknya bertanda sama."
        )
        try:
            baris = reconcile(sumber)
        except Exception as exc:
            baris = None
            st.error(f"Tidak dapat membandingkan angka: {exc}")
        if baris:
            st.dataframe(
                [
                    {
                        "Angka": row["label"],
                        "Berkas lokal": row["local"],
                        "Versi online": row["online"],
                        "Sama": "ya" if row["match"] else "belum sama",
                    }
                    for row in baris
                ],
                hide_index=True,
            )
            if all(row["match"] for row in baris):
                st.success("Seluruh angka sudah sama antara versi lokal dan versi online.")
            else:
                st.warning(
                    "Ada angka yang belum sama. Biasanya karena data baru ditambahkan setelah "
                    "berkas backup dibuat. Unggah berkas yang lebih baru bila perlu."
                )
        if st.button("Selesai, bersihkan berkas unggahan"):
            st.session_state.pop("import-source", None)
            st.rerun()
    st.stop()

if page == "Karyawan":
    st.header("Karyawan")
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
            except (ValueError, DB_ERROR) as exc:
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
        with st.container(key="group-omzet"):
            st.subheader("Omzet")
            st.caption("Isi omzet yang benar-benar diterima pada tanggal ini.")
            cash = st.number_input("Omzet cash (Rp)", min_value=0, step=1000, value=entry["cash"] if entry else 0)
            transfer = st.number_input("Omzet transfer (Rp)", min_value=0, step=1000, value=entry["transfer"] if entry else 0)
        with st.container(key="group-belanja"):
            st.subheader("Belanja")
            st.caption(
                "Ketik langsung di tabel. Tambahkan baris lewat tanda + di bawah tabel, hapus lewat tanda tempat sampah. "
                "Kosongkan bila tidak ada belanja."
            )
            saved_categories = [split_category(row["description"]) for row in saved_expenses]
            expense_data = pd.DataFrame(
                {
                    "kategori": pd.Series([item[0] for item in saved_categories], dtype="string"),
                    "amount": pd.Series([row["amount"] for row in saved_expenses], dtype="Int64"),
                }
            )
            edited = st.data_editor(
                expense_data,
                num_rows="dynamic",
                hide_index=True,
                key=f"expenses-{date_key}",
                column_config={
                    "kategori": st.column_config.SelectboxColumn("Keterangan", options=list(BELANJA_CHOICES), required=False),
                    "amount": st.column_config.NumberColumn("Nominal (Rp)", min_value=1, step=1, format="%d"),
                },
                alt="Daftar belanja",
            )
            belanja_total = int(pd.to_numeric(edited["amount"], errors="coerce").fillna(0).sum())
            st.metric("Total belanja hari ini", rupiah(belanja_total), border=True)
            custom_default = next(
                (text for (category, text) in saved_categories if category == BELANJA_CUSTOM and text),
                "",
            )
            belanja_custom = st.text_input(
                "Keterangan lain (isi bila memilih Lainnya)",
                value=custom_default,
                key=f"expense-custom-{date_key}",
                placeholder="Contoh: Sabun dan pewangi",
            )
        with st.container(key="group-jam"):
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
        st.write("")
        with st.container(key="save-daily"):
            submitted = st.form_submit_button("Simpan data harian", type="primary", icon=":material/save:", width="stretch")
    if submitted:
        try:
            expense_rows = []
            for _, row in edited.iterrows():
                category = "" if pd.isna(row["kategori"]) else str(row["kategori"]).strip()
                amount = row["amount"]
                if not category and pd.isna(amount):
                    continue
                if not category or category not in BELANJA_CHOICES:
                    raise ValueError("Setiap belanja harus memiliki keterangan dari daftar yang tersedia.")
                if pd.isna(amount) or amount <= 0 or int(amount) != amount:
                    raise ValueError("Setiap belanja harus memiliki nominal rupiah bulat positif.")
                description = join_category(category, belanja_custom)
                if not description:
                    raise ValueError("Isi keterangan lain untuk baris belanja yang memilih Lainnya.")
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
            ok, message = run_auto_backup()
            if ok:
                st.info(message)
            elif load_backup_settings()["enabled"]:
                st.warning(f"Backup otomatis: {message}")
        except (ValueError, DB_ERROR) as exc:
            st.error(f"Data tidak disimpan: {exc}")
    st.caption("Perhitungan gaji dan buku kas tersedia di menu Rekap; impor Excel di menu Impor Excel; ekspor dan backup di menu Ekspor & backup.")
    st.caption("Pengaturan backup otomatis dan pengingat tanggal ada di menu Pengingat.")
