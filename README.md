# 📘 Dokumentasi Laravel for Rust — Toko Grosir

Blueprint implementasi aplikasi web **Toko Grosir** menggunakan **Laravel for Rust v0.7.0**, Rust, MiniJinja, Tailwind CSS v4, Vite Plus, dan daisyUI 5 dengan tema light warm-neutral.

Repository ini berisi dokumentasi dan contoh implementasi bertahap, bukan source code aplikasi yang dapat langsung dijalankan. Setiap contoh kode harus dicocokkan dengan skeleton dan framework pada versi target.

## Versi dan status

- **Target dokumentasi:** Laravel for Rust **v0.7.0**, dengan dependency framework dipin ke `=0.7.0`.
- **Framework:** [laravel/rust-framework v0.7.0](https://github.com/laravel/rust-framework/tree/v0.7.0).
- **Skeleton CLI:** [laravel/rust v0.7.0](https://github.com/laravel/rust/tree/v0.7.0).
- **Changelog:** [Laravel Rust v0.7.0](https://github.com/laravel/rust-framework/blob/v0.7.0/CHANGELOG.md).
- **Upgrade guide:** [Laravel Rust upgrade guide](https://github.com/laravel/rust-framework/blob/v0.7.0/docs/upgrade.md).
- **Branch `main`:** snapshot pembanding dokumentasi versi sebelumnya; tidak diubah dalam pekerjaan migrasi ini.
- **Branch `draft`:** jalur aktif untuk audit dan migrasi dokumentasi v0.7.0.

Laravel Rust masih beta. Perubahan API dapat terjadi pada minor release sebelum 1.0. Versi framework, skeleton, dan dokumentasi harus selalu dipasangkan pada tag yang sama.

## Audit migrasi v0.5.0 → v0.7.0

Upgrade lintas versi harus membaca dan menerapkan bagian upgrade guide secara berurutan: v0.6.0, lalu v0.7.0. Perubahan yang relevan terhadap blueprint Toko Grosir:

### v0.6.0

- **Pluralisasi tabel dan resource route berubah.** Model domain yang digunakan di tutorial tetap menghasilkan nama tabel konvensional yang sama: `User → users`, `Product → products`, `Order → orders`, `OrderItem → order_items`, `StockMovement → stock_movements`, dan `Return → returns`. Karena itu, data bisnis dan nama tabel tutorial tidak perlu diubah.
- **Resource route parameter berubah untuk beberapa nama tidak beraturan.** Tutorial mendeklarasikan route secara manual dan tidak memakai macro `resource!`, sehingga tidak terkena perubahan parameter tersebut.
- **Login throttling aktif secara default.** Method `attempt` dan `validate` pada guard `Auth<User>` membatasi percobaan login menjadi lima kali per menit untuk identitas login dan jaringan client. Tutorial menggunakan `auth.attempt(...)` dan tidak menambahkan penghitung throttling buatan sendiri.
- **Perubahan API lain** seperti `RelationCount`, `isolation_lock_expires_at`, struct konfigurasi S3/Mail/AI, dan rule `distinct` tidak digunakan oleh contoh aplikasi ini.

### v0.7.0

- `config::app::App` memperoleh field `asset_url`. Blueprint menggunakan `Application::configure()` dari skeleton, bukan membangun struct `App` secara manual, sehingga tidak memerlukan field tambahan.
- `ASSET_URL` kini benar-benar digunakan helper `vite()` untuk membentuk URL aset. Biarkan kosong untuk host aplikasi; isi hanya jika aset build disajikan melalui CDN.
- Perubahan AI conversation/file, HTTP/2, dan SQS region tidak mengubah alur toko karena fitur tersebut tidak dipakai dalam blueprint SQLite + MiniJinja ini.

### Keputusan yang dipertahankan

- **Tidak mengubah data bisnis.** Role, produk, harga, stok, order, item order, stock movement, retur, status, dan contoh data tetap dipertahankan.
- **MiniJinja tetap menjadi server-side template engine.**
- **daisyUI 5 menjadi component/design system utama** di atas Tailwind CSS v4. Komponen semantik seperti `btn`, `card`, `fieldset`, `badge`, `alert`, `table`, dan `stat` tetap dipakai; tema light memakai palet warm-neutral, surface putih, border halus, dan primary gelap.
- **Skeleton v0.7.0 tetap menjadi sumber bootstrap.** Jangan mengganti `src/main.rs`, `src/app.rs`, `src/lib.rs`, konfigurasi Vite, atau script package dengan potongan dari versi lain.
- **Migration tetap forward-only** menggunakan fungsi `migrate(tx)` dan `laravel::db::Transaction` sesuai API framework. Untuk tutorial ini, setiap perubahan pada tabel yang sudah ada dilakukan dengan mengedit migration `create_*_table` asal; migration baru dibuat hanya untuk tabel baru.
- **Seeder menjadi sumber data contoh yang stabil.** Gunakan atribut model `#[default]` dan default kolom database untuk field opsional/default agar initializer seeder tidak perlu diedit berulang kali setiap model bertambah field.

## 🏪 Konteks Aplikasi dan Sumber Kebenaran Role

Toko grosir memberi konteks nyata untuk fitur framework. Nama yang tampil pada antarmuka dan nilai yang disimpan pada `users.role` harus dibedakan. Tabel ini adalah **sumber kebenaran tunggal** untuk seluruh bab.

| Nama pengguna | Nilai `users.role` | Tanggung jawab utama |
|---|---|---|
| Guest | — (tidak disimpan) | Mengakses katalog publik tanpa autentikasi |
| Member | `member` | Melihat harga member dan membuat pesanan online |
| Kasir | `kasir` | Mencatat penjualan langsung/POS |
| Petugas gudang | `gudang` | Menerima barang dan memindahkan stok gudang ke etalase |
| Penata barang | `penata_barang` | Mengatur saldo dan penyesuaian stok etalase |
| Kurir | `kurir` | Memproses pengiriman untuk order yang ditugaskan |
| Manajer | `manajer` | Membaca laporan dan dashboard bisnis |
| Admin | `admin` | Mengelola katalog dan publikasi produk, administrasi sistem, pengguna, serta aksi yang secara eksplisit diizinkan |

Guest bukan nilai role pada database; ia berarti belum ada pengguna terautentikasi. Sebaliknya, `petugas gudang` adalah label antarmuka, sedangkan string yang disimpan dan diperiksa middleware adalah `gudang`. Setiap route tetap menggunakan allow-list role yang eksplisit: keberadaan role `admin` tidak berarti admin otomatis melewati semua grup akses, misalnya keranjang yang khusus untuk member.

Setiap fitur dibangun karena kebutuhan proses bisnis, bukan hanya untuk mendemonstrasikan API.

## 📁 Struktur Dokumentasi

| # | File | Isi |
|---|---|---|
| 01 | [01 — Setup & Instalasi](01-setup-instalasi.md) | Toolchain, Laravel CLI, skeleton v0.7.0, SQLite, frontend |
| 02 | [02 — Routing, Handler, & View](02-routing-handler-view.md) | Modular route, handler, URL handler, MiniJinja, custom error page, Tailwind, daisyUI |
| 03 | [03 — Model, Database, & Seeder](03-model-database-seeder.md) | Model, migration, seeder, query dasar |
| 04 | [04 — Query, Filter, & Validasi](04-query-filter-validasi.md) | Query filters, validasi, pagination |
| 05 | [05 — Autentikasi](05-autentikasi.md) | Register, login, logout, session, middleware auth |
| 06 | [06 — Role, Middleware, & Dashboard](06-role-middleware.md) | Role, otorisasi, middleware, dashboard |
| 07 | [07 — Katalog Harga Member](07-katalog-harga-member.md) | Harga normal/member, katalog, detail produk |
| 08 | [08 — Kelola Produk](08-kelola-produk.md) | CRUD produk dan publikasi |
| 09 | [09 — Kasir POS](09-kasir-pos.md) | Keranjang kasir, order, item, struk |
| 10 | [10 — Pemisahan Stok, Ledger, & Integrasi POS](10-pemisahan-stok-ledger.md) | Skema dua lokasi stok, ledger, integrasi kasir dan CRUD produk |
| 11 | [11 — Operasional Gudang, Etalase, & Riwayat](11-operasional-gudang-etalase.md) | Handler gudang/etalase, view, riwayat, route dan verifikasi |
| 12 | [12 — Keranjang & Checkout Online](12-keranjang-checkout-online.md) | Session cart, validasi harga/stok dan transaksi checkout |
| 13 | [13 — Detail Pesanan & Kurir](13-detail-pesanan-kurir.md) | Detail order, otorisasi, penugasan dan status pengiriman |
| 14 | [14 — Laporan & Dashboard Manajer](14-laporan-dashboard.md) | Penjualan, produk terlaris, kondisi stok |
| 15 | [15 — Pembatalan, Retur, & Transaksi](15-pembatalan-retur-transaksi.md) | Pembatalan, retur, konsistensi transaksi |
| 16 | [16 — Testing](16-testing.md) | Testing HTTP, integrasi, regresi, dan smoke test UI |

## 🧭 Urutan belajar

Baca Bab 1–6 secara berurutan untuk membangun fondasi aplikasi. Bab 7–9 membangun katalog, pengelolaan produk, dan POS. Bab 10–11 memisahkan stok gudang/etalase dan menyelesaikan alur persediaan. Bab 12–13 membangun pesanan online hingga pengiriman. Bab 14–15 melengkapi laporan, pembatalan, retur, dan konsistensi data; Bab 16 membahas pengujian.

Bab 10–13 menyentuh skema dan alur lintas fitur. Selesaikan bagian-bagiannya secara berurutan karena bab lanjutan memakai model, migration, dan handler dari bagian sebelumnya.

## Prinsip implementasi

1. **Mulai dari skeleton resmi v0.7.0.** Pertahankan bootstrap, konfigurasi, dan struktur yang dibuat generator.
2. **Gunakan satu sumber kebenaran untuk skema.** Jika field berubah, perbarui migration asal, model, handler, view, dan test. Seeder hanya diubah jika bentuk data awal memang berubah; field default pada model tidak perlu ditulis ulang pada setiap initializer.

> **Pemetaan tipe ID:** skeleton resmi v0.7.0 menetapkan `User.id` sebagai `u64`. Model domain tutorial seperti `Product`, `Order`, dan `StockMovement` memakai `i64`, mengikuti pola primary key dan foreign key pada dokumentasi model Laravel Rust. Pada lapisan database, `table.id()` dan `table.foreign_id()` menghasilkan unsigned big integer. Karena field foreign key ke pengguna di tutorial direpresentasikan sebagai `i64`, konversi `user.id as i64` pada handler harus tetap eksplisit. Sebaliknya, input untuk `User::find` dan DTO yang membaca `users.id` dapat memakai `u64`. Jangan menghapus cast atau mengubah tipe secara parsial; perubahan strategi ID harus memperbarui model, DTO input, query, serta field foreign key secara bersamaan.
3. **Jaga kontrak role.** Gunakan hanya nilai `users.role` pada tabel role di atas. Label seperti "Petugas gudang" tidak boleh dipakai sebagai string database; kode yang benar adalah `gudang`.
4. **Harga dan stok selalu diverifikasi di server.** Harga normal disimpan pada `price`; diskon member disimpan sebagai nominal `member_discount` dan harga member dihitung sebagai `price - member_discount`. Jangan menyimpan harga member sebagai field ketiga atau mempercayai nominal dari browser.
5. **Nama kolom stok konsisten.** `products.stock` adalah saldo gudang (ditampilkan dengan label "Stok Gudang"), sedangkan `products.stock_etalase` adalah saldo etalase. Penerimaan dan pemindahan gudang menggunakan `stock`; POS dan pesanan online hanya menjual dari `stock_etalase`.
6. **Gunakan satu identifier transaksi.** `orders.id` adalah identifier order untuk POS dan online, ditampilkan ke pengguna sebagai `#ID`. Tutorial tidak membuat counter harian atau kolom `order_number` terpisah.
7. **Gunakan transaksi untuk operasi multi-tabel.** Order, order items, stok, dan ledger harus konsisten.
8. **Otorisasi di server.** Menyembunyikan tombol pada template bukan pengganti middleware/policy.
9. **Jangan mengarang API.** Jika sebuah API belum ditemukan di dokumentasi resmi v0.7.0, jangan menuliskannya sebagai contoh yang siap disalin.
10. **Gunakan design system bersama.** Template MiniJinja tetap memakai komponen daisyUI. Tema light mengatur komposisi warna agar netral dan clean; class komponen hanya mengatur presentasi, bukan perilaku atau otorisasi.
11. **Kelompokkan route berdasarkan domain.** `src/routes/web.rs` menjadi aggregator; setiap fitur mendaftarkan endpoint di file tersendiri pada `src/routes/web/`. Jangan membiarkan satu file route menampung seluruh endpoint aplikasi.
12. **Bedakan pemeriksaan statis dan runtime.** Pemeriksaan Markdown tidak membuktikan aplikasi berhasil dikompilasi atau berjalan.

Perintah `laravel migrate:fresh --seed` bersifat destruktif: perintah ini menghapus seluruh data pada database yang dipilih sebelum membangun ulang skema dan menjalankan seeder. Gunakan hanya pada database development/tutorial yang boleh dihapus; buat backup dan pastikan URL database sudah benar.

## Prasyarat

- Rust toolchain **1.99 atau lebih baru**, sesuai skeleton v0.7.0.
- Laravel CLI yang mendukung generator Rust.
- Node.js sesuai `engines` skeleton v0.7.0: `^22.18.0 || ^24.11.0 || >=26.0.0`.
- Git.
- SQLite untuk pengembangan awal.
- Pada Windows, Visual Studio Build Tools diperlukan untuk target Rust MSVC. MSYS2 UCRT64 tetap menjadi toolchain C/C++ terpisah dan bukan pengganti linker MSVC.

Instruksi instalasi rinci ada di [Bab 1](01-setup-instalasi.md).

## Pemeriksaan otomatis

Jalankan pemeriksaan dokumentasi dari root repository:

```bash
python scripts/check_docs.py
```

Pemeriksaan ini memvalidasi urutan file Bab 01–16, tautan relatif antardokumen, pasangan pembuka/penutup code fence, penanda bahasa, serta pola tipe generik `Option<T>`, `Query<T>`, dan `Valid<T>` pada blok Rust. GitHub Actions menjalankannya pada setiap push dan pull request ke branch `draft`.

Pemeriksaan tersebut bersifat statis. Ia membantu mencegah regresi dokumentasi, tetapi tidak menggantikan `cargo check`, `cargo test`, build frontend, atau pengujian aplikasi Toko Grosir.

## Batasan dokumentasi

Dokumentasi ini tidak mengklaim bahwa aplikasi contoh sudah melewati `cargo check`, `cargo clippy`, `cargo test`, build Vite, atau pengujian browser. Validasi tersebut harus dilakukan pada source code aplikasi Toko Grosir yang memakai dependency v0.7.0. Pemeriksaan statis pada repository dokumentasi hanya memverifikasi konsistensi teks, tautan, dan contoh yang dapat diaudit tanpa menjalankan aplikasi.

---

*Dokumentasi ini adalah blueprint implementasi yang terus berkembang. Tujuannya bukan sekadar memberi resep, tetapi menjaga alasan teknis dan keputusan bisnis tetap dapat dipahami ketika proyek dibuka kembali setelah beberapa waktu.*
