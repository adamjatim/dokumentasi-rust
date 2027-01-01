# Bab 14 — Testing

###### [← Sebelumnya: 13 — Pembatalan, Retur, & Transaksi Database](./13-pembatalan-retur-transaksi.md) | [Daftar Isi](./README.md)

---

## 🎯 Konteks

Testing memastikan perubahan pada satu fitur tidak merusak fitur lain. Untuk Toko Grosir, bagian yang paling penting diuji adalah autentikasi, otorisasi, checkout, konsistensi stok, pembatalan, dan retur.

Bab ini menggunakan **testing API resmi Laravel Rust v0.7.0**. `#[laravel::test]` dipilih karena macro tersebut mendaftarkan fungsi ke test harness Rust dan, ketika fungsi menerima parameter `Application`, membuat aplikasi khusus test lalu menjalankan fungsi di dalam scope aplikasi. Dengan begitu, request dapat melewati middleware, routing, handler, dan error handling tanpa membuka port jaringan.

`#[tokio::test]` menyediakan runtime async, tetapi tidak otomatis membangun aplikasi atau konteks testing Laravel; karena itu, ia bukan pengganti langsung untuk application test. API test v0.7.0 juga tidak memakai constructor `TestClient::new()`: method request seperti `.get()`, `.post()`, dan `.patch()` tersedia pada `Application` melalui `laravel::testing::prelude::*`. Helper tambahan untuk fixture atau aturan domain tetap boleh dibuat selama tidak mengklaim sebagai API framework. Bentuk dan lifecycle ini dijelaskan pada [Testing — Laravel Rust v0.7.0](https://github.com/laravel/rust-framework/blob/v0.7.0/docs/testing.md).

## 🧪 Testing API resmi

Laravel Rust menyediakan test attribute dan application test harness. Bentuk dasar integration test:

```rust
use laravel::testing::prelude::*;

#[laravel::test]
async fn the_application_returns_a_successful_response(app: Application) {
    app.get("/").await.assert_ok();
}
```

`#[laravel::test]` menyiapkan konteks test framework. Untuk unit test ringan yang tidak membutuhkan aplikasi, fungsi dapat tidak memiliki parameter. Ketika test menerima `Application`, harness membuat aplikasi baru khusus test dan menjalankan test di dalam scope aplikasi tersebut. Assertion dilakukan pada response yang dikembalikan oleh request.

Untuk form web, gunakan builder `.form(...)` dan nyatakan halaman asal request melalui `.from(...)`. Pada tutorial ini checkout online adalah form member di `/keranjang` yang mengirim alamat dan nomor telepon ke `POST /pesanan/checkout`. Test berikut mengirim nilai kosong untuk memeriksa validasi kedua field:

```rust
use app::models::User;
use laravel::model::create;
use laravel::testing::prelude::*;

#[laravel::test]
async fn checkout_requires_shipping_details(app: Application) -> laravel::Result<()> {
    let member = create!(User {
        name: "Member Test",
        email: "checkout-test@example.test",
        password: "password",
        role: "member",
    })
    .await?;

    app.post("/pesanan/checkout")
        .acting_as(&member)
        .from("/keranjang")
        .form([("address", ""), ("phone", "")])
        .await
        .assert_redirect_back_with_errors(&["address", "phone"]);

    Ok(())
}
```

Test memakai user ber-role `member` karena route checkout memang dibatasi untuk member. `.from("/keranjang")` membuat redirect validasi kembali ke halaman yang memuat form checkout. Untuk endpoint JSON, gunakan `.json(...)` dan assertion status/validasi JSON yang sesuai; jangan mengirim payload JSON ke form web hanya karena field-nya sama.

## 👤 Menguji route yang membutuhkan autentikasi

Test harness mendukung autentikasi melalui `.acting_as(&user)`. Buat user dengan macro `create!`, lalu kirim request sebagai user tersebut:

```rust
use app::models::User;
use laravel::model::create;
use laravel::testing::prelude::*;

#[laravel::test]
async fn authenticated_user_can_open_dashboard(app: Application) -> laravel::Result<()> {
    let user = create!(User {
        name: "Member Test",
        email: "member-test@example.test",
        password: "password",
        role: "member",
    })
    .await?;

    app.get("/dashboard")
        .acting_as(&user)
        .await
        .assert_ok();

    Ok(())
}
```

Pada integration test, import model aplikasi melalui crate library aplikasi, misalnya `use app::models::User;`—bukan `crate::models`. Sesuaikan field wajib dengan model aktual. Jika role memiliki default database, field `role` dapat dihilangkan dari `create!` setelah dipastikan atribut model dan migration mendefinisikan default yang sama.

## 🛡️ Matriks pengujian otorisasi

Buat test terpisah untuk setiap batas akses. Minimal:

| Route | Guest | Member | Kasir | Gudang | Penata barang | Kurir | Manajer | Admin |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `/katalog` | 200 | 200 | 200 | 200 | 200 | 200 | 200 | 200 |
| `/keranjang` | Redirect/login | 200 | 403 | 403 | 403 | 403 | 403 | 403 |
| `/admin/products` | Redirect/login | 403 | 403 | 403 | 403 | 403 | 403 | 200 |
| `/kasir` | Redirect/login | 403 | 200 | 403 | 403 | 403 | 403 | 200 |
| `/gudang` | Redirect/login | 403 | 403 | 200 | 403 | 403 | 403 | 200 |
| `/etalase` | Redirect/login | 403 | 403 | 403 | 200 | 403 | 403 | 200 |
| `/stok/riwayat` | Redirect/login | 403 | 403 | 200 | 200 | 403 | 403 | 200 |
| `/kurir/pesanan/{order}/shipping` | Redirect/login | 403 | 403 | 403 | 403 | 200* | 403 | 200 |
| `/manajer` | Redirect/login | 403 | 403 | 403 | 403 | 403 | 200 | 200 |

Guest bukan role database, melainkan request tanpa pengguna terautentikasi. Status redirect/login mengikuti middleware `Authenticate`. Tanda * pada route kurir berarti request tetap harus lolos pemeriksaan bahwa order memang ditugaskan kepada kurir tersebut dan transisi statusnya sah. Route `GET /pesanan/{order}` memakai satu handler bersama dengan allow-list `member`, `kasir`, `kurir`, dan `admin` pada route. Akses selanjutnya tetap bersifat kondisional: member hanya untuk order miliknya, kurir hanya untuk order yang ditugaskan, kasir hanya untuk order yang memenuhi syarat retur, dan admin mengikuti policy handler. Route pembatalan order memakai allow-list `member` dan `admin`; handler mengulang pemeriksaan kepemilikan serta status. Matriks dan skenario ini harus diperbarui bersama setiap perubahan allow-list.

## 📦 Invariant bisnis yang wajib diuji

### Kontrak skema dua lokasi stok

Gunakan satu kontrak nama kolom di seluruh aplikasi:

- `products.stock` adalah saldo gudang dan pada view internal diberi label "Stok Gudang".
- `products.stock_etalase` adalah saldo etalase yang siap dijual; detail produk publik hanya menampilkan nilai ini, bukan saldo gudang.
- Migration Bab 10a tidak mengganti nama atau menghapus `stock`; kolom baru `stock_etalase` dimulai dari nol.
- Penerimaan barang menambah `stock`; pemindahan mengurangi `stock` dan menambah `stock_etalase`.
- POS dan checkout online hanya mengurangi `stock_etalase`.
- Pembatalan order mengembalikan `stock_etalase`; retur barang menambah `stock`.

Pastikan tidak ada query, model, input handler, atau migration aktif yang merujuk pada kolom gudang dengan nama lain. Uji juga bahwa saldo tidak pernah negatif dan setiap perubahan stok memiliki catatan `stock_movements`.

### Verifikasi skema setelah migrate fresh

Pada database khusus testing, jalankan `laravel migrate:fresh --seed` setelah seluruh migration final diperbarui. Pastikan URL database benar-benar menunjuk ke database test yang boleh dihapus. Ambil produk contoh SKU `BRS-5KG`, yang pada seeder memiliki `stock = 50`, lalu pastikan:

- Kolom `products.stock` tersedia dan nilainya `50`.
- Kolom `products.stock_etalase` tersedia dan nilai awalnya `0`.
- Migration asal `create_products_table` mendefinisikan kedua kolom tanpa rename atau drop.
- Seeder tetap menggunakan data produk yang sama; field model yang memiliki `#[default]` tidak perlu ditulis ulang pada setiap initializer.

Pengujian ini memastikan database hasil migration dan seeder sesuai dengan model, handler, dan data contoh pada akhir tutorial.

### 1. Checkout tidak boleh menjual stok negatif

Siapkan produk dengan stok etalase terbatas. Kirim checkout dengan quantity yang melebihi stok. Pastikan:

- Request ditolak.
- Tidak ada order baru.
- Tidak ada order item parsial.
- Stok etalase tidak berubah.
- Tidak ada stock movement penjualan.

### 2. Checkout multi-item bersifat atomik

Siapkan keranjang dengan dua produk. Produk pertama memiliki stok cukup, produk kedua tidak cukup. Checkout harus gagal sebagai satu kesatuan. Jangan sampai order atau pengurangan stok untuk produk pertama tertinggal.

### 3. Pembatalan mengembalikan stok tepat satu kali

Uji pembatalan order `pending`:

- Status berubah menjadi `cancelled`.
- `cancelled_at` terisi.
- Stok etalase kembali sesuai jumlah yang dibatalkan.
- Ledger mencatat pergerakan pembatalan.

Kirim permintaan cancel kedua kali. Stok tidak boleh bertambah lagi. Ini mencegah pengembalian stok ganda akibat request berulang.

### 4. Retur tidak boleh melebihi jumlah pembelian

Jika order item memiliki quantity 3, retur quantity 4 harus ditolak. Retur yang berhasil harus tercatat dan menambah stok gudang, bukan stok etalase. Pastikan juga:

- Guest tidak dapat mengirim retur.
- Role selain `admin` dan `kasir` menerima `403`.
- POS berstatus `completed` dan online berstatus `delivered` dapat diproses.
- POS berstatus selain `completed`, online berstatus selain `delivered`, serta order `cancelled` ditolak.
- ID produk yang tidak terdapat pada order tersebut ditolak.
- Quantity nol/negatif dan alasan kosong atau lebih dari 500 karakter ditolak oleh validasi input.
- Dua request retur untuk order yang sama tidak dapat membuat jumlah kumulatif melebihi quantity pembelian.
- Kegagalan insert ledger membatalkan record retur dan perubahan stok dalam transaksi yang sama.

### 5. Harga member harus dihitung dari harga normal

Gunakan produk dengan `price = 68_000` dan `member_discount = 8_000`. Pastikan guest dan kasir dikenai harga `68_000`, sedangkan member dikenai `60_000`. Pastikan juga:

- `member_discount = 0` menghasilkan harga member sama dengan harga normal.
- `member_discount = price` menghasilkan harga member nol jika kebijakan bisnis mengizinkannya.
- `member_discount > price` ditolak oleh validasi server.
- Nilai diskon negatif ditolak.
- Harga pada `order_items.price` menyimpan harga final saat checkout, bukan dihitung ulang saat riwayat order dibuka.
- Perubahan `price` atau `member_discount` setelah transaksi tidak mengubah snapshot transaksi lama.

POS harus selalu menggunakan `product.price`; diskon member tidak diterapkan pada transaksi kasir kecuali kebijakan POS diubah secara eksplisit.

### 6. Kurir hanya boleh melakukan transisi status yang sah

Uji transisi berikut:

- `pending` → `shipping`
- `shipping` → `delivered`

Transisi `delivered` → `shipping` atau pengambilan order yang sudah dibatalkan harus ditolak. Karena `courier_id` sudah menjadi foreign key nullable pada skema final, uji pula bahwa admin hanya dapat menetapkan user ber-role `kurir` pada order online berstatus `pending`; assignment harus menulis ID kurir ke `orders.courier_id`. Kurir lain dan order yang belum ditugaskan tidak boleh dapat memulai atau menyelesaikan pengiriman.

### 7. Detail pesanan dan laporan produk terlaris

Uji handler `orders::show` dan view `resources/views/orders/show.html`:

- Member dapat membuka detail order miliknya sendiri.
- Member yang mencoba membuka order milik member lain menerima `403`.
- Kurir hanya dapat membuka order yang ditugaskan kepadanya; order kurir lain ditolak.
- Admin dapat membuka detail order.
- Struk POS dan detail pesanan online sama-sama menampilkan `#orders.id`; tidak ada `order_number` terpisah untuk salah satu kanal.
- Kasir dapat membuka detail POS `completed` dan online `delivered` untuk mencatat retur, tetapi tidak dapat membuka order yang belum memenuhi syarat retur.
- Form penugasan kurir hanya muncul untuk admin pada order online berstatus `pending`; setelah disimpan, `orders.courier_id` berisi ID user ber-role `kurir` yang dipilih.
- Tombol mulai pengiriman/konfirmasi diterima hanya muncul untuk admin atau kurir yang berhak dan sesuai status order.
- Form pembatalan hanya muncul untuk admin atau pemilik order online yang masih `pending`.
- Form penerimaan retur hanya muncul untuk admin/kasir pada POS `completed` atau online `delivered`.
- Order POS tidak dapat diubah menjadi `shipping` atau `delivered`, termasuk melalui request HTTP langsung.
- Nama produk, harga, jumlah, subtotal, dan total di halaman detail berasal dari snapshot `order_items` serta `orders`, bukan harga produk terkini.

Uji helper `manager_reports::top_products` dengan dataset terisolasi:

- POS `completed` dan online `delivered` masuk ke agregasi.
- Online `pending` dan `shipping` tidak masuk ke agregasi.
- Produk yang sama tetap menjadi satu baris ranking berdasarkan `product_id`, meskipun snapshot nama pada order item lama berbeda dari nama produk saat ini.
- Urutan ranking berdasarkan unit dibeli terbanyak; jika jumlah sama, urutannya stabil berdasarkan ID produk.
- Periode laporan menggunakan batas awal inklusif dan batas akhir eksklusif.
- `gross_sales` merupakan subtotal bruto sebelum retur/refund, sesuai batas cakupan Bab 12.

## 🗄️ Database test

Untuk menjalankan migration sebelum integration test, pastikan `src/testing.rs` memakai `refresh_database()`. Bentuk konfigurasi test skeleton v0.7.0:

```rust
use laravel::Application;
use laravel::foundation::ApplicationBuilder;

/// Create a fresh application for tests, reading `.env.testing` or `.env` with the overrides below.
pub fn create() -> Application {
    configure().create()
}

pub fn configure() -> ApplicationBuilder {
    crate::configure()
        .for_testing(env!("CARGO_MANIFEST_DIR"))
        .with_envs([
            ("APP_ENV", "testing"),
            ("APP_DEBUG", "true"),
            ("BCRYPT_ROUNDS", "4"),
            ("BROADCAST_CONNECTION", "discard"),
            ("CACHE_STORE", "memory"),
            ("FEATURE_STORE", "memory"),
            ("INERTIA_SSR", "false"),
            ("MAIL_MAILER", "log"),
            ("OTEL_SDK_DISABLED", "true"),
            ("QUEUE_CONNECTION", "sync"),
            ("SEARCH_ENGINE", "database"),
            ("SESSION_DRIVER", "memory"),
            ("SMS_SENDER", "log"),
            ("WORKFLOW_STORE", "memory"),
        ])
        .refresh_database()
}
```

Pertahankan override lain yang dihasilkan skeleton; jangan mengganti seluruh `src/testing.rs` hanya dengan contoh ringkas ini. Buat `.env.testing` dan atur `DATABASE_URL` ke database khusus test (misalnya `sqlite://storage/app/testing.sqlite?mode=rwc`). Jangan arahkan konfigurasi ini ke database development atau produksi. Pastikan direktori penyimpanan dapat ditulis.

Jika mengubah konfigurasi test database:

1. Pastikan URL database mengarah ke database khusus test.
2. Pastikan migration dijalankan pada database tersebut.
3. Pastikan state dibersihkan atau di-refresh sesuai konfigurasi skeleton.
4. Pastikan test tidak berbagi state yang dapat membuat hasil bergantung pada urutan eksekusi.

## ▶️ Menjalankan test

Dari root proyek:

```bash
cargo test
```

Untuk menjalankan test tertentu:

```bash
cargo test nama_test
```

Gunakan opsi Cargo untuk menampilkan output test jika diperlukan:

```bash
cargo test -- --nocapture
```

`#[laravel::test]` adalah pilihan untuk unit test async yang membutuhkan runtime framework atau integration test yang memakai `Application`. Test sinkron murni tanpa aplikasi juga dapat menggunakan attribute yang sama. Tambahkan dependency tambahan hanya jika kode test benar-benar memakai API yang belum disediakan dependency framework.

## 🎨 Pemeriksaan tampilan MiniJinja dan daisyUI

Selain integration test backend, lakukan smoke test manual pada browser setelah `npm run dev`:

- [ ] Layout utama memuat `resources/css/app.css` melalui helper Vite.
- [ ] Tema `light` aktif dengan base warm-neutral, surface putih, border halus, dan primary gelap.
- [ ] Navbar dan konten tidak overflow pada viewport mobile.
- [ ] Katalog menampilkan card dan harga Rupiah dengan benar.
- [ ] Form login, register, dan CRUD menampilkan label, input, serta pesan validasi.
- [ ] Tabel POS, riwayat stok, dan laporan dapat digulir horizontal pada layar kecil.
- [ ] Badge status menggunakan warna yang sesuai dan tidak menjadi satu-satunya penanda status.
- [ ] Tombol aksi tetap mengirim method, CSRF token, dan data yang benar.
- [ ] URI web yang tidak tersedia menghasilkan HTTP 404 dan menampilkan `resources/views/errors/404.html`.
- [ ] Status 4xx tanpa view spesifik memakai `errors/4xx.html`, sedangkan kegagalan 5xx pada konfigurasi `APP_DEBUG=false` memakai `errors/5xx.html`.
- [ ] Request API/JSON tetap menerima payload error JSON, bukan HTML.
- [ ] Komponen visual tidak menyembunyikan kontrol dari pengguna yang tidak berwenang.

daisyUI adalah lapisan komponen visual. Keberadaan class seperti `btn`, `modal`, atau `dropdown` tidak membuktikan bahwa alur bisnis maupun interaksi telah bekerja. Uji form, navigasi, otorisasi, dan responsivitas secara terpisah.

## 🧭 Checklist sebelum merge

- [ ] `cargo fmt --check` berhasil.
- [ ] `cargo check` berhasil.
- [ ] `cargo clippy --all-targets` berhasil tanpa warning yang diabaikan.
- [ ] `cargo test` berhasil.
- [ ] `cargo run -- route:list` menampilkan route yang diharapkan.
- [ ] Setiap handler HTTP hanya terdaftar pada satu route; alias URI menggunakan `route.redirect(...)`, bukan memasang handler yang sama berulang kali.
- [ ] Route detail bersama (misalnya detail pesanan) didaftarkan satu kali, memakai allow-list role eksplisit di route, dan memeriksa kepemilikan/penugasan/status di handler.
- [ ] `npm run build` berhasil untuk aset frontend.
- [ ] Test dijalankan dengan database khusus test.
- [ ] Guest tidak dapat mengakses route terlindungi.
- [ ] Setiap role hanya dapat mengakses route yang diizinkan.
- [ ] Checkout gagal tanpa meninggalkan data parsial.
- [ ] Stok tidak pernah menjadi negatif.
- [ ] Cancel berulang tidak mengembalikan stok dua kali.
- [ ] Retur tidak melebihi jumlah yang dibeli.
- [ ] Status pengiriman hanya berubah melalui transisi yang sah.

## ⚠️ Batas verifikasi contoh

Potongan test di bab ini menunjukkan API test resmi dan bentuk assertion dasar. Fixture `User`, `Product`, `Order`, dan `OrderItem` harus disesuaikan dengan model akhir aplikasi. Karena repository dokumentasi ini tidak berisi source code aplikasi Toko Grosir, tidak ada klaim bahwa seluruh skenario di atas telah dijalankan atau lulus.

---

## ✅ Ringkasan Bab 14

Gunakan `#[laravel::test]` dan `Application` dari testing prelude untuk integration test Laravel Rust. Prioritaskan invariant bisnis dan keamanan: role, stok, transaksi atomik, pembatalan, retur, dan transisi status. Test yang baik harus dapat dijalankan berulang kali dengan database test yang terisolasi.
