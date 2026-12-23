# Bab 08 — Kelola Produk
###### [← Sebelumnya: 07 — Katalog Harga Member](./07-katalog-harga-member.md) | [Daftar Isi](./README.md) | [Lanjut ke 09: Kasir POS →](./09-kasir-pos.md)

---

## 🎯 Konteks

Di Bab 7, katalog sudah membedakan harga member dan guest, dan detail produk bisa dibuka. Tapi semua data produk masih berasal dari **seeder** — untuk menambah barang baru, kamu harus mengedit `product_seeder.rs` dan menjalankan ulang `laravel db:seed`. Itu tidak bisa dipakai di toko nyata.

Bab ini membangun **antarmuka pengelolaan produk**: manajer dan editor bisa menambah, mengubah, dan menghapus produk lewat form di web. Setelah bab ini selesai:

- `/admin/products` menampilkan daftar produk dalam tabel dengan aksi (edit, hapus, publish/unpublish).
- `/admin/products/create` menampilkan form tambah produk.
- `/admin/products/{id}/edit` menampilkan form edit produk.
- Validasi input bekerja: nama wajib, harga minimal, SKU unik.
- Submit berhasil → redirect dengan pesan sukses.
- Submit gagal → kembali ke form dengan pesan error dan input lama tetap terisi.
- Produk bisa di-*publish* (muncul di katalog publik) atau *unpublish* (disembunyikan).

Ini adalah bab pertama yang melibatkan **`Valid<T>` untuk POST data**, bukan hanya `Query<T>` untuk GET. Pola validasi yang dibangun di sini akan dipakai ulang di bab-bab lanjutan — kasir, gudang, dan seterusnya.

---

## 🧱 Struct Validasi — `StoreProduct` & `UpdateProduct`

Buat file baru `src/http/requests/product.rs` untuk menyimpan struct validasi. Ini memisahkan struct request dari handler — kalau nanti struct-nya dipakai di beberapa handler, tinggal diimpor.

### `src/http/requests/mod.rs`

```rust
pub mod product;
```

### `src/http/requests/product.rs`

```rust
use serde::{Deserialize, Serialize};

#[derive(Deserialize, Serialize)]
pub struct StoreProduct {
    #[validate(required, max_length(50))]
    pub sku: String,

    #[validate(required, max_length(200))]
    pub name: String,

    #[validate(max_length(100))]
    pub category: Option<String>,

    #[validate(required, min(100))]
    pub price: i64,

    #[validate(min(0))]
    pub member_price: Option<i64>,

    #[validate(required, min(0))]
    pub stock: i64,
}

#[derive(Deserialize, Serialize)]
pub struct UpdateProduct {
    #[validate(required, max_length(50))]
    pub sku: String,

    #[validate(required, max_length(200))]
    pub name: String,

    #[validate(max_length(100))]
    pub category: Option<String>,

    #[validate(required, min(100))]
    pub price: i64,

    #[validate(min(0))]
    pub member_price: Option<i64>,

    #[validate(required, min(0))]
    pub stock: i64,
}
```

Beberapa hal yang perlu dijelaskan:

### 1. Kenapa dua struct, bukan satu?

`StoreProduct` dan `UpdateProduct` saat ini punya field yang **identik** — tetapi dipisah untuk mengantisipasi kalau aturan validasinya nanti berbeda. Misalnya:

- Di `StoreProduct`, `sku` mungkin harus unik di database — di `UpdateProduct`, `sku` boleh sama dengan miliknya sendiri, tapi tidak boleh sama dengan produk lain.
- Di `UpdateProduct`, mungkin ada field yang tidak boleh diubah (misalnya `sku` di-lock setelah produk dibuat).
- Field yang hanya ada di satu konteks (misalnya `initial_stock` hanya untuk create).

Memisahkan sejak awal membuat perubahan aturan ke depan tidak perlu merombak satu struct besar.

> **Catatan:** untuk saat ini keduanya identik. Kalau benar-benar yakin tidak akan berbeda, kamu bisa pakai satu struct. Tapi konvensi Laravel (dan banyak framework lain) memisahkan `StoreX` dan `UpdateX` justru karena alasan di atas.

### 2. `#[validate(...)]` — aturan validasi

Framework membaca atribut ini saat menerima `Valid<T>`:

| Atribut | Arti |
|---|---|
| `required` | Field harus ada dan tidak kosong. Untuk `String`, berarti tidak string kosong. Untuk angka, field harus ada (karena `i64` tidak nullable, `required` di sini lebih ke arah "field wajib ada di payload"). |
| `max_length(N)` | String maksimal N karakter |
| `min(N)` | Angka minimal N |
| `max(N)` | Angka maksimal N |

Ada banyak lagi aturan (email, url, in, regex, dll.) — cek dokumentasi untuk daftar lengkap.

