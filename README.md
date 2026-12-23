# 📘 Dokumentasi Rust — Toko Grosir

Ini adalah catatan pribadi untuk membangun aplikasi web **toko grosir** menggunakan **Laravel for Rust** (`laravel-rust` v0.4), **MiniJinja**, dan **Tailwind CSS v4**.

Tujuannya bukan membuat framework baru, bukan juga menyalin dokumentasi resmi. Tujuannya adalah **mencatat perjalanan membangun satu aplikasi nyata dari nol sampai bisa dipakai**, supaya ketika suatu saat ada bagian yang lupa, atau ada error yang sudah pernah dipecahkan, semuanya bisa ditemukan lagi di sini.

---

## 🏪 Kenapa Toko Grosir?

Contoh "produk generik" di dokumentasi resmi mudah diikuti, tetapi cepat terasa kosong. Tidak ada alasan kenapa seorang kasir perlu melihat halaman yang sama dengan pelanggan, tidak ada alasan kenapa stok perlu dipisah antara gudang dan etalase, dan tidak ada alasan kenapa seorang kurir perlu tahu status pesanan.

Toko grosir memberi alasan untuk semuanya:

- **Pelanggan** ingin melihat barang dan harga — tapi member mendapat harga lebih murah.
- **Kasir** butuh halaman cepat untuk mencatat penjualan langsung.
- **Petugas etalase** memindahkan barang dari gudang ke rak depan.
- **Petugas gudang** mencatat barang masuk dari supplier.
- **Kurir** mengantar pesanan online.
- **Manajer** mengawasi semuanya.

Dengan tema ini, setiap fitur punya **alasan bisnis** — bukan sekadar "karena framework mendukung". Itu yang membuat catatan ini tetap relevan ketika dibaca ulang.

---

## 👥 Aktor dan Perannya

| Aktor | Peran | Yang bisa dilakukan |
|---|---|---|
| **Guest** | Pengunjung tanpa login | Lihat katalog publik, lihat harga normal |
| **Member** | Pelanggan terdaftar | Lihat harga member, pesan online, lihat riwayat pesanan |
| **Kasir** | Petugas kasir | Buat transaksi penjualan langsung, lihat struk |
| **Penata Barang** | Petugas etalase | Pindahkan stok dari gudang ke etalase, atur tampilan produk |
| **Gudang** | Petugas gudang | Kelola stok gudang, catat barang masuk/keluar |
| **Kurir** | Pengantar pesanan | Lihat daftar antar, ubah status kirim |
| **Manajer** | Pemilik/manager | Kelola produk, lihat laporan, kelola semua role |

Di awal (base), **hanya Guest dan Member** yang benar-benar dibahas. Role lain menyusul di bab fitur, ketika handler-nya memang sudah dibutuhkan.

---

## 📁 Struktur Dokumentasi

Dokumentasi ini terdiri dari **10 file Markdown**. Enam file pertama adalah **fondasi** — setelah Bab 6 selesai, aplikasi sudah hidup: katalog bisa dibuka, pengguna bisa daftar dan login, dan role mulai membatasi akses. Empat file terakhir adalah **fitur toko** yang menempel di atas fondasi tersebut.

| # | File | Isi | Jenis |
|---|---|---|---|
| 1 | [`01-setup-instalasi.md`](01-setup-instalasi.md) | Prasyarat, `laravel new`, `.env`, `Cargo.toml` minimal, struktur direktori, `src/lib.rs` minimal, menjalankan server pertama kali | ✅ Base |
| 2 | [`02-routing-handler-view.md`](02-routing-handler-view.md) | Router, aturan satu handler satu URI, `route.redirect`, handler pertama, MiniJinja, Tailwind, `data!` | ✅ Base |
| 3 | [`03-model-database-seeder.md`](03-model-database-seeder.md) | Model `Product` dan `User`, migration, `#[model]`, seeder barang contoh, query dasar | ✅ Base |
| 4 | [`04-query-filter-validasi.md`](04-query-filter-validasi.md) | `Query<ProductFilters>`, `#[derive(Serialize)]`, validasi `Valid`, filter pencarian & kategori, pagination | ✅ Base |
| 5 | [`05-autentikasi.md`](05-autentikasi.md) | Register, login, logout, session, throttling, `RedirectIfAuthenticated`, `Authenticate` | ✅ Base |
| 6 | [`06-role-middleware.md`](06-role-middleware.md) | Kolom `role` di User, definisi lengkap `require_role`, dashboard per role, policy | ✅ Base |
| 7 | [`07-katalog-harga-member.md`](07-katalog-harga-member.md) | Harga normal vs member, tampilan katalog untuk guest/member, detail produk | 🔶 Fitur |
| 8 | [`08-kelola-produk.md`](08-kelola-produk.md) | CRUD produk oleh manajer & penata barang, form create/edit, atur lokasi etalase | 🔶 Fitur |
| 9 | [`09-kasir-pos.md`](09-kasir-pos.md) | Halaman kasir, keranjang, hitung total, simpan `Order` + `OrderItem`, kurangi stok | 🔶 Fitur |
| 10 | [`10-stok-gudang-etalase.md`](10-stok-gudang-etalase.md) | `StockMovement`, pindah stok gudang → etalase, barang masuk dari supplier, riwayat pergerakan | 🔶 Fitur |

