# Bab 14 — Testing
###### [← Sebelumnya: 13 — Pembatalan, Retur, & Transaksi Database](./13-pembatalan-retur-transaksi.md) | [Daftar Isi](./README.md)

---

## 🎯 Konteks

Di Bab 1–13, semua fitur sudah ada: katalog, auth, role, kelola produk, kasir, stok gudang-etalase, pesanan online, kurir, laporan manajer, cancel, retur, dan transaction. Tapi semuanya hanya diuji dengan **membuka browser dan mencoba manual**. Cara ini:

- **Lambat** — setiap perubahan kode butuh menavigasi UI untuk memverifikasi.
- **Tidak bisa diulang** — kalau lupa langkah, harus mulai dari awal.
- **Rentan kelalaian** — lupa satu skenario, bug baru lolos.
- **Tidak menjaga regresi** — fitur yang dulu bekerja bisa rusak tanpa disadari.

Bab ini menambahkan **test otomatis** — kode yang memverifikasi kode. Setelah bab ini selesai:

- Unit test untuk fungsi statistik (`stats::orders`, `stats::products`, `stats::stock`).
- Integration test untuk alur end-to-end: register → login → belanja → checkout → kurir → delivered.
- Test atomisitas transaksi — kalau gagal di tengah, rollback.
- Test role-based access control — setiap role hanya bisa akses yang seharusnya.
- Test edge case: stok tidak cukup, quantity melebihi, cancel order yang sudah shipping.
- Command `cargo test` menjalankan semua test dan memberi hasil hijau/merah.

Yang **belum** dilakukan di bab ini:

- **Test coverage 100%** — test difokuskan pada alur kritis dan edge case, bukan semua baris kode.
- **Browser testing (Playwright, dsb.)** — test di level HTTP dan database, bukan browser.
- **Performance test** — tidak ada load test atau stress test.
- **CI/CD** — test hanya dijalankan lokal; setup GitHub Actions dibahas sebagai lampiran.

Fokus di sini adalah **test yang benar-benar berguna** — bukan test yang menguji semua hal, tapi test yang menangkap bug nyata.

---

## 🧪 Setup Testing

### `Cargo.toml` — development dependencies

Buka `Cargo.toml` dan tambahkan `[dev-dependencies]`:

```toml
[dev-dependencies]
tokio = { version = "1", features = ["full", "test-util"] }
```

Beberapa hal yang perlu diperhatikan:

### 1. Kenapa `tokio` di dev-dependencies?

Handler dan action kita **async** — membutuhkan runtime async. Untuk unit test yang memanggil fungsi async, kita perlu `#[tokio::test]` — bukan `#[test]` biasa. `tokio` di dev-dependencies menyediakan atribut tersebut.

Kalau `tokio` sudah ada di `[dependencies]`, tidak perlu duplikat — cukup pakai yang sudah ada. Tapi menambahkannya di `[dev-dependencies]` memastikan test-only feature aktif (`test-util`).

### 2. Apa itu `test-util`?

Fitur `test-util` di tokio menyediakan `tokio::time::pause()` dan sejenisnya — untuk memanipulasi waktu di test. Kita mungkin tidak memakainya di bab ini, tapi berguna untuk test yang melibatkan timestamp.

### 3. Framework testing helpers

`laravel-rust` mungkin punya modul testing — `laravel::testing` atau sejenisnya — dengan helper untuk:

- Membuat request HTTP fiktif (`get("/katalog")`, `post("/login", data)`, dsb.)
- Memeriksa response (`assert_status(200)`, `assert_redirect("/login")`, dsb.)
- Setup database test (`RefreshDatabase` — migrasi + rollback per test)
- Acting as user (`acting_as(user)`) — memanggil handler sebagai user tertentu

**Cek dokumentasi `laravel-rust` v0.4** untuk nama persisnya. Di bab ini, kita akan memakai **pola umum** yang mungkin sedikit berbeda dengan API aktual — sesuaikan.

### 4. Database test

Test yang menyentuh database sebaiknya memakai **database test terpisah** — bukan database development. Dua pilihan:

- **SQLite in-memory** — cepat, tapi setiap test mulai dari kosong.
- **SQLite file terpisah** (`storage/app/test.sqlite`) — lebih lambat, tapi persistent antar test.

Untuk base, **SQLite in-memory** adalah pilihan yang baik — setiap test akan mendapat database yang bersih. Tambahkan ke `.env.testing` (atau set di setup test):

```env
DB_CONNECTION=sqlite
DATABASE_URL=sqlite::memory:
```

Atau kalau test dijalankan dari command:

```bash
DATABASE_URL="sqlite::memory:" cargo test
```

Ini memastikan test tidak menyentuh database development — kalau ada bug di test, data dev tetap aman.

---

## 📁 Struktur Test

Untuk base, struktur test dibagi dua:

```
tests/
├── integration/
│   ├── mod.rs
│   ├── auth_test.rs
│   ├── katalog_test.rs
│   ├── kasir_test.rs
│   ├── pesanan_test.rs
│   ├── kurir_test.rs
│   ├── cancel_retur_test.rs
│   └── role_access_test.rs
└── unit/
    ├── mod.rs
    └── stats_test.rs
```