### 3. `Option<T>` dan `required`

Perhatikan bahwa `member_price: Option<i64>` **tidak** memiliki `#[validate(required)]` — karena memang opsional. Kalau field tidak dikirim, nilainya `None`, dan itu valid.

Sebaliknya, `price: i64` (non-Option) punya `#[validate(required, min(100))]`. Meskipun `i64` tidak bisa `None`, `required` di sini memastikan field-nya benar-benar dikirim di payload — kalau tidak ada, framework akan menolak sebelum parsing angka.

### 4. `min(100)` untuk harga

Harga minimal Rp 100. Ini mencegah produk dengan harga Rp 0 (atau negatif) yang tidak masuk akal. Angka 100 adalah contoh — sesuaikan dengan kebijakan bisnis.

### 5. `#[derive(Serialize)]` — untuk mengisi ulang form

Ketika validasi gagal, framework mengembalikan redirect dengan data lama agar form bisa diisi ulang. Serialization memungkinkan framework membawa struct ini ke sesi atau ke render template berikutnya.

Kalau kamu tidak mengembalikan form dengan input lama (selalu kosong saat error), `Serialize` boleh dilewati — tapi input lama adalah UX yang penting. Untuk base, sertakan.

---

## 🧩 Handler — `admin_products`

Buat file `src/http/handlers/admin_products.rs`. Ini berisi lima handler untuk CRUD:

```rust
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

use crate::http::requests::product::{StoreProduct, UpdateProduct};
use crate::models::Product;

#[derive(Serialize)]
struct AdminProductRow {
    id: i64,
    sku: String,
    name: String,
    category: Option<String>,
    price: i64,
    stock: i64,
    is_published: bool,
}

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .order_by(Product::id.desc())
        .get()
        .await?;

    let rows: Vec<AdminProductRow> = products
        .into_iter()
        .map(|p| AdminProductRow {
            id: p.id,
            sku: p.sku,
            name: p.name,
            category: p.category,
            price: p.price,
            stock: p.stock,
            is_published: p.published_at.is_some(),
        })
        .collect();

    Ok(view("admin.products.index", data! {
        title => "Kelola Produk",
        products => rows,
    }))
}

pub async fn create() -> laravel::Result<View> {
    Ok(view("admin.products.create", data! {
        title => "Tambah Produk",
    }))
}

pub async fn store(Valid(input): Valid<StoreProduct>) -> laravel::Result<Redirect> {
    // Cek SKU unik
    let existing = Product::query()
        .filter(Product::sku.eq(&input.sku))
        .first()
        .await?;

    if existing.is_some() {
        return Ok(Redirect::back().with_error("sku", "SKU sudah dipakai produk lain."));
    }

    let now = laravel::now();
    let product = Product {
        id: 0,
        sku: input.sku,
        name: input.name,
        category: input.category,
        price: input.price,
        member_price: input.member_price,
        stock: input.stock,
        published_at: None,
        created_at: now,
        updated_at: now,
    };

    product.save().await?;

    Ok(Redirect::to("/admin/products").with_message("Produk berhasil ditambahkan."))
}

pub async fn edit(product: Product) -> laravel::Result<View> {
    Ok(view("admin.products.edit", data! {
        title => "Edit Produk",
        product,
    }))
}

pub async fn update(
    product: Product,
    Valid(input): Valid<UpdateProduct>,
) -> laravel::Result<Redirect> {
    // Cek SKU unik, kecuali milik sendiri
    let existing = Product::query()
        .filter(Product::sku.eq(&input.sku))
        .filter(Product::id.ne(product.id))
        .first()
        .await?;

    if existing.is_some() {
        return Ok(Redirect::back().with_error("sku", "SKU sudah dipakai produk lain."));
    }

    let mut updated = product;
    updated.sku = input.sku;
    updated.name = input.name;
    updated.category = input.category;
    updated.price = input.price;
    updated.member_price = input.member_price;
    updated.stock = input.stock;
    updated.updated_at = laravel::now();

    updated.save().await?;

    Ok(Redirect::to("/admin/products").with_message("Produk berhasil diperbarui."))
}

pub async fn destroy(product: Product) -> laravel::Result<Redirect> {
    product.delete().await?;

    Ok(Redirect::to("/admin/products").with_message("Produk berhasil dihapus."))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `AdminProductRow` — kenapa bukan langsung `Product`?

`Product` sudah punya semua field yang dibutuhkan tabel admin, tapi:

- `published_at` adalah `Option<Timestamp>` — untuk tabel admin, kita hanya butuh **boolean**: sudah dipublikasikan atau belum. Menyederhanakan di `AdminProductRow` membuat view lebih mudah.
- `created_at` dan `updated_at` tidak ditampilkan di tabel — jadi tidak dibawa ke view.

Ini pola yang berguna: **struct khusus untuk view** yang hanya membawa field yang benar-benar ditampilkan. Lebih ringan, lebih jelas, dan perubahan di `Product` tidak otomatis merusak view.

### 2. `into_iter().map(...).collect()` — konversi `Vec<Product>` ke `Vec<AdminProductRow>`

Perhatikan bahwa ini adalah konversi **owned** — `products` dikonsumsi. Karena kita tidak memakai `products` setelahnya, ini tidak masalah.

Kalau kita ingin mempertahankan `products`, kita akan pakai `.iter().map(...).collect()` dan `AdminProductRow` dibuat dari referensi.

### 3. `store` — `published_at: None` (produk baru = draft)

Produk yang baru dibuat **belum dipublikasikan**. Ini keputusan desain: `published_at: None` berarti draft. Untuk memunculkan di katalog publik, admin perlu klik tombol "Publish" — ditangani oleh handler `published_products` (di bawah).

Alasan:
- Admin bisa mempersiapkan produk (harga, stok, gambar) sebelum muncul di katalog.
- Produk dengan harga salah tidak langsung tampil ke publik.
- Draft produk tidak muncul di halaman publik — hanya di `/admin/products`.

### 4. `update` — `Product::id.ne(product.id)`

Ini bagian penting. Untuk cek SKU unik saat update, kita harus **mengecualikan produk itu sendiri**:

```rust
.filter(Product::id.ne(product.id))
```

Tanpa ini, saat admin menyimpan produk tanpa mengubah SKU, query akan menemukan **dirinya sendiri** dan menganggap SKU duplikat.

`.ne()` adalah "not equal" — kebalikan dari `.eq()`. Query menjadi `WHERE sku = 'X' AND id != 3` — kalau hasilnya kosong, berarti SKU tidak dipakai produk lain.

### 5. `let mut updated = product;` — mutasi setelah ownership

Parameter `product: Product` diterima dengan ownership. Untuk mengubah field, kita perlu `mut`. Baris `let mut updated = product;` membuat binding mutable dari `product`.

Alternatifnya adalah mendeklarasikan `mut product: Product` di parameter:

```rust
pub async fn update(
    mut product: Product,
    Valid(input): Valid<UpdateProduct>,
) -> laravel::Result<Redirect>
```

Dua cara ini setara. Yang pertama lebih eksplisit — variabel `product` di parameter tidak mutable, tapi di dalam fungsi kita buat binding mutable `updated`.

### 6. `product.delete().await?`

Method `delete()` pada model menghapus baris dari database. Setelah ini, produk tidak ada lagi di tabel `products`.

**Tidak ada soft delete** di bab ini — hapus sungguhan. Kalau nanti mau soft delete (record tetap ada tapi ditandai `deleted_at`), bisa ditambah di bab lanjutan.

### 7. `Redirect::back().with_error(...)` — error validasi

Sama seperti di `register::store` (Bab 5). Framework mengembalikan redirect ke halaman sebelumnya (form) dengan pesan error yang bisa ditampilkan di template.

### 8. `Valid<T>` — validasi otomatis

Sama seperti `register::store`. Framework menjalankan aturan `#[validate(...)]` sebelum handler dijalankan. Kalau validasi gagal, handler **tidak dipanggil** — framework langsung mengembalikan redirect dengan pesan error.

Ini berbeda dari `Query<T>` di Bab 4. Dengan `Query<T>`, validasi yang gagal akan menghasilkan **response error langsung** (biasanya 400 atau 422). Dengan `Valid<T>`, validasi yang gagal akan **redirect back** dengan pesan error — karena konteksnya adalah form yang baru disubmit, dan pengguna perlu memperbaiki.

---

## 🧩 Handler — `published_products`

Publish dan unpublish adalah operasi khusus yang mengubah status `published_at`. Buat file `src/http/handlers/published_products.rs`:

```rust
use laravel::prelude::*;

use crate::models::Product;

pub async fn store(product: Product) -> laravel::Result<Redirect> {
    if product.published_at.is_some() {
        return Ok(Redirect::back().with_message("Produk sudah dipublikasikan."));
    }

    let mut updated = product;
    updated.published_at = Some(laravel::now());
    updated.save().await?;

    Ok(Redirect::back().with_message("Produk berhasil dipublikasikan."))
}

pub async fn destroy(product: Product) -> laravel::Result<Redirect> {
    if product.published_at.is_none() {
        return Ok(Redirect::back().with_message("Produk sudah tidak dipublikasikan."));
    }

    let mut updated = product;
    updated.published_at = None;
    updated.save().await?;

    Ok(Redirect::back().with_message("Produk berhasil di-unpublish."));
}
```

Beberapa hal yang perlu dijelaskan:

