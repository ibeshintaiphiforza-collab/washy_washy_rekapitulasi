# Washy Washy Laundry — Versi Online

Berkas ini menjelaskan cara menjalankan aplikasi rekap laundry dalam versi **online**, supaya bisa dibuka dari mana saja (misalnya dari telepon atau komputer lain), sementara aplikasi lokal di `C:\Users\Asus\Documents\WashyWashy` tetap berjalan seperti biasa.

Versi online memakai dua layanan gratis:

| Bagian | Layanan | Biaya |
|---|---|---|
| Tempat menjalankan aplikasi | Streamlit Community Cloud | Rp0 |
| Tempat menyimpan database | Supabase (Postgres), paket Free | Rp0 |

Aturan perhitungan (gaji, buku kas, transfer mingguan, saldo mingguan, saldo berjalan) **tidak berubah sama sekali**. Yang berubah hanya tempat penyimpanan data: dari berkas `data\laundry.sqlite3` di komputer menjadi database Postgres di internet.

---

## Bagian 1 — Hal penting sebelum mulai

1. **Kata sandi wajib.** Sebelum satu angka pun tampil, aplikasi meminta kata sandi. Tanpa kata sandi yang benar, tidak ada data yang bisa dilihat.
2. **Kata sandi dan kunci database hanya disimpan di menu Secrets**, bukan di dalam kode dan bukan di GitHub. Berkas `.streamlit/secrets.toml` sudah masuk daftar abaikan `.gitignore`, jadi tidak akan pernah ter-commit.
3. **Tabel dikunci dari pembacaan publik.** Skrip `schema_postgres.sql` menyalakan *Row Level Security* pada semua tabel dan mencabut seluruh izin dari peran publik (`anon` dan `authenticated`). Artinya, orang yang tahu alamat database pun tidak bisa membaca tabel lewat API Supabase tanpa kunci yang benar.
4. **Repository sudah Private.** Sudah diperiksa: `ibeshintaiphiforza-collab/washy_washy_rekapitulasi` berstatus **private**, jadi kode tidak bisa dilihat orang lain.
5. **Aplikasi lokal tidak terganggu.** Semua pekerjaan ini dilakukan di branch `online`. Branch `main` dan folder `Documents\WashyWashy` tidak diubah, dan database lokal tidak pernah ditimpa.
6. **Database online masih kosong.** Data lama dipindahkan **oleh Anda sendiri** lewat menu **Impor data lokal** di aplikasi online, memakai berkas backup yang Anda unggah. Jadi tidak ada data yang berpindah tanpa sepengetahuan Anda.

---

## Bagian 2 — Membuat database di Supabase (dikerjakan sendiri)

1. Buka <https://supabase.com> lalu daftar (bisa memakai akun GitHub). Pilih paket **Free**.
2. Tekan **New project**. Isi:
   - **Name**: `washy-washy`
   - **Database Password**: buat kata sandi yang kuat, lalu **catat di tempat aman**. Kata sandi ini tidak bisa dilihat lagi setelah dibuat.
   - **Region**: pilih **Southeast Asia (Singapore)** supaya sambungannya cepat dari Indonesia.
3. Tunggu 1–2 menit sampai project selesai disiapkan.
4. Buka menu **SQL Editor** (ikon di kiri), tekan **New query**, lalu tempel seluruh isi berkas `schema_postgres.sql` dari repository ini dan tekan **Run**.
   - Kalau berhasil, akan muncul keterangan `Success. No rows returned`.
   - Skrip ini membuat semua tabel **dan** mengunci tabel dari pembacaan publik.
5. Ambil alamat database: buka **Project Settings** (ikon gerigi) → **Database** → bagian **Connection string** → pilih tab **Session pooler** (bukan *Direct connection*, karena Supabase sekarang mewajibkan IPv4 untuk banyak jaringan).
   - Salin alamatnya, bentuknya seperti:
     `postgresql://postgres.abcdefghijklm:[YOUR-PASSWORD]@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres`
   - Ganti bagian `[YOUR-PASSWORD]` dengan kata sandi database yang Anda buat di langkah 2.
   - **Jangan bagikan alamat ini ke siapa pun.** Siapa pun yang memilikinya bisa membuka seluruh data usaha.

