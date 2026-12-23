# Rekap laundry

Tahap 4 menyediakan pengaturan karyawan, input harian, serta perhitungan gaji dan buku kas. Tahap 5 menambahkan tampilan rekap per minggu pada menu **Rekap**, tahap 6 menambahkan menu **Impor Excel**, tahap 7 menambahkan menu **Ekspor & backup**, dan menu **Analisis** menambahkan pembacaan data tanpa mengubah apa pun. Fitur tambahan tahap A menambahkan menu **Cocokkan kas**, menu **Pengingat**, dan backup otomatis setiap kali data harian disimpan. Tahap B menambahkan menu **Biaya rutin** untuk perkiraan laba, dan tahap C menambahkan menu **Slip gaji** beserta ringkasan mingguan siap disalin ke WhatsApp.

Versi online (Streamlit Community Cloud + Supabase Postgres) disiapkan di branch `online`. Cara memasang, memindahkan data, dan membuat backup ada di [`README-online.md`](README-online.md). Aturan perhitungannya sama persis dengan versi lokal.

## Tampilan

Tampilan memakai tema gelap biru tua dengan aksen cyan dan ungu. Pengaturannya ada di `.streamlit/config.toml` (warna, huruf, dan ukuran) ditambah CSS di dalam `streamlit_app.py`. Semua itu hanya mengatur tampilan; perhitungan, database, impor, dan ekspor tidak berubah.

Menu di sidebar berupa tombol besar berikon: **Rekap**, **Analisis**, **Slip gaji**, **Cocokkan kas**, **Biaya rutin**, **Input harian**, **Karyawan**, **Impor Excel**, **Ekspor & backup**, dan **Pengingat**. Menu yang sedang dibuka menyala. Halaman **Rekap** menampilkan saldo berjalan paling menonjol, kartu ringkasan, grafik interaktif, dan tabel. Halaman **Input harian** mengelompokkan omzet, belanja, dan jam kerja.

Setelah mengubah `.streamlit/config.toml` atau berkas Python, hentikan aplikasi dengan `Ctrl+C` lalu jalankan ulang `python -m streamlit run streamlit_app.py` agar tema baru terbaca.

## Cara mencoba di Windows

1. Pasang Python jika belum tersedia, lalu buka terminal di folder proyek ini.
2. Jalankan `python -m pip install -r requirements.txt`.
3. Jalankan `python -m streamlit run streamlit_app.py`. Buka alamat lokal yang ditampilkan di terminal jika browser tidak terbuka otomatis.
4. Buka **Karyawan**, tambahkan nama dan tarif, lalu simpan. Pilih karyawan untuk mengubah nama, tarif, atau status aktif.
5. Buka **Input harian**, pilih tanggal, isi omzet dan belanja, lalu isi kedua jam kerja atau kosongkan keduanya untuk libur. Konfirmasi jika jam pulang lebih awal daripada jam datang. Simpan dan pilih tanggal itu kembali untuk memeriksa data. Menyimpan ulang mengganti data tanggal tersebut. Tabel belanja bisa diketik langsung: pilih keterangan dari daftar **Belanja**, **Listrik**, **Makan**, **Rokok**, **Gaji (Ongkos)**, atau **Lainnya** yang diisi sendiri, isi nominalnya, lalu tambah atau hapus baris sesuai kebutuhan. Total belanja hari itu langsung tampil di bawah tabel.
6. Buka **Rekap** untuk memilih minggu (Minggu–Sabtu) dan melihat ringkasan omzet cash, transfer, gaji, belanja, saldo minggu, saldo berjalan, dan transfer belum dibukukan, lengkap dengan tabel harian, gaji per karyawan, dan grafik omzet dibanding pengeluaran. Gaji dihitung dari jam kerja dikali tarif per jam (dibulatkan ke rupiah terdekat). Sebelum Sabtu, omzet transfer ditampilkan sebagai `Transfer belum dibukukan` dan belum menambah saldo kas. Tabel gaji berisi satu baris per karyawan untuk periode yang dipilih, ditutup baris `TOTAL`; nominal negatif ditulis seperti `-Rp146.500`.
7. Buka **Impor Excel** untuk memuat rekap lama dari berkas Excel. Unggah berkas, periksa pratinjau beserta masalah yang ditemukan, lalu tekan tombol konfirmasi untuk menyimpan. Data baru tidak disimpan sebelum tombol itu ditekan.
8. Buka **Analisis** untuk membaca data tanpa mengubah apa pun. Pilih periode **Minggu**, **Bulan**, atau **Rentang tanggal**, lalu lihat ringkasan singkat, laba usaha beserta persentasenya, perbandingan dengan periode sebelumnya yang jumlah harinya sama, rata-rata omzet per hari Minggu sampai Sabtu, hari teramai dan tersepi, belanja per kategori, porsi cash dan transfer, gaji sebagai persentase omzet, omzet per jam kerja, serta daftar hari yang pengeluarannya lebih besar daripada omzet. Laba usaha berbeda dari saldo kas karena laba menghitung seluruh transfer, sedangkan saldo kas menahan transfer yang belum dibukukan sampai hari Sabtu. Bila periode pembanding belum punya data, aplikasi mengatakannya dan tidak mengarang angka.
9. Buka **Ekspor & backup** untuk mengunduh rekap sebagai berkas Excel baru (satu minggu atau semua data) atau membuat cadangan database manual.
10. Buka **Cocokkan kas** untuk memeriksa uang fisik. Isi uang di laci dan uang laundry di rekening, lihat selisihnya beserta keadaan **Cocok**, **Lebih**, atau **Kurang**, beri catatan, lalu simpan. Riwayat pemeriksaan tampil di bawah dan bisa dihapus satu per satu.
11. Buka **Pengingat** untuk melihat tanggal yang belum diisi, menandai tanggal sebagai **toko libur**, mengubah pengaturan backup otomatis, atau membuat backup sekarang. Peringatan singkat juga muncul di halaman **Rekap**.
12. Buka **Slip gaji** untuk membuat slip gaji mingguan per karyawan. Pilih minggu (Minggu–Sabtu), lihat tabel gaji, kasbon, dan jumlah yang diterima beserta baris `TOTAL`, lalu tandai tiap karyawan dengan **Tandai sudah dibayar**. Tambahkan kasbon pada bagian **Kasbon karyawan**; nominalnya otomatis dipotong dari gaji minggu tempat tanggal kasbon berada. Slip per karyawan bisa disalin atau diunduh sebagai berkas `.txt`. Bagian **Ringkasan siap kirim ke WhatsApp** menyediakan teks polos yang siap ditempel. Gaji dibayarkan setiap hari Minggu. Menandai dibayar dan menambah kasbon **tidak mengubah saldo** karena keduanya hanya catatan pembayaran.
13. Database lokal tersimpan di `data\laundry.sqlite3`. Untuk menghentikan aplikasi, kembali ke terminal dan tekan `Ctrl+C`.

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

