# Bab 04 — Query, Filter, & Validasi
###### [← Sebelumnya: 03 — Model, Database, & Seeder](./03-model-database-seeder.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Autentikasi →](./05-autentikasi.md)

---

## 🎯 Konteks

Di Bab 3, katalog menampilkan semua produk tanpa penyaring. Untuk toko grosir dengan puluhan barang, itu tidak praktis — pelanggan harus menggulir panjang untuk menemukan satu barang. Bab ini menambahkan tiga hal di atas katalog:

- **Pencarian nama produk** — satu kotak input di atas katalog.
- **Filter kategori** — dropdown "Sembako", "Minuman", "Makanan Ringan".
- **Pagination** — 12 produk per halaman, dengan navigasi halaman.

Semua filter datang dari **query string** — `/katalog?search=beras&category=Sembako&page=2`. Framework menyediakan `#[laravel::query]` untuk memetakan query string ke struct Rust, dan `Query<T>` sebagai parameter handler untuk membacanya.

Dua kunci bab ini: struct filter **harus `Serialize`** kalau ingin dikirim balik ke view (supaya form bisa diisi ulang dengan nilai yang aktif), dan **validasi** memastikan input dari URL tidak merusak query atau membebani database.

---

## 🧩 Struct `ProductFilters`

Tambahkan di bagian atas `src/http/handlers/products.rs`:

```rust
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

    pub page: Option<u32>,
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `#[laravel::query]` memberi kemampuan *deserialize*

Atribut ini menghasilkan implementasi `Deserialize` untuk `ProductFilters` — inilah yang membuat framework bisa mengubah query string `?search=beras&category=Sembako&page=2` menjadi struct. Tanpa atribut ini, parameter `Query<ProductFilters>` di handler akan gagal kompilasi.

### 2. `#[derive(Serialize)]` untuk mengirim balik ke view

`#[laravel::query]` **hanya** memberi `Deserialize`. Ia tidak memberi `Serialize`. Kalau struct ini dikirim ke `data!` — supaya view bisa mengisi kembali input form — kamu perlu `#[derive(Serialize)]` **secara eksplisit**.

Ini sumber error yang sering muncul:

> `the trait bound ProductFilters: Serialize is not satisfied`

**Solusinya:** tambahkan `#[derive(Serialize)]` di samping `#[laravel::query]`. Keduanya bekerja sama, bukan menggantikan. Atribut `#[laravel::query]` mengurus input (dari URL ke struct), `#[derive(Serialize)]` mengurus output (dari struct ke template).

### 3. Semua field bertipe `Option<T>`

Query string bisa datang tanpa parameter sama sekali — `/katalog` tanpa `?search=...`. Dalam situasi itu, `search` adalah `None`. `Option<T>` adalah tipe yang tepat untuk itu. Framework secara otomatis membiarkan field `None` kalau parameternya tidak dikirim.

### 4. `page: Option<u32>`

Nomor halaman. Kalau tidak ada di URL, dianggap 1 (ditangani nanti di handler). Memakai `u32` karena nomor halaman tidak mungkin negatif.

### 5. `#[validate(max_length(...))]`

Validasi pada query string — `search` dibatasi 100 karakter, `category` 50 karakter. Ini mencegah `?search=` dengan 10.000 karakter membanjiri database. Framework akan menolak query yang terlalu panjang sebelum sampai ke query builder.

Validasi ini **tidak** menampilkan pesan error ke pengguna di bab ini. Fokusnya adalah melindungi backend. Validasi form (dari POST) dengan pesan error akan dibahas di Bab 8 saat CRUD produk dibangun.

---

## 🧩 Handler dengan `Query<ProductFilters>`

Ubah handler `products::index` menjadi:

```rust
pub async fn index(Query(filters): Query<ProductFilters>) -> laravel::Result<View> {
    let mut query = Product::query()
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
        app_name => "Toko Grosir",
        products,
        filters,
        page,
    }))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `Query(filters): Query<ProductFilters>`

Parameter handler dalam bentuk tuple struct. Ini cara framework menyuntikkan hasil ekstraksi query string. Nama variabel `filters` bebas — yang penting tipe di dalam `Query<...>`.

### 2. `.as_deref().filter(|x| !x.is_empty())`

Pola umum untuk menangani `Option<String>` dari query:

- `.as_deref()` mengubah `Option<String>` menjadi `Option<&str>` agar tidak perlu clone.
- `.filter(...)` hanya meloloskan nilai yang tidak kosong. `?search=` (kosong) diperlakukan sama dengan tidak ada `search` — keduanya tidak menambahkan filter.

Tanpa `.filter(|c| !c.is_empty())`, `?search=` akan menambahkan filter `.contains("")` yang cocok dengan semua nama produk — secara teknis tidak salah, tapi boros dan membingungkan saat dibaca.

### 3. `.filter(Product::name.contains(search))`

Ini menghasilkan `WHERE name LIKE '%search%'`. Operator `.contains()` yang disediakan framework membungkus `LIKE` dengan wildcard di kedua sisi. Untuk `category`, `.eq(category)` menghasilkan `WHERE category = 'Sembako'` — pencocokan persis.

### 4. `.unwrap_or(1).max(1)` untuk `page`

Dua lapis pertahanan:

- `.unwrap_or(1)` — kalau `page` tidak ada di URL, anggap halaman 1.
- `.max(1)` — kalau ada yang mengirim `?page=0`, tetap diperlakukan sebagai 1.

Tanpa `.max(1)`, `(page - 1)` akan **underflow** pada `u32` ketika `page` adalah 0 — panic di runtime. Ini penting untuk diingat: query string adalah input pengguna, jangan pernah percaya begitu saja.

### 5. Pagination dengan `limit` + `offset`

- `limit(per_page)` membatasi jumlah baris.
- `offset((page - 1) * per_page)` melewati baris dari halaman sebelumnya.

Perhitungan:

| Halaman | Offset | Baris yang diambil |
|---|---|---|
| 1 | 0 | 1–12 |
| 2 | 12 | 13–24 |
| 3 | 24 | 25–36 |

### 6. `filters` dikirim balik ke view

Ini memungkinkan form pencarian menampilkan kembali nilai yang sedang dipakai:

```html
<input value="{{ filters.search or '' }}">
```

Tanpa mengirim `filters`, form akan kosong setiap kali halaman dimuat ulang — pengguna tidak tahu filter apa yang sedang aktif.

### 7. `page` juga dikirim ke view

Untuk menampilkan "Halaman 2" atau membuat tautan "Halaman berikutnya".

---

## 🖼️ Update View — Form Pencarian & Pagination

Ubah `resources/views/products/index.html` menjadi:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<form method="GET" action="{{ route('products::index') }}" class="mb-6 flex flex-wrap gap-3">
    <input
        type="text"
        name="search"
        value="{{ filters.search or '' }}"
        placeholder="Cari produk..."
        class="rounded border px-3 py-2 text-sm"
    >
    <select name="category" class="rounded border px-3 py-2 text-sm">
        <option value="">Semua Kategori</option>
        <option value="Sembako" {% if filters.category == "Sembako" %}selected{% endif %}>Sembako</option>
        <option value="Minuman" {% if filters.category == "Minuman" %}selected{% endif %}>Minuman</option>
        <option value="Makanan Ringan" {% if filters.category == "Makanan Ringan" %}selected{% endif %}>Makanan Ringan</option>
    </select>
    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Cari
    </button>
    {% if filters.search or filters.category %}
    <a href="{{ route('products::index') }}" class="rounded border px-4 py-2 text-sm text-slate-600 hover:bg-slate-100">
        Reset
    </a>
    {% endif %}
</form>

<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3">
    {% for product in products %}
    <div class="rounded-lg border bg-white p-4">
        <h2 class="font-semibold">{{ product.name }}</h2>
        <p class="mt-1 text-sm text-slate-500">{{ product.category or "Tanpa Kategori" }}</p>
        <p class="mt-1 text-slate-600">Rp {{ product.price }}</p>
    </div>
    {% else %}
    <p class="col-span-3 text-center text-slate-500">Tidak ada produk yang cocok.</p>
    {% endfor %}
</div>

{% if page > 1 or products | length == 12 %}
<div class="mt-6 flex justify-center items-center gap-2">
    {% if page > 1 %}
    <a href="{{ route('products::index') }}?page={{ page - 1 }}&search={{ filters.search or '' }}&category={{ filters.category or '' }}"
       class="rounded border px-3 py-1 text-sm hover:bg-slate-100">
        ← Sebelumnya
    </a>
    {% endif %}
    <span class="rounded bg-slate-900 px-3 py-1 text-sm text-white">Halaman {{ page }}</span>
    {% if products | length == 12 %}
    <a href="{{ route('products::index') }}?page={{ page + 1 }}&search={{ filters.search or '' }}&category={{ filters.category or '' }}"
       class="rounded border px-3 py-1 text-sm hover:bg-slate-100">
        Berikutnya →
    </a>
    {% endif %}
</div>
{% endif %}
{% endblock %}
```