Dan konfigurasi di `Cargo.toml`:

```toml
[[test]]
name = "integration"
path = "tests/integration/mod.rs"

[[test]]
name = "unit"
path = "tests/unit/mod.rs"
```

### 1. Kenapa dua file utama?

Cargo mendukung **multiple test targets** — setiap target punya file entry point sendiri. Dengan dua target:

- `cargo test --test unit` — jalankan unit test saja (cepat, tanpa database).
- `cargo test --test integration` — jalankan integration test (lambat, butuh database).
- `cargo test` — jalankan semuanya.

Ini berguna saat iterasi cepat: unit test untuk verifikasi cepat, integration test untuk verifikasi menyeluruh.

### 2. Kenapa `mod.rs` sebagai entry point?

Cargo akan mencari file `tests/unit.rs` atau `tests/unit/mod.rs`. Menggunakan `mod.rs` memudahkan pengorganisasian — semua sub-file dideklarasikan di sini.

### 3. `tests/unit/mod.rs`

```rust
mod stats_test;
```

### 4. `tests/integration/mod.rs`

```rust
mod auth_test;
mod cancel_retur_test;
mod kasir_test;
mod katalog_test;
mod kurir_test;
mod pesanan_test;
mod role_access_test;
```

---

## 🧪 Test Pertama — Unit Test untuk `stats::orders`

Mulai dari yang paling sederhana: fungsi statistik yang hanya membaca data.

Buat file `tests/unit/stats_test.rs`:

```rust
use laravel::time::Timestamp;

use crate::models::{Order, User};

// Helper — buat order untuk test
async fn create_test_order(
    order_number: &str,
    order_type: &str,
    total: i64,
    created_at: Timestamp,
) -> Order {
    let now = laravel::now();

    let order = Order {
        id: 0,
        order_number: order_number.into(),
        user_id: None,
        r#type: order_type.into(),
        status: "completed".into(),
        total,
        address: None,
        phone: None,
        shipping_at: None,
        delivered_at: None,
        cancelled_at: None,
        cancel_reason: None,
        created_at,
        updated_at: now,
    };

    order.save().await.unwrap();
    order
}

#[tokio::test]
async fn test_revenue_between_sums_orders_in_range() {
    // Setup — 3 order di tanggal berbeda
    let today = laravel::now();
    let yesterday = today - chrono::Duration::days(1);
    let last_week = today - chrono::Duration::days(7);

    create_test_order("POS-001", "pos", 100_000, today).await;
    create_test_order("POS-002", "pos", 50_000, today).await;
    create_test_order("POS-003", "pos", 75_000, yesterday).await;
    create_test_order("POS-004", "pos", 200_000, last_week).await;

    // Test — hanya hari ini
    let today_str = today.format("%Y-%m-%d");
    let today_end = format!("{} 23:59:59", today_str);

    let revenue = crate::stats::orders::revenue_between(&today_str, &today_end)
        .await
        .unwrap();

    // Verify — hanya 2 order hari ini (100k + 50k)
    assert_eq!(revenue, 150_000);
}

#[tokio::test]
async fn test_revenue_between_empty_returns_zero() {
    let today = laravel::now();
    let today_str = today.format("%Y-%m-%d");
    let today_end = format!("{} 23:59:59", today_str);

    let revenue = crate::stats::orders::revenue_between(&today_str, &today_end)
        .await
        .unwrap();

    assert_eq!(revenue, 0);
}

#[tokio::test]
async fn test_pos_revenue_only_counts_pos_orders() {
    let today = laravel::now();

    create_test_order("POS-001", "pos", 100_000, today).await;
    create_test_order("WEB-001", "online", 200_000, today).await;

    let today_str = today.format("%Y-%m-%d");
    let today_end = format!("{} 23:59:59", today_str);

    let pos_revenue = crate::stats::orders::pos_revenue_between(&today_str, &today_end)
        .await
        .unwrap();

    // Hanya POS — 100k. Online 200k tidak ikut.
    assert_eq!(pos_revenue, 100_000);
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `#[tokio::test]` — bukan `#[test]`

Handler dan fungsi async butuh runtime tokio. `#[tokio::test]` adalah varian `#[test]` yang menyiapkan runtime tokio untuk test.

Kalau kamu pakai `#[test]` dengan fungsi async, compiler akan complain:

```
error[E0277]: `impl Future` cannot be sent between threads safely
```

atau sejenis. Ganti ke `#[tokio::test]`.

### 2. Setup data di dalam test

Setiap test menyiapkan datanya sendiri — tidak bergantung pada test lain. Ini prinsip penting: **test harus independen**, bisa dijalankan dalam urutan apa saja, bisa dijalankan paralel.

`create_test_order` adalah helper yang membuat order untuk test — dengan parameter yang bisa diubah untuk skenario berbeda.

### 3. `assert_eq!` — tidak ada magic di framework

Test hanya memverifikasi dengan `assert_eq!` standar Rust. Framework tidak menyediakan assertion khusus untuk angka — tidak perlu. `assert_eq!(revenue, 150_000)` sudah cukup jelas.