> **Catatan paket Free:** database Supabase gratis akan **tertidur (pause)** setelah kira-kira 7 hari tidak ada aktivitas. Kalau itu terjadi, aplikasi online akan gagal tersambung. Buka dasbor Supabase dan tekan **Restore** / **Resume project**, lalu coba lagi. Selama dipakai menyimpan data setiap hari, hal ini tidak akan terjadi. Paket berbayar (Pro, sekitar $25 per bulan) tidak punya batas ini. Untuk sekarang paket Free sudah cukup.

---

## Bagian 3 — Menjalankan aplikasi di Streamlit Community Cloud (dikerjakan sendiri)

1. Buka <https://share.streamlit.io> dan masuk memakai akun GitHub Anda.
2. Saat diminta memberi izin, pilih **private repositories** (repository ini private, jadi izin itu diperlukan).
3. Tekan **Create app** → **Deploy a public app from GitHub** (meskipun repository-nya private, pilihannya bernama begitu) atau **New app**, lalu isi:
   - **Repository**: `ibeshintaiphiforza-collab/washy_washy_rekapitulasi`
   - **Branch**: `online`
   - **Main file path**: `streamlit_app.py`
   - **App URL**: pilih nama, misalnya `washy-washy-laundry`
4. Buka **Advanced settings** → kotak **Secrets**, lalu tempel isi berikut (ganti nilainya dengan milik Anda):

   ```toml
   app_password = "kata-sandi-pilihan-anda"

   database_url = "postgresql://postgres.abcdefghijklm:[KATA-SANDI-DATABASE]@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
   ```

   - `app_password` adalah kata sandi untuk membuka aplikasi. Pilih yang panjang dan tidak mudah ditebak.
   - `database_url` adalah alamat dari Bagian 2 langkah 5, sudah diganti kata sandinya.
   - Contoh penulisan ada di berkas `.streamlit/secrets.toml.example`.
5. Tekan **Deploy**. Proses pertama biasanya 2–5 menit.
6. Setelah selesai, aplikasi akan terbuka dan **langsung meminta kata sandi**. Masukkan `app_password` tadi.
7. **Simpan alamatnya** (misalnya `https://washy-washy-laundry.streamlit.app`) supaya bisa dibuka dari telepon. Tambahkan ke layar utama telepon kalau ingin seperti aplikasi.

### Kalau ingin aplikasi tidak bisa ditemukan orang lain

Buka pengaturan aplikasi di Streamlit Community Cloud → **Sharing** → pilih **Only me** (hanya pemilik akun yang bisa membuka). Dengan begitu alamatnya pun tidak bisa diakses orang lain, di samping kata sandi di dalam aplikasi.

---

## Bagian 4 — Memindahkan data lama ke database online (dikerjakan sendiri)

Semua pemindahan dilakukan **dari dalam aplikasi online**, memakai berkas backup. Data tidak pernah dikirim ke mana pun selain database Supabase Anda sendiri.

1. **Siapkan berkas data lokal.** Di komputer yang menjalankan aplikasi lokal, buka menu **Ekspor & backup** → **Buat cadangan database** (atau salin berkas `C:\Users\Asus\Documents\WashyWashy\data\laundry.sqlite3`). Anda akan mendapat satu berkas `.sqlite3`.
   - Berkas backup yang sudah ada di `G:\My Drive\Washy Washy Backup` juga bisa dipakai.
2. Di aplikasi **online**, buka menu **Impor data lokal**.
3. Unggah berkas `.sqlite3` tadi.
4. **Periksa pratinjau.** Aplikasi menampilkan, untuk setiap tabel, berapa baris yang ada di berkas, berapa yang sudah ada di database online, dan berapa yang akan ditambahkan. Pada pemindahan pertama, kolom "sudah ada" seharusnya berisi 0.
5. Centang kotak konfirmasi, lalu tekan tombol **Simpan ke database online**.
6. Setelah selesai, aplikasi menampilkan **tabel pemeriksaan**: jumlah baris per tabel di versi lokal dibanding versi online, beserta keterangan **sama** atau **berbeda**.

**Aman diulang.** Kalau tombol impor ditekan dua kali, atau berkas yang sama diunggah lagi, aplikasi memakai aturan `ON CONFLICT DO NOTHING` dengan nomor asli dari database lokal. Baris yang sudah ada dilewati, jadi **data tidak akan menjadi dobel**.

### Yang ikut dipindahkan

Seluruh tabel: `app_metadata`, `employees`, `daily_entries`, `expenses`, `shifts`, `cash_counts`, `day_notes`, `routine_costs`, `payslips`, dan `kasbon`.

