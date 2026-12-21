[← Kembali ke 03: Database, Model, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Session, Policy, & Middleware →](./05-auth-session-policy-middleware.md)
---

# Validasi, Input Body (`Valid<T>`), & Query String (`Query<T>`)

Dokumentasi untuk memvalidasi request body, query string, partial update (`PATCH`), angka desimal presisi, serta aturan otorisasi input di Laravel for Rust.

## Daftar Isi Halaman Ini
- [1. Aturan Dasar & Pemisahan Body vs Query](#1-aturan-dasar--pemisahan-body-vs-query)
- [2. Validasi Body dengan `#[laravel::input]` & `Valid<T>`](#2-validasi-body-dengan-laravelinput--validt)
- [3. Query String dengan `#[laravel::query]` & `Query<T>`](#3-query-string-dengan-laravelquery--queryt)
- [4. Partial Update (`Sometimes<T>`) & `Decimal`](#4-partial-update-sometimest--decimal)
- [5. Custom Validation Rules](#5-custom-validation-rules)

---

## 1. Aturan Dasar & Pemisahan Body vs Query

- **Jangan gunakan** extractor bawaan Axum (`Form<T>`, `Json<T>`, `Query<T>`) karena melewati penanganan error Laravel dan mengembalikan plain text. Selalu gunakan `Valid<T>` (atau `ValidRequest<T>`) dan `Query<T>`.
- **Body dan query string terpisah secara ketat:**
  - `Valid<T>` dan `request.parse()` **hanya** membaca request body.
  - `Query<T>` dan `request.query()` **hanya** membaca query string URL.
- `Valid<T>` mengonsumsi request body sehingga **harus menjadi argumen terakhir** di handler. Jika handler juga membutuhkan `Request`, gunakan `ValidRequest<T>` sebagai argumen terakhir.

---

## 2. Validasi Body dengan `#[laravel::input]` & `Valid<T>`

### Deklarasi Otorisasi Input
Setiap struct `#[laravel::input]` wajib mendeklarasikan siapa yang boleh mengirim input tersebut:
- `#[validate(anyone)]` — form publik (misal: login, registrasi, kontak).
- `#[validate(authenticated)]` — hanya user yang sudah login.
- `#[validate(authorize(PostPolicy::update, route))]` — mengecek policy terhadap model dari parameter route (`{post}`) sebelum validasi berjalan.
- Atau implementasikan `ValidatesRequest::authorize` untuk pengecekan kustom.

### Mass-Assignment Aman (`fills = Model`)
Tambahkan `fills = Post` pada `#[laravel::input(fills = Post)]` agar `create!(Post { ..form })` atau `update!` hanya mengisi field yang dideklarasikan dan mengabaikan field ekstra yang tidak sah.

### Contoh Lengkap
```rust
use laravel::model::create;
use laravel::prelude::*;

use crate::models::{Post, PostPolicy, User};

#[laravel::input(fills = Post)]
#[validate(authenticated)]
pub struct StorePost {
    #[validate(required, max_length(255), unique(Post::title))]
    pub title: String,

    #[validate(required)]
    pub body: String,
}

#[laravel::input(fills = Post)]
#[validate(authorize(PostPolicy::update, route))]
pub struct UpdatePost {
    #[validate(required, max_length(255))]
    pub title: String,

    #[validate(required)]
    pub body: String,
}

pub async fn store(
    Authenticated(user): Authenticated<User>,
    Valid(form): Valid<StorePost>,
) -> laravel::Result<Redirect> {
    let post = create!(Post { user: &user, ..form }).await?;

    Ok(redirect!(show, &post))
}
```

> **Catatan:** Aturan tipe seperti `string` atau `integer` tidak perlu ditulis karena tipe field Rust sudah menegakkannya. Gunakan argumen bertanda kurung pada `#[validate(...)]`, seperti `max_length(255)`, `min_value(1)`, `unique(Post::title)`, `exists(Post::id)`.

---

## 3. Query String dengan `#[laravel::query]` & `Query<T>`

Gunakan `#[laravel::query]` dan `Query<T>` untuk filter, pencarian, dan pagination. Field yang memiliki fallback (`Option<T>`, `#[default]`, `#[default = value]`) bersifat *lenient*—nilai kosong atau tidak valid di URL akan jatuh ke nilai default alih-alih menggagalkan halaman.

```rust
#[laravel::query]
pub struct PostFilters {
    pub search: Option<String>,

    #[default = 1]
    #[validate(min_value(1))]
    pub page: u32,
}

pub async fn index(Query(filters): Query<PostFilters>) -> laravel::Result<Page> {
    // Gunakan filters.search dan filters.page...
    todo!()
}
```

---

## 4. Partial Update (`Sometimes<T>`) & `Decimal`

- **Input Nullable:** Gunakan `Option<T>` untuk kolom opsional (middleware default memangkas spasi dan mengubah string kosong menjadi `null`).
- **Partial Update (`PATCH`):**
  - Gunakan `Sometimes<T>` ketika field yang tidak dikirim berarti *"pertahankan nilai saat ini"*.
  - Gunakan `Sometimes<Option<T>>` ketika `null` yang dikirim berarti *"hapus/kosongkan nilainya"*.
- **Nilai Uang & Desimal Eksak:** Selalu gunakan `laravel::numeric::Decimal` (jangan pernah memakai `f64`) untuk harga, saldo, atau perhitungan finansial.

---

## 5. Custom Validation Rules

- Jika aturan validasi kustom (`ValidationRule`) hanya dipakai sekali, simpan langsung di file handler terkait.
- Jika dipakai ulang di beberapa handler, letakkan di `src/rules.rs` atau `src/rules/`.

---
[← Kembali ke 03: Database, Model, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Session, Policy, & Middleware →](./05-auth-session-policy-middleware.md)