## Menu Analisis

- Pilihan periode **Minggu**, **Bulan**, atau **Rentang tanggal**. Menu ini hanya membaca data: tidak menyimpan, tidak mengubah aturan perhitungan, dan tidak mengubah database.
- **Laba usaha** = omzet cash + seluruh transfer - gaji - belanja, ditampilkan bersama persentasenya terhadap omzet. Angka ini berbeda dari **saldo kas** pada menu Rekap: saldo kas menahan transfer yang belum dibukukan sampai hari Sabtu, sedangkan laba usaha menghitung seluruh transfer yang sudah masuk.
- **Perbandingan periode sebelumnya** memakai rentang tepat sebelumnya dengan jumlah hari yang sama, ditampilkan dalam Rupiah dan persen. Bila periode pembanding belum punya data, aplikasi mengatakannya; persen ditulis `—` bila nilai pembandingnya nol.
- **Rata-rata omzet per hari** Minggu sampai Sabtu, hari teramai, hari tersepi, dan jumlah hari data.
- **Belanja per kategori**, **porsi cash dan transfer**, **gaji sebagai persentase omzet**, dan **omzet per jam kerja** (tidak ditampilkan bila belum ada jam kerja tercatat).
- **Daftar hari yang pengeluarannya lebih besar daripada omzet**, yaitu hari dengan gaji ditambah belanja melebihi omzet.

## Menu Ekspor & backup

