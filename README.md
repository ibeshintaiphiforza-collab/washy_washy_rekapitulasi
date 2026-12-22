# Rekap laundry

Tahap 4 menyediakan pengaturan karyawan, input harian, serta perhitungan gaji dan buku kas. Tahap 5 menambahkan tampilan rekap per minggu pada menu **Rekap**, tahap 6 menambahkan menu **Impor Excel**, dan tahap 7 menambahkan menu **Ekspor & backup**.

## Tampilan

Tampilan memakai tema gelap biru tua dengan aksen cyan dan ungu. Pengaturannya ada di `.streamlit/config.toml` (warna, huruf, dan ukuran) ditambah CSS di dalam `streamlit_app.py`. Semua itu hanya mengatur tampilan; perhitungan, database, impor, dan ekspor tidak berubah.

Menu di sidebar berupa tombol besar berikon: **Rekap**, **Input harian**, **Karyawan**, **Impor Excel**, dan **Ekspor & backup**. Menu yang sedang dibuka menyala. Halaman **Rekap** menampilkan saldo berjalan paling menonjol, kartu ringkasan, grafik interaktif, dan tabel. Halaman **Input harian** mengelompokkan omzet, belanja, dan jam kerja.

Setelah mengubah `.streamlit/config.toml` atau berkas Python, hentikan aplikasi dengan `Ctrl+C` lalu jalankan ulang `python -m streamlit run streamlit_app.py` agar tema baru terbaca.

## Cara mencoba di Windows

1. Pasang Python jika belum tersedia, lalu buka terminal di folder proyek ini.
2. Jalankan `python -m pip install -r requirements.txt`.
3. Jalankan `python -m streamlit run streamlit_app.py`. Buka alamat lokal yang ditampilkan di terminal jika browser tidak terbuka otomatis.
4. Buka **Karyawan**, tambahkan nama dan tarif, lalu simpan. Pilih karyawan untuk mengubah nama, tarif, atau status aktif.
5. Buka **Input harian**, pilih tanggal, isi omzet dan belanja, lalu isi kedua jam kerja atau kosongkan keduanya untuk libur. Konfirmasi jika jam pulang lebih awal daripada jam datang. Simpan dan pilih tanggal itu kembali untuk memeriksa data. Menyimpan ulang mengganti data tanggal tersebut. Tabel belanja bisa diketik langsung: pilih keterangan dari daftar **Belanja**, **Listrik**, **Makan**, **Rokok**, **Gaji (Ongkos)**, atau **Lainnya** yang diisi sendiri, isi nominalnya, lalu tambah atau hapus baris sesuai kebutuhan. Total belanja hari itu langsung tampil di bawah tabel.
6. Buka **Rekap** untuk memilih minggu (Minggu–Sabtu) dan melihat ringkasan omzet cash, transfer, gaji, belanja, saldo minggu, saldo berjalan, dan transfer belum dibukukan, lengkap dengan tabel harian, gaji per karyawan, dan grafik omzet dibanding pengeluaran. Gaji dihitung dari jam kerja dikali tarif per jam (dibulatkan ke rupiah terdekat). Sebelum Sabtu, omzet transfer ditampilkan sebagai `Transfer belum dibukukan` dan belum menambah saldo kas. Tabel gaji berisi satu baris per karyawan untuk periode yang dipilih, ditutup baris `TOTAL`; nominal negatif ditulis seperti `-Rp146.500`.
7. Buka **Impor Excel** untuk memuat rekap lama dari berkas Excel. Unggah berkas, periksa pratinjau beserta masalah yang ditemukan, lalu tekan tombol konfirmasi untuk menyimpan. Data baru tidak disimpan sebelum tombol itu ditekan.
8. Buka **Ekspor & backup** untuk mengunduh rekap sebagai berkas Excel baru (satu minggu atau semua data) atau membuat cadangan database manual.
9. Database lokal tersimpan di `data\laundry.sqlite3`. Untuk menghentikan aplikasi, kembali ke terminal dan tekan `Ctrl+C`.

## Menu Impor Excel

Sumber data yang dibaca (berkas Excel tidak pernah diubah):

- **CASHatauTF** — kolom TANGGAL, CASH, dan TF untuk omzet cash dan transfer harian. Tanggal yang belum terisi dilewati dan dicatat pada daftar masalah.
- **GAJI** — kolom TANGGAL, NAMA, DATANG, dan PULANG untuk jam kerja. `00:00` pada kedua jam berarti libur. Kolom dan baris total diabaikan, dan nama yang tercatat dua kali pada tanggal yang sama dilewati.
- **Lembar berawalan `MINGGU `** — baris `OUTCOME` selain transaksi yang persis `GAJI` dianggap belanja, termasuk `GAJI (ONGKOS)`. Transaksi `OMZET` di buku kas tidak diimpor karena omzet sudah dibaca dari `CASHatauTF`.

Perilaku impor:

- Gaji dihitung ulang dari jam kerja dan tarif karyawan, bukan dari kolom gaji Excel. Selisih dengan angka Excel dilaporkan sebagai catatan.
- Tanggal yang sudah ada di database ditandai dan dilewati secara bawaan. Pilih tanggal pada kotak **Ganti data tanggal yang sudah ada** bila ingin menimpanya.
- Nama karyawan yang sudah ada dipakai kembali; karyawan baru dibuat dengan tarif awal Rp6.000 per jam dan dapat diubah di menu **Karyawan**.
- Database dicadangkan lebih dahulu ke `data\backup\` sebelum penyimpanan, dan lokasi cadangan ditampilkan setelah impor selesai.
- Mengimpor ulang berkas yang sama tidak menggandakan data.

## Menu Ekspor & backup

- **Unduh rekap Excel** membuat berkas Excel baru berisi lembar `Ringkasan mingguan`, `Rincian harian`, `Gaji per karyawan`, dan `Keterangan`. Pilih satu minggu atau semua data. Berkas dibuat di memori lalu diunduh, jadi berkas Excel asli pemilik tidak pernah disentuh.
- **Buat backup sekarang** menyalin database ke `data\backup\laundry-YYYYMMDD-HHMMSS.sqlite3` tanpa mengubah database aslinya. Impor Excel juga membuat cadangan dengan cara yang sama sebelum menyimpan.
- **Cara memulihkan backup**: tutup aplikasi, ganti nama `data\laundry.sqlite3` menjadi `laundry-lama.sqlite3`, salin berkas cadangan dari `data\backup\` ke `data\` dan ubah namanya menjadi `laundry.sqlite3`, lalu jalankan ulang aplikasi.

Jalankan `python -m unittest test_database` untuk menguji penyimpanan, inisialisasi ulang, perhitungan gaji/buku kas, ringkasan mingguan, ekspor Excel, backup, serta aturan impor Excel. File Excel, database, dan berkas rahasia diabaikan oleh Git; `.gitignore` tidak melindungi file yang sudah terlanjur terlacak dan bukan pengganti backup atau pengamanan akses.