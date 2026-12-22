"""Pilihan keterangan belanja untuk halaman Input harian.

Modul ini hanya mengatur pilihan pada formulir. Aturan perhitungan tahap 4 dan
susunan database tidak diubah: keterangan belanja tetap disimpan sebagai satu
teks pada kolom ``description`` tabel ``expenses``.

Keterangan lama hasil impor Excel dipetakan ke pilihan yang setara supaya data
lama tetap muncul saat tanggalnya dibuka. Teks yang tidak dikenali tetap
ditampilkan apa adanya lewat pilihan ``Lainnya``.
"""

from __future__ import annotations

CATEGORIES = ("Belanja", "Listrik", "Makan", "Rokok", "Gaji (Ongkos)")
CUSTOM = "Lainnya"
CHOICES = (*CATEGORIES, CUSTOM)

# Pemetaan keterangan lama dari lembar MINGGU pada berkas Excel.
_ALIASES = {
    "belanja": "Belanja",
    "belanja (listrik)": "Listrik",
    "listrik": "Listrik",
    "belanja (makan)": "Makan",
    "makan": "Makan",
    "belanja (rokok)": "Rokok",
    "rokok": "Rokok",
    "gaji (ongkos)": "Gaji (Ongkos)",
}


def split_category(description: str) -> tuple[str, str]:
    """Pisahkan keterangan tersimpan menjadi pilihan dan teks bebas."""
    text = (description or "").strip()
    category = _ALIASES.get(text.casefold())
    if category is not None:
        return category, ""
    return CUSTOM, text


def join_category(category: str, custom: str = "") -> str:
    """Gabungkan pilihan dan teks bebas menjadi keterangan yang disimpan."""
    if category == CUSTOM:
        return (custom or "").strip()
    return (category or "").strip()