### 4. Database test — tergantung setup

Test di atas mengasumsikan:

- Database test terisolasi (setiap test mulai kosong).
- Migrasi sudah dijalankan — atau helper test menjalankannya.

Kalau database tidak terisolasi antar test, test di atas akan **gagal** — order dari test sebelumnya masih ada. Framework `laravel-rust` biasanya punya fitur `RefreshDatabase` — trait yang menjalankan migrasi saat test dimulai dan rollback saat test selesai.

**Kalau framework tidak punya**, kamu bisa:

- Menjalankan `DELETE FROM orders` di awal setiap test.
- Atau menggunakan database in-memory — setiap test mendapat database baru.

Untuk base, gunakan database in-memory:

```rust
async fn setup_database() {
    // Jalankan migrasi di database in-memory
    // Framework menyediakan cara untuk ini — cek dokumentasi
}
```

---

## 🧪 Integration Test — Role-Based Access

Sekarang kita masuk ke test yang lebih penting — memverifikasi **wewenang**.

Buat file `tests/integration/role_access_test.rs`:

```rust
use laravel::testing::TestClient; // atau helper sejenis

use crate::models::User;

async fn create_user(email: &str, role: &str) -> User {
    let now = laravel::now();
    let user = User {
        id: 0,
        name: format!("Test {}", role),
        email: email.into(),
        password: laravel::hash::make("password").unwrap(),
        role: role.into(),
        created_at: now,
        updated_at: now,
    };
    user.save().await.unwrap();
    user
}

#[tokio::test]
async fn test_guest_cannot_access_admin_products() {
    let client = TestClient::new();
    let response = client.get("/admin/products").await;

    // Guest seharusnya di-redirect ke login, atau 403
    assert!(response.is_redirect() || response.status() == 403);
}

#[tokio::test]
async fn test_member_cannot_access_admin_products() {
    let _member = create_user("member@test.com", "basic").await;

    let client = TestClient::new().acting_as("member@test.com");
    let response = client.get("/admin/products").await;

    assert_eq!(response.status(), 403);
}

#[tokio::test]
async fn test_admin_can_access_admin_products() {
    let _admin = create_user("admin@test.com", "admin").await;

    let client = TestClient::new().acting_as("admin@test.com");
    let response = client.get("/admin/products").await;

    assert_eq!(response.status(), 200);
}

#[tokio::test]
async fn test_kasir_cannot_access_admin_products() {
    let _kasir = create_user("kasir@test.com", "kasir").await;

    let client = TestClient::new().acting_as("kasir@test.com");
    let response = client.get("/admin/products").await;

    assert_eq!(response.status(), 403);
}

#[tokio::test]
async fn test_kasir_can_access_kasir_page() {
    let _kasir = create_user("kasir@test.com", "kasir").await;

    let client = TestClient::new().acting_as("kasir@test.com");
    let response = client.get("/kasir").await;

    assert_eq!(response.status(), 200);
}

#[tokio::test]
async fn test_manajer_cannot_access_admin_products() {
    let _manajer = create_user("manajer@test.com", "manajer").await;

    let client = TestClient::new().acting_as("manajer@test.com");
    let response = client.get("/admin/products").await;

    assert_eq!(response.status(), 403);
}

#[tokio::test]
async fn test_manajer_can_access_dashboard() {
    let _manajer = create_user("manajer@test.com", "manajer").await;

    let client = TestClient::new().acting_as("manajer@test.com");
    let response = client.get("/manajer").await;

    assert_eq!(response.status(), 200);
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `TestClient` — helper untuk request fiktif

Framework `laravel-rust` biasanya punya test client — entitas yang bisa "mengirim request" ke aplikasi tanpa server sungguhan. API-nya kira-kira:

```rust
let client = TestClient::new();
let response = client.get("/path").await;
```

Kalau nama atau API-nya berbeda, sesuaikan. Yang penting: test client memberi kita `response` dengan status code, body, headers.

### 2. `acting_as` — menjadi user tertentu

`acting_as("admin@test.com")` — test client akan "menjadi" user tersebut untuk request-nya. Ini menyimulasikan session yang sudah login.

Kalau framework tidak menyediakan `acting_as`, alternatifnya:

- Login lewat `POST /login` di awal test.
- Set session secara manual.

Cek dokumentasi untuk nama method yang benar.

### 3. Test role access — **tabel keputusan**

Test di atas mewakili **matriks keputusan**:

| User role | `/admin/products` | `/kasir` | `/manajer` |
|---|---|---|---|
| guest | redirect/403 | redirect/403 | redirect/403 |
| basic | 403 | 403 | 403 |
| admin | 200 | 200 | 200 |
| editor | 200 | 403 | 403 |
| kasir | 403 | 200 | 403 |
| gudang | 403 | 403 | 403 |
| penata_barang | 403 | 403 | 403 |
| kurir | 403 | 403 | 403 |
| manajer | 403 | 403 | 200 |

Idealnya ada test untuk **setiap sel** di tabel ini — atau setidaknya untuk sel-sel yang paling kritis (admin bisa, non-admin tidak bisa). Test di atas sudah mencakup beberapa sel.

Kalau nanti ada role baru atau route baru, tabel ini harus diperbarui — dan test baru ditambahkan.

---

## 🧪 Test Atomisitas Transaksi

Ini adalah test paling penting di bab ini — memverifikasi bahwa transaksi database benar-benar bekerja.

Buat file `tests/integration/transaction_test.rs`:

```rust
use crate::models::{Order, OrderItem, Product, User};

