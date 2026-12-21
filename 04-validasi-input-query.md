[← Kembali ke 03: Database, Model, Seeder, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Registrasi, Role Dashboard, & Middleware →](./05-auth-session-policy-middleware.md)
---

# Validasi, Input Body (`Valid<T>`), & Query String (`Query<T>`)

Dokumentasi untuk memvalidasi request body, query string, partial update (`PATCH`), angka desimal presisi, serta otorisasi input di Laravel for Rust.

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

Setiap struct `#[laravel::input]` wajib mendeklarasikan siapa yang boleh mengirim input tersebut:
- `#[validate(anyone)]` — form publik (login, registrasi).
- `#[validate(authenticated)]` — hanya user yang sudah login.
- `#[validate(authorize(ProductPolicy::update, route))]` — mengecek policy terhadap model dari parameter route (`{product}`) sebelum validasi berjalan.

Tambahkan `fills = Product` pada `#[laravel::input(fills = Product)]` agar `create!(Product { ..form })` hanya mengisi field yang dideklarasikan dan mencegah *mass-assignment*.

```rust
use laravel::model::create;
use laravel::numeric::Decimal;
use laravel::prelude::*;

use crate::http::handlers::products;
use crate::models::{Product, ProductPolicy, User};

#[laravel::input(fills = Product)]
#[validate(authenticated)]
pub struct StoreProduct {
    #[validate(required, max_length(64), unique(Product::sku))]
    pub sku: String,

    #[validate(required, max_length(255))]
    pub name: String,

    #[validate(required, max_length(255), unique(Product::slug))]
    pub slug: String,

    #[validate(required, max_length(100))]
    pub category: String,

    #[validate(required)]
    pub description: String,

    #[validate(required, min_value(0))]
    pub price: Decimal,

    #[validate(min_value(0))]
    pub stock: i32,
}

#[laravel::input(fills = Product)]
#[validate(authorize(ProductPolicy::update, route))]
pub struct UpdateProduct {
    #[validate(required, max_length(255))]
    pub name: String,
    #[validate(required)]
    pub description: String,
    #[validate(required, min_value(0))]
    pub price: Decimal,
}

pub async fn store(
    Authenticated(user): Authenticated<User>,
    Valid(form): Valid<StoreProduct>,
) -> laravel::Result<Redirect> {
    user.authorize(ProductPolicy::manage, ()).await?;

    let product = create!(Product { user: &user, ..form }).await?;

    Ok(redirect!(products::show, &product)
        .with("status", "Produk berhasil ditambahkan."))
}
```

---

## 3. Query String dengan `#[laravel::query]` & `Query<T>`

Gunakan `#[laravel::query]` dan `Query<T>` untuk filter, pencarian, dan pagination. Field dengan fallback (`Option<T>`, `#[default]`, `#[default = value]`) bersifat *lenient*—nilai kosong atau tidak valid di URL akan jatuh ke default tanpa menggagalkan halaman.

```rust
#[laravel::query]
pub struct ProductFilters {
    pub search: Option<String>,
    pub category: Option<String>,

    #[default = 1]
    #[validate(min_value(1))]
    pub page: u32,
}
```

---

## 4. Partial Update (`Sometimes<T>`) & `Decimal`

- **Input Nullable:** Gunakan `Option<T>` untuk kolom opsional (middleware default memangkas spasi dan mengubah string kosong menjadi `null`).
- **Partial Update (`PATCH`):**
  - Gunakan `Sometimes<T>` ketika field yang tidak dikirim berarti *"pertahankan nilai saat ini"*.
  - Gunakan `Sometimes<Option<T>>` ketika `null` yang dikirim berarti *"hapus/kosongkan nilainya"*.
- **Nilai Uang & Desimal Eksak:** Selalu gunakan `laravel::numeric::Decimal` (jangan pernah memakai `f64`).

---

## 5. Custom Validation Rules

- Jika aturan validasi kustom (`ValidationRule`) hanya dipakai sekali, simpan langsung di file handler terkait.
- Jika dipakai ulang di beberapa handler, letakkan di `src/rules.rs` atau `src/rules/`.

---
[← Kembali ke 03: Database, Model, Seeder, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Registrasi, Role Dashboard, & Middleware →](./05-auth-session-policy-middleware.md)
