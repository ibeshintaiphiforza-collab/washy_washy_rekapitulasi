# Spesifikasi dashboard rekap harian laundry

Dokumen ini mencatat kebutuhan dan keputusan pemilik. Tahap 3, tahap 4, impor Excel tahap 6, tampilan rekap tahap 5, serta ekspor dan backup tahap 7 sudah dikerjakan dan menunggu persetujuan sebelum tahap berikutnya.

## Tujuan dan teknologi

Membuat dashboard rekap harian yang mudah digunakan pemilik laundry, menggunakan Python, Streamlit, dan SQLite, dengan Excel yang diberikan sebagai referensi. Bahasa antarmuka dan penjelasan ditujukan untuk pengguna berbahasa Indonesia.

## Aturan yang sudah ditetapkan

### Input harian

- Tanggal, omzet cash, dan omzet transfer.
- Daftar belanja, masing-masing berisi keterangan dan nominal.
- Jam datang dan jam pulang untuk setiap karyawan.
- Kedua jam kosong atau `00:00` berarti libur; sediakan keterangan `libur`. Jika hanya satu jam terisi, tolak penyimpanan dan tampilkan peringatan.
- Shift melewati tengah malam dihitung seperti MOD Excel, dengan konfirmasi untuk membantu mendeteksi salah ketik.

### Gaji

- Gaji dihitung otomatis dari jam kerja dikalikan tarif per jam; tarif awal Rp6.000 per jam.
- Gaji dibulatkan ke rupiah terdekat untuk setiap karyawan setiap hari.
- Total gaji seluruh karyawan otomatis menjadi pengeluaran pada hari tersebut.
- Nama karyawan dan tarif dapat diubah melalui menu pengaturan. Perubahan tarif tidak mengubah gaji lama; perubahan nama berlaku juga pada riwayat. Karyawan yang keluar dinonaktifkan, bukan dihapus.

### Buku kas dan saldo

- Omzet cash dicatat setiap hari.
- Omzet transfer yang diinput harian dicatat dalam buku kas sebagai satu total mingguan pada hari Sabtu.
- Satu minggu pembukuan berlangsung dari Minggu sampai Sabtu, termasuk kedua hari tersebut.
- Tampilkan saldo setiap minggu, dimulai dari nol untuk masing-masing minggu, serta saldo berjalan keseluruhan yang dimulai Rp0 pada 6 Desember 2026.
- Sebelum Sabtu, transfer masuk omzet harian dan ditampilkan sebagai `Transfer belum dibukukan`, tanpa menambah saldo kas.
- Gaji dan belanja merupakan pengeluaran; omzet merupakan pemasukan.

### Privasi berkas

- Berkas Excel, database, dan secrets harus masuk aturan `.gitignore` agar tidak ikut tersimpan di Git.
- Excel referensi dibaca secara lokal dan tidak diubah atau diunggah.

## Temuan dari Excel referensi

- Ada lembar `BALANCE TOTAL` untuk buku kas keseluruhan dan lembar `MINGGU SATU`, `MINGGU DUA`, serta `MINGGU TIGA` untuk buku kas mingguan. Kolomnya mencakup hari, tanggal, pemasukan/pengeluaran, transaksi, jenis, nominal, dan saldo. Saldo dihitung berurutan dari pemasukan dan pengeluaran; lembar mingguan memulai perhitungan dari transaksi pertamanya.
- Lembar `GAJI` memuat nama, jam datang, jam pulang, jam kerja, gaji, dan total harian. Rumus jam kerja menggunakan selisih waktu dengan putaran melewati tengah malam; rumus gaji memakai Rp6.000 per jam. Perlakuan jam `00:00` dalam aplikasi mengikuti aturan pemilik di atas, bukan otomatis menyalin perilaku Excel.
- Lembar `CASHatauTF` memisahkan omzet cash dan transfer harian dan memiliki perhitungan total mingguan. Salah satu rumus total transfer mingguan yang ada hanya menjumlahkan sebagian hari pada rentang minggu tersebut. Aplikasi harus mengikuti aturan pemilik untuk total Minggu–Sabtu, bukan menyalin kekeliruan rentang itu.
- Data lama dari Excel wajib dapat diimpor mulai 6 Desember 2026, dengan pratinjau dan tanpa duplikasi saat impor ulang. Impor dikerjakan pada tahap 6.

## Aturan impor Excel (tahap 6)