### 1. Dua handler di satu file, satu untuk setiap aksi

`published_products` punya dua aksi: `store` (publish) dan `destroy` (unpublish). Keduanya berpasangan seperti `POST` dan `DELETE` di resource conventional.

Nama `store` dan `destroy` dipilih untuk **konsistensi dengan sub-resource pattern**. Anggap saja `/admin/products/{product}/publish` adalah resource `published_product` — membuatnya berarti `POST`, menghapusnya berarti `DELETE`.

### 2. Idempotent — publish dua kali tidak error

Pemeriksaan di awal:

```rust
if product.published_at.is_some() {
    return Ok(Redirect::back().with_message("Produk sudah dipublikasikan."));
}
```

Kalau produk sudah published dan ada yang klik tombol Publish lagi (misalnya double-click), kita tidak melakukan apa-apa selain memberi pesan. Operasinya **idempotent** — hasil akhirnya sama.

Ini juga mencegah `updated_at` diubah percuma saat tidak ada perubahan sebenarnya.

### 3. `published_at: None` untuk unpublish

Kebalikan dari publish: field `published_at` dikosongkan. Setelah ini, produk tidak muncul di `/katalog` (karena query di Bab 3 memfilter `published_at is not null`, kalau memang sudah ditambahkan — kalau belum, ini menjadi momen untuk menambahkannya).

> **Catatan:** di Bab 3, `products::index` belum memfilter `published_at`. Sekarang setelah ada draft, filter itu perlu ditambahkan. Lihat bagian Update Handler Publik di bawah.

---

## 🧩 Daftarkan Handler

### `src/http/handlers/mod.rs`

```rust
pub mod admin;
pub mod admin_products;
pub mod auth;
pub mod dashboard;
pub mod etalase;
pub mod gudang;
pub mod kasir;
pub mod products;
pub mod published_products;
pub mod register;
pub mod stock_history;
```

---

## 🧩 Update Handler Publik — Filter Draft

Karena sekarang produk bisa berupa draft (`published_at: None`), katalog publik harus memfilternya. Buka `src/http/handlers/products.rs` dan ubah `products::index`:

```rust
pub async fn index(Query(filters): Query<ProductFilters>) -> laravel::Result<View> {
    let mut query = Product::query()
        .filter(Product::published_at.is_not_null())
        .order_by(Product::price.asc());

    if let Some(category) = filters.category.as_deref().filter(|c| !c.is_empty()) {
        query = query.filter(Product::category.eq(category));
    }

    if let Some(search) = filters.search.as_deref().filter(|s| !s.is_empty()) {
        query = query.filter(Product::name.contains(search));
    }

    let page = filters.page.unwrap_or(1).max(1);
    let per_page = 12u32;

    let products = query
        .limit(per_page)
        .offset((page - 1) * per_page)
        .get()
        .await?;

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
        filters,
        page,
    }))
}
```

Yang berubah hanya satu baris:

```rust
.filter(Product::published_at.is_not_null())
```

Ini yang menyembunyikan draft dari publik. Handler `products::show` sudah punya pemeriksaan sendiri (`if product.published_at.is_none() { abort!(404) }`) sejak Bab 7 — jadi akses langsung ke `/katalog/{id}` untuk draft tetap ditolak.

---

## 🎨 View — `resources/views/admin/products/index.html`

