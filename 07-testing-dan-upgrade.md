###### [← Kembali ke 06: Queues, Workflows, Events, & Scheduling](./06-queues-workflows-events-scheduling.md) | [Daftar Isi](./README.md)
---

# Testing & Upgrade Framework

Dokumentasi untuk menulis test aplikasi dengan `#[laravel::test]`, HTTP feature tests, subsystem fakes, pengujian job & waktu, serta prosedur upgrade versi `laravel-rust`.

## Daftar Isi Halaman Ini
- [1. Filosofi Testing](#1-filosofi-testing)
- [2. HTTP Feature Tests](#2-http-feature-tests)
- [3. Database, Factories, & Faking Subsystems](#3-database-factories--faking-subsystems)
- [4. Testing Jobs, Scheduled Logic, & Time Travel](#4-testing-jobs-scheduled-logic--time-travel)
- [5. Menjalankan Test](#5-menjalankan-test)
- [6. Panduan Upgrade `laravel-rust`](#6-panduan-upgrade-laravel-rust)

---

## 1. Filosofi Testing

- **Uji perilaku aplikasi Anda, bukan framework.** Asumsikan routing, aturan validasi bawaan, middleware plumbing, dan `schedule:run` sudah bekerja.
- Utamakan **HTTP feature tests** di `tests/` (mis. `tests/posts.rs`) menggunakan `laravel::testing::prelude::*` dan `#[laravel::test]`.
- Untuk setiap endpoint, pastikan skenario berikut teruji:
  1. Request tanpa login (redirect ke login untuk web; `401` untuk API).
  2. Request tanpa izin / lintas-tenant (`403` atau `404`).
  3. Input tidak valid (pastikan error validasi muncul di field yang diharapkan).
  4. Jalur sukses (verifikasi response/redirect, state database, dan side effects yang di-dispatch).

---

## 2. HTTP Feature Tests

Setiap test mendapatkan `Application` terisolasi dan transaksi database yang otomatis di-rollback (ketika `refresh_database()` aktif di `src/testing.rs`).

```rust
// tests/posts.rs
use app::http::handlers::posts;
use app::jobs::ProcessPost;
use app::mail::PostPublished;
use app::models::{Post, User};
use laravel::{mail, queue};
use laravel::testing::prelude::*;

#[laravel::test]
async fn users_can_create_a_post(app: Application) -> laravel::Result<()> {
    let user = User::factory().create().await?;
    let queue = queue::fake();
    let mail = mail::fake();

    let response = app
        .post("/posts")
        .acting_as(&user)
        .form([
            ("title", "Hello World"),
            ("body", "First post body."),
        ])
        .await;

    let post = Post::query()
        .filter(Post::title.eq("Hello World"))
        .first_or_fail()
        .await?;

    assert_eq!(post.user_id, user.id);
    response.assert_redirect_to_route(posts::show, &post);

    queue.assert_pushed_where::<ProcessPost>(|job| job.post.id == post.id);
    mail.assert_queued_to::<PostPublished>(&user.email);

    Ok(())
}
```

### Helper Request & Assertion Populer
- **Auth:** `.acting_as(&user)` (session) atau `.token("...")` (bearer token).
- **Payload:** `.form([("key", "value")])` untuk web/Inertia, `.json(json!({ ... }))` untuk API JSON.
- **Inertia:** `.assert_inertia().component("Posts/Index").has("posts")`.
- **Database:** `app.assert_database_has`, `assert_database_missing`, `assert_database_count`, `assert_model_exists`, `assert_model_missing`.

---

## 3. Database, Factories, & Faking Subsystems

- **Jangan hardcode ID auto-increment** seperti `1` dalam assertion karena rollback transaksi tidak mereset sequence database—selalu rujuk `model.id`.
- Buat record test secara inline memakai factory & named states:
  ```rust
  let unverified = User::factory().unverified().create().await?;
  let posts = Post::factory().for_(Post::user, &user).count(3).create().await?;
  ```
- **Bind fake handle ke variabel bernama** (jangan `let _ = mail::fake();` karena guard langsung di-drop dan fake menjadi nonaktif):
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

## 4. Testing Jobs, Scheduled Logic, & Time Travel

### Menguji Job Secara Langsung
Letakkan test job di file terpisah di `tests/` (mis. `tests/process_post_job.rs`) dan panggil dengan `app.job(...)`:

```rust
use app::jobs::ProcessPost;
use app::models::Post;
use laravel::mail;
use laravel::testing::prelude::*;

#[laravel::test]
async fn processing_a_post_publishes_it(app: Application) -> laravel::Result<()> {
    let post = Post::factory().create().await?;
    let mail = mail::fake();

    app.job(ProcessPost { post: post.clone() })
        .await
        .assert_succeeded();

    let post = Post::find_or_fail(post.id).await?;
    assert!(post.published_at.is_some());
    mail.assert_nothing_sent();

    Ok(())
}
```

### Menguji Logika Berbasis Waktu
Selalu baca waktu saat ini lewat `laravel::now()` (bukan `SystemTime::now()`), sehingga test dapat menggeser waktu dengan `app.travel(25.hours())`, `app.travel_to(...)`, `app.freeze_time()`, atau `app.freeze_second()`.

---

## 5. Menjalankan Test

```bash
cargo test                         # Seluruh test suite
cargo test users_can_create_a_post # Filter berdasarkan nama test
cargo test --test jobs             # Menjalankan target tests/jobs/main.rs
```

---

## 6. Panduan Upgrade `laravel-rust`

1. **Catat versi saat ini:**
   ```bash
   cargo pkgid laravel-rust
   ```
2. **Cek versi terbaru & perbarui dependensi:**
   ```bash
   cargo info laravel-rust
   # Edit versi di Cargo.toml jika naik minor series (mis. 0.4 -> 0.5), lalu:
   cargo update -p laravel-rust
   ```
3. **Baca panduan upgrade bawaan versi baru:**
   ```bash
   node .agents/skills/writing-laravel-rust-apps/scripts/docs-path.mjs
   ```
   Buka `<docs>/upgrade.md` dan terapkan seluruh perubahan yang berlaku dari versi terlama ke terbaru.
4. **Verifikasi penuh:**
   ```bash
   cargo fmt
   cargo clippy --all-targets
   cargo test
   cargo run -- route:list
   ```

---
[← Kembali ke 06: Queues, Workflows, Events, & Scheduling](./06-queues-workflows-events-scheduling.md) | [Daftar Isi](./README.md)