- Omzet cash dan transfer harian dibaca dari lembar `CASHatauTF`; tanggal yang belum terisi dilewati dan dilaporkan.
- Jam kerja dibaca dari lembar `GAJI`; `00:00` pada kedua jam berarti libur; kolom dan baris total diabaikan.
- Belanja dibaca dari setiap lembar berawalan `MINGGU ` pada baris `OUTCOME` yang transaksinya bukan persis `GAJI`; `GAJI (ONGKOS)` termasuk belanja.
- Gaji dan omzet tidak diambil dari buku kas agar tidak terhitung dua kali.
- Gaji dihitung ulang dari jam kerja dan tarif karyawan; selisih dengan angka Excel hanya dilaporkan sebagai catatan.
- Tanggal yang sudah ada ditandai dan dilewati secara bawaan, dengan pilihan menggantinya.
- Nama karyawan yang sudah ada dipakai kembali; tidak ada karyawan baru dengan nama sama.
- Database dicadangkan ke `data\backup\` sebelum penyimpanan, dan penyimpanan hanya terjadi setelah pemilik menekan tombol konfirmasi.

## Tampilan rekap mingguan (tahap 5)

- Pilihan minggu dengan rentang Minggu–Sabtu, ditambah pilihan `Semua minggu`.
- Ringkasan berisi omzet cash, omzet transfer, gaji, belanja, saldo minggu, saldo berjalan, dan transfer belum dibukukan.
- Tabel harian, gaji per karyawan, serta grafik omzet dibanding pengeluaran.
- Tampilan sederhana dan mudah dibaca, seluruh nominal dalam format Rupiah, misalnya `Rp1.536.100`.
- Tampilan hanya membaca hasil perhitungan yang sudah ada; aturan perhitungan tidak diubah.

## Ekspor dan backup (tahap 7)

- Tombol unduh rekap dalam bentuk Excel untuk satu minggu atau semua data.
- Berkas ekspor memuat lembar ringkasan mingguan, rincian harian, gaji per karyawan, dan keterangan; dibuat di memori dan tidak menyentuh Excel referensi milik pemilik.
- Tombol backup database manual yang menyalin database ke `data\backup\laundry-YYYYMMDD-HHMMSS.sqlite3` tanpa mengubah database aslinya.
- Petunjuk memulihkan backup ditampilkan pada halaman yang sama.

## Perbaikan tampilan dan input (setelah tahap 7)

- Tabel `Gaji per karyawan` menampilkan satu baris per karyawan untuk seluruh periode terpilih, ditambah baris `TOTAL`. Kolom `Menit kerja` dihapus; cukup `Jam kerja` dalam bentuk jam dan menit.
- Input belanja memakai tabel yang bisa diketik langsung dengan kolom `Keterangan` dan `Nominal (Rp)`, dilengkapi tombol tambah dan hapus baris. Pilihan keterangan: `Belanja`, `Listrik`, `Makan`, `Rokok`, `Gaji (Ongkos)`, dan `Lainnya` yang diisi sendiri. Total belanja hari itu langsung tampil dalam Rupiah.
- Belanja lama tetap muncul saat tanggalnya dibuka. Keterangan hasil impor dipetakan ke pilihan yang setara (`BELANJA (ROKOK)` menjadi `Rokok`); teks lain ditampilkan lewat pilihan `Lainnya`.
- Nominal negatif ditulis dengan tanda minus di depan, misalnya `-Rp146.500`, bukan `Rp-146.500`.
- Aturan perhitungan, susunan database, impor, dan ekspor tidak berubah.

## Menu Analisis (hanya membaca)

- Pilihan periode: **Minggu**, **Bulan**, atau **Rentang tanggal**.
- **Laba usaha** = omzet cash + SELURUH transfer - gaji - belanja. Angka ini berbeda dari **saldo kas**: saldo kas menahan transfer yang belum dibukukan sampai hari Sabtu, sedangkan laba usaha menghitung seluruh transfer yang sudah masuk. Perbedaan itu dijelaskan pada halaman Analisis. Ditampilkan juga persentase laba terhadap omzet.
- **Perbandingan periode sebelumnya** memakai rentang tepat sebelumnya dengan jumlah hari yang sama, ditampilkan dalam Rupiah dan persen (naik/turun). Bila salah satu periode belum punya data, aplikasi mengatakan datanya belum cukup dan tidak mengarang angka atau prediksi. Persen ditulis `—` bila nilai pembandingnya nol.
- **Rata-rata omzet per hari** untuk Minggu sampai Sabtu, hari teramai, hari tersepi, dan jumlah hari yang ada datanya. Bila ada nilai yang sama, tanggal paling awal yang dipakai.
- **Belanja per kategori** memakai pemetaan yang sama dengan menu Input harian.
- **Porsi cash dan transfer** masing-masing sebagai persentase dari total omzet.
- **Gaji sebagai persentase omzet**, belanja sebagai persentase omzet, dan **omzet per jam kerja** (total omzet dibagi total menit kerja yang tercatat). Omzet per jam kerja tidak ditampilkan bila belum ada jam kerja tercatat.
- **Hari yang pengeluarannya lebih besar daripada omzet**, yaitu hari dengan gaji ditambah belanja melebihi omzet.
- **Ringkasan singkat** dalam kalimat sederhana di bagian atas halaman.
- Halaman Analisis hanya membaca data: tidak menyimpan, tidak mengubah aturan perhitungan, dan tidak mengubah susunan database.

## Fitur tambahan tahap A

### 1. Cocokkan kas

- Pemilik memasukkan uang di laci dan uang laundry di rekening, lalu aplikasi membandingkannya dengan angka menurut aplikasi.
- Angka pembanding disusun dari empat bagian, dan **setiap bagian ditampilkan terpisah** di halaman Cocokkan kas:

  `uang fisik = saldo berjalan + transfer belum dibukukan + gaji yang belum dibayar − kasbon yang sudah diberikan tetapi belum diperhitungkan`

  1. **Saldo berjalan** menurut buku kas.
  2. **Transfer belum dibukukan**, karena transfer sudah masuk rekening tetapi belum dihitung sebagai saldo kas sampai hari Sabtu.
  3. **Gaji minggu yang belum ditandai dibayar**, karena gaji sudah menjadi pengeluaran sejak jam kerjanya dicatat padahal uangnya masih ada di laci. Gaji dibayarkan setiap hari Minggu.
  4. **Kasbon yang sudah diberikan tetapi belum diperhitungkan dalam pembayaran gaji**, karena uangnya sudah keluar dari laci lebih dahulu dan belum pernah masuk buku kas.
- Setelah satu minggu ditandai sudah dibayar di menu **Slip gaji**, gaji dan kasbon minggu itu tidak lagi ditambahkan atau dikurangkan.
- **Sisa kasbon yang melebihi gaji benar-benar terbawa**, bukan hanya ditampilkan: sisa itu dipotong pada minggu-minggu berikutnya sampai tertutup. Perhitungan berantainya ada di `payslip.carry_chain`.
- Ada tombol **Tandai satu minggu ini sudah dibayar** untuk menandai seluruh karyawan pada minggu-minggu lama sekaligus, beserta tombol pembatalannya. Tanda ini **tidak pernah otomatis**; hanya tersimpan setelah tombol ditekan.
- Selisih ditampilkan sebagai `Cocok`, `Lebih`, atau `Kurang`, beserta kolom catatan.
- Setiap pemeriksaan disimpan di tabel `cash_counts` bersama angka pembanding saat itu, sehingga riwayat lama tidak berubah ketika data baru masuk. Riwayat bisa dihapus satu per satu.
- Hanya membaca hasil `finance.build_report`; aturan perhitungan tahap 4 tidak diubah. Saldo berjalan, laba, dan buku kas tetap sama.

### 2. Backup otomatis

- Setiap kali data harian disimpan, aplikasi menyalin database ke folder Google Drive pilihan pemilik (bawaan `G:\My Drive\Washy Washy Backup`) dan menyimpan **30 backup terakhir**.
- Bila folder belum ada atau tidak dapat ditulisi, data **tetap tersimpan** dan aplikasi hanya menampilkan peringatan; kegagalan backup tidak pernah membatalkan penyimpanan.
- Pengaturan (aktif/mati, folder, jumlah yang disimpan) disimpan di `app_metadata` dan dapat diubah dari halaman `Pengingat`.
- Tombol `Buat backup sekarang` menjalankan backup manual kapan saja.

### 3. Pengingat tanggal

- Aplikasi menampilkan tanggal sejak 6 Desember 2026 yang belum punya catatan harian, dan menandai tanggal yang dipilih sebagai **toko libur**.
- Tanggal yang ditandai libur tidak lagi dianggap tertinggal dan bisa dibuka kembali.
- Catatan disimpan di tabel `day_notes`.
- Peringatan singkat muncul di halaman Rekap dengan tombol menuju halaman `Pengingat`.

### Susunan database tahap A

- Tabel baru `cash_counts` dan `day_notes`; `schema_version` menjadi `"3"`.
- Tabel dan aturan perhitungan lama tidak diubah. `initialize_database` memakai `CREATE TABLE IF NOT EXISTS`, sehingga database lama otomatis mendapat tabel baru tanpa kehilangan data.

## Fitur tambahan tahap B

### 4. Biaya rutin bulanan

- Biaya rutin (sewa, air, detergen, cicilan, dan sejenisnya) diisi per bulan pada menu **Biaya rutin**.
- Nominal bulanan **dibagi rata ke setiap hari** pada bulan itu, lalu dikalikan jumlah hari periode yang sedang dilihat. Contoh: Rp1.550.000 pada Desember (31 hari) menjadi Rp50.000 per hari.
- Hasilnya dipakai **hanya untuk perkiraan laba** di menu Analisis sebagai `Perkiraan laba setelah biaya rutin`. Laba usaha biasa tetap ditampilkan apa adanya.
- Biaya rutin **tidak pernah** masuk ke tabel `expenses`, tidak mengubah buku kas, dan **tidak mengurangi saldo berjalan** maupun saldo mingguan.
- Setiap biaya punya bulan mulai, bulan selesai (boleh kosong berarti terus berjalan), dan tanda aktif. Biaya di luar rentang berlaku tidak dihitung.

### Pencegahan hitung dobel

- Sebelum dihitung, nama biaya rutin dicocokkan dengan keterangan belanja pada periode yang sama, termasuk hasil pemecahan kategori seperti `Belanja (listrik)`.
- Bila cocok, biaya rutin itu **dilewati** dan diberi keterangan `sudah ada di Belanja`, lalu nominalnya dilaporkan sebagai bagian yang dilewati supaya tidak dihitung dua kali.
- Biaya nonaktif juga dilaporkan sebagai dilewati, dengan keterangan `tidak aktif`.

### Susunan database tahap B

- Tabel baru `routine_costs (id, name, amount, start_month, end_month, active, note)`; `schema_version` menjadi `"4"`.
- Tabel dan aturan perhitungan lama tidak diubah. `initialize_database` memakai `CREATE TABLE IF NOT EXISTS`, sehingga database lama (termasuk yang masih `schema_version` `"2"` atau `"3"`) otomatis mendapat tabel baru tanpa kehilangan data.

## Fitur tambahan tahap C

### 5. Slip gaji mingguan, tanda sudah dibayar, dan kasbon

- Menu **Slip gaji** menampilkan satu baris per karyawan untuk minggu pembukuan yang dipilih (Minggu–Sabtu), berisi hari kerja, jam kerja, gaji, kasbon, dan jumlah yang diterima. Ada baris **TOTAL**.
- Gaji karyawan dibayarkan **setiap hari Minggu**. Tombol **Tandai sudah dibayar** menyimpan bukti pembayaran (nominal, waktu, dan catatan) untuk satu karyawan pada satu minggu; satu karyawan hanya punya satu slip per minggu, jadi menekan tombol lagi hanya memperbarui catatannya.
- **Kasbon** adalah uang yang diambil karyawan lebih dahulu. Kasbon pada satu minggu dipotong dari gaji minggu itu. `Diterima = gaji − kasbon`, dan **tidak pernah negatif**; bila kasbon melebihi gaji, sisanya **benar-benar terbawa** ke minggu berikutnya dan ikut dipotong di sana sampai tertutup, bukan hanya ditampilkan. Perhitungan berantai ini ada di `payslip.carry_chain` dan `payslip.carry_at`.
- **Gaji dan kasbon tidak pernah mengurangi saldo dua kali.** Gaji sudah menjadi pengeluaran pada perhitungan tahap 4, sehingga tabel `payslips` dan `kasbon` hanya menyimpan catatan. Keduanya tidak pernah masuk ke tabel `expenses`, tidak mengubah buku kas, dan tidak mengubah saldo mingguan maupun saldo berjalan. Ada test khusus yang membuktikan saldo berjalan tidak berubah setelah slip dan kasbon disimpan.
- Setiap karyawan bisa membuka **slip siap disalin atau dicetak** dalam bentuk teks sederhana dan mengunduhnya sebagai berkas `.txt`.

### 6. Ringkasan mingguan siap disalin ke WhatsApp

- Bagian **Ringkasan siap kirim ke WhatsApp** pada menu Slip gaji menyusun teks polos (tanpa tanda bintang atau tabel) berisi omzet cash, omzet transfer, total omzet, gaji, belanja, saldo minggu, saldo berjalan, keadaan transfer, jumlah hari berisi data, dan daftar gaji per karyawan beserta kasbon dan status pembayarannya.
- Teks bisa disalin langsung dari kotak teks atau diunduh sebagai berkas `.txt`. Rincian harian tersedia di tombol **Rincian harian**.
- Angkanya diambil dari `finance.build_report` dan `finance.week_summary`, jadi sama dengan menu Rekap dan tidak ada perhitungan baru. Bila minggu yang dipilih tidak ada, teks kosong ditampilkan sebagai pesan, bukan angka karangan.

### Susunan database tahap C

- Tabel baru `payslips (id, week_start, employee_id, amount, paid_at, note, UNIQUE(week_start, employee_id))` dan `kasbon (id, date, employee_id, amount, note, recorded_at)`; `schema_version` menjadi `"5"`.
- `finance.build_report` hanya ditambah kunci `employee_id` pada rincian gaji per hari dan pada rekap gaji per karyawan. Tidak ada rumus yang berubah.
- `initialize_database` memakai `CREATE TABLE IF NOT EXISTS`, sehingga database lama (termasuk yang masih `schema_version` `"2"`, `"3"`, atau `"4"`) otomatis mendapat tabel baru tanpa kehilangan data.

## Kebutuhan tambahan

- Kerjakan dan jelaskan pengujian tahap demi tahap, lalu tunggu persetujuan sebelum melanjutkan tahap berikutnya.
- Keputusan tentang cara menangani tepat setengah rupiah dan tampilan minggu yang belum lengkap belum dirinci; jangan anggap sudah disetujui.

## Rencana bertahap

1. Konfirmasi kebutuhan dan keputusan pemilik — selesai.
2. Siapkan struktur aplikasi dan penyimpanan SQLite; lindungi Excel, database, dan secrets melalui `.gitignore`.
3. Buat pengaturan karyawan dan tarif, serta input harian omzet, belanja, dan jam kerja.
4. Terapkan perhitungan gaji, buku kas, total transfer Minggu–Sabtu pada Sabtu, saldo mingguan, dan saldo berjalan. — selesai, menunggu persetujuan.
5. Buat dashboard dan tampilan rekap yang mudah dipahami, sesuai keputusan yang disepakati. — dikerjakan, menunggu persetujuan.
6. Tambahkan impor historis dengan pratinjau dan pencegahan duplikasi; uji perhitungan dan lengkapi petunjuk. — dikerjakan dan sudah diuji pemilik; saldo berjalan per 22 Desember 2026 menunjukkan Rp1.536.100.
7. Tambahkan ekspor Excel dan backup database manual beserta petunjuk pemulihan. — dikerjakan, menunggu persetujuan.
8. Tambahkan fitur lanjutan dalam tiga tahap pada cabang `fitur-tambahan`:
   - **Tahap A** — cocokkan kas, backup otomatis ke Google Drive, dan pengingat tanggal. — dikerjakan, menunggu persetujuan.
   - **Tahap B** — biaya rutin bulanan yang dibagi per hari untuk perkiraan laba. — dikerjakan, menunggu persetujuan.
   - **Tahap C** — slip gaji mingguan dengan tanda sudah dibayar dan kasbon, serta ringkasan mingguan siap disalin ke WhatsApp. — dikerjakan, menunggu persetujuan.
   - **Perbaikan Cocokkan kas** — gaji belum dibayar ditambahkan, kasbon dikurangkan, dan sisa kasbon yang melebihi gaji benar-benar terbawa ke minggu berikutnya. — dikerjakan, menunggu persetujuan.

**Status: tahap 3 selesai; tahap 4 dikerjakan dan menunggu persetujuan; impor Excel tahap 6 sudah diuji pemilik; tampilan rekap tahap 5 dan ekspor serta backup tahap 7 dikerjakan dan menunggu persetujuan; menu Analisis (hanya membaca) dikerjakan dan menunggu persetujuan; fitur tambahan tahap A sudah disetujui pemilik; tahap B dan tahap C dikerjakan dan menunggu persetujuan; perbaikan Cocokkan kas dikerjakan dan menunggu persetujuan.**