### Cara memastikan hasilnya benar

1. Buka menu **Rekap** di aplikasi online, pilih minggu terakhir, lalu bandingkan **saldo berjalan** dengan versi lokal. Untuk data sampai 22 Desember 2026, angkanya harus tetap **Rp1.536.100**.
2. Bandingkan juga: omzet cash **Rp3.406.500**, omzet transfer **Rp2.587.500**, belanja **Rp1.648.500**, gaji **Rp2.138.400**, dan **saldo minggu 20–22 Desember Rp50.500**.
3. Pada minggu yang sama, **transfer belum dibukukan** berjumlah **Rp671.000**. Angka itu belum masuk saldo, karena transfer mingguan baru dibukukan saat hari Sabtu. Jangan tertukar dengan saldo minggu.
4. Saldo penutup tiap minggu: 6–12 Desember **Rp807.500**, 13–19 Desember **Rp678.100**, 20–26 Desember **Rp50.500**.
5. Kalau ada angka yang berbeda, jangan menyimpan data baru dulu. Jalankan menu **Impor data lokal** sekali lagi, atau hubungi saya.

---

## Bagian 5 — Backup dan cara memulihkannya

Karena aplikasi online tidak lagi menulis ke folder `G:\My Drive\Washy Washy Backup`, backup diganti dengan **tombol unduh**.

**Membuat backup:**
1. Buka menu **Unduh backup** di aplikasi online.
2. Tekan tombol **Unduh backup lengkap (.sqlite3)**.
3. Aplikasi membuat satu berkas `washy-washy-backup-YYYYMMDD-HHMMSS.sqlite3` yang berisi **seluruh data** dalam bentuk database SQLite, sama seperti database lokal.
4. Simpan berkas itu di tempat aman, sebaiknya **dua tempat berbeda** (misalnya Google Drive dan flashdisk).
5. Lakukan minimal sekali seminggu, atau setiap kali ada perubahan penting.

**Cara memulihkan di komputer (aplikasi lokal):**
1. Tutup aplikasi lokal lebih dahulu (`Ctrl+C` di jendela terminalnya).
2. Buka folder `data` di dalam folder aplikasi lokal.
3. Ganti nama `laundry.sqlite3` menjadi `laundry-lama.sqlite3` sebagai simpanan, supaya data sekarang tidak hilang.
4. Salin berkas backup yang diunduh ke folder `data`, lalu ubah namanya menjadi `laundry.sqlite3`.
5. Jalankan ulang aplikasi lokal. Data kembali seperti saat backup dibuat.

**Cara memulihkan ke aplikasi online:**
1. Buka menu **Impor data lokal** di aplikasi online.
2. Unggah berkas backup tadi, periksa pratinjaunya, lalu simpan.
3. Baris yang sudah ada dilewati, jadi data yang sudah masuk tidak menjadi dobel.

> Berkas backup berisi seluruh data usaha (omzet, gaji, kasbon, catatan kas). Jangan dibagikan ke orang lain.

---

## Bagian 6 — Daftar berkas versi online

| Berkas | Isi |
|---|---|
| `database.py` | Penyimpanan data dua mode: SQLite (lokal) dan Postgres (online). Semua perintah SQL lama tetap sama; penerjemahan dilakukan di satu tempat. |
| `auth.py` | Gerbang kata sandi: masa berlaku 60 menit, 5 kali salah → tunggu 300 detik, pembandingan kata sandi aman. |
| `migrasi_online.py` | Pratinjau, impor, dan pemeriksaan jumlah baris saat memindahkan data lokal ke online. |
| `backup_download.py` | Membuat berkas backup lengkap dan menyusun petunjuk pemulihan. |
| `schema_postgres.sql` | Skrip pembuat tabel di Supabase beserta penguncian dari pembacaan publik. |
| `.streamlit/secrets.toml.example` | Contoh isi Secrets (hanya contoh, bukan rahasia sungguhan). |
| `streamlit_app.py` | Menambahkan gerbang login, keterangan mode database, dan dua menu baru: **Unduh backup** dan **Impor data lokal**. |
| `requirements.txt` | Menambahkan `psycopg` dan `psycopg_pool` untuk menyambung ke Postgres. |

