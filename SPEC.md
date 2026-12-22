# Spesifikasi dashboard rekap harian laundry

Dokumen ini mencatat kebutuhan dan keputusan pemilik. Tahap 3 telah disetujui; berhenti setelah tahap 3 untuk menunggu persetujuan tahap berikutnya.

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
- Data lama dari Excel wajib dapat diimpor mulai 6 Desember 2026, dengan pratinjau dan tanpa duplikasi saat impor ulang. Impor belum dikerjakan pada tahap 2.

## Kebutuhan tambahan

- Sediakan ekspor Excel dan backup database pada tahap lanjutan.
- Kerjakan dan jelaskan pengujian tahap demi tahap, lalu tunggu persetujuan sebelum melanjutkan tahap berikutnya.
- Keputusan tentang cara menangani tepat setengah rupiah dan tampilan minggu yang belum lengkap belum dirinci; jangan anggap sudah disetujui.

## Rencana bertahap

1. Konfirmasi kebutuhan dan keputusan pemilik — selesai.
2. Siapkan struktur aplikasi dan penyimpanan SQLite; lindungi Excel, database, dan secrets melalui `.gitignore`.
3. Buat pengaturan karyawan dan tarif, serta input harian omzet, belanja, dan jam kerja.
4. Terapkan perhitungan gaji, buku kas, total transfer Minggu–Sabtu pada Sabtu, saldo mingguan, dan saldo berjalan.
5. Buat dashboard dan tampilan rekap yang mudah dipahami, sesuai keputusan yang disepakati.
6. Tambahkan impor historis dengan pratinjau dan pencegahan duplikasi, ekspor Excel, dan backup database; uji perhitungan dan lengkapi petunjuk.

**Status: tahap 3 disetujui; berhenti setelah tahap 3 dan tunggu persetujuan sebelum tahap 4.**