Buat file `resources/views/admin/products/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-6 flex items-center justify-between">
    <h1 class="text-2xl font-bold">{{ title }}</h1>
    <a href="{{ route('admin_products::create') }}"
       class="rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        + Tambah Produk
    </a>
</div>

{% if message %}
<div class="mb-4 rounded bg-green-50 p-3 text-sm text-green-700">{{ message }}</div>
{% endif %}

<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">SKU</th>
                <th class="px-4 py-3">Nama</th>
                <th class="px-4 py-3">Kategori</th>
                <th class="px-4 py-3">Harga</th>
                <th class="px-4 py-3">Stok</th>
                <th class="px-4 py-3">Status</th>
                <th class="px-4 py-3 text-right">Aksi</th>
            </tr>
        </thead>
        <tbody>
            {% for product in products %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 font-mono text-xs">{{ product.sku }}</td>
                <td class="px-4 py-3 font-medium">{{ product.name }}</td>
                <td class="px-4 py-3 text-slate-600">{{ product.category or "—" }}</td>
                <td class="px-4 py-3">Rp {{ product.price }}</td>
                <td class="px-4 py-3">{{ product.stock }}</td>
                <td class="px-4 py-3">
                    {% if product.is_published %}
                        <span class="rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">Published</span>
                    {% else %}
                        <span class="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">Draft</span>
                    {% endif %}
                </td>
                <td class="px-4 py-3 text-right">
                    <div class="flex justify-end gap-2">
                        {% if product.is_published %}
                        <form method="POST" action="/admin/products/{{ product.id }}/publish" class="inline">
                            <input type="hidden" name="_method" value="DELETE">
                            <button type="submit" class="text-xs text-slate-600 hover:text-slate-900">
                                Unpublish
                            </button>
                        </form>
                        {% else %}
                        <form method="POST" action="/admin/products/{{ product.id }}/publish" class="inline">
                            <button type="submit" class="text-xs text-green-700 hover:text-green-900">
                                Publish
                            </button>
                        </form>
                        {% endif %}

                        <a href="/admin/products/{{ product.id }}/edit" class="text-xs text-slate-600 hover:text-slate-900">
                            Edit
                        </a>

                        <form method="POST" action="/admin/products/{{ product.id }}" class="inline"
                              onsubmit="return confirm('Hapus produk ini?')">
                            <input type="hidden" name="_method" value="DELETE">
                            <button type="submit" class="text-xs text-red-600 hover:text-red-800">
                                Hapus
                            </button>
                        </form>
                    </div>
                </td>
            </tr>
            {% else %}
            <tr>
                <td colspan="7" class="px-4 py-8 text-center text-slate-500">
                    Belum ada produk.
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. `_method` — method spoofing

Ini penting. HTML form hanya mendukung `GET` dan `POST`. Tapi route untuk update adalah `PATCH` dan destroy adalah `DELETE`:

```rust
route.patch("/products/{product}", admin_products::update);
route.delete("/products/{product}", admin_products::destroy);
```

Untuk mengirim request dengan method `PATCH`/`DELETE` dari form HTML, framework menggunakan **method spoofing**: form dikirim sebagai `POST`, tapi ada field tersembunyi:

```html
<input type="hidden" name="_method" value="DELETE">
```

Framework membaca `_method` dan memperlakukannya sebagai method yang sebenarnya. Pola ini standar di Laravel.

Tanpa `_method`, form `POST` ke `/admin/products/{id}` tidak akan cocok dengan route mana pun — karena route-nya adalah `DELETE`, bukan `POST`. Hasilnya: 405 Method Not Allowed.

### 2. Publish dan Unpublish — dua form dengan aksi berbeda

Publish dan unpublish memakai **URL yang sama** (`/admin/products/{id}/publish`), tapi method berbeda:

- Publish = `POST /admin/products/{id}/publish` → `published_products::store`
- Unpublish = `DELETE /admin/products/{id}/publish` → `published_products::destroy`

Di view, keduanya memakai `<form method="POST" action=".../publish">` — bedanya, yang unpublish punya `<input name="_method" value="DELETE">`.

### 3. `onsubmit="return confirm(...)"` — konfirmasi hapus

Sebelum form dikirim, browser menampilkan dialog konfirmasi. Kalau pengguna klik Cancel, form tidak dikirim. Ini melindungi dari hapus tidak sengaja.

Untuk base, ini cukup. Kalau nanti ingin modal yang lebih rapi, gunakan JavaScript atau library seperti Alpine.js.

### 4. `product.is_published` — boolean dari `AdminProductRow`

Field `is_published: bool` di `AdminProductRow` dikonversi dari `published_at.is_some()`. Di template, `{% if product.is_published %}` bekerja langsung.

### 5. `colspan="7"` — kolom kosong

Kalau `products` kosong, satu baris dengan 7 kolom (sesuai jumlah kolom header) dan teks "Belum ada produk."

---

## 🎨 View — `resources/views/admin/products/create.html`

Buat file `resources/views/admin/products/create.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/admin/products" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke daftar produk
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if error %}
<div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
{% endif %}

<form method="POST" action="{{ route('admin_products::store') }}" class="space-y-4 max-w-lg">
    <div>
        <label class="block text-sm font-medium">SKU</label>
        <input type="text" name="sku" required value="{{ old.sku or '' }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <div>
        <label class="block text-sm font-medium">Nama Produk</label>
        <input type="text" name="name" required value="{{ old.name or '' }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <div>
        <label class="block text-sm font-medium">Kategori</label>
        <input type="text" name="category" value="{{ old.category or '' }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <div class="grid grid-cols-2 gap-4">
        <div>
            <label class="block text-sm font-medium">Harga Normal</label>
            <input type="number" name="price" required min="100" value="{{ old.price or '' }}"
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <div>
            <label class="block text-sm font-medium">Harga Member</label>
            <input type="number" name="member_price" min="0" value="{{ old.member_price or '' }}"
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
    </div>
    <div>
        <label class="block text-sm font-medium">Stok</label>
        <input type="number" name="stock" required min="0" value="{{ old.stock or 0 }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
        Simpan Produk
    </button>
</form>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. `value="{{ old.sku or '' }}"` — input lama

