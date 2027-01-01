# Bab 07 — Katalog Harga Member

###### [← Sebelumnya: 06 — Role, Middleware, & Dashboard](./06-role-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 08: Kelola Produk →](./08-kelola-produk.md)

---

## 🎯 Konteks

Semua pengunjung saat ini melihat harga normal. Toko grosir ingin memberi potongan nominal khusus kepada pelanggan yang sudah memiliki akun. Bab ini menambahkan `member_discount` dan halaman detail produk. Harga member selalu dihitung otomatis dari `price - member_discount`; tidak ada kolom harga member terpisah.

## 🗄️ Migration — Tambah Aturan Harga Member

Buat migration:

~~~bash
laravel make:migration add_member_pricing_to_products_table
~~~

Gunakan fungsi `migrate`:

~~~rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .alter("products", |table| {
            table.integer("member_discount").default(0);
        })
        .await
}
~~~

`alter` digunakan untuk mengubah tabel yang sudah ada. Migration v0.7.0 tidak memakai trait `Migration`, `up()`, atau `down()`.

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

**Jangan mengubah isi data contoh atau menjalankan ulang seeder 25 produk dari Bab 3 hanya untuk menambahkan aturan harga member.** Migration di atas menambahkan `member_discount` dengan default `0`. Record yang sudah ada otomatis memakai harga normal sampai admin mengatur nominal potongan melalui halaman kelola produk. Source seeder tetap harus disinkronkan dengan field model baru seperti instruksi di bawah; menambahkan nilai default ke initializer bukan berarti membuat atau mengubah record pada database yang sudah ada.

Artinya:
- Bab 3 tetap menjadi satu-satunya tempat untuk membuat 25 data produk awal.
- Bab 7 hanya mengubah skema dan perilaku harga, bukan membuat ulang data produk.
- Produk yang sudah ada tetap tersimpan; tidak perlu menghapus database atau menjalankan seeder ulang.
- Seeder hanya dijalankan untuk instalasi database baru yang belum memiliki data contoh.

Contoh konfigurasi satu produk setelah migration (ini **contoh perubahan record**, bukan record baru di seeder):

~~~text
SKU: BRS-5KG
Harga normal: Rp68.000
Potongan member: Rp8.000
Harga member efektif: Rp60.000
~~~

Admin hanya perlu mengisi nominal potongan. Tidak ada input harga member final; aplikasi menghitungnya dari harga normal dikurangi potongan.

Karena kolom `member_discount` dibuat dengan default database `0`, tandai field model dengan `#[default]` seperti pada definisi `Product` di atas. Ini menyelaraskan metadata model dengan migration.

**Pembaruan source seeder (wajib untuk compile):** buka `database/seeders/product_seeder.rs` dan tambahkan `member_discount: 0,` pada **setiap** initializer `Product { ... }`, tepat setelah field `price`. Lakukan untuk seluruh 25 produk. Ini bukan perubahan data contoh atau instruksi untuk menjalankan seeder ulang pada database yang sudah ada; ini memperbarui source Rust agar semua initializer tetap lengkap terhadap model terbaru. Macro `create!` memeriksa kolom model saat compile, sehingga perubahan model perlu diikuti pembaruan initializer seeder.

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
<div class="flex flex-col gap-1">
    {% if user and user.role == "member" %}
        {% set effective_member_price = product.price - product.member_discount %}
        <span class="badge badge-primary badge-outline w-fit">Harga Member</span>
        <p class="text-xl font-bold text-primary">{{ effective_member_price|idr }}</p>
        {% if effective_member_price < product.price %}
            <p class="text-sm text-base-content/50 line-through">{{ product.price|idr }}</p>
        {% endif %}
    {% else %}
        <p class="text-xl font-bold text-primary">{{ product.price|idr }}</p>
    {% endif %}
</div>
~~~

Aturan bisnisnya: guest dan role selain `member` melihat `price`. Member melihat hasil `price - member_discount`. Migration memberi `member_discount` nilai default nol, sehingga produk tanpa konfigurasi diskon tetap memakai harga normal.

Untuk harga yang digunakan pada perhitungan transaksi, jangan hanya mengandalkan kondisi template. Handler yang menghitung transaksi harus menentukan harga berdasarkan pengguna dan mengambil nilai harga dari database.

Pada card katalog yang dibuat di Bab 2, ganti placeholder label produk dengan tautan detail setelah route `products::show` didaftarkan:

~~~html
<a href="{{ route("products::show", product) }}" class="btn btn-primary btn-sm">Lihat detail</a>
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
<div class="mb-6">
    <div class="breadcrumbs text-sm">
        <ul>
            <li><a href="{{ route("products::index") }}">Katalog</a></li>
            <li>{{ product.name }}</li>
        </ul>
    </div>
</div>

<div class="grid gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
    <section class="card card-border bg-base-100 shadow-sm">
        <div class="card-body gap-4">
            <div class="flex flex-wrap gap-2">
                <span class="badge badge-outline">{{ product.category or "Tanpa Kategori" }}</span>
                <span class="badge badge-success badge-outline">Stok {{ product.stock }}</span>
            </div>
            <h1 class="text-3xl font-bold">{{ product.name }}</h1>
            <p class="text-sm text-base-content/60">SKU: {{ product.sku }}</p>
            <div class="divider my-1"></div>

            {% if user and user.role == "member" %}
                {% set effective_member_price = product.price - product.member_discount %}
                <div>
                    <p class="text-sm text-base-content/60">Harga khusus member</p>
                    <p class="text-3xl font-bold text-primary">{{ effective_member_price|idr }}</p>
                    {% if effective_member_price < product.price %}
                        <p class="text-sm text-base-content/50 line-through">{{ product.price|idr }}</p>
                    {% endif %}
                </div>
                <span class="badge badge-primary">Harga Member</span>
            {% else %}
                <div>
                    <p class="text-sm text-base-content/60">Harga satuan</p>
                    <p class="text-3xl font-bold text-primary">{{ product.price|idr }}</p>
                </div>
                {% if not user %}
                    <div role="alert" class="alert alert-info">
                        <span><a class="link link-hover font-semibold" href="{{ route("auth::show_login") }}">Masuk</a> untuk melihat harga member.</span>
                    </div>
                {% endif %}
            {% endif %}
        </div>
    </section>

    <aside class="card card-border h-fit bg-base-100 shadow-sm">
        <div class="card-body">
            <h2 class="card-title">Informasi ketersediaan</h2>
            <div class="stat px-0">
                <div class="stat-title">Stok tersedia</div>
                <div class="stat-value text-primary">{{ product.stock }}</div>
                <div class="stat-desc">Unit tersedia untuk penjualan</div>
            </div>
            <a href="{{ route("products::index") }}" class="btn btn-outline">Kembali ke katalog</a>
        </div>
    </aside>
</div>
{% endblock %}
~~~

## 🧩 Modul dan Verifikasi

Pastikan handler products tetap terdaftar pada `src/http/handlers/mod.rs`. Jalankan:

~~~bash
laravel migrate
cargo check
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
