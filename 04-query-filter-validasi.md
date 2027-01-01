# Bab 04 — Query, Filter, & Validasi

###### [← Sebelumnya: 03 — Model, Database, & Seeder](./03-model-database-seeder.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Autentikasi →](./05-autentikasi.md)

---

## 🎯 Konteks

Katalog sekarang mengambil produk dari database, tetapi belum memiliki pencarian atau filter. Bab ini membaca parameter URL seperti `/katalog?search=beras&category=Sembako&page=2` dan menerapkannya ke query produk.

Laravel for Rust v0.7.0 menyediakan `#[laravel::query]` untuk mendeklarasikan tipe query string dan extractor `Query<T>` untuk menerimanya di handler.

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

Field `Option<T>` dan field dengan `#[default]` mempunyai fallback, sehingga field tersebut diproses secara lenient: nilai yang hilang, kosong, gagal di-decode, atau gagal validasi kembali ke `None` atau nilai default-nya. Field tanpa fallback bersifat wajib dan menghasilkan `400 Bad Request` jika tidak dapat dibaca. Karena itu, `page` memakai default 1 dan aturan `min_value(1)`.

Contoh: pada `/katalog?search=beras&page=abc`, nilai pencarian tetap dipakai dan hanya `page` yang kembali ke 1. Pada `/katalog?search=&page=0`, pencarian menjadi `None` dan halaman kembali ke 1. Perilaku fallback ini berlaku per field, bukan berarti seluruh query string diabaikan.

## 🔎 Handler Pencarian dan Filter

Ubah handler `index`:

~~~rust
pub async fn index(Query(filters): Query<ProductFilters>) -> laravel::Result<View> {
    let mut query = Product::query()
        .filter(Product::published_at.is_not_null())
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

    // Ambil satu baris ekstra untuk mengetahui apakah halaman berikutnya tersedia.
    let mut products = query
        .limit(per_page + 1)
        .offset(offset)
        .get()
        .await?;

    let has_next_page = products.len() > per_page as usize;

    if has_next_page {
        let _ = products.pop();
    }

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
        filters,
        has_next_page,
    }))
}
~~~

Predikat `published_at.is_not_null()` adalah bagian tetap dari query katalog publik sejak bab ini. Field tersebut sudah ada pada model Bab 3; record dengan `published_at: None` adalah draft dan tidak boleh bocor ke halaman publik. Halaman admin memakai query terpisah jika perlu membaca semua produk.

Penjelasan:

- `Query(filters): Query<ProductFilters>` mengambil query string, bukan body POST.
- `contains` mencari teks pada kolom nama produk.
- `eq` membandingkan kategori secara persis.
- `limit` dan `offset` membatasi hasil per halaman.
- Urutan `name` lalu `id` memberi urutan deterministik ketika beberapa produk memiliki nama yang sama.
- `saturating_sub` dan `saturating_mul` menjaga perhitungan offset agar tidak underflow/overflow.
- Query mengambil `per_page + 1` baris. Baris ekstra dipakai untuk menghitung `has_next_page`, lalu dibuang sebelum data dikirim ke view. Dengan demikian, jumlah produk yang ditampilkan tetap maksimal 12.

Contoh URL:

| URL | Hasil |
|---|---|
| `/katalog` | Semua produk yang sudah dipublikasikan, halaman pertama |
| `/katalog?search=beras` | Nama produk mengandung beras |
| `/katalog?category=Sembako` | Kategori Sembako |
| `/katalog?search=minyak&page=2` | Pencarian minyak, halaman kedua |

## 🖼️ Update View

Di `resources/views/products/index.html`, tambahkan form pencarian:

~~~html
<form method="GET" action="{{ route("products::index") }}" class="card card-border mb-6 bg-base-100 shadow-sm">
    <div class="card-body">
        <div class="grid grid-cols-1 gap-3 md:grid-cols-[1fr_16rem_auto] md:items-end">
            <fieldset class="fieldset w-full">
                <legend class="fieldset-legend">Cari produk</legend>
                <input
                    type="search"
                    name="search"
                    value="{{ filters.search or "" }}"
                    placeholder="Nama produk..."
                    class="input w-full"
                >
            </fieldset>

            <fieldset class="fieldset w-full">
                <legend class="fieldset-legend">Kategori</legend>
                <select name="category" class="select w-full">
        <option value="">Semua Kategori</option>
        <option value="Sembako" {% if filters.category == "Sembako" %}selected{% endif %}>Sembako</option>
        <option value="Minuman" {% if filters.category == "Minuman" %}selected{% endif %}>Minuman</option>
        <option value="Makanan Ringan" {% if filters.category == "Makanan Ringan" %}selected{% endif %}>Makanan Ringan</option>
                </select>
            </fieldset>

            <button type="submit" class="btn btn-primary">Terapkan filter</button>
        </div>
    </div>
</form>
~~~

Untuk pagination, gunakan helper route dan keyword arguments agar parameter query di-encode dengan benar:

~~~html
<nav class="join mt-8 flex justify-center" aria-label="Pagination">
    {% if filters.page > 1 %}
        <a class="btn join-item btn-outline" href="{{ route(
            "products::index",
            page=filters.page - 1,
            search=filters.search|default("", true),
            category=filters.category|default("", true)
        ) }}">
            « Sebelumnya
        </a>
    {% endif %}

    <span class="btn join-item btn-active" aria-current="page">Halaman {{ filters.page }}</span>

    {% if has_next_page %}
        <a class="btn join-item btn-outline" href="{{ route(
            "products::index",
            page=filters.page + 1,
            search=filters.search|default("", true),
            category=filters.category|default("", true)
        ) }}">
            Berikutnya »
        </a>
    {% endif %}
</nav>
~~~

Parameter `search` dan `category` bertipe `Option<String>`, sehingga keduanya dapat bernilai `None` ketika pengguna membuka katalog tanpa filter. Helper `route()` membutuhkan nilai parameter berupa string, angka, atau map dengan `id`; karena itu, normalisasikan nilai opsional di template dengan `|default("", true)` sebelum meneruskannya. Argumen `true` juga mengganti nilai kosong/none, bukan hanya variabel yang tidak terdefinisi.

Status halaman berikutnya ditentukan di handler melalui `has_next_page`, bukan dengan memeriksa apakah jumlah produk yang ditampilkan tepat 12. Teknik mengambil satu baris ekstra menghindari tautan Berikutnya palsu ketika jumlah hasil tepat kelipatan 12.

## 🧯 Catatan Jebakan

- **Query struct tidak dapat dikirim ke view** — tambahkan `#[derive(Serialize)]`.
- **`page=0` menyebabkan underflow** — gunakan default dan aturan `min_value(1)`.
- **Parameter buruk membuat seluruh halaman gagal** — field dengan fallback seperti `Option<T>` dan `#[default]` diproses secara lenient.
- **Pagination tidak stabil** — selalu gunakan urutan deterministik, termasuk tie-breaker seperti kolom `id`.
- **Parameter route bernilai `None`** — normalisasikan `Option<String>` dengan `|default("", true)` sebelum mengirimkannya ke helper `route()`.
- **Tombol Berikutnya muncul pada halaman terakhir** — ambil satu baris ekstra dan kirimkan boolean `has_next_page` ke view.

## ✅ Ringkasan Bab 4

- Query string dibaca melalui `Query<ProductFilters>`.
- Struct filter menggunakan `#[laravel::query]` dengan fallback lenient per field.
- Query katalog publik selalu mengecualikan produk dengan `published_at: None`.
- Validasi angka memakai `min_value`, bukan `min`.
- Pencarian dan kategori diterapkan dengan typed query builder.
- Nilai filter dikirim kembali ke view.

Bab berikutnya membangun register, login, logout, dan session menggunakan sistem autentikasi bawaan framework.