Ini adalah pola **form repopulation**: kalau validasi gagal dan pengguna dikembalikan ke form, input yang sudah diisi tidak hilang. Mereka bisa memperbaiki field yang salah tanpa mengetik ulang semuanya.

`old` adalah objek yang berisi data POST sebelumnya — disimpan di sesi oleh framework saat redirect back. Kalau `old` kosong (misalnya form baru dibuka), `old.sku or ''` menghasilkan string kosong.

> **Catatan:** nama helper `old` mungkin berbeda di `laravel-rust` v0.4. Kalau template error `undefined variable: old`, cek dokumentasi untuk nama helper yang benar. Alternatifnya, framework mungkin menamainya `input`, `form_data`, atau mekanisme lain.

### 2. `min="100"` dan `required` — validasi HTML5

Atribut HTML5 di `input` memberi validasi di **browser**:

- `required` — form tidak bisa disubmit kalau kosong.
- `min="100"` — angka minimal 100.

Ini **bukan pengganti** validasi server (`#[validate(...)]`), tapi melengkapinya:

- Validasi browser: cepat, feedback instan, tapi bisa dilewati (via dev tools atau `curl`).
- Validasi server: tidak bisa dilewati, tapi lebih lambat (perlu roundtrip).

Gunakan keduanya. Validasi browser untuk UX; validasi server untuk keamanan.

### 3. Form action ke `route('admin_products::store')`

`admin_products::store` = handler `store` di modul `admin_products`. Route-nya `POST /admin/products`.

Nama route sesuai dengan yang didaftarkan di `routes/web.rs` (lihat bagian Update Route di bawah).

---

## 🎨 View — `resources/views/admin/products/edit.html`

