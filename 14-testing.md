# Bab 14 — Testing

###### [← Sebelumnya: 13 — Pembatalan, Retur, & Transaksi Database](./13-pembatalan-retur-transaksi.md) | [Daftar Isi](./README.md)

---

## 🎯 Konteks

Testing memastikan perubahan pada satu fitur tidak merusak fitur lain. Untuk Toko Grosir, bagian yang paling penting diuji adalah autentikasi, otorisasi, checkout, konsistensi stok, pembatalan, dan retur.

Bab ini menggunakan **testing API Laravel Rust v0.5.x**. Jangan mencampur pola testing framework ini dengan `#[tokio::test]`, `TestClient::new()`, atau helper buatan sendiri yang tidak tercantum dalam dokumentasi resmi.

## 🧪 Testing API resmi

Laravel Rust menyediakan test attribute dan application test harness. Bentuk dasar integration test:

```rust
use laravel::testing::prelude::*;

#[laravel::test]
async fn the_application_returns_a_successful_response(app: Application) {
    app.get("/").await.assert_ok();
}
```

`#[laravel::test]` menyiapkan konteks test framework. Parameter `Application` adalah aplikasi yang akan menerima request simulasi. Assertion dilakukan pada response yang dikembalikan oleh request.

Untuk route yang menerima JSON, gunakan builder `.json(...)`:

```rust
use laravel::testing::prelude::*;
use serde_json::json;

#[laravel::test]
async fn login_route_accepts_a_json_request(app: Application) {
    let response = app
        .post("/login")
        .json(json!({
            "email": "member@tokogrosir.test",
            "password": "password"
        }))
        .await;

    // Pilih assertion sesuai kontrak route login:
    // redirect jika login berbasis form, atau status sukses jika endpoint JSON.
    assert!(response.status().is_success() || response.status().is_redirection());
}
```

Jangan mengasumsikan semua route harus mengembalikan status 200. Route form umumnya melakukan redirect setelah berhasil, sedangkan endpoint JSON dapat mengembalikan status sukses secara langsung.

## 👤 Menguji route yang membutuhkan autentikasi

Test harness mendukung autentikasi test melalui `.acting_as(&user)`. Gunakan object model user yang dibuat melalui fixture atau setup database test, bukan email/string yang ditebak oleh test client.

Pola request terautentikasi:

```rust
use laravel::testing::prelude::*;

#[laravel::test]
async fn authenticated_user_can_open_dashboard(app: Application) {
    let user = /* buat User fixture dengan role yang sesuai */;

    app.get("/dashboard")
        .acting_as(&user)
        .await
        .assert_ok();
}
```

Baris pembuatan fixture di atas sengaja ditulis sebagai titik integrasi, bukan API framework. Implementasikan fixture memakai model, factory, atau seeder yang memang tersedia pada aplikasi. Jangan menyalin helper fiktif.

## 🛡️ Matriks pengujian otorisasi

Buat test terpisah untuk setiap batas akses. Minimal:

| Route | Guest | Member | Kasir | Gudang | Kurir | Manajer/Admin |
|---|---:|---:|---:|---:|---:|---:|
| `/katalog` | 200 | 200 | 200 | 200 | 200 | 200 |
| `/kasir` | Redirect/login | 403 | 403 | 403 | 403 | Sesuai policy |
| `/gudang` | Redirect/login | 403 | 403 | 200 | 403 | Sesuai policy |
| `/kurir` | Redirect/login | 403 | 403 | 403 | 200 | Sesuai policy |
| `/manajer` | Redirect/login | 403 | 403 | 403 | 403 | 200 |

Sesuaikan status guest dengan middleware yang digunakan. Jika route memakai `Authenticate`, guest biasanya diarahkan ke login; jika hanya memakai middleware role, hasilnya dapat berupa 403. Yang harus diuji adalah kontrak route aktual, bukan tabel ini secara membabi buta.

## 📦 Invariant bisnis yang wajib diuji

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

Jika order item memiliki quantity 3, retur quantity 4 harus ditolak. Retur yang berhasil harus tercatat dan menambah stok gudang, bukan stok etalase.

### 5. Kurir hanya boleh melakukan transisi status yang sah

Uji transisi berikut:

- `pending` → `shipping`
- `shipping` → `delivered`

Transisi `delivered` → `shipping` atau pengambilan order yang sudah dibatalkan harus ditolak. Jika sistem nantinya menyimpan `courier_id`, tambahkan pengujian bahwa kurir tidak dapat mengubah order milik kurir lain.

## 🗄️ Database test

Gunakan konfigurasi testing yang disediakan skeleton Laravel Rust. Periksa `src/testing.rs` dan konfigurasi environment test yang dihasilkan generator v0.5.x. Skeleton mengatur database test dan layanan pendukung agar test tidak memakai database development secara tidak sengaja.

Jangan menjalankan test terhadap database produksi. Jangan mengandalkan data yang tersisa dari test sebelumnya. Setiap test harus menyiapkan data yang dibutuhkannya sendiri atau menggunakan fixture yang terisolasi.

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

Jangan menambahkan `tokio` sebagai dev-dependency hanya untuk menggunakan `#[tokio::test]` jika test tersebut seharusnya memakai `#[laravel::test]`. Tambahkan dependency test tambahan hanya ketika kode test memang membutuhkannya dan versi framework tidak sudah menyediakan dependensi terkait.

## 🧭 Checklist sebelum merge

- [ ] `cargo check` berhasil.
- [ ] `cargo test` berhasil.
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
