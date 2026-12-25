# Multi-Platform Job & Content Crawlers Suite

Multi-Platform Job & Content Crawlers Suite merupakan infrastruktur otomasi data berbasis Python yang dirancang untuk mengekstrak, menstrukturkan, dan mengumpulkan informasi lowongan pekerjaan dari 7 platform portal kerja aktif di Indonesia (2 lainnya dinonaktifkan sementara), serta artikel/postingan profil pengguna LinkedIn.

Sistem ini menggabungkan pendekatan pencarian statis berbasis HTTP berkecepatan tinggi dengan headless browser automation (**Playwright Chromium**) untuk menangani aplikasi berbasis Single Page Application (SPA), dynamic rendering (React/Next.js), serta proteksi pengaman platform.

---

## Daftar Platform yang Didukung

1. **LinkedIn Jobs**: Mendukung penyaringan rentang waktu pencarian (24 jam terakhir, 1 minggu, dll.) dan ekstraksi deskripsi kualifikasi pekerjaan secara utuh.
2. **Glints**: Ekstraksi kartu lowongan, informasi lokasi, struktur gaji yang telah dibersihkan, serta detail persyaratan pekerjaan.
3. **Jobstreet (SEEK)**: Halaman daftar dan detail dimuat lewat Playwright (permintaan HTTP biasa dibalas 403).
4. **Indeed** (nonaktif): Diblokir verifikasi Cloudflare.
5. **Kalibrr**: Ekstraksi lowongan berbasis platform rekrutmen teknologi.
6. **Dealls**: Penggunaan parameter pencarian spesifik `?searchJob=` untuk pencarian akurat posisi target dan segmentasi tipe kerja.
7. **KitaLulus**: Ekstraksi berkinerja tinggi pada platform berbasis React SPA menggunakan eksekusi DOM Playwright.
8. **Karirhub Kemnaker**: Pencarian situs dilindungi anti-bot, jadi crawler memindai daftar lowongan terbaru (3 halaman daftar per nilai `-pg`, maksimal 15) lalu mencocokkan judulnya dengan kata kunci.
9. **Kupu** (nonaktif): Situs kupu.id sedang tidak dapat diakses.
10. **LinkedIn User Posts**: Crawler khusus untuk mengambil riwayat postingan pada profil pengguna LinkedIn spesifik dengan manajemen sesi terotentikasi.

---

Platform nonaktif diatur di `DISABLED_PLATFORMS` pada `config.py`; hapus barisnya untuk mengaktifkan lagi.

Di akhir eksekusi, setiap platform dilaporkan sebagai `success`, `empty` (berjalan, tidak ada lowongan yang cocok), `error`, atau `disabled`.

---

## 1. Persyaratan Sistem & Instalasi

### Persyaratan Lingkungan
- Python versi 3.8 atau lebih baru.
- Node.js & browser Chromium (dikelola oleh Playwright).

### Langkah Instalasi

1. Pasang seluruh dependensi pustaka Python yang diperlukan:
   ```bash
   pip install -r requirements.txt
   ```

2. Pasang pustaka browser Chromium yang dibutuhkan oleh Playwright:
   ```bash
   playwright install chromium
   ```

---

## 2. Struktur Schema Data Standar

Seluruh crawler dalam suite ini mengembalikan format data terstruktur yang seragam dalam bentuk **JSON** dan **CSV** dengan bidang utama berikut:

| Nama Field | Tipe Data | Deskripsi |
|---|---|---|
| `platform` | String | Nama platform penyedia lowongan (cth: `LinkedIn`, `Glints`, `Dealls`) |
| `job_id` | String | Identifikasi unik lowongan pada platform bersangkutan |
| `title` | String | Judul posisi pekerjaan |
| `company` | String | Nama perusahaan penyedia lowongan |
| `location` | String | Lokasi kerja (Kota, Provinsi, atau indikator `On-site` / `Hybrid` / `Remote`) |
| `salary` | String | Informasi kompensasi/gaji (`Negotiable` atau rentang nominal) |
| `posted_date` | String | Tanggal pengumpulan data (`YYYY-MM-DD`) |
| `posted_text` | String | Teks relatif tanggal publikasi (cth: `2 days ago`, `Terakhir diperbarui...`) |
| `job_url` | String | Tautan langsung menuju halaman lowongan |
| `description` | String | Teks deskripsi pekerjaan, tanggung jawab, dan kualifikasi lengkap |

---