Buat file `resources/views/admin/products/edit.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/admin/products" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke daftar produk
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if error %}
<div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
{% endif %}

<form method="POST" action="/admin/products/{{ product.id }}" class="space-y-4 max-w-lg">
    <input type="hidden" name="_method" value="PATCH">

    <div>
        <label class="block text-sm font-medium">SKU</label>
        <input type="text" name="sku" required value="{{ old.sku or product.sku }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <div>
        <label class="block text-sm font-medium">Nama Produk</label>
        <input type="text" name="name" required value="{{ old.name or product.name }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <div>
        <label class="block text-sm font-medium">Kategori</label>
        <input type="text" name="category" value="{{ old.category or product.category or '' }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <div class="grid grid-cols-2 gap-4">
        <div>
            <label class="block text-sm font-medium">Harga Normal</label>
            <input type="number" name="price" required min="100" value="{{ old.price or product.price }}"
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <div>
            <label class="block text-sm font-medium">Harga Member</label>
            <input type="number" name="member_price" min="0"
                   value="{{ old.member_price or product.member_price or '' }}"
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
    </div>
    <div>
        <label class="block text-sm font-medium">Stok</label>
        <input type="number" name="stock" required min="0" value="{{ old.stock or product.stock }}"
               class="mt-1 w-full rounded border px-3 py-2">
    </div>
    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
        Simpan Perubahan
    </button>
</form>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. `<input type="hidden" name="_method" value="PATCH">`

Form dikirim sebagai `POST`, tapi framework membacanya sebagai `PATCH`. Route `admin_products::update` didaftarkan untuk method `PATCH` — jadi ini yang membuatnya cocok.

### 2. `{{ old.sku or product.sku }}` — urutan fallback

Kalau ada error validasi (`old` ada), pakai nilai terakhir yang di-submit. Kalau tidak ada (`old` kosong), pakai nilai dari database (`product.sku`).

Ini penting: kalau hanya `{{ product.sku }}`, form akan selalu menampilkan nilai database meskipun admin baru saja mengubahnya dan validasi gagal — admin harus mengubah lagi dari awal.

### 3. `{{ old.category or product.category or '' }}` — tiga lapis

`category` bisa `None` di database, jadi butuh fallback ketiga. `old.category` (jika ada) → `product.category` (jika ada di DB) → string kosong.

Pola ini akan sering muncul untuk field `Option<T>`.

---

## 🧩 Update Route — `src/routes/web.rs`

Ubah grup `/admin` di `src/routes/web.rs` untuk menambahkan route CRUD dan publish:

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{
    admin, admin_products, auth, dashboard, products, published_products, register,
};
use crate::http::middleware::{require_role, share_context};

pub fn routes(route: &mut Router) {
    route.middleware(share_context).group(|route| {
        // Halaman publik
        route.redirect("/", "/katalog");
        route.get("/katalog", products::index);
        route.get("/katalog/{product}", products::show);

        // Halaman khusus guest
        route.middleware(RedirectIfAuthenticated).group(|route| {
            route.get("/login", auth::show_login);
            route.post("/login", auth::login);
            route.get("/register", register::create);
            route.post("/register", register::store);
        });

        // Halaman wajib login
        route.middleware(Authenticate).group(|route| {
            route.post("/logout", auth::logout);
            route.get("/dashboard", dashboard::show);
        });

        // Halaman khusus admin/editor
        route
            .prefix("/admin")
            .middleware(require_role(&["admin", "editor"]))
            .group(|route| {
                route.get("/", admin::index);

                // CRUD produk
                route.get("/products", admin_products::index);
                route.get("/products/create", admin_products::create);
                route.post("/products", admin_products::store);
                route.get("/products/{product}/edit", admin_products::edit);
                route.patch("/products/{product}", admin_products::update);
                route.delete("/products/{product}", admin_products::destroy);

                // Sub-resource: publish & unpublish
                route.post("/products/{product}/publish", published_products::store);
                route.delete("/products/{product}/publish", published_products::destroy);
            });
    });
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Urutan route — `/products/create` sebelum `/products/{product}`

Route statis `/products/create` **harus** didaftarkan sebelum `/products/{product}/edit` atau `/products/{product}`. Kalau tidak, request ke `/admin/products/create` akan dianggap sebagai `/admin/products/{product}` dengan `product = "create"` — dan framework akan gagal mencari produk dengan id "create".

Aturan praktis: **semua route statis di dalam grup harus di atas route dinamis**. Perhatikan urutannya:

```
/admin/products            (index)
/admin/products/create     (create) — statis
/admin/products/{id}/edit  (edit) — dinamis
/admin/products/{id}       (update/destroy) — dinamis
/admin/products/{id}/publish — dinamis
```

Karena `create` muncul sebelum `{product}/edit`, `create` akan di-match lebih dulu.

### 2. `/products/{product}` untuk update dan destroy

Perhatikan bahwa `PATCH /products/{product}` dan `DELETE /products/{product}` memakai URI yang sama — hanya method HTTP yang berbeda. Framework membedakan berdasarkan method, jadi keduanya tidak bentrok.

Route parameter `{product}` di path akan di-bind otomatis ke parameter `product: Product` di handler. Ini berlaku untuk `edit`, `update`, dan `destroy`.

### 3. `/products/{product}/publish` — sub-resource

Ini pola **sub-resource**: publish/unpublish adalah operasi pada resource yang sudah ada. Dua route untuk sub-resource ini:

- `POST /products/{id}/publish` → publish (membuat "published" state)
- `DELETE /products/{id}/publish` → unpublish (menghapus "published" state)

URL yang sama, method berbeda — sesuai konvensi REST.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

Coba skenario berikut sebagai **admin** atau **editor** (login dengan akun dari `UserSeeder` di Bab 6):

| Skenario | Yang seharusnya terjadi |
|---|---|
| Buka `/admin/products` | Tabel daftar produk muncul |
| Klik "+ Tambah Produk" | Form create muncul |
| Submit form kosong | Validasi gagal — redirect back dengan error |
| Submit form dengan SKU yang sudah ada | Error "SKU sudah dipakai produk lain" |
| Submit form dengan harga < 100 | Validasi gagal — redirect back dengan error |
| Submit form valid | Redirect ke `/admin/products` dengan pesan sukses |
| Produk baru muncul di tabel | Status: "Draft" (karena `published_at: None`) |
| Buka `/katalog` (publik) | Produk baru **tidak muncul** (karena draft) |
| Klik "Publish" di tabel | Redirect back, status berubah jadi "Published" |
| Buka `/katalog` | Produk baru **muncul** di katalog publik |
| Klik "Unpublish" | Status kembali "Draft", hilang dari katalog |
| Klik "Edit" | Form edit muncul dengan data terisi |
| Ubah nama, submit | Redirect ke daftar, nama berubah |
| Submit edit dengan SKU milik sendiri | Berhasil (tidak dianggap duplikat) |
| Submit edit dengan SKU milik produk lain | Error "SKU sudah dipakai produk lain" |
| Klik "Hapus" + konfirmasi | Produk terhapus, redirect ke daftar |
| Login sebagai basic, akses `/admin/products` | **403 Forbidden** (dari `require_role`) |

### Kalau ada error

- **`no admin_products in handlers`** → belum dideklarasikan di `src/http/handlers/mod.rs`. Cek apakah `pub mod admin_products;` ada.
- **`no published_products in handlers`** → sama, tambahkan `pub mod published_products;`.
- **`no product in requests`** → `src/http/requests/mod.rs` belum dideklarasikan di `src/lib.rs`. Tambahkan `pub mod requests;` di `src/lib.rs`, dan pastikan `src/http/mod.rs` punya `pub mod requests;`.
- **`the trait bound StoreProduct: Serialize is not satisfied`** → lupa `#[derive(Serialize)]`. Kalau kamu tidak menggunakan form repopulation, bisa dilewati. Tapi untuk UX yang baik, sertakan.
- **`validasi gagal tapi form kosong`** → helper `old` tidak bekerja. Cek nama helper di dokumentasi `laravel-rust`. Alternatif sementara: hapus `{{ old.x or '' }}` dan pakai nilai default.
- **`405 Method Not Allowed` saat submit edit** → lupa `<input type="hidden" name="_method" value="PATCH">`. Form dikirim sebagai POST, tapi route-nya PATCH.
- **`404` saat akses `/admin/products/create`** → route `/products/{product}/edit` didaftarkan sebelum `/products/create`. Pindahkan `create` ke atas.
- **`product.delete` tidak ada** → nama method mungkin berbeda. Cek dokumentasi. Alternatifnya `Product::destroy(product.id).await?` atau sejenis.