Beberapa hal yang perlu dijelaskan:

### 1. `value="{{ filters.search or '' }}"`

Mengisi kembali input pencarian dengan nilai yang sedang aktif. `filters.search` bertipe `Option<String>`, yang di JSON menjadi string atau `null`. Operator `or` di MiniJinja mengembalikan sisi kiri jika *truthy*, sisi kanan jika tidak. Jadi `null or ''` menghasilkan `''`, dan `"beras" or ''` menghasilkan `"beras"`.

> **Catatan sintaks:** MiniJinja **tidak** mengenal operator `??` seperti PHP atau JavaScript. Gunakan `or` atau filter `default`, misalnya `{{ filters.search | default(value='') }}`. Menulis `{{ filters.search ?? '' }}` akan gagal saat template dirender.

### 2. `{{ product.category or "Tanpa Kategori" }}`

Produk tanpa kategori akan menampilkan teks fallback, bukan string kosong. Berguna untuk data yang belum lengkap.

### 3. `{% else %}` di dalam `{% for %}`

MiniJinja mendukung `{% for ... %}...{% else %}...{% endfor %}` — bagian `else` dijalankan kalau koleksinya kosong. Ini menggantikan kebutuhan pengecekan terpisah `{% if products | length == 0 %}`.

### 4. `products | length == 12`

Filter `| length` mengembalikan jumlah item dalam array. Dipakai untuk menebak apakah masih ada halaman berikutnya: kalau halaman ini berisi tepat 12 produk (sama dengan `per_page`), kemungkinan besar ada lebih banyak data.

Ini heuristik, bukan kepastian — kalau total produk tepat 12, tombol "Berikutnya" akan muncul meskipun halaman berikutnya kosong. Untuk hitungan yang akurat, framework biasanya punya method `.paginate()` yang mengembalikan objek paginator lengkap dengan `total`. Di base, heuristik ini cukup.

### 5. `page` di URL pagination

Tautan "Berikutnya" dan "Sebelumnya" **mempertahankan filter aktif** dengan menyertakan `search` dan `category` di URL. Tanpa itu, mengklik "Berikutnya" akan menghilangkan filter — pengguna harus mencari ulang di halaman 2. Ini detail kecil yang penting untuk pengalaman pengguna.

> **Catatan URL encoding:** Nilai filter dimasukkan langsung ke URL tanpa encoding. Untuk pencarian yang mengandung karakter khusus seperti `&` atau `?`, tambahkan `| urlencode` setelah nilai, misalnya `{{ filters.search or '' | urlencode }}`. Di base, pencarian diasumsikan alfanumerik, jadi encoding dilewati untuk kesederhanaan.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

Coba skenario berikut di browser:

| URL | Yang seharusnya terjadi |
|---|---|
| `/katalog` | Semua produk, halaman 1, input kosong |
| `/katalog?search=beras` | Hanya "Beras 5kg" |
| `/katalog?category=Sembako` | Semua produk kategori Sembako |
| `/katalog?search=minyak&category=Sembako` | Hanya "Minyak Goreng 2L" |
| `/katalog?page=2` | Halaman 2 — kosong kalau hanya ada 4 produk |
| `/katalog?page=0` | Tetap halaman 1 (karena `.max(1)`) |
| `/katalog?search=` | Tidak ada filter — sama dengan `/katalog` |

### Kalau halaman tidak tampil seperti yang diharapkan

- **`ProductFilters: Serialize is not satisfied`** → lupa `#[derive(Serialize)]` di samping `#[laravel::query]`.
- **`unknown filter '??'` atau error parse template** → ada `??` di template. Ganti dengan `or`.
- **`undefined variable: filters`** → lupa mengirim `filters` di `data!`.
- **Filter tidak bekerja** → cek `.filter(|s| !s.is_empty())`. Kalau lupa, `?search=` akan menambahkan filter kosong.
- **Underflow panic di `page`** → lupa `.max(1)`. Ini hanya terjadi kalau ada yang mengirim `?page=0`.

### Tentang pagination dengan data contoh

Dengan hanya 4 produk hasil seeder dan `per_page = 12`, tombol "Berikutnya" tidak akan muncul — sesuai harapan. Untuk menguji pagination, ada dua pilihan:

- **Tambah data**: tambah 20+ produk di `ProductSeeder`, lalu jalankan ulang `laravel db:seed`.
- **Perkecil `per_page` sementara**: ubah `let per_page = 12u32;` menjadi `let per_page = 2u32;` untuk melihat tombol muncul.

Jangan lupa mengembalikan `per_page` ke 12 setelah selesai menguji.

---

## 🗓️ Perintah Harian (Bab 4)

Tidak ada perintah baru. Yang sudah ada dari Bab 1–3 masih berlaku:

```bash
cargo run
cargo check
laravel route:list
laravel db:seed
```

---

## ✅ Ringkasan Bab 4

Di akhir bab ini:

- Struct `ProductFilters` ada di `products.rs` dengan `#[laravel::query]` **dan** `#[derive(Serialize)]`.
- Validasi `#[validate(max_length(...))]` pada `search` dan `category`.
- Handler `products::index` menerima `Query<ProductFilters>`, membangun query dinamis, dan mempaginasi hasil.
- View `products/index.html` punya form pencarian, dropdown kategori, tombol Reset, dan navigasi halaman.
- Filter bisa dikombinasi: `?search=beras&category=Sembako&page=2`.
- `filters` dikirim balik ke view supaya form menampilkan nilai yang aktif.

Aturan yang sudah berlaku dan akan terus dipakai:

- **Struct `#[laravel::query]` yang dikirim ke `data!` wajib `#[derive(Serialize)]`.**
- **Query string adalah input pengguna.** Jangan percaya begitu saja: `.filter(|s| !s.is_empty())` untuk string, `.unwrap_or(1).max(1)` untuk angka.
- **MiniJinja tidak mengenal `??`.** Gunakan `or` atau filter `default`.
- **Tautan pagination harus mempertahankan filter aktif** dengan menyertakan `search` dan `category` di URL.

Yang **belum** ada dan akan muncul di bab berikutnya:

- Model `User`, register, login, logout, session (Bab 5).
- Middleware `require_role`, dashboard per role (Bab 6).
- Harga member (Bab 7) — untuk saat ini semua pengunjung melihat harga yang sama.
- CRUD produk oleh admin (Bab 8) — dengan validasi form lengkap dari POST.
- Kasir POS dan pergerakan stok (Bab 9–10).

Bab berikutnya, [`05-autentikasi.md`](./05-autentikasi.md), mulai membahas `User`: register, login, logout, dan session. Ini fondasi untuk pembedaan member vs guest — yang baru akan terasa di Bab 7 saat harga member diperkenalkan.

---
###### [← Sebelumnya: 03 — Model, Database, & Seeder](./03-model-database-seeder.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Autentikasi →](./05-autentikasi.md)