Menu yang hanya muncul di versi online: **Unduh backup** dan **Impor data lokal**. Di versi lokal, kedua menu itu disembunyikan dan backup otomatis ke folder Google Drive tetap berjalan seperti biasa.

---

## Bagian 7 — Hasil pengujian dengan Postgres sungguhan

Mode Postgres **sudah diuji** terhadap database Postgres sungguhan (PostgreSQL 16.2), bukan hanya diperiksa tulisannya. Pengujian dijalankan pada salinan database, database asli tidak pernah disentuh.

**Yang diuji dan hasilnya:**

| Pengujian | Hasil |
|---|---|
| Membuat 10 tabel baru dari nol, `schema_version` = 5 | Lulus |
| Simpan, ubah, dan hapus di seluruh tabel (karyawan, hari, belanja, absensi, kas, catatan, biaya rutin, slip, kasbon) | Lulus |
| Menyimpan ulang satu hari yang sama: belanja dan absensi diganti, bukan ditambah | Lulus |
| Nomor urut baris baru tidak bertabrakan setelah baris dihapus | Lulus |
| Impor dari berkas lokal **skema lama (versi 2)** — berkas yang belum punya tabel slip, kasbon, biaya rutin, dan riwayat kas | Lulus |
| Impor dari berkas lokal **skema 5** (versi sekarang) | Lulus |
| Menekan impor dua kali: penambahan baris kedua = **0** (tidak dobel) | Lulus |
| Data asli pemilik (17 hari, 3 karyawan, 45 absensi, 18 belanja, 83 baris) diimpor ke Postgres kosong | Lulus |
| Pemeriksaan jumlah: hari 17, omzet cash Rp3.406.500, omzet transfer Rp2.587.500, belanja Rp1.648.500, absensi 45, karyawan 3 | Semua **sama** |
| Seluruh 30 angka mingguan (omzet, transfer, gaji, belanja, saldo) versi lokal vs online | **Sama semua** |
| Saldo berjalan 22 Desember 2026 | **Rp1.536.100** di kedua versi |
| Isi menu Analisis (omzet, laba, persentase, omzet per jam) versi lokal vs online | **Sama semua** |
| Tabel tidak bisa dibaca publik: 10 dari 10 tabel terkunci, hak akses publik dicabut | Lulus |
| Database online tidak dapat dihubungi: pesan menyebut sebabnya (server tidak menjawab / nama server tidak ditemukan / sambungan ditolak), tanpa membocorkan kata sandi | Lulus |
| Pemeriksaan ketersediaan berhenti dalam ±4 detik, bukan 30 detik, dan tidak diulang setiap halaman | Lulus |
| Jalur normal tetap cepat: 20 pembacaan berturut-turut ke Postgres hidup selesai dalam 0,14 detik | Lulus |

**Satu kesalahan sungguhan ditemukan dan sudah diperbaiki.** Setelah impor, tabel yang tidak menerima satu baris pun dari berkas lokal akan memberi nomor **2** untuk baris baru pertamanya, bukan 1. Penyebabnya perintah penyelarasan nomor urut menyetel nilai terakhir ke 1, sehingga nomor berikutnya menjadi 2. Perbaikannya ada di `migrasi_online.py`, dan sekarang tabel kosong mulai dari 1 sedangkan tabel yang sudah berisi melanjutkan dari nomor tertinggi + 1.

**Yang belum diuji, supaya tidak menimbulkan harapan berlebih:**

- Menyimpan lewat **tampilan** Streamlit di mode Postgres belum diuji. Yang diuji adalah lapisan penyimpanannya langsung. Tampilan mode online sudah dicoba dibuka seluruh halamannya (12 menu, tanpa kesalahan), tetapi belum ada tombol simpan yang ditekan sungguhan di mode online.
- Alur **Cocokkan kas** dan **slip gaji** lewat tampilan di mode Postgres juga belum diuji terpisah.
- Pengujian dilakukan pada Postgres lokal, belum pada Supabase sungguhan. Karena keduanya Postgres, hasilnya seharusnya sama, tetapi baru bisa dipastikan setelah Anda menyambungkan Supabase.
- Saat pengujian, ada beberapa kegagalan yang ternyata **bukan** kesalahan aplikasi, melainkan kesalahan naskah pengujian saya sendiri (data uji tertinggal dari pengujian sebelumnya, angka pembanding yang saya tebak salah, dan urutan penghapusan tabel yang salah). Setelah naskahnya dibetulkan, semuanya lulus. Saya laporkan apa adanya supaya Anda tahu tidak semua kegagalan berarti aplikasinya rusak.