---

## 🗓️ Perintah Harian (Bab 8)

```bash
cargo check
cargo run
laravel route:list
```

`laravel route:list` sekarang harusnya menunjukkan semua route admin. Pastikan urutannya benar — route statis sebelum dinamis:

```
GET     /admin/products             admin_products::index
GET     /admin/products/create      admin_products::create
POST    /admin/products             admin_products::store
GET     /admin/products/{product}/edit  admin_products::edit
PATCH   /admin/products/{product}   admin_products::update
DELETE  /admin/products/{product}   admin_products::destroy
POST    /admin/products/{product}/publish  published_products::store
DELETE  /admin/products/{product}/publish  published_products::destroy
```

Untuk uji cepat via database (misalnya mem-publish produk):

```bash
sqlite3 storage/app/database.sqlite "UPDATE products SET published_at = datetime('now') WHERE id = 1;"
```

---

## ✅ Ringkasan Bab 8

Di akhir bab ini:

- Struct `StoreProduct` dan `UpdateProduct` di `src/http/requests/product.rs` dengan aturan `#[validate(...)]`.
- Handler CRUD di `src/http/handlers/admin_products.rs`: `index`, `create`, `store`, `edit`, `update`, `destroy`.
- Handler publish/unpublish di `src/http/handlers/published_products.rs`: `store` (publish), `destroy` (unpublish).
- View `admin/products/index.html` — tabel dengan tombol aksi (publish, edit, hapus).
- View `admin/products/create.html` dan `edit.html` — form dengan validasi HTML5 + repopulation.
- `products::index` (katalog publik) sekarang memfilter `published_at is not null` — draft tidak muncul.
- Semua route `/admin/products/*` dilindungi `require_role(&["admin", "editor"])`.

Aturan yang sudah berlaku dan akan terus dipakai:

- **`Valid<T>` untuk POST, `Query<T>` untuk GET.** Keduanya parameter yang disuntikkan framework ke handler.
- **Struct `StoreX` dan `UpdateX` dipisah**, meskipun saat ini identik.
- **Route statis sebelum route dinamis.** `/products/create` sebelum `/products/{id}/edit`.
- **Method spoofing untuk PATCH/DELETE dari form HTML**: `<input type="hidden" name="_method" value="PATCH">`.
- **Cek duplikat di kode + constraint unique di database.** Dua lapis — database untuk keamanan, kode untuk pesan yang ramah.
- **Saat update, cek duplikat dengan mengecualikan diri sendiri**: `.filter(Product::id.ne(product.id))`.
- **Idempotent operation**: publish dua kali tidak error, unpublish dua kali tidak error.
- **Produk baru = draft.** Publish lewat aksi terpisah, bukan default.
- **`old.x or product.x`** untuk form repopulation di halaman edit.

Yang **belum** ada dan akan muncul di bab berikutnya:

- Kasir POS — transaksi penjualan langsung, pengurangan stok (Bab 9).
- Stok gudang-etalase — pemindahan stok antar lokasi (Bab 10).
- Pesanan online + kurir — member bisa memesan dan kurir mengantar (bab terpisah setelah Bab 10).
- Laporan penjualan dan dashboard manajer.
- Upload gambar produk — opsional, bisa jadi bab atau lampiran tersendiri.

Bab berikutnya, [`09-kasir-pos.md`](./09-kasir-pos.md), masuk ke area **transaksi**. Kasir bisa memilih produk, memasukkan jumlah, menghitung total, dan menyimpan penjualan — yang sekaligus mengurangi stok dan menciptakan riwayat penjualan. Ini bab pertama yang melibatkan lebih dari satu model (Order + OrderItem) dan transaksi database.

---
###### [← Sebelumnya: 07 — Katalog Harga Member](./07-katalog-harga-member.md) | [Daftar Isi](./README.md) | [Lanjut ke 09: Kasir POS →](./09-kasir-pos.md)