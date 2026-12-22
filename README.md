# Rekap laundry

Tahap 3 menyediakan pengaturan karyawan dan input harian. Impor Excel, perhitungan gaji dan buku kas, ekspor, serta backup belum tersedia.

## Cara mencoba di Windows

1. Pasang Python jika belum tersedia, lalu buka terminal di folder proyek ini.
2. Jalankan `python -m pip install -r requirements.txt`.
3. Jalankan `python -m streamlit run streamlit_app.py`. Buka alamat lokal yang ditampilkan di terminal jika browser tidak terbuka otomatis.
4. Buka **Pengaturan karyawan**, tambahkan nama dan tarif, lalu simpan. Pilih karyawan untuk mengubah nama, tarif, atau status aktif.
5. Buka **Input harian**, pilih tanggal, isi omzet dan belanja, lalu isi kedua jam kerja atau kosongkan keduanya untuk libur. Konfirmasi jika jam pulang lebih awal daripada jam datang. Simpan dan pilih tanggal itu kembali untuk memeriksa data. Menyimpan ulang mengganti data tanggal tersebut.
6. Database lokal tersimpan di `data\laundry.sqlite3`. Untuk menghentikan aplikasi, kembali ke terminal dan tekan `Ctrl+C`.

Jalankan `python -m unittest test_database` untuk menguji penyimpanan dan inisialisasi ulang. File Excel, database, dan berkas rahasia diabaikan oleh Git; `.gitignore` tidak melindungi file yang sudah terlanjur terlacak dan bukan pengganti backup atau pengamanan akses.