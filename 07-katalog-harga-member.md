# Bab 07 — Katalog Harga Member

###### [← Sebelumnya: 06 — Role, Middleware, & Dashboard](./06-role-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 08: Kelola Produk →](./08-kelola-produk.md)

---

## 🎯 Konteks

Semua pengunjung saat ini melihat harga normal. Toko grosir ingin memberi potongan nominal khusus kepada pelanggan yang sudah memiliki akun. Bab ini menambahkan `member_discount` dan halaman detail produk. Harga member selalu dihitung otomatis dari `price - member_discount`; tidak ada kolom harga member terpisah.

## 🗄️ Migration — Tambah Aturan Harga Member

Pada tutorial ini, jangan membuat migration baru untuk mengubah tabel `products`. Buka file migration `create_products_table` yang dibuat pada Bab 3, lalu tambahkan kolom `member_discount` di dalam closure `create("products", ...)`, tepat setelah kolom `price`:

~~~rust
table.integer("price");
table.integer("member_discount").default(0);
table.integer("stock").default(0);
~~~

Tidak perlu membuat migration alter baru. Karena database tutorial selalu dibangun ulang, file migration awal menjadi definisi lengkap tabel `products` pada tahap Bab 7.

Setelah migration dan model diperbarui, jalankan `cargo check`, lalu `laravel migrate:fresh --seed` dari root project. Perintah tersebut menghapus dan membangun ulang database development, kemudian mengisi kembali 25 produk melalui seeder default. Jangan gunakan pada database produksi atau database yang datanya ingin dipertahankan.

## 🧱 Update Model Product

Tambahkan field berikut ke `src/models/product.rs`, tepat setelah `price`:

~~~rust
#[model]
pub struct Product {
    pub id: i64,
    pub sku: String,
    pub name: String,
    pub category: Option<String>,
    pub price: i64,
    #[default]
    pub member_discount: i64,
    pub stock: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Pertahankan field yang sudah ada. Kolom nullable dipetakan menjadi `Option<i64>`. Atribut `#[model]` tetap menjadi satu-satunya macro model; ia otomatis menyediakan derive umum model.

## 🌱 Data Seeder Tetap Satu Sumber

Seeder 25 produk tetap berada di `database/seeders/product_seeder.rs` dari Bab 3. **Jangan menambahkan `member_discount: 0` ke setiap initializer produk.** Field `member_discount` sudah diberi atribut `#[default]` pada model dan default `0` pada migration `create_products_table`, sehingga macro `create!` dapat menghilangkan field tersebut dari initializer.

Tidak perlu membuat seeder baru atau menggandakan data produk. Setelah perubahan migration dan model, jalankan `laravel migrate:fresh --seed` untuk membangun ulang database development dan mengisi kembali data contoh.

Contoh konfigurasi satu produk setelah database di-seed (ini contoh nilai record setelah admin mengatur diskon, bukan perubahan pada initializer seeder):

~~~text
SKU: BRS-5KG
Harga normal: Rp68.000
Potongan member: Rp8.000
Harga member efektif: Rp60.000
~~~

Admin hanya perlu mengisi nominal potongan. Tidak ada input harga member final; aplikasi menghitungnya dari harga normal dikurangi potongan.

## 🔎 Sembunyikan Produk Draft dari Katalog Publik

Handler katalog dari Bab 4 harus menampilkan produk yang sudah dipublikasikan saja. Tambahkan kondisi ini pada query di `products::index` sebelum filter pencarian dan kategori:

~~~rust
let mut query = Product::query()
    .filter(Product::published_at.is_not_null())
    .order_by(Product::name.asc())
    .order_by(Product::id.asc());
~~~

Dengan kondisi ini, produk baru yang dibuat oleh admin dengan `published_at: None` tidak muncul pada katalog publik sampai dipublikasikan. Halaman admin tetap dapat mengambil seluruh produk melalui query terpisah.

## 🛍️ Harga di Katalog

Gunakan custom filter `idr` dari Bab 2 untuk seluruh nilai harga. Filter ini menambahkan awalan `Rp` sekaligus pemisah ribuan titik; jangan menambahkan `Rp` secara manual di template.

Middleware `share_context` dari Bab 6 sudah membagikan `user` ke view. Pada kartu produk, gunakan kondisi berikut:

~~~html
<div flex flex-col gap-1>
    {% if user and user.role == "member" %}
        {% set effective_member_price = product.price - product.member_discount %}
        <span badge badge-neutral w-fit>Harga Member</span>
        <p text-xl font-bold text-zinc-900>{{ effective_member_price|idr }}</p>
        {% if effective_member_price < product.price %}
            <p text-sm text-zinc-500 line-through>{{ product.price|idr }}</p>
        {% endif %}
    {% else %}
        <p text-xl font-bold text-zinc-900>{{ product.price|idr }}</p>
    {% endif %}
</div>

~~~
Aturan bisnisnya: guest dan role selain `member` melihat `price`. Member melihat hasil `price - member_discount`. Migration memberi `member_discount` nilai default nol, sehingga produk tanpa konfigurasi diskon tetap memakai harga normal.

Untuk harga yang digunakan pada perhitungan transaksi, jangan hanya mengandalkan kondisi template. Handler yang menghitung transaksi harus menentukan harga berdasarkan pengguna dan mengambil nilai harga dari database.

Pada card katalog yang dibuat di Bab 2, ganti placeholder label produk dengan tautan detail setelah route `products::show` didaftarkan:

~~~html
<a href="{{ route("products::show", product) }}" btn btn-primary btn-sm>Lihat detail</a>

~~~
Dengan begitu setiap kartu mengarah ke detail produk yang benar, bukan kembali ke halaman katalog.

## 🔎 Detail Produk

Tambahkan handler `show` pada `src/http/handlers/products.rs`:

~~~rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Product;

pub async fn show(product: Product) -> laravel::Result<View> {
    if product.published_at.is_none() {
        laravel::abort!(404, "Produk tidak ditemukan.");
    }

    let title = product.name.clone();

    Ok(view("products.show", data! {
        title,
        product,
    }))
}
~~~

Parameter `product: Product` menggunakan route model binding. Untuk URI `/katalog/{product}`, Laravel mengambil model berdasarkan key route. Model yang tidak ditemukan menghasilkan 404.

Daftarkan route:

~~~rust
route.get("/katalog/{product}", products::show);
~~~

Buat `resources/views/products/show.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<nav class="mb-6 text-sm text-zinc-500" aria-label="Breadcrumb">
    <ol class="flex items-center gap-2">
        <li><a class="hover:text-zinc-900 hover:underline" href="{{ route("products::index") }}">Katalog</a></li>
        <li aria-hidden="true">/</li>
        <li class="text-zinc-900" aria-current="page">{{ product.name }}</li>
    </ol>
</nav>

<div class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
    <section class="panel space-y-4 p-6">
        <div class="flex flex-wrap gap-2">
            <span class="badge badge-neutral">{{ product.category or "Tanpa Kategori" }}</span>
            <span class="badge badge-success">Stok {{ product.stock }}</span>
        </div>
        <div>
            <h1 class="text-2xl font-semibold tracking-tight text-zinc-900">{{ product.name }}</h1>
            <p class="mt-1 text-sm text-zinc-500">SKU: {{ product.sku }}</p>
        </div>
        <div class="border-t border-zinc-100 pt-4">
            {% if user and user.role == "member" %}
                {% set effective_member_price = product.price - product.member_discount %}
                <p class="text-sm text-zinc-500">Harga khusus member</p>
                <p class="mt-1 text-3xl font-semibold tabular-nums text-zinc-900">{{ effective_member_price|idr }}</p>
                {% if effective_member_price < product.price %}
                    <p class="mt-1 text-sm text-zinc-400 line-through">{{ product.price|idr }}</p>
                {% endif %}
                <span class="badge badge-neutral mt-3">Harga Member</span>
            {% else %}
                <p class="text-sm text-zinc-500">Harga satuan</p>
                <p class="mt-1 text-3xl font-semibold tabular-nums text-zinc-900">{{ product.price|idr }}</p>
                {% if not user %}
                    <div role="alert" class="mt-4 rounded-md border border-zinc-200 bg-zinc-50 px-4 py-3 text-sm text-zinc-700">
                        <a class="font-medium text-zinc-900 underline hover:no-underline" href="{{ route("auth::show_login") }}">Masuk</a> untuk melihat harga member.
                    </div>
                {% endif %}
            {% endif %}
        </div>
    </section>
    <aside class="panel h-fit space-y-4 p-5">
        <h2 class="text-base font-semibold tracking-tight">Informasi ketersediaan</h2>
        <div>
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Stok tersedia</p>
            <p class="mt-1 text-3xl font-semibold tabular-nums text-zinc-900">{{ product.stock }}</p>
            <p class="mt-1 text-xs text-zinc-500">Unit tersedia untuk penjualan</p>
        </div>
        <a href="{{ route("products::index") }}" class="btn btn-secondary w-full">Kembali ke katalog</a>
    </aside>
</div>
{% endblock %}
~~~
## 🧩 Modul dan Verifikasi

Pastikan handler products tetap terdaftar pada `src/http/handlers/mod.rs`. Jalankan:

~~~bash
cargo check
laravel migrate:fresh --seed
laravel route:list
npm run dev
~~~

Periksa `GET /katalog/{product}` dan uji katalog sebagai guest serta sebagai user yang sudah login.

## 🧯 Catatan Jebakan

- **Harga member salah** — pastikan aplikasi menghitung `price - member_discount` dan memvalidasi agar potongan tidak melebihi harga normal.
- **Produk draft terlihat publik** — detail handler dan query katalog harus memeriksa `published_at`.
- **Harga member tidak muncul** — pastikan `share_context` berjalan pada route katalog dan `member_discount` tersedia pada model serta hasil query.
- **Seeder gagal karena SKU duplikat** — seeder contoh bukan operasi upsert.

## ✅ Ringkasan Bab 7

Katalog kini memiliki harga normal, potongan nominal member yang dihitung otomatis, halaman detail produk, serta route model binding. Bab berikutnya membangun CRUD produk dengan validasi input yang aman.
