# 📘 Dokumentasi Laravel for Rust — Toko Grosir

Catatan pengembangan aplikasi web **Toko Grosir** menggunakan **Laravel for Rust v0.5.0**, MiniJinja, Tailwind CSS v4, Vite Plus, dan daisyUI 5 v4, Vite Plus, dan daisyUI 5. Repository ini adalah dokumentasi/tutorial bertahap, bukan source code aplikasi yang dapat langsung dijalankan.

Tujuannya adalah menjelaskan alasan bisnis, desain data, alur request, dan jebakan implementasi ketika membangun aplikasi toko grosir dari nol.

## Versi dan status

- **Target dokumentasi:** Laravel for Rust **v0.5.0** (dependency dipin ke `=0.5.0`).
- **Referensi framework:** tag [`laravel/rust-framework v0.5.0`](https://github.com/laravel/rust-framework/tree/v0.5.0) pada commit [`f4b1062234b5b20f3d4de43939b1aad4339fc5a7`](https://github.com/laravel/rust-framework/commit/f4b1062234b5b20f3d4de43939b1aad4339fc5a7).
- **Referensi skeleton CLI:** tag [`laravel/rust v0.5.0`](https://github.com/laravel/rust/tree/v0.5.0) pada commit [`2b825621c61a6118256dcc3186a084f18ef2da4b`](https://github.com/laravel/rust/commit/2b825621c61a6118256dcc3186a084f18ef2da4b).
- **Branch `main`:** snapshot dokumentasi v0.4.x yang dipertahankan sebagai pembanding; belum boleh dianggap sebagai rilis aplikasi yang telah diuji runtime.
- **Branch `draft`:** tempat pengembangan dokumentasi v0.5.0 sebelum ditinjau dan dipromosikan.
- API Laravel for Rust masih dapat berubah sebelum 1.0. Selalu cocokkan contoh dengan versi dependency yang benar-benar dipakai proyek dan pertahankan `Cargo.lock` pada aplikasi.

## Catatan perubahan v0.5.x

Saat memperbarui proyek dari v0.4.x, baca [changelog resmi](https://github.com/laravel/rust-framework/blob/v0.5.0/CHANGELOG.md) dan [upgrade guide](https://github.com/laravel/rust-framework/blob/v0.5.0/docs/upgrade.md). Beberapa perubahan v0.5.0 yang perlu diingat:

- Skeleton menambahkan `APP_LOCALE` dan `APP_FALLBACK_LOCALE`; keduanya sudah dicantumkan di Bab 1.
- Hasil dispatch job unik dapat berupa `Option`; jangan mengasumsikan dispatch selalu menghasilkan job ID.
- Penanganan koneksi database yang terputus berubah; helper `retry_on_lost_connection()` dihapus.
- Perilaku `Auth::validate` diperbarui untuk route stateless ketika session guard terdaftar.
- Laravel Rust masih beta dan minor release dapat mengubah API publik sebelum 1.0.

Bab-bab tutorial ini tidak menggunakan semua fitur tersebut. Catatan ini disertakan agar perubahan versi yang tidak tampak langsung pada alur toko tetap tidak terlewat ketika dependency dinaikkan.

## 🏪 Kenapa Toko Grosir?

Tema toko grosir memberi konteks nyata untuk fitur framework:

- **Guest** melihat katalog dan harga normal.
- **Member** melihat harga khusus dan membuat pesanan online.
- **Kasir** mencatat penjualan langsung.
- **Petugas gudang** menerima barang dan memindahkan stok.
- **Penata barang** mengelola stok etalase.
- **Kurir** mengelola pengiriman.
- **Manajer** membaca laporan bisnis.
- **Admin** mengelola konfigurasi dan pengguna.

Setiap fitur dibangun karena kebutuhan proses bisnis, bukan hanya untuk mendemonstrasikan API.

## 📁 Struktur Dokumentasi

| # | File | Isi |
|---|---|---|
| 1 | [01 — Setup & Instalasi](01-setup-instalasi.md) | Toolchain, Laravel CLI, skeleton, SQLite, frontend |
| 2 | [02 — Routing, Handler, & View](02-routing-handler-view.md) | Router, handler, URL handler, MiniJinja, Tailwind, daisyUI layout |
| 3 | [03 — Model, Database, & Seeder](03-model-database-seeder.md) | Model, migration, seeder, query dasar |
| 4 | [04 — Query, Filter, & Validasi](04-query-filter-validasi.md) | Query filters, validasi, pagination |
| 5 | [05 — Autentikasi](05-autentikasi.md) | Register, login, logout, session, middleware auth |
| 6 | [06 — Role, Middleware, & Dashboard](06-role-middleware.md) | Role, otorisasi, middleware, dashboard |
| 7 | [07 — Katalog Harga Member](07-katalog-harga-member.md) | Harga normal/member, katalog, detail produk |
| 8 | [08 — Kelola Produk](08-kelola-produk.md) | CRUD produk dan publikasi |
| 9 | [09 — Kasir POS](09-kasir-pos.md) | Keranjang kasir, order, item, struk |
| 10 | [10 — Stok Gudang & Etalase](10-stok-gudang-etalase.md) | Pemisahan stok dan stock movement |
| 11 | [11 — Pesanan Online & Kurir](11-pesanan-online-kurir.md) | Keranjang online, checkout, status pengiriman |
| 12 | [12 — Laporan & Dashboard Manajer](12-laporan-dashboard.md) | Penjualan, produk terlaris, kondisi stok |
| 13 | [13 — Pembatalan, Retur, & Transaksi](13-pembatalan-retur-transaksi.md) | Pembatalan, retur, konsistensi transaksi |
| 14 | [14 — Testing](14-testing.md) | Testing HTTP, integrasi, dan regresi |

## 🧭 Urutan belajar

Baca Bab 1–6 secara berurutan untuk membangun fondasi aplikasi. Bab 7–10 menambahkan alur toko fisik. Bab 11–13 menambahkan pesanan online, laporan, pembatalan, retur, dan konsistensi data. Bab 14 membahas pengujian.

Bab 11–14 menyentuh alur lintas fitur dan skema yang lebih kompleks. Jangan menyalin potongan kode secara terpisah tanpa menerapkan migration dan perubahan model dari bab sebelumnya.

## Prinsip implementasi

1. **Mulai dari skeleton resmi.** Pertahankan bootstrap, konfigurasi, dan struktur yang dibuat generator.
2. **Gunakan satu sumber kebenaran untuk skema.** Jika field berubah, perbarui migration, model, handler, seeder, view, dan test.
3. **Harga dan stok selalu diverifikasi di server.** Jangan mempercayai nominal atau ketersediaan yang dikirim browser.
4. **Gunakan transaksi untuk operasi multi-tabel.** Order, order items, stok, dan ledger harus konsisten.
5. **Otorisasi di server.** Menyembunyikan tombol pada template bukan pengganti middleware/policy.
6. **Jangan mengarang API.** Jika sebuah API belum ditemukan di dokumentasi resmi versi target, jangan menuliskannya sebagai contoh yang siap disalin.
7. **Gunakan design system bersama.** Template MiniJinja memakai komponen daisyUI dan semantic color tokens agar form, tabel, kartu, navigasi, dan status konsisten. daisyUI hanya mengatur presentasi, bukan perilaku atau otorisasi.
7. **Bedakan pemeriksaan statis dan runtime.** Repository ini berisi Markdown; pemeriksaan tautan dan pola kode tidak membuktikan aplikasi berhasil dikompilasi.

## Prasyarat

- Rust toolchain sesuai persyaratan Laravel Rust v0.5.x.
- Laravel CLI terbaru yang mendukung opsi Rust.
- Node.js sesuai rentang `engines` pada skeleton resmi.
- Git.
- SQLite untuk pengembangan awal.
- Pada Windows, Visual Studio Build Tools diperlukan untuk target Rust MSVC. MSYS2 UCRT64 tetap direkomendasikan sebagai toolchain GCC/GDB terpisah untuk C/C++ dan target GNU.

Instruksi instalasi rinci ada di [Bab 1](01-setup-instalasi.md).

## Batasan dokumentasi

Dokumentasi ini tidak mengklaim bahwa aplikasi contoh sudah melewati `cargo check`, `cargo test`, atau pengujian browser. Validasi tersebut harus dilakukan pada source code aplikasi Toko Grosir yang memakai versi dependency yang sama. Periksa changelog dan upgrade guide resmi sebelum menaikkan versi framework.

---

*Dokumentasi ini adalah catatan implementasi yang terus berkembang. Tujuannya bukan sekadar memberi resep, tetapi menjaga alasan teknis dan keputusan bisnis tetap dapat dipahami ketika proyek dibuka kembali setelah beberapa waktu.*
