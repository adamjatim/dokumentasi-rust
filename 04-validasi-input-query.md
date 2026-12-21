[← Kembali ke 03: Database, Model, Seeder, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Registrasi, Role Dashboard, & Middleware →](./05-auth-session-policy-middleware.md)
---

# Validasi, Input Body (`Valid<T>`), & Query String (`Query<T>`)

Dokumentasi untuk memvalidasi request body, query string, partial update (`PATCH`), angka desimal presisi, serta otorisasi input di Laravel for Rust.

## Daftar Isi Halaman Ini
- [1. Aturan Dasar & Pemisahan Body vs Query](#1-aturan-dasar--pemisahan-body-vs-query)
- [2. Validasi Body dengan `#[laravel::input]` & `Valid<T>`](#2-validasi-body-dengan-laravelinput--validt)
- [3. Query String dengan `#[laravel::query]` & `Query<T>`](#3-query-string-dengan-laravelquery--queryt)
- [4. Partial Update (`Sometimes<T>`) & `Decimal`](#4-partial-update-sometimest--decimal)
- [5. Custom Error Messages, `ValidationRule`, & `invalid!`](#5-custom-error-messages-validationrule--invalid)
- [6. Menampilkan Error Validasi di Form MiniJinja + Tailwind](#6-menampilkan-error-validasi-di-form-minijinja--tailwind)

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

## 5. Custom Error Messages, `ValidationRule`, & `invalid!`

### A. Mengganti Pesan Error Bawaan (`.message(...)`, `label`, & `invalid`)
Setiap aturan bawaan dapat diberi pesan kustom (misalnya Bahasa Indonesia) dengan `.message(...)`, mengubah nama field dengan `label = "..."`, dan mengganti pesan salah tipe dengan `invalid = "..."`:

```rust
use laravel::numeric::Decimal;
use laravel::prelude::*;

#[laravel::input(fills = Product)]
#[validate(authenticated)]
pub struct StoreProduct {
    #[validate(
        required.message(":Attribute produk wajib diisi."),
        max_length(64).message(":Attribute maksimal :max karakter."),
        unique(Product::sku).message("Kode SKU ini sudah terdaftar."),
        SkuFormat,
        label = "kode SKU",
    )]
    pub sku: String,

    #[validate(
        required.message(":Attribute wajib diisi."),
        min_value(0).message(":Attribute tidak boleh kurang dari :min."),
        invalid = "Masukkan angka harga yang valid.",
        label = "harga",
    )]
    pub price: Decimal,

    #[validate(
        min_value(0).message("Stok minimal :min."),
        invalid = "Stok harus berupa bilangan bulat.",
    )]
    pub stock: i32,
}
```

### B. Membuat Custom `ValidationRule`
Jika validasi tidak tercakup oleh aturan bawaan, implementasikan `ValidationRule` dan pakai langsung di `#[validate(...)]` (simpan di file handler jika dipakai sekali, atau di `src/rules.rs` / `src/rules/` jika dipakai ulang):

```rust
use laravel::validation::{Field, RuleError, ValidationRule};

pub struct SkuFormat;

impl ValidationRule for SkuFormat {
    async fn validate(&self, field: &Field<'_>) -> Result<(), RuleError> {
        match field.value.and_then(|v| v.as_str()) {
            Some(val) if val.starts_with("SKU-") && val.len() >= 7 => Ok(()),
            _ => Err(field.reject("Format :attribute harus diawali 'SKU-' (contoh: SKU-001).")),
        }
    }
}
```

### C. Menambahkan Error Validasi Manual di Handler (`invalid!`)
Jika masalah baru terdeteksi setelah lolos validasi struct (misal stok gudang eksternal habis), kembalikan `InvalidInput` dengan makro `invalid!`:

```rust
use laravel::validation::invalid;

if stock_is_locked {
    invalid!(sku => "SKU ini sedang dikunci untuk audit stok.");
}
```

---
<<<<<<< HEAD

## 6. Menampilkan Error Validasi di Form MiniJinja + Tailwind

Saat validasi gagal pada form web, Laravel otomatis melakukan redirect kembali ke form beserta pesan error dan input lama (`old(...)`):

```html
{% extends "layouts.app" %}

{% block title %}Tambah Produk - {{ app_name }}{% endblock %}

{% block content %}
<div class="mx-auto max-w-lg rounded-xl border bg-white p-6 shadow-sm">
    <h1 class="mb-4 text-xl font-bold text-slate-900">Tambah Produk Baru</h1>

    {# Ringkasan seluruh error jika ada #}
    {% if errors %}
        <div class="mb-5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            <p class="font-semibold">Periksa kembali input Anda:</p>
            <ul class="mt-1 list-disc pl-5">
                {% for field, messages in errors|items %}
                    {% for msg in messages %}
                        <li>{{ msg }}</li>
                    {% endfor %}
                {% endfor %}
            </ul>
        </div>
    {% endif %}

    <form method="POST" action="{{ route('products::store') }}" class="space-y-4">
        {{ csrf_field() }}

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Kode SKU</label>
            <input
                type="text"
                name="sku"
                value="{{ old('sku', '') }}"
                placeholder="SKU-001"
                class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('sku') else 'border-slate-300' }}"
            >
            {% if error("sku") %}
                <p class="mt-1 text-xs text-red-600">{{ error("sku") }}</p>
            {% endif %}
        </div>

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Harga</label>
            <input
                type="text"
                name="price"
                value="{{ old('price', '') }}"
                class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('price') else 'border-slate-300' }}"
            >
            {% if error("price") %}
                <p class="mt-1 text-xs text-red-600">{{ error("price") }}</p>
            {% endif %}
        </div>

        <button type="submit" class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500">
            Simpan Produk
        </button>
    </form>
</div>
{% endblock %}
```

---
=======
>>>>>>> 9b7cb562f2993f4089accf0ee8507a5b3e93d085
[← Kembali ke 03: Database, Model, Seeder, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Registrasi, Role Dashboard, & Middleware →](./05-auth-session-policy-middleware.md)