**Cara menjalankan pengujiannya sendiri:**

```
set WASHY_TEST_DATABASE_URL=postgresql://.../postgres
python -m unittest test_database.PostgresBackendTests -v
```

Tanpa `WASHY_TEST_DATABASE_URL`, 6 pengujian itu dilewati dan 174 pengujian lain tetap berjalan.

---

## Bagian 8 — Kalau ada masalah

| Gejala | Sebab dan jalan keluar |
|---|---|
| Aplikasi menampilkan "Aplikasi belum tersambung ke database" | `database_url` belum diisi atau salah. Periksa kembali Secrets di Streamlit Community Cloud. |
| "Database online tidak dapat dihubungi" lalu berhenti | Aplikasi tidak bisa mencapai Supabase. Pesannya sudah menyebut sebabnya: server tidak menjawab, nama server tidak ditemukan, atau server menolak sambungan. Ikuti petunjuk pada pesan itu. |
| Aplikasi tiba-tiba tidak bisa dibuka setelah lama tidak dipakai | Penyebab paling sering: database Supabase Free tertidur karena lama tidak dipakai. Buka dasbor Supabase, lihat status proyek; bila tertulis **Paused**, tekan **Restore**/**Resume project**, tunggu satu sampai dua menit, lalu muat ulang aplikasi. |
| "password authentication failed" | Kata sandi database di `database_url` salah atau sudah diganti. Salin ulang alamat dari Supabase, ganti `[YOUR-PASSWORD]`. |
| "permission denied for table ..." | Skrip `schema_postgres.sql` belum dijalankan, atau dijalankan dengan akun yang bukan pemilik tabel. Jalankan ulang skrip itu di SQL Editor. |
| Angka di versi online berbeda dengan versi lokal | Jangan menyimpan data baru. Jalankan menu **Impor data lokal** sekali lagi dan bandingkan tabel pemeriksaannya. |
| Lupa kata sandi aplikasi | Ganti nilai `app_password` di Secrets. Aplikasi akan langsung meminta kata sandi baru. |
| Tidak bisa menekan tombol Deploy karena repository tidak terlihat | Beri izin **private repositories** untuk Streamlit di halaman <https://github.com/settings/installations>. |

### Kalau muncul "PoolTimeout" pada catatan Streamlit Cloud

Catatan ini muncul saat aplikasi tidak bisa mengambil sambungan database.
Sejak versi ini, aplikasi memeriksa lebih dahulu apakah database online bisa
dihubungi, jadi kegagalannya terdeteksi sekitar empat detik dan pesannya
menyebut sebabnya. Yang perlu diperiksa, berurutan:

1. Buka dasbor Supabase. Bila proyeknya berstatus **Paused**, tekan
   **Restore** lalu tunggu satu sampai dua menit.
2. Buka Streamlit Cloud → aplikasi → **Settings → Secrets**. Pastikan
   `database_url` memakai kata sandi yang benar, tanpa tanda `[` `]` atau
   tanda kutip yang tersisa.
3. Bila kata sandi diragukan, ganti di Supabase → **Project Settings →
   Database → Reset database password**, lalu perbarui Secrets.
4. Bila masih gagal, buka **Manage app → logs** di Streamlit Cloud; di sana
   tertulis keterangan asli dari server.

---

## Bagian 9 — Yang tidak berubah

- Perhitungan gaji: jam kerja × tarif per jam, dibulatkan ke rupiah terdekat. Jam pulang lebih awal daripada jam datang dianggap kerja lintas tengah malam.
- Minggu pembukuan: Minggu sampai Sabtu.
- Omzet transfer baru menambah saldo pada hari Sabtu.
- Saldo minggu dimulai dari nol setiap minggu; saldo berjalan mulai dari nol pada 6 Desember 2026.
- Gaji karyawan dibayarkan setiap hari Minggu.
- Menandai slip sudah dibayar dan menambah kasbon tidak mengurangi saldo.
- Perhitungan **Cocokkan kas** dan seluruh isi menu **Analisis** tidak diubah.

Versi online dan versi lokal memakai aturan yang sama persis, karena keduanya menjalankan berkas perhitungan yang sama (`finance.py`, `analysis.py`, `cash_match.py`, `payslip.py`, `weekly_summary.py`, `routine_cost.py`).
