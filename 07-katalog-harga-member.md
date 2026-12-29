# Bab 07 — Katalog Harga Member

###### [← Sebelumnya: 06 — Role, Middleware, & Dashboard](./06-role-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 08: Kelola Produk →](./08-kelola-produk.md)

---

## 🎯 Konteks

Semua pengunjung saat ini melihat harga normal. Toko grosir ingin memberi harga khusus kepada pelanggan yang sudah memiliki akun. Bab ini menambahkan `member_price` dan halaman detail produk.

## 🗄️ Migration — Tambah member_price

Buat migration:

~~~bash
laravel make:migration add_member_price_to_products_table
~~~

Gunakan fungsi `migrate`:

~~~rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .alter("products", |table| {
            table.integer("member_price").nullable();
        })
        .await
}
~~~

`alter` digunakan untuk mengubah tabel yang sudah ada. Migration v0.5.0 tidak memakai trait `Migration`, `up()`, atau `down()`.

## 🧱 Update Model Product

Tambahkan field `member_price` ke `src/models/product.rs`:

~~~rust
#[model]
pub struct Product {
    pub id: i64,
    pub sku: String,
    pub name: String,
    pub category: Option<String>,
    pub price: i64,
    pub member_price: Option<i64>,
    pub stock_etalase: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Pertahankan field yang sudah ada. Kolom nullable dipetakan menjadi `Option<i64>`. Atribut `#[model]` tetap menjadi satu-satunya macro model; ia otomatis menyediakan derive umum model.

## 🌱 Perbarui Data Contoh

Ubah seeder `products` di `database/seeders/product_seeder.rs` agar menyertakan `member_price`. Contoh nilai:

| Produk | Harga normal | Harga member |
|---|---:|---:|
| Beras 5kg | 65000 | 60000 |
| Minyak Goreng 2L | 32000 | 30000 |
| Gula Pasir 1kg | 18000 | 16500 |
| Tepung Terigu 1kg | 12000 | 11000 |

Field ini perlu disertakan dalam setiap ekspresi `create!` untuk produk baru. Seeder awal memakai unique SKU, jadi jangan menjalankan ulang seeder pada data yang sama tanpa strategi upsert atau reset database pengembangan.

Untuk mengisi data yang sudah ada, gunakan SQL/update terkontrol atau seeder yang melakukan update/upsert. Jangan menghapus data produksi hanya untuk memperbarui contoh.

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
{% if user and user.role == "member" and product.member_price %}
    <p class="font-semibold">{{ product.member_price|idr }}</p>
    <p class="text-sm line-through text-slate-400">{{ product.price|idr }}</p>
    <span>Harga Member</span>
{% else %}
    <p>{{ product.price|idr }}</p>
{% endif %}
~~~

Aturan bisnisnya: pengunjung tanpa session login melihat `price`. Pengguna yang login melihat `member_price` jika kolom itu berisi nilai. Jika `member_price` adalah `None`, gunakan harga normal.

Untuk harga yang digunakan pada perhitungan transaksi, jangan hanya mengandalkan kondisi template. Handler yang menghitung transaksi harus menentukan harga berdasarkan pengguna dan mengambil nilai harga dari database.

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
<a href="{{ route("products::index") }}">← Kembali ke katalog</a>

<h1 class="text-2xl font-bold">{{ product.name }}</h1>
<p>{{ product.sku }} · {{ product.category or "Tanpa Kategori" }}</p>

{% if user and user.role == "member" and product.member_price %}
    <p class="text-3xl font-bold">{{ product.member_price|idr }}</p>
    <p class="line-through">{{ product.price|idr }}</p>
    <p>Harga Member</p>
{% else %}
    <p class="text-3xl font-bold">{{ product.price|idr }}</p>
    {% if not user %}
        <p><a href="{{ route("auth::show_login") }}">Masuk</a> untuk melihat harga member.</p>
    {% endif %}
{% endif %}

<p>Stok tersedia: {{ product.stock_etalase }}</p>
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

- **`member_price` tidak ada pada model** — migration dan struct model harus diperbarui bersama.
- **Produk draft terlihat publik** — detail handler dan query katalog harus memeriksa `published_at`.
- **Harga member tidak muncul** — pastikan `share_context` berjalan pada route katalog dan `member_price` tidak NULL.
- **Seeder gagal karena SKU duplikat** — seeder contoh bukan operasi upsert.

## ✅ Ringkasan Bab 7

Katalog kini memiliki harga normal dan harga member, halaman detail produk, serta route model binding. Bab berikutnya membangun CRUD produk dengan validasi input yang aman.
