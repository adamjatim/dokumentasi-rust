[← Kembali ke 06: Queues, Workflows, Events, & Scheduling](./06-queues-workflows-events-scheduling.md) | [Daftar Isi](./README.md)
---

# Testing & Upgrade Framework

Dokumentasi untuk konfigurasi `src/testing.rs`, menulis test aplikasi dengan `#[laravel::test]`, HTTP feature tests (registrasi role `basic`, akses dashboard per role, CRUD produk, validasi SKU, dan sub-resource publish), subsystem fakes, pengujian job `ProcessProduct`, serta prosedur upgrade `laravel-rust`.

## Daftar Isi Halaman Ini
- [1. Filosofi Testing & `src/testing.rs`](#1-filosofi-testing--srctestingrs)
- [2. HTTP Feature Tests (Registrasi, Role, & Produk)](#2-http-feature-tests-registrasi-role--produk)
- [3. Database, Factories, & Faking Subsystems](#3-database-factories--faking-subsystems)
- [4. Testing Jobs (`ProcessProduct`) & Time Travel](#4-testing-jobs-processproduct--time-travel)
- [5. Menjalankan Test](#5-menjalankan-test)
- [6. Panduan Upgrade `laravel-rust`](#6-panduan-upgrade-laravel-rust)

---

## 1. Filosofi Testing & `src/testing.rs`

- **Uji perilaku aplikasi Anda, bukan framework.** Asumsikan routing, aturan validasi bawaan, middleware plumbing, dan `schedule:run` sudah bekerja.
- Utamakan **HTTP feature tests** di `tests/` menggunakan `laravel::testing::prelude::*` dan `#[laravel::test]`.
- Untuk setiap endpoint, uji:
  1. Request tanpa login (redirect ke `/login` untuk web; `401` untuk API).
  2. Request tanpa izin / role tidak sesuai (`403` atau `404`).
  3. Input tidak valid (error validasi pada field yang diharapkan).
  4. Jalur sukses (response/redirect, state database, dan side effects).

### Konfigurasi `src/testing.rs`
File ini mengatur override environment untuk test dan mengaktifkan `refresh_database()` agar setiap test berjalan di dalam transaksi yang otomatis di-rollback:

```rust
// src/testing.rs
use laravel::Application;
use laravel::foundation::ApplicationBuilder;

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

---

## 2. HTTP Feature Tests (Registrasi, Role, & Produk)

### A. Test Registrasi & Proteksi Role (`tests/auth_and_roles.rs`)
```rust
// tests/auth_and_roles.rs
use app::models::User;
use laravel::testing::prelude::*;

#[laravel::test]
async fn registration_creates_a_basic_user_and_logs_in(app: Application) -> laravel::Result<()> {
    let response = app
        .post("/register")
        .form([
            ("name", "Budi Santoso"),
            ("email", "budi@example.com"),
            ("password", "secret-password"),
            ("password_confirmation", "secret-password"),
        ])
        .await;

    response.assert_redirect("/dashboard");

    let user = User::query()
        .filter(User::email.eq("budi@example.com"))
        .first_or_fail()
        .await?;

    assert_eq!(user.role, "basic");

    Ok(())
}

#[laravel::test]
async fn basic_user_cannot_access_admin_products(app: Application) -> laravel::Result<()> {
    let basic = User::factory().create().await?; // default role: "basic"

    let response = app.get("/admin/products").acting_as(&basic).await;

    response.assert_status(403);

    Ok(())
}

#[laravel::test]
async fn admin_can_access_admin_products(app: Application) -> laravel::Result<()> {
    let admin = User::factory().admin().create().await?;

    let response = app.get("/admin/products").acting_as(&admin).await;

    response.assert_ok();

    Ok(())
}
```

### B. Test Validasi, CRUD, & Sub-Resource Publish (`tests/admin_products.rs`)
```rust
// tests/admin_products.rs
use app::events::ProductPublished;
use app::models::{Product, User};
use laravel::event;
use laravel::testing::prelude::*;

#[laravel::test]
async fn guest_is_redirected_to_login(app: Application) -> laravel::Result<()> {
    let response = app.get("/admin/products").await;

    response.assert_redirect("/login");

    Ok(())
}

#[laravel::test]
async fn invalid_sku_fails_validation(app: Application) -> laravel::Result<()> {
    let admin = User::factory().admin().create().await?;

    let response = app
        .post("/admin/products")
        .acting_as(&admin)
        .form([
            ("sku", "BAD"),
            ("name", "Produk Test"),
            ("slug", "produk-test"),
            ("category", "Periferal"),
            ("description", "Deskripsi produk."),
            ("price", "150000"),
            ("stock", "10"),
        ])
        .await;

    response.assert_session_has_errors(["sku"]);

    Ok(())
}

#[laravel::test]
async fn admin_can_publish_a_draft_product(app: Application) -> laravel::Result<()> {
    let admin = User::factory().admin().create().await?;
    let product = Product::factory().draft().for_(Product::user, &admin).create().await?;
    let events = event::fake();

    let response = app
        .post(&format!("/admin/products/{}/publish", product.id))
        .acting_as(&admin)
        .await;

    response.assert_redirect("/admin/products");

    let updated = Product::find_or_fail(product.id).await?;
    assert!(updated.published_at.is_some());
    events.assert_dispatched_where::<ProductPublished>(|e| e.product_id == product.id);

    Ok(())
}
```

### Helper Request & Assertion Populer
- **Auth:** `.acting_as(&user)` (session) atau `.token("...")` (bearer token).
- **Payload:** `.form([("key", "value")])` untuk form web, `.json(json!({ ... }))` untuk API JSON.
- **Database:** `app.assert_database_has`, `assert_database_missing`, `assert_database_count`, `assert_model_exists`, `assert_model_missing`.

---

## 3. Database, Factories, & Faking Subsystems

- **Jangan hardcode ID auto-increment** seperti `1` dalam assertion karena rollback transaksi tidak mereset sequence database—selalu rujuk `model.id`.
- Buat record test secara inline memakai factory & named states:
  ```rust
  let admin = User::factory().admin().create().await?;
  let products = Product::factory().for_(Product::user, &admin).count(3).create().await?;
  ```
- **Bind fake handle ke variabel bernama** (jangan `let _ = mail::fake();` karena guard langsung di-drop):
  - `let queue = queue::fake();`
  - `let mail = mail::fake();`
  - `let notifications = notification::fake();`
  - `let events = event::fake();`
  - `let http = client::fake();`
  - `let disk = storage::fake("public")?;`
  - `let broadcast = broadcast::fake();`
  - `feature::fake(features::new_api, true);`
  - `let process = process::fake();`

---

## 4. Testing Jobs (`ProcessProduct`) & Time Travel

### Menguji Job Secara Langsung (`tests/process_product_job.rs`)
Letakkan test job di file terpisah di `tests/` dan panggil dengan `app.job(...)`:

```rust
// tests/process_product_job.rs
use app::jobs::ProcessProduct;
use app::models::Product;
use laravel::testing::prelude::*;

#[laravel::test]
async fn processing_a_draft_product_publishes_it(app: Application) -> laravel::Result<()> {
    let product = Product::factory().draft().create().await?;

    app.job(ProcessProduct { product_id: product.id })
        .await
        .assert_succeeded();

    let updated = Product::find_or_fail(product.id).await?;
    assert!(updated.published_at.is_some());

    Ok(())
}
```

### Menguji Logika Berbasis Waktu
Selalu baca waktu saat ini lewat `laravel::now()` (bukan `SystemTime::now()`), sehingga test dapat menggeser waktu dengan `app.travel(25.hours())`, `app.travel_to(...)`, `app.freeze_time()`, atau `app.freeze_second()`.

---

## 5. Menjalankan Test

```bash
cargo test                                    # Seluruh test suite
cargo test registration_creates_a_basic_user  # Filter berdasarkan nama test
```

---

## 6. Panduan Upgrade `laravel-rust`

1. **Catat versi saat ini:** `cargo pkgid laravel-rust`
2. **Cek & perbarui dependensi:** `cargo info laravel-rust`, ubah versi di `Cargo.toml` bila naik minor series, lalu jalankan `cargo update -p laravel-rust`.
3. **Baca panduan upgrade bawaan versi baru:** cek path lewat `node .agents/skills/writing-laravel-rust-apps/scripts/docs-path.mjs`, buka `<docs>/upgrade.md`, dan terapkan perubahan yang berlaku.
4. **Verifikasi penuh:**
   ```bash
   cargo fmt
   cargo clippy --all-targets
   cargo test
   cargo run -- route:list
   ```

---
[← Kembali ke 06: Queues, Workflows, Events, & Scheduling](./06-queues-workflows-events-scheduling.md) | [Daftar Isi](./README.md)
