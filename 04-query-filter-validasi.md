# Bab 04 — Query, Filter, & Validasi

###### [← Sebelumnya: 03 — Model, Database, & Seeder](./03-model-database-seeder.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Autentikasi →](./05-autentikasi.md)

---

## 🎯 Konteks

Katalog sekarang mengambil produk dari database, tetapi belum memiliki pencarian atau filter. Bab ini membaca parameter URL seperti `/katalog?search=beras&category=Sembako&page=2` dan menerapkannya ke query produk.

Laravel for Rust v0.4.0 menyediakan `#[laravel::query]` untuk mendeklarasikan tipe query string dan extractor `Query<T>` untuk menerimanya di handler.

## 🧩 Struct ProductFilters

Tambahkan ke `src/http/handlers/products.rs`:

~~~rust
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

use crate::models::Product;

#[laravel::query]
#[derive(Serialize)]
pub struct ProductFilters {
    #[validate(max_length(100))]
    pub search: Option<String>,

    #[validate(max_length(50))]
    pub category: Option<String>,

    #[default = 1]
    #[validate(min_value(1))]
    pub page: u32,
}
~~~

`#[laravel::query]` menghasilkan dukungan deserialisasi query string. `Serialize` ditambahkan karena filter dikirim kembali ke template melalui `data!`.

Field `Option<T>` dan field dengan `#[default]` bersifat lenient: jika parameter kosong, gagal di-decode, atau gagal aturan validasi, Laravel menggunakan fallback-nya dan tetap memproses parameter lain. Karena itu, `page` memakai default 1 dan aturan `min_value(1)`. Parameter `page=0` akan kembali ke nilai default 1.

## 🔎 Handler Pencarian dan Filter

Ubah handler `index`:

~~~rust
pub async fn index(Query(filters): Query<ProductFilters>) -> laravel::Result<View> {
    let mut query = Product::query()
        .order_by(Product::name.asc())
        .order_by(Product::id.asc());

    if let Some(search) = filters.search.as_deref().filter(|value| !value.is_empty()) {
        query = query.filter(Product::name.contains(search));
    }

    if let Some(category) = filters.category.as_deref().filter(|value| !value.is_empty()) {
        query = query.filter(Product::category.eq(category.to_owned()));
    }

    let per_page = 12_u64;
    let offset = u64::from(filters.page.saturating_sub(1)).saturating_mul(per_page);

    let products = query
        .limit(per_page)
        .offset(offset)
        .get()
        .await?;

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
        filters,
    }))
}
~~~

Penjelasan:

- `Query(filters): Query<ProductFilters>` mengambil query string, bukan body POST.
- `contains` mencari teks pada kolom nama produk.
- `eq` membandingkan kategori secara persis.
- `limit` dan `offset` membatasi hasil per halaman.
- Urutan `name` lalu `id` memberi urutan deterministik ketika beberapa produk memiliki nama yang sama.
- `saturating_sub` dan `saturating_mul` menjaga perhitungan offset agar tidak underflow/overflow.

Contoh URL:

| URL | Hasil |
|---|---|
| `/katalog` | Semua produk, halaman pertama |
| `/katalog?search=beras` | Nama produk mengandung beras |
| `/katalog?category=Sembako` | Kategori Sembako |
| `/katalog?search=minyak&page=2` | Pencarian minyak, halaman kedua |

## 🖼️ Update View

Di `resources/views/products/index.html`, tambahkan form pencarian:

~~~html
<form method="GET" action="{{ route("products::index") }}" class="mb-6 flex flex-wrap gap-3">
    <input
        type="text"
        name="search"
        value="{{ filters.search or "" }}"
        placeholder="Cari produk..."
        class="rounded border px-3 py-2 text-sm"
    >

    <select name="category" class="rounded border px-3 py-2 text-sm">
        <option value="">Semua Kategori</option>
        <option value="Sembako" {% if filters.category == "Sembako" %}selected{% endif %}>Sembako</option>
        <option value="Minuman" {% if filters.category == "Minuman" %}selected{% endif %}>Minuman</option>
        <option value="Makanan Ringan" {% if filters.category == "Makanan Ringan" %}selected{% endif %}>Makanan Ringan</option>
    </select>

    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-sm text-white">
        Cari
    </button>
</form>
~~~

Untuk pagination, gunakan helper route dan keyword arguments agar parameter query di-encode dengan benar:

~~~html
<nav class="mt-6 flex items-center justify-center gap-3">
    {% if filters.page > 1 %}
        <a href="{{ route("products::index", page=filters.page - 1, search=filters.search, category=filters.category) }}">
            Sebelumnya
        </a>
    {% endif %}

    <span>Halaman {{ filters.page }}</span>

    {% if products | length == 12 %}
        <a href="{{ route("products::index", page=filters.page + 1, search=filters.search, category=filters.category) }}">
            Berikutnya
        </a>
    {% endif %}
</nav>
~~~

Perlu diingat: pemeriksaan `products | length == 12` hanya perkiraan bahwa mungkin masih ada halaman berikutnya. Jika jumlah hasil tepat kelipatan 12, tautan berikutnya dapat menuju halaman kosong. Untuk pagination yang akurat, gunakan fasilitas pagination framework yang dibahas di dokumentasi query v0.4.0.

## 🧯 Catatan Jebakan

- **Query struct tidak dapat dikirim ke view** — tambahkan `#[derive(Serialize)]`.
- **`page=0` menyebabkan underflow** — gunakan default dan aturan `min_value(1)`.
- **Parameter buruk membuat seluruh halaman gagal** — field dengan fallback seperti `Option<T>` dan `#[default]` diproses secara lenient.
- **Pagination tidak stabil** — selalu gunakan urutan deterministik, termasuk tie-breaker seperti kolom `id`.

## ✅ Ringkasan Bab 4

- Query string dibaca melalui `Query<ProductFilters>`.
- Struct filter menggunakan `#[laravel::query]`.
- Validasi angka memakai `min_value`, bukan `min`.
- Pencarian dan kategori diterapkan dengan typed query builder.
- Nilai filter dikirim kembali ke view.

Bab berikutnya membangun register, login, logout, dan session menggunakan sistem autentikasi bawaan framework.