## 3. Penggunaan Orchestrator Utama (`multi_job_crawler.py`)

Skrip `multi_job_crawler.py` bertindak sebagai CLI master untuk mengordinasikan eksekusi beberapa atau seluruh platform secara paralel maupun sekuensial, kemudian menggabungkan seluruh hasil ke dalam satu file terpadu.

### Opsi Perintah CLI

- `-k`, `--keywords`: Kata kunci posisi atau keahlian yang dicari (Default: `"Business Analyst"`).
- `-l`, `--location`: Lokasi geografis target (Default: `"Jakarta"`).
- `-p`, `--platforms`: Daftar nama platform spesifik yang ingin dijalankan (`linkedin`, `glints`, `jobstreet`, `indeed`, `kalibrr`, `dealls`, `kitalulus`, `karirhub`, `kupu`).
- `--all`: Menjalankan crawling pada seluruh platform aktif.
- `-pg`, `--pages`: Jumlah halaman atau kedalaman batch yang akan diambil per platform.
- `-d`, `--details`: Mengaktifkan penarikan deskripsi kualifikasi lengkap untuk setiap lowongan.
- `-o`, `--output-dir`: Direktori kustom penyimpanan data hasil penggabungan.

### Contoh Perintah Orchestrator

1. **Jalankan Platform Spesifik (Glints, Jobstreet, dan KitaLulus):**
   ```bash
   python multi_job_crawler.py -p glints jobstreet kitalulus -k "Business Analyst" -l "Jakarta" -pg 2
   ```

2. **Jalankan Seluruh Platform Aktif Sekaligus dengan Detail Pekerjaan:**
   ```bash
   python multi_job_crawler.py --all -k "Software Engineer" -l "Indonesia" -pg 2 -d
   ```

---

## 4. Penggunaan Crawler Individu Per Platform

Setiap platform memiliki modul crawler mandiri yang dapat dijalankan secara terpisah untuk pengujian atau eksekusi terkustomisasi:

| Platform | Modul Python | Contoh Perintah Eksekusi |
|---|---|---|
| **LinkedIn Jobs** | `linkedin_crawler.py` | `python linkedin_crawler.py -k "Business Analyst" -l "Jakarta" -t 24h -d` |
| **Glints** | `glints_crawler.py` | `python glints_crawler.py -k "Business Analyst" -l "Jakarta" -p 2 -d` |
| **Jobstreet** | `jobstreet_crawler.py` | `python jobstreet_crawler.py -k "Business Analyst" -l "Jakarta" -p 2 -d` |
| **Indeed** | `indeed_crawler.py` | `python indeed_crawler.py -k "Business Analyst" -l "Jakarta" -p 2` |
| **Kalibrr** | `kalibrr_crawler.py` | `python kalibrr_crawler.py -k "Business Analyst" -l "Jakarta" -p 2` |
| **Dealls** | `dealls_crawler.py` | `python dealls_crawler.py -k "Business Analyst" -l "Jakarta" -p 2` |
| **KitaLulus** | `kitalulus_crawler.py` | `python kitalulus_crawler.py -k "Business Analyst" -l "Jakarta" -p 2 -d` |
| **Karirhub Kemnaker** | `karirhub_crawler.py` | `python karirhub_crawler.py -k "Business Analyst" -l "Jakarta" -p 2` |
| **Kupu** | `kupu_crawler.py` | `python kupu_crawler.py -k "Business Analyst" -l "Jakarta" -p 2` |

---

## 5. Modul Crawler Postingan LinkedIn (`linkedin_posts_crawler.py`)

Modul ini digunakan untuk mengekstrak postingan, konten, serta engagement dari profil pengguna LinkedIn spesifik. Modul ini membutuhkan otentikasi akun melalui manajemen file status sesi (`auth_state.json`).

### Tahap 1: Inisialisasi Login Interaktif (Satu Kali)
```bash
python linkedin_posts_crawler.py --login
```
Perintah di atas akan membuka jendela browserPlaywright secara interaktif. Silakan lakukan proses login ke akun LinkedIn Anda. Sesi login akan disimpan secara otomatis ke dalam file `auth_state.json`.

### Tahap 2: Jalankan Penarikan Postingan Pengguna Target
```bash
python linkedin_posts_crawler.py -u "username-target" -s 5
```
Parameter `-u` menerima username LinkedIn target (contoh: `fahroedin`), dan `-s` menentukan jumlah scroll halaman untuk memuat postingan terdahulu.

---

