# 🏢 Kantor Virtual AI — United Go

Tim AI agent yang menjalankan konten **@unitedgo.id** (Instagram + Facebook Page) secara otomatis,
**biaya Rp0** — memakai GitHub Actions (gratis), Meta Graph API (gratis), dan LLM free tier.

## Struktur Organisasi

| Agen | Jabatan | Tugas |
|---|---|---|
| **Manager** | Kepala kantor | Baca kalender konten, bagi tugas, ganti konten yang performanya jeblok |
| **Scout** | Riset | Ambil data FPL resmi + judul berita MU dari RSS |
| **Writer** | Copywriter | Tulis naskah carousel & caption bahasa Indonesia (Gemini → Groq → template) |
| **Designer** | Desainer | Render carousel 1080×1350 JPEG dari template HTML |
| **Monetizer** | Bisnis | Sisipkan CTA bergiliran: tool FPL → grup premium → affiliate → sponsor |
| **Publisher** | Admin posting | Posting carousel ke FB Page + IG |
| **Analyst** | Data | Tiap Senin: nilai konten (like, komen, simpan, share), atur ulang strategi |
| **Community** | Admin komentar | Balas komentar otomatis (opsional, maks 15/jalan) |

**Jadwal kerja (WIB):** posting 12:00 & 19:00 · balas komentar tiap 3 jam · laporan Senin 09:00.
Jenis konten per hari diatur di `config.yaml` → `calendar`.

## Biaya

| Komponen | Layanan | Biaya |
|---|---|---|
| Server/penjadwal | GitHub Actions (repo **privat**: 2.000 menit/bulan gratis; pemakaian ±900 menit) | Rp0 |
| Otak AI | Google Gemini API free tier, cadangan Groq free tier | Rp0 |
| Posting & statistik | Meta Graph API resmi | Rp0 |
| Desain | HTML + Chromium headless | Rp0 |

## Pemasangan (±1 jam, sekali saja)

### 1. Siapkan akun Meta
1. Ubah IG @unitedgo.id ke akun **Professional (Creator/Business)**.
2. Hubungkan IG ke **Facebook Page** United Go (Pengaturan Page → Akun Tertaut → Instagram).
3. Buka **developers.facebook.com** → *Create App* → tipe **Business**.
4. Di **Graph API Explorer**: pilih app-mu, pilih Page, centang izin
   `pages_show_list, pages_read_engagement, pages_manage_posts, pages_manage_engagement,
   instagram_basic, instagram_content_publish, instagram_manage_comments, instagram_manage_insights`
   → *Generate Access Token*.
5. Tukar jadi token jangka panjang: buka **Access Token Debugger** → *Extend Access Token*.
   Lalu panggil `GET /me/accounts` dengan token itu → ambil `access_token` milik Page
   (Page token dari user token jangka panjang **tidak kedaluwarsa**).
6. Catat: **Page ID** (dari `/me/accounts`) dan **IG User ID**
   (`GET /{page-id}?fields=instagram_business_account`).

> App cukup mode *Development* karena hanya dipakai untuk akunmu sendiri (kamu admin app & Page).

### 2. Ambil API key AI gratis
- Gemini: **aistudio.google.com** → *Get API key*
- Groq (cadangan): **console.groq.com** → *API Keys*

### 3. Pasang di GitHub
1. Buat repo **privat** baru, unggah seluruh folder ini.
2. *Settings → Secrets and variables → Actions → New repository secret*:
   `GEMINI_API_KEY`, `GROQ_API_KEY`, `META_PAGE_TOKEN`, `META_PAGE_ID`, `META_IG_USER_ID`
3. (Opsional) tab *Variables*: `AUTO_REPLY` = `1` untuk mengaktifkan agen Community.
4. Tab **Actions** → *United Go Office* → **Run workflow** (task `post`) untuk uji pertama.

### 4. Uji di komputer sendiri (opsional)
```bash
pip install -r requirements.txt && python -m playwright install chromium
python run.py post --kind fpl_captain     # tanpa token = mode DRAFT, hasil di folder output/
```

## Saran mode aman (minggu pertama)
Jalankan **tanpa** `META_PAGE_TOKEN` dulu: kantor tetap bekerja tapi hanya menyimpan draft
(unduh dari tab Actions → artifact *hasil-…*). Setelah 3–5 draft terlihat bagus, isi token.

## Mesin Uang
1. **Funnel FPL Squad Hack** — tool gratis = magnet follower → arahkan ke versi/fitur premium.
2. **Grup Premium** (Telegram/WA, langganan via Lynk.id/Trakteer/Saweria) — tips kapten, chip, mini-league berhadiah.
3. **Affiliate** Shopee/Tokopedia — jersey, sepatu bola, merch (link di bio).
4. **Monetisasi Facebook** — Page bisa mendaftar program *Content Monetization* Meta bila memenuhi syarat.
5. **Endorse/sponsor** — makin konsisten posting, makin mudah jual paket endorse ke toko jersey/brand lokal.

Ubah teks CTA & link di `config.yaml` → `monetization`.

## Aturan main (penting)
- **Hak cipta:** template sengaja tanpa logo klub & foto pemain resmi. Berita hanya diambil judulnya lalu ditulis ulang.
- **Kontrol kualitas:** AI bisa salah. Cek draft berkala; ubah `calendar` kalau ada jenis konten yang tidak cocok.
- **Batas IG:** maks 50 postingan API per 24 jam (kita hanya pakai 2).
- Data FPL hanya tersedia saat musim berjalan; di luar musim, ganti kalender ke `mu_news` & `engagement_poll`.