#[tokio::test]
async fn test_checkout_rollback_when_stock_insufficient() {
    // Setup: dua produk dengan stok etalase 1 masing-masing
    let now = laravel::now();

    let product_a = Product {
        id: 0,
        sku: "TEST-A".into(),
        name: "Produk A".into(),
        category: Some("Test".into()),
        price: 10_000,
        member_price: Some(9_000),
        stock_gudang: 0,
        stock_etalase: 1,
        published_at: Some(now),
        created_at: now,
        updated_at: now,
    };
    product_a.save().await.unwrap();

    let product_b = Product {
        id: 0,
        sku: "TEST-B".into(),
        name: "Produk B".into(),
        category: Some("Test".into()),
        price: 20_000,
        member_price: Some(18_000),
        stock_gudang: 0,
        stock_etalase: 1,
        published_at: Some(now),
        created_at: now,
        updated_at: now,
    };
    product_b.save().await.unwrap();

    // Buat user member
    let member = User {
        id: 0,
        name: "Test Member".into(),
        email: "test@test.com".into(),
        password: laravel::hash::make("password").unwrap(),
        role: "basic".into(),
        created_at: now,
        updated_at: now,
    };
    member.save().await.unwrap();

    // Setup: member punya keranjang dengan A dan B
    // (lewat POST /keranjang/add atau langsung set session)
    let client = TestClient::new().acting_as("test@test.com");
    client.post("/keranjang/add", serde_json::json!({"product_id": product_a.id})).await;
    client.post("/keranjang/add", serde_json::json!({"product_id": product_b.id})).await;

    // Sekarang "rusak" kondisi: stok B jadi 0 (simulasi race condition)
    let mut product_b_updated = Product::query()
        .filter(Product::id.eq(product_b.id))
        .first()
        .await
        .unwrap()
        .unwrap();
    product_b_updated.stock_etalase = 0;
    product_b_updated.save().await.unwrap();

    // Checkout — seharusnya gagal dan rollback
    let response = client.post("/keranjang/checkout", serde_json::json!({
        "address": "Jl. Test 1",
        "phone": "08123456789"
    })).await;

    // Verifikasi: order tidak tersimpan
    let orders_count = Order::query().get().await.unwrap().len();
    assert_eq!(orders_count, 0, "Order tidak boleh tersimpan saat transaksi gagal");

    // Verifikasi: order_items tidak ada
    let items_count = OrderItem::query().get().await.unwrap().len();
    assert_eq!(items_count, 0, "OrderItem tidak boleh tersimpan saat transaksi gagal");

    // Verifikasi: stok A tidak berkurang (rollback)
    let product_a_after = Product::query()
        .filter(Product::id.eq(product_a.id))
        .first()
        .await
        .unwrap()
        .unwrap();
    assert_eq!(
        product_a_after.stock_etalase, 1,
        "Stok A harus tidak berubah saat transaksi rollback"
    );
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Skenario test

Test di atas mensimulasikan **race condition**:

1. Member menambah A dan B ke keranjang saat keduanya punya stok 1.
2. Di antara penambahan dan checkout, stok B menjadi 0 (misalnya member lain baru saja checkout B).
3. Member checkout — seharusnya gagal karena B tidak cukup.
4. **Yang diuji**: apakah A tetap utuh atau ikut ter-rollback?

Tanpa transaction: A akan tersimpan, B gagal, stok A berkurang — **data inkonsisten**.
Dengan transaction: semuanya di-rollback — **data bersih**.

### 2. `assert_eq!` dengan pesan

Perhatikan `assert_eq!(orders_count, 0, "Order tidak boleh tersimpan...")`. Parameter ketiga adalah pesan error yang ditampilkan kalau assertion gagal. Ini **sangat berguna** — tanpa pesan, `assert_eq!(0, 0)` gagal tidak memberi tahu apa-apa.

Aturan: **selalu beri pesan di assertion yang menguji invariant penting**.

### 3. Setup keranjang — lewat POST atau session?

Test di atas memakai `client.post("/keranjang/add", ...)` — melalui handler. Alternatifnya adalah **set session langsung** — lebih cepat tapi kurang realistis.

Pendekatan pertama (lewat POST) lebih baik untuk **integration test** — memverifikasi seluruh alur. Untuk unit test, set session langsung lebih cepat.

### 4. Test setup yang sama bisa dipakai untuk kasir

Test serupa untuk `kasir::store_order` — dengan produk yang stoknya tidak cukup. Karena transaksi yang di-refactor di Bab 13 untuk kasir juga, ini penting untuk diverifikasi.

---

## 🧪 Test Cancel dan Retur

Buat file `tests/integration/cancel_retur_test.rs`:

```rust
use crate::models::{Order, OrderItem, Product, User};

#[tokio::test]
async fn test_member_can_cancel_own_pending_order() {
    let member = create_member("member@test.com").await;
    let order = create_pending_order(member.id, 100_000).await;

    let client = TestClient::new().acting_as("member@test.com");
    let response = client.post(
        &format!("/pesanan/{}/cancel", order.id),
        serde_json::json!({"reason": "Berubah pikiran"})
    ).await;

    assert!(response.is_redirect());

    let updated_order = Order::query()
        .filter(Order::id.eq(order.id))
        .first()
        .await
        .unwrap()
        .unwrap();

    assert_eq!(updated_order.status, "cancelled");
    assert!(updated_order.cancelled_at.is_some());
    assert_eq!(updated_order.cancel_reason.as_deref(), Some("Berubah pikiran"));
}

#[tokio::test]
async fn test_member_cannot_cancel_other_members_order() {
    let _member1 = create_member("member1@test.com").await;
    let member2 = create_member("member2@test.com").await;
    let order = create_pending_order(member2.id, 100_000).await;

    let client = TestClient::new().acting_as("member1@test.com");
    let response = client.post(
        &format!("/pesanan/{}/cancel", order.id),
        serde_json::json!({})
    ).await;

    assert_eq!(response.status(), 403);

    // Order tidak berubah
    let updated_order = Order::query()
        .filter(Order::id.eq(order.id))
        .first()
        .await
        .unwrap()
        .unwrap();
    assert_eq!(updated_order.status, "pending");
}

#[tokio::test]
async fn test_cannot_cancel_shipping_order() {
    let member = create_member("member@test.com").await;
    let mut order = create_pending_order(member.id, 100_000).await;
    order.status = "shipping".into();
    order.save().await.unwrap();

    let client = TestClient::new().acting_as("member@test.com");
    let response = client.post(
        &format!("/pesanan/{}/cancel", order.id),
        serde_json::json!({})
    ).await;

    // Redirect back dengan error, bukan 403
    assert!(response.is_redirect());

    let updated_order = Order::query()
        .filter(Order::id.eq(order.id))
        .first()
        .await
        .unwrap()
        .unwrap();
    assert_eq!(updated_order.status, "shipping", "Status tidak boleh berubah");
}

#[tokio::test]
async fn test_cancel_returns_stock_to_etalase() {
    let now = laravel::now();

    // Produk dengan stok etalase 5
    let product = Product {
        id: 0,
        sku: "TEST-1".into(),
        name: "Test".into(),
        category: None,
        price: 10_000,
        member_price: None,
        stock_gudang: 10,
        stock_etalase: 5,
        published_at: Some(now),
        created_at: now,
        updated_at: now,
    };
    product.save().await.unwrap();

    let member = create_member("member@test.com").await;

    // Order dengan 2 item
    let order = Order {
        id: 0,
        order_number: "WEB-001".into(),
        user_id: Some(member.id),
        r#type: "online".into(),
        status: "pending".into(),
        total: 20_000,
        address: Some("Jl. Test".into()),
        phone: Some("08123".into()),
        shipping_at: None,
        delivered_at: None,
        cancelled_at: None,
        cancel_reason: None,
        created_at: now,
        updated_at: now,
    };
    order.save().await.unwrap();

    let saved_order = Order::query()
        .filter(Order::order_number.eq("WEB-001"))
        .first()
        .await
        .unwrap()
        .unwrap();

    let order_item = OrderItem {
        id: 0,
        order_id: saved_order.id,
        product_id: product.id,
        product_name: "Test".into(),
        price: 10_000,
        quantity: 2,
        subtotal: 20_000,
        created_at: now,
        updated_at: now,
    };
    order_item.save().await.unwrap();

    // Cancel
    let client = TestClient::new().acting_as("member@test.com");
    client.post(
        &format!("/pesanan/{}/cancel", saved_order.id),
        serde_json::json!({"reason": "Test"})
    ).await;

    // Verifikasi: stok etalase bertambah 2 (dari 5 jadi 7)
    let product_after = Product::query()
        .filter(Product::id.eq(product.id))
        .first()
        .await
        .unwrap()
        .unwrap();
    assert_eq!(product_after.stock_etalase, 7, "Stok etalase harus bertambah 2");
    assert_eq!(product_after.stock_gudang, 10, "Stok gudang tidak boleh berubah");
}

// Helper
async fn create_member(email: &str) -> User {
    let now = laravel::now();
    let user = User {
        id: 0,
        name: "Member".into(),
        email: email.into(),
        password: laravel::hash::make("password").unwrap(),
        role: "basic".into(),
        created_at: now,
        updated_at: now,
    };
    user.save().await.unwrap();
    user
}

async fn create_pending_order(user_id: i64, total: i64) -> Order {
    let now = laravel::now();
    let order = Order {
        id: 0,
        order_number: format!("WEB-{}", now.format("%Y%m%d%H%M%S")),
        user_id: Some(user_id),
        r#type: "online".into(),
        status: "pending".into(),
        total,
        address: Some("Jl. Test".into()),
        phone: Some("08123".into()),
        shipping_at: None,
        delivered_at: None,
        cancelled_at: None,
        cancel_reason: None,
        created_at: now,
        updated_at: now,
    };
    order.save().await.unwrap();
    order
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Empat test — empat invariant

Test di atas memverifikasi empat hal berbeda:

1. **Member bisa cancel miliknya** — happy path.
2. **Member tidak bisa cancel milik member lain** — keamanan.
3. **Order shipping tidak bisa di-cancel** — validasi status.
4. **Stok kembali ke etalase** — efek samping cancel.

Setiap test memverifikasi **satu** invariant — bukan semua sekaligus. Ini membuat test mudah dibaca dan kalau gagal, penyebabnya jelas.

### 2. Test cancel mengembalikan stok — **paling penting**

Test keempat adalah yang paling penting — memverifikasi bahwa `cancel` **benar-benar mengembalikan stok**. Tanpa test ini, kalau suatu saat ada bug yang membuat `product.stock_etalase += item.quantity` hilang, kita tidak akan tahu sampai user komplain.

### 3. Helper — setup yang konsisten

`create_member` dan `create_pending_order` adalah helper yang membuat data uji. Ini pola yang baik: **setup yang seragam di semua test**. Kalau nanti kolom baru ditambahkan ke `Order` atau `User`, cukup ubah di helper — bukan di setiap test.

### 4. `serde_json::json!` — body request

Test client menerima body JSON — biasanya sebagai `serde_json::Value`. `json!` macro membuat `Value` dari literal — ringkas dan jelas.

Untuk test form-like POST (yang biasanya `application/x-www-form-urlencoded`), kamu mungkin perlu API berbeda — `client.post_form(...)` atau sejenisnya. Cek dokumentasi.

---

## 🧪 Test Alur End-to-End — Member Belanja

Test paling realistis — menguji seluruh alur dari register sampai pesanan.

Buat file `tests/integration/e2e_test.rs`:

```rust
#[tokio::test]
async fn test_full_member_journey_register_to_delivered() {
    let client = TestClient::new();

    // 1. Register
    let response = client.post("/register", serde_json::json!({
        "name": "Budi",
        "email": "budi@test.com",
        "password": "password",
        "password_confirmation": "password"
    })).await;
    assert!(response.is_redirect(), "Register harus redirect");

    // 2. Login
    let response = client.post("/login", serde_json::json!({
        "email": "budi@test.com",
        "password": "password"
    })).await;
    assert!(response.is_redirect(), "Login harus redirect");

    // 3. Lihat katalog — harus ada produk
    let response = client.get("/katalog").await;
    assert_eq!(response.status(), 200);

    // 4. Tambah produk ke keranjang
    let product = Product::query()
        .filter(Product::published_at.is_not_null())
        .first()
        .await
        .unwrap()
        .expect("Harus ada produk published");
    let product_id = product.id;
    let initial_stock = product.stock_etalase;

    let response = client.post("/keranjang/add", serde_json::json!({
        "product_id": product_id
    })).await;
    assert!(response.is_redirect());

    // 5. Checkout
    let response = client.post("/keranjang/checkout", serde_json::json!({
        "address": "Jl. Merdeka 1",
        "phone": "08123456789"
    })).await;
    assert!(response.is_redirect());

    // 6. Verifikasi order tersimpan
    let orders = Order::query()
        .filter(Order::r#type.eq("online"))
        .get()
        .await
        .unwrap();
    assert_eq!(orders.len(), 1, "Harus ada 1 order online");
    let order = &orders[0];
    assert_eq!(order.status, "pending");

    // 7. Verifikasi stok berkurang
    let product_after = Product::query()
        .filter(Product::id.eq(product_id))
        .first()
        .await
        .unwrap()
        .unwrap();
    assert_eq!(
        product_after.stock_etalase, initial_stock - 1,
        "Stok etalase harus berkurang 1"
    );

    // 8. Kurir ambil dan antar
    let _kurir = create_user("kurir@test.com", "kurir").await;
    let kurir_client = TestClient::new().acting_as("kurir@test.com");

    let response = kurir_client.post(
        &format!("/kurir/{}/pickup", order.id),
        serde_json::json!({})
    ).await;
    assert!(response.is_redirect());

    // Verifikasi status berubah ke shipping
    let order_after_pickup = Order::query()
        .filter(Order::id.eq(order.id))
        .first()
        .await
        .unwrap()
        .unwrap();
    assert_eq!(order_after_pickup.status, "shipping");
    assert!(order_after_pickup.shipping_at.is_some());

    // 9. Kurir tandai delivered
    let response = kurir_client.post(
        &format!("/kurir/{}/delivered", order.id),
        serde_json::json!({})
    ).await;
    assert!(response.is_redirect());

    // Verifikasi status final
    let order_after_delivery = Order::query()
        .filter(Order::id.eq(order.id))
        .first()
        .await
        .unwrap()
        .unwrap();
    assert_eq!(order_after_delivery.status, "delivered");
    assert!(order_after_delivery.delivered_at.is_some());

    // 10. Member lihat riwayat pesanan
    let response = client.get("/pesanan").await;
    assert_eq!(response.status(), 200);

    // 11. Member lihat detail pesanan
    let response = client.get(&format!("/pesanan/{}", order.id)).await;
    assert_eq!(response.status(), 200);
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Test ini adalah **satu skenario penuh**

Dari register sampai pesanan terkirim — **satu test, satu cerita**. Ini adalah integration test sejati: menguji integrasi semua komponen.

Kalau satu langkah gagal (misalnya `assert_eq!(order.status, "pending")`), kita tahu **di mana** masalahnya — bukan sekadar "sesuatu rusak".

### 2. Membutuhkan data produk published

Test ini butuh **produk published** di database — kalau tidak ada, langkah 4 akan panic di `expect("Harus ada produk published")`.

Ada dua pilihan:

- **Setup produk** di dalam test (seperti test sebelumnya).
- **Asumsikan seeder** sudah dijalankan.

Pilihan kedua lebih ringkas — tapi membuat test bergantung pada seeder. Kalau seeder berubah, test bisa rusak.

Untuk base, setup produk di dalam test adalah pilihan yang lebih aman — meskipun test jadi lebih panjang.

### 3. `create_user` — helper yang dipakai di semua test

`create_user("kurir@test.com", "kurir")` — helper yang sama seperti di `role_access_test.rs`. Kalau helper ini dipakai di banyak file test, sebaiknya dipindah ke modul bersama:

```rust
// tests/common/mod.rs
pub async fn create_user(email: &str, role: &str) -> User { ... }
```

dan di setiap test file:

```rust
use crate::common::create_user;
```

Ini menghindari duplikasi — dan memudahkan perubahan.

### 4. Perhatikan alur antar user

Test ini melibatkan **tiga user berbeda**:

- Member (`budi@test.com`) — register, login, checkout.
- Kurir (`kurir@test.com`) — pickup, delivered.
- Anonim — untuk step register/login.

Test client yang berbeda untuk user yang berbeda. Ini menyimulasikan **realita** di mana tiga orang berbeda membuka aplikasi bersamaan.

---

## 🗓️ Menjalankan Test

Dari direktori kerja:

```bash
# Semua test
cargo test

# Unit test saja (lebih cepat)
cargo test --test unit

# Integration test saja
cargo test --test integration

# Satu test spesifik
cargo test test_full_member_journey

# Dengan output verbose
cargo test -- --nocapture
```

### `--nocapture` — melihat output print

Secara default, output `println!` di test ditangkap oleh Cargo — tidak ditampilkan kecuali test gagal. `--nocapture` menampilkan semua output — berguna untuk debug.

### `--test-threads=1` — jalankan test satu per satu

Kalau test memakai database yang sama dan ada race condition, `--test-threads=1` memaksa test berjalan **berurutan**, bukan paralel:

```bash
cargo test -- --test-threads=1
```

Untuk test yang memakai database in-memory — setiap test punya database sendiri, jadi paralel aman. Tapi untuk test yang memakai database file — ini penting.

---

## 🚀 Verifikasi

Setelah semua test ditulis, jalankan:

```bash
cargo test
```

Yang seharusnya terlihat:

```
running 8 tests
test stats_test::test_revenue_between_sums_orders_in_range ... ok
test stats_test::test_revenue_between_empty_returns_zero ... ok
test stats_test::test_pos_revenue_only_counts_pos_orders ... ok
...
test result: ok. 8 passed; 0 failed
```

Semua test **hijau**. Kalau ada yang merah — perbaiki kode (atau test-nya) sampai hijau.

### Kalau ada test merah

Beberapa penyebab umum:

- **`error[E0433]: failed to resolve: use of undeclared crate or module`** — salah import. Cek `use` statement.
- **Test gagal karena data dari test lain** — database tidak terisolasi. Jalankan dengan `--test-threads=1`, atau perbaiki setup database in-memory.
- **`assertion failed: left == right`** — nilai tidak cocok. Baca pesan error — menunjukkan nilai kiri dan kanan.
- **Test lambat** — banyak setup data di setiap test. Pertimbangkan fixture atau helper yang lebih efisien.

### Kalau test tidak menyentuh database

Ini gejala bahwa database test tidak terkonfigurasi. Test berjalan, tapi tidak benar-benar menguji apa-apa — semua query mengembalikan kosong karena database kosong, atau test gagal karena tidak bisa connect.

Periksa:

- `DATABASE_URL` untuk test — apakah di-set dengan benar?
- Migrasi — apakah dijalankan saat test dimulai?
- Apakah setiap test mendapat database bersih?

---

## 🗓️ Perintah Harian (Bab 14)

```bash
cargo test                              # semua test
cargo test --test unit                  # unit test saja
cargo test --test integration           # integration test saja
cargo test -- --nocapture               # dengan output
cargo test -- --test-threads=1          # berurutan
cargo test test_full_member_journey     # satu test
```

Test sekarang menjadi **sahabat** — setiap perubahan kode, jalankan `cargo test` untuk memastikan tidak ada yang rusak.

---

## ✅ Ringkasan Bab 14

Di akhir bab ini:

- `Cargo.toml` punya `[dev-dependencies]` dengan tokio untuk test async.
- Struktur `tests/unit/` dan `tests/integration/` dibuat dengan entry point `mod.rs`.
- Unit test untuk `stats::orders` — verifikasi `revenue_between`, `pos_revenue_between`, dsb.
- Integration test untuk role-based access — setiap role hanya bisa akses yang seharusnya.
- Integration test untuk **atomisitas transaksi** — verifikasi rollback kalau stok tidak cukup.
- Integration test untuk cancel dan retur — termasuk verifikasi stok kembali.
- Integration test **end-to-end** — satu skenario penuh dari register sampai delivered.
- Helper `create_user` untuk setup yang konsisten.
- Semua test bisa dijalankan dengan `cargo test`.

Aturan yang sudah berlaku dan akan terus dipakai:

- **`#[tokio::test]`, bukan `#[test]`** untuk test yang memanggil fungsi async.
- **Setiap test independen** — bisa dijalankan dalam urutan apa saja, tidak bergantung pada test lain.
- **Setiap test menyiapkan datanya sendiri** — lewat helper atau setup langsung.
- **Selalu beri pesan di assertion** — `assert_eq!(a, b, "penjelasan mengapa")` — bukan hanya `assert_eq!(a, b)`.
- **Satu test, satu invariant** — bukan menguji lima hal sekaligus.
- **Test atomisitas adalah yang paling penting** — kalau transaksi tidak bekerja, data bisa rusak diam-diam.
- **Database test terisolasi** — in-memory atau file terpisah. Jangan pernah test di database development.
- **`serde_json::json!` untuk body request** — ringkas dan jelas.
- **Helper untuk setup yang seragam** — perubahan skema cukup diubah di satu tempat.

Yang **belum** ada dan bisa menjadi bab atau lampiran berikutnya:

- **CI/CD** — GitHub Actions atau GitLab CI untuk menjalankan test otomatis di setiap push. Ini penting untuk proyek tim.
- **Test coverage** — mengukur berapa persen kode yang teruji. Tools seperti `tarpaulin` atau `cargo llvm-cov`.
- **Browser testing** — Playwright atau Selenium untuk menguji UI secara nyata.
- **Performance test** — load test untuk handler yang kritis.
- **Fixture bersama** — kalau test bertambah banyak, setup data bisa dipindah ke fixture yang reusable.
- **Snapshot test** — untuk memverifikasi output HTML tanpa harus menulis assertion per elemen.

Ini adalah **bab terakhir** dari rencana utama. Setelah Bab 14, sistem toko grosir punya:

- ✅ Fondasi yang solid (Bab 1–3).
- ✅ Katalog yang bisa dicari dan difilter (Bab 4).
- ✅ Autentikasi dan role-based access (Bab 5–6).
- ✅ Harga member yang membedakan (Bab 7).
- ✅ Pengelolaan produk oleh admin/editor (Bab 8).
- ✅ Penjualan langsung di kasir (Bab 9).
- ✅ Pemisahan stok gudang-etalase dengan audit trail (Bab 10).
- ✅ Pesanan online dan pengiriman kurir (Bab 11).
- ✅ Laporan dan dashboard manajer (Bab 12).
- ✅ Pembatalan, retur, dan transaksi database (Bab 13).
- ✅ Test otomatis yang menjaga semua di atas (Bab 14).

Sistem ini sekarang bisa dijalankan, diuji, dan dipelihara. Kalau nanti ada fitur baru — misalnya **payment gateway**, **notifikasi email**, **export PDF**, **grafik penjualan** — semuanya bisa ditambahkan sebagai bab baru di atas fondasi ini.

---

## 🎓 Penutup

Dokumentasi ini dimulai dari **setup kosong** dan berakhir dengan **sistem toko grosir yang teruji**. Setiap bab dibangun di atas bab sebelumnya — tidak ada lompatan, tidak ada asumsi yang tidak dijelaskan.

Prinsip yang dipegang sepanjang perjalanan:

- **Base dulu, fitur kemudian.** Setiap fitur ditambahkan saat benar-benar dibutuhkan.
- **Error yang pernah muncul dicatat.** Setiap jebakan adalah pelajaran — bukan sekadar dihapus dan lupa.
- **Satu handler, satu URI.** Satu tanggung jawab, satu tempat.
- **Logika domain di tempatnya.** Handler menerima request, view menyajikan, stats menghitung — masing-masing di tempat yang benar.
- **Test yang berguna, bukan test yang lengkap.** Menguji invariant penting, bukan semua baris.
- **Transaction untuk multi-tabel.** Kalau gagal di tengah, rollback — data tetap konsisten.

Kalau nanti kembali ke dokumentasi ini setelah berbulan-bulan, semoga tetap bisa dibaca — bukan hanya sebagai resep cepat, tapi sebagai **catatan perjalanan** yang menjelaskan **kenapa** setiap keputusan diambil.

---
###### [← Sebelumnya: 13 — Pembatalan, Retur, & Transaksi Database](./13-pembatalan-retur-transaksi.md) | [Daftar Isi](./README.md)