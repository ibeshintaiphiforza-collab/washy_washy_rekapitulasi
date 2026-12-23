"""Pintu masuk aplikasi versi online.

Aplikasi versi online bisa dibuka siapa saja yang tahu alamatnya, jadi seluruh
data baru ditampilkan setelah pengguna memasukkan kata sandi. Kata sandi
disimpan di `st.secrets`, bukan di dalam kode dan bukan di GitHub.

Bila `app_password` belum diisi di secrets (misalnya saat dipakai di komputer
sendiri), pintu masuk ini otomatis dilewati supaya aplikasi lokal tetap
terbuka seperti semula.
"""

from __future__ import annotations

import hmac
import time

import streamlit as st

SESSION_MINUTES = 60
MAX_ATTEMPTS = 5
COOLDOWN_SECONDS = 300
_KEY_OK = "auth-ok"
_KEY_TIME = "auth-time"
_KEY_TRIES = "auth-tries"
_KEY_UNTIL = "auth-until"


def configured_password() -> str | None:
    """Kata sandi dari secrets, atau None bila belum diatur."""
    try:
        value = st.secrets.get("app_password")
    except Exception:
        value = None
    value = (value or "").strip()
    return value or None


def login_required() -> bool:
    """True bila aplikasi meminta kata sandi sebelum data ditampilkan."""
    return configured_password() is not None


def _now() -> float:
    return time.time()


def session_active(now: float | None = None) -> bool:
    """True bila pengguna masih dalam masa berlaku setelah berhasil masuk."""
    if not st.session_state.get(_KEY_OK):
        return False
    started = float(st.session_state.get(_KEY_TIME, 0))
    moment = _now() if now is None else now
    if moment - started > SESSION_MINUTES * 60:
        logout()
        return False
    return True


def cooldown_left(now: float | None = None) -> int:
    """Sisa waktu tunggu dalam detik setelah terlalu banyak percobaan gagal."""
    until = float(st.session_state.get(_KEY_UNTIL, 0))
    moment = _now() if now is None else now
    return max(0, int(round(until - moment)))


def check_password(entered: str, now: float | None = None) -> bool:
    """Periksa kata sandi; catat percobaan gagal dan masa tunggunya."""
    moment = _now() if now is None else now
    if cooldown_left(moment) > 0:
        return False
    expected = configured_password()
    if expected is None:
        return True
    if hmac.compare_digest(entered or "", expected):
        st.session_state[_KEY_OK] = True
        st.session_state[_KEY_TIME] = moment
        st.session_state[_KEY_TRIES] = 0
        st.session_state[_KEY_UNTIL] = 0
        return True
    tries = int(st.session_state.get(_KEY_TRIES, 0)) + 1
    st.session_state[_KEY_TRIES] = tries
    if tries >= MAX_ATTEMPTS:
        st.session_state[_KEY_UNTIL] = moment + COOLDOWN_SECONDS
        st.session_state[_KEY_TRIES] = 0
    return False


def logout() -> None:
    """Keluarkan pengguna dan bersihkan penanda sesi."""
    for key in (_KEY_OK, _KEY_TIME, _KEY_TRIES, _KEY_UNTIL):
        st.session_state.pop(key, None)


def render_login() -> None:
    """Tampilkan halaman kata sandi. Data belum dibaca sama sekali."""
    st.title("Washy Washy Laundry")
    st.caption("Aplikasi ini hanya untuk pemilik. Masukkan kata sandi untuk membuka data.")
    waiting = cooldown_left()
    if waiting > 0:
        st.error(f"Terlalu banyak percobaan salah. Coba lagi dalam {waiting} detik.")
    with st.form("login"):
        entered = st.text_input("Kata sandi", type="password", autocomplete="current-password")
        submitted = st.form_submit_button("Masuk", type="primary", icon=":material/lock_open:")
    if submitted:
        if waiting > 0:
            st.error(f"Masih menunggu {waiting} detik sebelum bisa mencoba lagi.")
        elif check_password(entered):
            st.rerun()
        else:
            st.error("Kata sandi salah. Periksa kembali huruf besar-kecilnya.")
    st.stop()


def require_login() -> None:
    """Hentikan halaman sebelum data dibaca bila pengguna belum masuk."""
    if not login_required():
        return
    if session_active():
        return
    render_login()