- **Unduh rekap Excel** membuat berkas Excel baru berisi lembar `Ringkasan mingguan`, `Rincian harian`, `Gaji per karyawan`, dan `Keterangan`. Pilih satu minggu atau semua data. Berkas dibuat di memori lalu diunduh, jadi berkas Excel asli pemilik tidak pernah disentuh.
- **Buat backup sekarang** menyalin database ke `data\backup\laundry-YYYYMMDD-HHMMSS.sqlite3` tanpa mengubah database aslinya. Impor Excel juga membuat cadangan dengan cara yang sama sebelum menyimpan.
- **Cara memulihkan backup**: tutup aplikasi, ganti nama `data\laundry.sqlite3` menjadi `laundry-lama.sqlite3`, salin berkas cadangan dari `data\backup\` ke `data\` dan ubah namanya menjadi `laundry.sqlite3`, lalu jalankan ulang aplikasi.

## Fitur tambahan tahap A

### Menu Cocokkan kas

- Pemilik memasukkan **uang di laci** dan **uang laundry di rekening**, lalu aplikasi membandingkan jumlahnya dengan **Menurut aplikasi**.
- Angka pembanding adalah **saldo berjalan ditambah transfer yang belum dibukukan**. Transfer mingguan baru menambah saldo kas pada hari Sabtu, padahal uangnya sudah masuk rekening, sehingga uang fisik harus dibandingkan dengan saldo berjalan **plus** transfer yang belum dibukukan.
- Selisih ditampilkan sebagai **Cocok**, **Lebih**, atau **Kurang**, beserta nominalnya dan kolom catatan.
- Setiap pemeriksaan disimpan sebagai riwayat. Angka pembanding disimpan bersama hasil pemeriksaan, jadi riwayat lama tidak berubah ketika data baru masuk. Riwayat dapat dihapus satu per satu.
- Menu ini hanya membaca hasil perhitungan; aturan tahap 4 tidak diubah.

### Rincian uang fisik di menu Cocokkan kas

- Angka **Menurut aplikasi** disusun dari empat bagian yang ditampilkan terpisah, supaya mudah ditelusuri:

  `saldo berjalan + transfer belum dibukukan + gaji yang belum dibayar − kasbon yang sudah diberikan tetapi belum diperhitungkan`

- **Gaji yang belum dibayar** ditambahkan karena gaji sudah tercatat sebagai pengeluaran padahal uangnya masih ada di laci. Gaji karyawan dibayarkan **setiap hari Minggu**.
- **Kasbon** dikurangkan karena uangnya sudah keluar dari laci lebih dahulu dan belum pernah masuk buku kas.
- Setelah minggunya ditandai sudah dibayar di menu **Slip gaji**, gaji dan kasbon minggu itu tidak lagi dihitung. Tersedia tombol **Tandai satu minggu ini sudah dibayar** untuk menandai minggu-minggu lama sekaligus, dan tanda itu tidak pernah otomatis.
- **Sisa kasbon yang melebihi gaji otomatis terbawa** ke minggu berikutnya sampai tertutup, jadi bukan hanya ditampilkan.
- Ada bagian **Keadaan gaji tiap minggu** untuk melihat gaji yang belum dibayar dan kasbon pada tiap minggu.

### Menu Pengingat

- Menampilkan tanggal sejak 6 Desember 2026 yang belum punya catatan harian.
- Setiap tanggal dapat ditandai **toko libur**; tanggal itu tidak lagi dianggap tertinggal dan dapat dibuka kembali.
- Peringatan singkat muncul di halaman **Rekap** beserta tombol menuju halaman ini.

### Backup otomatis

- Setiap kali data harian disimpan, aplikasi menyalin database ke folder Google Drive pilihan pemilik dan menyimpan **30 backup terakhir**.
- Folder bawaan adalah `G:\My Drive\Washy Washy Backup`. Folder itu dibuat otomatis bila folder induknya sudah ada; bila gagal, aplikasi menampilkan peringatan dan **data tetap tersimpan**.
- Pengaturan aktif/mati, folder, dan jumlah backup yang disimpan diubah dari halaman **Pengingat**. Tombol **Buat backup sekarang** menjalankan backup manual kapan saja.
- Susunan database bertambah tabel `cash_counts` dan `day_notes`, dan `schema_version` menjadi `"3"`; tahap B menambah tabel `routine_costs` dan menaikkan `schema_version` menjadi `"4"`. Tabel lama serta aturan perhitungan tidak diubah, dan database lama otomatis mendapat tabel baru tanpa kehilangan data.

### Menu Biaya rutin

- Untuk biaya yang dibayar per bulan seperti sewa, air, detergen, dan cicilan. Isi nama, nominal per bulan, bulan mulai, dan bulan selesai (boleh dikosongkan bila terus berjalan).
- Nominal dibagi rata ke setiap hari pada bulan itu. Contoh: Rp1.550.000 pada Desember (31 hari) menjadi Rp50.000 per hari.
- Halaman ini menampilkan perkiraan bulan ini, rincian tiap biaya beserta bagian per hari, peringatan bila ada biaya yang bentrok dengan catatan Belanja, dan daftar bagian per hari.
- Biaya rutin hanya dipakai untuk **perkiraan laba** di menu **Analisis**. Biaya rutin **tidak mengurangi saldo kas**, tidak masuk ke tabel belanja, dan tidak mengubah aturan perhitungan tahap 4.
- Bila nama biaya rutin sudah muncul di catatan Belanja pada periode yang sama, biaya itu otomatis dilewati supaya tidak dihitung dua kali.

### Perkiraan laba di menu Analisis

- Bagian **Perkiraan laba setelah biaya rutin bulanan** menampilkan laba usaha, biaya rutin periode itu, perkiraan laba setelah biaya rutin, dan persentasenya terhadap omzet.
- Tabel rincian menunjukkan nominal per bulan, bagian untuk periode yang dipilih, dan alasan sebuah biaya dihitung atau dilewati.
- Ringkasan singkat di bagian atas juga menyebut perkiraan setelah biaya rutin, lengkap dengan keterangan bahwa biaya rutin hanya perkiraan analisis dan tidak mengurangi saldo kas.

### Susunan database tahap B

- Tabel baru `routine_costs`; `schema_version` menjadi `"4"`. Tabel lama dan aturan perhitungan tidak diubah, dan database lama otomatis mendapat tabel baru tanpa kehilangan data.

## Fitur tambahan tahap C

### Menu Slip gaji

- Untuk membuat slip gaji mingguan per karyawan. Pilih minggu pembukuan (Minggu–Sabtu), lalu lihat satu baris per karyawan berisi hari kerja, jam kerja, gaji, kasbon, jumlah yang diterima, dan status pembayarannya, ditutup baris `TOTAL`.
- Tombol **Tandai sudah dibayar** menyimpan bukti pembayaran beserta catatan dan waktunya. Tombol **Batalkan tanda dibayar** menghapus bukti itu. Satu karyawan hanya punya satu slip per minggu.
- Ada juga tombol **Tandai satu minggu ini sudah dibayar** yang menandai seluruh karyawan pada minggu itu sekaligus — berguna untuk minggu-minggu lama yang gajinya sudah diserahkan sebelum aplikasi ini dipakai — beserta tombol pembatalannya. Tanda ini **tidak pernah otomatis**.
- Gaji karyawan dibayarkan **setiap hari Minggu**.
- Bagian **Kasbon karyawan** mencatat uang yang diambil karyawan lebih dahulu. Kasbon dipotong dari gaji minggu tempat tanggalnya berada, jadi `Diterima = gaji − kasbon`. Bila kasbon lebih besar daripada gaji, sisanya **benar-benar terbawa** ke minggu berikutnya dan ikut dipotong di sana sampai tertutup, bukan hanya ditampilkan; jumlah yang diterima tidak pernah negatif. Kolom **Sisa minggu lalu** menunjukkan bagian yang terbawa dari minggu sebelumnya.
- Bagian **Slip siap disalin atau dicetak** menampilkan slip satu karyawan sebagai teks sederhana yang bisa disalin atau diunduh sebagai berkas `.txt`.
- Bagian **Ringkasan siap kirim ke WhatsApp** menyusun teks polos berisi omzet cash, omzet transfer, total omzet, gaji, belanja, saldo minggu, saldo berjalan, keadaan transfer, jumlah hari berisi data, dan daftar gaji per karyawan beserta kasbon dan status pembayarannya. Teks bisa disalin langsung atau diunduh sebagai berkas `.txt`, dan rincian harian tersedia lewat tombol **Rincian harian**.
- **Gaji dan kasbon tidak mengurangi saldo dua kali.** Gaji sudah menjadi pengeluaran pada perhitungan tahap 4, sehingga slip dan kasbon hanya catatan: keduanya tidak pernah masuk ke tabel belanja, tidak mengubah buku kas, dan tidak mengubah saldo mingguan maupun saldo berjalan. Test khusus membuktikan saldo berjalan tidak berubah setelah keduanya disimpan.
- Angka pada ringkasan diambil dari perhitungan yang sama dengan menu **Rekap**, jadi tidak ada perhitungan baru. Bila minggu yang dipilih tidak punya data, aplikasi mengatakannya dan tidak mengarang angka.

### Susunan database tahap C

- Tabel baru `payslips` (satu slip per karyawan per minggu) dan `kasbon`; `schema_version` menjadi `"5"`. Tabel lama dan aturan perhitungan tidak diubah, dan database lama otomatis mendapat tabel baru tanpa kehilangan data.

Jalankan `python -m unittest test_database` untuk menguji penyimpanan, inisialisasi ulang, perhitungan gaji/buku kas, ringkasan mingguan, ekspor Excel, backup, aturan impor Excel, perhitungan menu Analisis, fitur tambahan tahap A (pencocokan kas, backup otomatis, dan pengingat tanggal), fitur tambahan tahap B (biaya rutin bulanan dan perkiraan laba di menu Analisis), serta fitur tambahan tahap C (slip gaji, tanda sudah dibayar, kasbon, dan ringkasan WhatsApp), dan perbaikan Cocokkan kas (gaji belum dibayar ditambahkan, kasbon dikurangkan, serta sisa kasbon yang melebihi gaji terbawa ke minggu berikutnya). File Excel, database, dan berkas rahasia diabaikan oleh Git; `.gitignore` tidak melindungi file yang sudah terlanjur terlacak dan bukan pengganti backup atau pengamanan akses.