## 6. Manajemen & Manifes Output Data

Setiap proses penarikan data secara otomatis akan menghasilkan file keluaran berformat **JSON** dan **CSV** yang dilengkapi dengan stempel waktu (`YYYYMMDD_HHMMSS`) pada nama file. Data disimpan di dalam folder `output/` dengan struktur sebagai berikut:

```
output/
├── combined/     # Berisi file gabungan hasil eksekusi multi_job_crawler.py
├── jobs/         # Data spesifik dari LinkedIn Jobs
├── glints/       # Data spesifik dari Glints
├── jobstreet/    # Data spesifik dari Jobstreet
├── indeed/       # Data spesifik dari Indeed
├── kalibrr/      # Data spesifik dari Kalibrr
├── dealls/       # Data spesifik dari Dealls
├── kitalulus/    # Data spesifik dari KitaLulus
├── karirhub/     # Data spesifik dari Karirhub Kemnaker
├── kupu/         # Data spesifik dari Kupu
└── posts/        # Data postingan profil pengguna dari LinkedIn Posts Crawler
```

---

## 7. Penanganan Pertimbangan Teknis & Pembatasan Akses

- **Rate Limiting & Delay**: Seluruh crawler dilengkapi dengan jeda acak (*random delay*) di antara permintaan untuk mematuhi etika scraping dan mencegah pembatasan IP oleh server target.
- **Handling SPA & Hydration**: Platform seperti KitaLulus, Dealls, dan Jobstreet diproses menggunakan Playwright Chromium untuk memastikan seluruh elemen JavaScript dan state hydration telah ter-render sebelum ekstraksi dilakukan.
- **Isolasi Sesi LinkedIn**: Pengisian identitas cookie login LinkedIn diisolasi secara lokal pada `auth_state.json` untuk menjaga keamanan kredensial pengguna.

---

## 8. Web HTML Dashboard (`app.py`)

Aplikasi web berbasis Flask menyediakan antarmuka visual yang modern dengan **Wise-Inspired Design System** untuk melihat dan menyaring lowongan pekerjaan terkumpul.

### Cara Menjalankan Web Dashboard Secara Lokal:

```bash
python app.py
```
Aplikasi akan berjalan pada `http://localhost:5000`.

### Fitur Utama Dashboard Web:
- **KPI Metrics Cards**: Ringkasan total lowongan, jumlah platform aktif, top perusahaan, dan stempel waktu crawl terbaru.
- **Filter & Search Real-time**: Pencarian kata kunci posisi/perusahaan dan penyaringan berdasarkan badge platform.
- **Histori Daily Crawl**: Dropdown untuk memilih file riwayat hasil crawl harian terdahulu.
- **Detail Kualifikasi Pekerjaan**: Modal pop-up interaktif untuk membaca deskripsi pekerjaan utuh dan tautan aplikasi asli.
- **Manual Trigger Crawling**: Tombol dan modal untuk memicu eksekusi crawler baru secara asynchronous langsung dari UI browser.

### Deployment di VPS (menggunakan PM2 / Systemd & Nginx):

```bash
# Menjalankan Flask Web Server di background menggunakan PM2
pm2 start app.py --name "job-crawlers-web" --interpreter python3
```

---

## 9. Pengaturan Cron Job Otomatis Harian

Untuk mengumpulkan lowongan kerja secara rutin setiap hari tanpa campur tangan manual:

### A. Pengaturan di Linux / VPS (`crontab`)

1. Buka editor crontab pada VPS Anda:
   ```bash
   crontab -e
   ```

2. Tambahkan baris jadwal berikut untuk menjalankan crawler setiap hari jam 07:00 Pagi:
   ```cron
   0 7 * * * /bin/bash /path/to/job-posting-crawlers/run_cron.sh >/dev/null 2>&1
   ```

3. Atau Anda dapat menjalankan skrip `cron_daily.py` secara langsung:
   ```cron
   0 7 * * * cd /path/to/job-posting-crawlers && /usr/bin/python3 cron_daily.py
   ```

### B. Pengaturan di Windows (Task Scheduler)

1. Buka **Task Scheduler** pada Windows.
2. Pilih **Create Basic Task** -> Beri nama `JobCrawlerDailyTask`.
3. Pilih Trigger **Daily** dan atur jam eksekusi yang diinginkan.
4. Pada Action pilih **Start a Program**, kemudian masukkan path ke `run_cron.bat` (atau `python.exe` dengan argumen `cron_daily.py`).

