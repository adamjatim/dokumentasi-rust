[← Kembali ke 03: Database, Model, Seeder, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Registrasi, Role Dashboard, & Middleware →](./05-auth-session-policy-middleware.md)
---

# Validasi, Input Body (`Valid<T>`), & Query String (`Query<T>`)

Dokumentasi untuk memvalidasi request body, query string, partial update (`PATCH`), angka desimal presisi, aturan kustom `src/rules.rs`, serta menampilkan pesan error validasi kustom di form **MiniJinja + Tailwind CSS**.

## Daftar Isi Halaman Ini
- [1. Aturan Dasar & Pemisahan Body vs Query](#1-aturan-dasar--pemisahan-body-vs-query)
- [2. Validasi Body dengan `#[laravel::input]` & `Valid<T>`](#2-validasi-body-dengan-laravelinput--validt)
- [3. Query String dengan `#[laravel::query]` & `Query<T>`](#3-query-string-dengan-laravelquery--queryt)
- [4. Partial Update (`Sometimes<T>`) & `Decimal`](#4-partial-update-sometimest--decimal)
- [5. Custom `ValidationRule` (`src/rules.rs`) & `invalid!`](#5-custom-validationrule-srcrulesrs--invalid)
- [6. Menampilkan Error Validasi Lengkap di Form MiniJinja (`create.html`)](#6-menampilkan-error-validasi-lengkap-di-form-minijinja-createhtml)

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

Tambahkan `fills = Product` pada `#[laravel::input(fills = Product)]` agar `create!(Product { ..form })` dan `update!(product { ..form })` hanya mengisi field yang dideklarasikan dan mencegah *mass-assignment*.

### Definisi Tunggal `StoreProduct` & `UpdateProduct` (Sinkron dengan `admin_products.rs`)
```rust
// src/http/handlers/admin_products.rs
use laravel::numeric::Decimal;
use laravel::prelude::*;

use crate::models::{Product, ProductPolicy};
use crate::rules::SkuFormat;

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
        max_length(255).message(":Attribute maksimal :max karakter."),
        label = "nama produk",
    )]
    pub name: String,

    #[validate(
        required.message(":Attribute wajib diisi."),
        max_length(255).message(":Attribute maksimal :max karakter."),
        unique(Product::slug).message("Slug produk sudah digunakan."),
        label = "slug",
    )]
    pub slug: String,

    #[validate(
        required.message(":Attribute wajib diisi."),
        max_length(100).message(":Attribute maksimal :max karakter."),
        label = "kategori",
    )]
    pub category: String,

    #[validate(required.message("Deskripsi produk wajib diisi."))]
    pub description: String,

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

#[laravel::input(fills = Product)]
#[validate(authorize(ProductPolicy::update, route))]
pub struct UpdateProduct {
    #[validate(
        required.message(":Attribute wajib diisi."),
        max_length(255).message(":Attribute maksimal :max karakter."),
        label = "nama produk",
    )]
    pub name: String,

    #[validate(
        required.message(":Attribute wajib diisi."),
        max_length(100).message(":Attribute maksimal :max karakter."),
        label = "kategori",
    )]
    pub category: String,

    #[validate(required.message("Deskripsi produk wajib diisi."))]
    pub description: String,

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

> **Placeholder Pesan Error:** `:attribute` (nama/label field), `:Attribute` (kapital awal), `:min`, `:max`, `:digits`, `:other`, `:value`, `:values`, `:format`, `:index`, `:position`.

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
  ```rust
  use laravel::validation::Sometimes;

  #[laravel::input(fills = Product)]
  #[validate(authorize(ProductPolicy::update, route))]
  pub struct PatchProduct {
      pub name: Sometimes<String>,                // tidak dikirim -> tetap pakai nilai lama
      pub description: Sometimes<Option<String>>, // null -> kosongkan nilainya
  }
  ```
- **Nilai Uang & Desimal Eksak:** Selalu gunakan `laravel::numeric::Decimal` (jangan pernah memakai `f64`).

---

## 5. Custom `ValidationRule` (`src/rules.rs`) & `invalid!`

### A. Membuat Custom `ValidationRule` Reusable di `src/rules.rs`
Jika aturan validasi hanya dipakai satu handler, letakkan langsung di file handler. Jika dipakai ulang di beberapa handler, letakkan di `src/rules.rs` (dan pastikan `pub mod rules;` terdaftar di `src/lib.rs`):

```rust
// src/rules.rs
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

### B. Menambahkan Error Validasi Manual di Handler (`invalid!`)
Jika masalah baru terdeteksi setelah lolos validasi struct (misal kode SKU sedang dikunci audit stok):

```rust
use laravel::validation::invalid;

if stock_is_locked {
    invalid!(sku => "SKU ini sedang dikunci untuk audit stok.");
}
```

---

## 6. Menampilkan Error Validasi Lengkap di Form MiniJinja (`create.html`)

Saat validasi gagal pada form web, Laravel otomatis melakukan redirect kembali ke form beserta map `errors` dan input lama `old(...)` (seluruh 7 field di bawah ini cocok 1-to-1 dengan `StoreProduct`):

```html
{# resources/views/admin/products/create.html #}
{% extends "layouts.app" %}

{% block title %}Tambah Produk - {{ app_name }}{% endblock %}

{% block content %}
<div class="mx-auto max-w-2xl rounded-xl border bg-white p-6 shadow-sm">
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

    <form method="POST" action="{{ route('admin_products::store') }}" class="space-y-4">
        {{ csrf_field() }}

        <div class="grid gap-4 sm:grid-cols-2">
            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Kode SKU</label>
                <input
                    type="text"
                    name="sku"
                    value="{{ old('sku', '') }}"
                    placeholder="SKU-004"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('sku') else 'border-slate-300' }}"
                >
                {% if error("sku") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("sku") }}</p>
                {% endif %}
            </div>

            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Kategori</label>
                <input
                    type="text"
                    name="category"
                    value="{{ old('category', '') }}"
                    placeholder="Periferal"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('category') else 'border-slate-300' }}"
                >
                {% if error("category") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("category") }}</p>
                {% endif %}
            </div>
        </div>

        <div class="grid gap-4 sm:grid-cols-2">
            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Nama Produk</label>
                <input
                    type="text"
                    name="name"
                    value="{{ old('name', '') }}"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('name') else 'border-slate-300' }}"
                >
                {% if error("name") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("name") }}</p>
                {% endif %}
            </div>

            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Slug URL</label>
                <input
                    type="text"
                    name="slug"
                    value="{{ old('slug', '') }}"
                    placeholder="headset-wireless-pro"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('slug') else 'border-slate-300' }}"
                >
                {% if error("slug") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("slug") }}</p>
                {% endif %}
            </div>
        </div>

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Deskripsi</label>
            <textarea
                name="description"
                rows="3"
                class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('description') else 'border-slate-300' }}"
            >{{ old('description', '') }}</textarea>
            {% if error("description") %}
                <p class="mt-1 text-xs text-red-600">{{ error("description") }}</p>
            {% endif %}
        </div>

        <div class="grid gap-4 sm:grid-cols-2">
            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Harga</label>
                <input
                    type="text"
                    name="price"
                    value="{{ old('price', '') }}"
                    placeholder="750000"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('price') else 'border-slate-300' }}"
                >
                {% if error("price") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("price") }}</p>
                {% endif %}
            </div>

            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Stok</label>
                <input
                    type="number"
                    name="stock"
                    value="{{ old('stock', '0') }}"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('stock') else 'border-slate-300' }}"
                >
                {% if error("stock") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("stock") }}</p>
                {% endif %}
            </div>
        </div>

        <div class="flex items-center justify-end gap-3 pt-2">
            <a href="{{ route('admin_products::index') }}" class="rounded-lg border px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">
                Batal
            </a>
            <button type="submit" class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500">
                Simpan Produk
            </button>
        </div>
    </form>
</div>
{% endblock %}
```

---
[← Kembali ke 03: Database, Model, Seeder, & Query](./03-database-model-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Auth, Registrasi, Role Dashboard, & Middleware →](./05-auth-session-policy-middleware.md)