**Status setelah Bab 6:** aplikasi sudah bisa dijalankan, katalog publik tampil, pengguna bisa register/login, dan role mulai membatasi halaman. Itulah definisi "base yang hidup" di dokumentasi ini.

**Status setelah Bab 10:** toko grosir sudah bisa melayani penjualan langsung (kasir) dan pergerakan stok (gudang → etalase). Pesanan online dan kurir menyusul di bab terpisah setelah fondasi ini stabil.

---

## 🧭 Prinsip yang Dipegang

### 1. Base dulu, fitur kemudian

Enam bab pertama sengaja **tidak menyentuh** action, event, listener, queue, atau workflow. Semua logika ditulis langsung di handler. Alasannya sederhana: abstraksi yang dibuat sebelum dibutuhkan hanya menambah lapisan yang harus diingat, tanpa memberi manfaat nyata.

Jika nanti suatu handler sudah terlalu besar dan logikanya dipakai di lebih dari satu tempat, **barulah** action dibuat — dan itu dicatat sebagai bab atau lampiran tersendiri, bukan diselipkan ke bab base.

### 2. URL route berbasis handler

Laravel for Rust mengidentifikasi route melalui fungsi handler. Di template, helper `route(...)` menerima path handler seperti yang ditampilkan oleh `laravel route:list`. Jika beberapa handler memiliki suffix yang sama, gunakan path modul yang lebih lengkap agar tidak ambigu.

Untuk URI lama yang perlu dialihkan, gunakan `route.redirect` (302) atau `route.permanent_redirect` (301).

### 3. Setiap error yang pernah muncul dicatat

Di akhir bab yang relevan, ada bagian **"Catatan Jebakan"** yang berisi error nyata yang pernah terjadi beserta penyebabnya. Ini bagian yang paling sering dibaca ulang di masa depan, karena error yang sama cenderung muncul lagi ketika proyek di-reset atau dibangun ulang.

### 4. Bahasa yang mengalir, bukan resep cepat

Setiap bab dimulai dengan paragraf **Konteks** yang menjelaskan masalah nyata yang dipecahkan bab itu. Blok kode besar selalu didahului kalimat yang menjelaskan perannya dalam alur. Tujuannya supaya catatan ini tetap enak dibaca ketika sedang tidak buru-buru.

---

## 🚫 Yang Sengaja Belum Dibahas

Daftar ini penting supaya ketika membaca ulang, tidak ada kebingungan mencari bagian yang ternyata memang belum ada:

- **Pesanan online dan kurir** — butuh `Order` yang baru ada di Bab 9. Akan menjadi bab terpisah setelah base stabil.
- **Laporan dan dashboard manajer** — butuh data transaksi dari Bab 9.
- **Action, event, listener, queue, workflow** — tidak masuk hitungan 10 file. Jika nanti dipakai, ditambahkan sebagai lampiran atau bab terpisah.
- **Testing** — bisa menjadi lampiran di akhir, atau bab tersendiri jika diperlukan.
- **Upload gambar produk** — opsional, dibahas di Bab 8 jika diperlukan.

---

## 🛠️ Prasyarat

Sebelum mulai Bab 1, pastikan sudah terpasang:

- **Rust** (stable, versi terbaru)
- **C compiler** (untuk beberapa dependensi native)
- **Node.js** (untuk Tailwind CSS v4)
- **Laravel CLI** (`laravel-rust`)
- **Database** — SQLite cukup untuk memulai; PostgreSQL jika ingin mendekati produksi

Cara pemasangan masing-masing ada di Bab 1.

---

## 📌 Cara Membaca Dokumentasi Ini

Jika baru pertama kali, baca berurutan dari Bab 1 sampai Bab 6. Setelah itu aplikasi sudah hidup dan bisa dijalankan — Bab 7 sampai Bab 10 bisa dibaca sesuai kebutuhan fitur.

Jika sedang mencari solusi error tertentu, buka **"Catatan Jebakan"** di akhir bab yang relevan, atau gunakan pencarian teks di seluruh file Markdown untuk pesan error yang muncul.

Jika ingin menambah fitur baru di luar 10 bab ini, buat file baru dengan nomor berikutnya (11, 12, dst.) dan tambahkan barisnya ke tabel struktur di atas — supaya daftar ini tetap menjadi sumber kebenaran tentang apa yang sudah dan belum ditulis.

---

*Dokumentasi ini adalah catatan pribadi. Gaya bahasanya sengaja tidak terlalu singkat dan teknis, tetapi tetap mendalam — supaya tetap nyaman dibaca ulang ketika konteksnya sudah lupa.*