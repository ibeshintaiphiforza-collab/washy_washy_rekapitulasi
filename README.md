# Rekap laundry

Tahap 4 menyediakan pengaturan karyawan, input harian, serta perhitungan gaji dan buku kas pada menu **Rekap**. Tahap 6 menambahkan menu **Impor Excel** untuk memuat data historis dengan pratinjau. Ekspor Excel dan backup manual belum tersedia.

## Cara mencoba di Windows

1. Pasang Python jika belum tersedia, lalu buka terminal di folder proyek ini.
2. Jalankan `python -m pip install -r requirements.txt`.
3. Jalankan `python -m streamlit run streamlit_app.py`. Buka alamat lokal yang ditampilkan di terminal jika browser tidak terbuka otomatis.
4. Buka **Pengaturan karyawan**, tambahkan nama dan tarif, lalu simpan. Pilih karyawan untuk mengubah nama, tarif, atau status aktif.
5. Buka **Input harian**, pilih tanggal, isi omzet dan belanja, lalu isi kedua jam kerja atau kosongkan keduanya untuk libur. Konfirmasi jika jam pulang lebih awal daripada jam datang. Simpan dan pilih tanggal itu kembali untuk memeriksa data. Menyimpan ulang mengganti data tanggal tersebut.
6. Buka **Rekap** untuk melihat gaji otomatis, buku kas, transfer mingguan pada Sabtu, saldo mingguan, dan saldo berjalan. Gaji dihitung dari jam kerja dikali tarif per jam (dibulatkan ke rupiah terdekat). Sebelum Sabtu, omzet transfer ditampilkan sebagai `Transfer belum dibukukan` dan belum menambah saldo kas.
7. Buka **Impor Excel** untuk memuat rekap lama dari berkas Excel. Unggah berkas, periksa pratinjau beserta masalah yang ditemukan, lalu tekan tombol konfirmasi untuk menyimpan. Data baru tidak disimpan sebelum tombol itu ditekan.
8. Database lokal tersimpan di `data\laundry.sqlite3`. Untuk menghentikan aplikasi, kembali ke terminal dan tekan `Ctrl+C`.

## Menu Impor Excel

Sumber data yang dibaca (berkas Excel tidak pernah diubah):

- **CASHatauTF** — kolom TANGGAL, CASH, dan TF untuk omzet cash dan transfer harian. Tanggal yang belum terisi dilewati dan dicatat pada daftar masalah.
- **GAJI** — kolom TANGGAL, NAMA, DATANG, dan PULANG untuk jam kerja. `00:00` pada kedua jam berarti libur. Kolom dan baris total diabaikan, dan nama yang tercatat dua kali pada tanggal yang sama dilewati.
- **Lembar berawalan `MINGGU `** — baris `OUTCOME` selain transaksi yang persis `GAJI` dianggap belanja, termasuk `GAJI (ONGKOS)`. Transaksi `OMZET` di buku kas tidak diimpor karena omzet sudah dibaca dari `CASHatauTF`.

Perilaku impor:

- Gaji dihitung ulang dari jam kerja dan tarif karyawan, bukan dari kolom gaji Excel. Selisih dengan angka Excel dilaporkan sebagai catatan.
- Tanggal yang sudah ada di database ditandai dan dilewati secara bawaan. Pilih tanggal pada kotak **Ganti data tanggal yang sudah ada** bila ingin menimpanya.
- Nama karyawan yang sudah ada dipakai kembali; karyawan baru dibuat dengan tarif awal Rp6.000 per jam dan dapat diubah di menu Pengaturan karyawan.
- Database dicadangkan lebih dahulu ke `data\backup\` sebelum penyimpanan, dan lokasi cadangan ditampilkan setelah impor selesai.
- Mengimpor ulang berkas yang sama tidak menggandakan data.

Jalankan `python -m unittest test_database` untuk menguji penyimpanan, inisialisasi ulang, perhitungan gaji/buku kas, serta aturan impor Excel. File Excel, database, dan berkas rahasia diabaikan oleh Git; `.gitignore` tidak melindungi file yang sudah terlanjur terlacak dan bukan pengganti backup atau pengamanan akses.