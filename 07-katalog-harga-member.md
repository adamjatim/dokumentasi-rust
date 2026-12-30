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

`alter` digunakan untuk mengubah tabel yang sudah ada. Migration v0.7.0 tidak memakai trait `Migration`, `up()`, atau `down()`.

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
    pub stock: i64,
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

Field ini perlu disertakan dalam setiap ekspresi `create!` untuk produk baru. Pada tahap Bab 7, model masih memakai field `stock`; **jangan menggantinya menjadi `stock_etalase` pada bab ini**. Pemisahan stok gudang dan etalase baru dilakukan pada migration Bab 10.

Untuk data seeder yang sudah ada dari Bab 3, tambahkan nilai `member_price` pada setiap produk. Gunakan nilai harga member yang sesuai untuk produk yang ingin diberi diskon, dan `None` untuk produk tanpa harga khusus. Jangan mengubah field `stock` pada tahap ini. Contoh satu record setelah diperbarui:

~~~rust
Product {
    sku: "BRS-5KG",
    name: "Beras Premium 5kg",
    category: Some("Sembako"),
    price: 68_000,
    member_price: Some(60_000),
    stock: 50,
    published_at: Some(laravel::now()),
},
~~~

Terapkan field `member_price` pada seluruh record seeder, bukan hanya record contoh di atas. Seeder awal memakai unique SKU, jadi jangan menjalankan ulang seeder pada data yang sama tanpa strategi upsert atau reset database pengembangan.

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
<div class="flex flex-col gap-1">
    {% if user and user.role == "member" and product.member_price %}
        <span class="badge badge-primary badge-outline w-fit">Harga Member</span>
        <p class="text-xl font-bold text-primary">{{ product.member_price|idr }}</p>
        <p class="text-sm text-base-content/50 line-through">{{ product.price|idr }}</p>
    {% else %}
        <p class="text-xl font-bold text-primary">{{ product.price|idr }}</p>
    {% endif %}
</div>
~~~

Aturan bisnisnya: pengunjung tanpa session login melihat `price`. Pengguna yang login melihat `member_price` jika kolom itu berisi nilai. Jika `member_price` adalah `None`, gunakan harga normal.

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

            {% if user and user.role == "member" and product.member_price %}
                <div>
                    <p class="text-sm text-base-content/60">Harga khusus member</p>
                    <p class="text-3xl font-bold text-primary">{{ product.member_price|idr }}</p>
                    <p class="text-sm text-base-content/50 line-through">{{ product.price|idr }}</p>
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

- **`member_price` tidak ada pada model** — migration dan struct model harus diperbarui bersama.
- **Produk draft terlihat publik** — detail handler dan query katalog harus memeriksa `published_at`.
- **Harga member tidak muncul** — pastikan `share_context` berjalan pada route katalog dan `member_price` tidak NULL.
- **Seeder gagal karena SKU duplikat** — seeder contoh bukan operasi upsert.

## ✅ Ringkasan Bab 7

Katalog kini memiliki harga normal dan harga member, halaman detail produk, serta route model binding. Bab berikutnya membangun CRUD produk dengan validasi input yang aman.
