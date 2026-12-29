# Bab 03 — Model, Database, & Seeder

###### [← Sebelumnya: 02 — Routing, Handler, & View](./02-routing-handler-view.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Query, Filter, & Validasi →](./04-query-filter-validasi.md)

---

## 🎯 Konteks

Pada Bab 2, katalog memakai data statis yang dibuat langsung di handler. Sekarang kita pindahkan data produk ke database agar produk dapat disimpan dan dikelola tanpa mengubah source code.

Bab ini membangun tiga bagian: model `Product`, migration tabel `products`, dan seeder untuk data contoh. Polanya mengikuti API Laravel for Rust **v0.5.0**.

## 🧱 Model Product

Buat `src/models/product.rs`:

~~~rust
use laravel::model::model;
use laravel::time::Timestamp;

#[model]
pub struct Product {
    pub id: i64,
    pub sku: String,
    pub name: String,
    pub category: Option<String>,
    pub price: i64,
    pub stock: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Atribut `#[model]` menghubungkan struct dengan tabel database. Nama tabel secara konvensi diturunkan dari nama model; `Product` menjadi `products`. Jika nama tabel tidak mengikuti konvensi, gunakan `#[model(table = "nama_tabel")]`.

Macro `#[model]` otomatis menyediakan `Clone`, `Debug`, dan `Serialize`. Jangan menambahkan derive yang sama secara manual. Field nullable di database direpresentasikan dengan `Option<T>`. Primary key integer seperti `i64` dibuat oleh database ketika record baru dibuat.

## 🧩 Daftarkan Model

Tambahkan modul di `src/models/mod.rs` tanpa menghapus modul yang sudah ada:

~~~rust
pub mod product;
pub use product::Product;
~~~

Re-export membuat model dapat diimpor sebagai `crate::models::Product`.

## 🗄️ Migration — Tabel products

Buat migration melalui Laravel CLI agar nama file memiliki timestamp yang benar:

~~~bash
laravel make:migration create_products_table
~~~

Isi file yang dibuat di `database/migrations/` dengan fungsi `migrate`:

~~~rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("products", |table| {
            table.id();
            table.string("sku").unique();
            table.string("name");
            table.string("category").nullable();
            table.integer("price");
            table.integer("stock").default(0);
            table.timestamp("published_at").nullable();
            table.timestamps();
        })
        .await
}
~~~

Hal penting:

- Migration v0.5.0 adalah fungsi publik bernama `migrate`, bukan struct yang mengimplementasikan trait `Migration`.
- `tx.schema().create(...)` membuat tabel; gunakan `alter(...)` untuk mengubah tabel yang sudah ada.
- `table.timestamps()` menambahkan `created_at` dan `updated_at`.
- Migration menerima `&mut Transaction<'_>` sehingga perubahan skema berjalan di dalam transaksi.
- Migration bersifat **forward-only**. Tidak ada method `down()` dan tidak ada perintah rollback. Perubahan skema berikutnya dibuat sebagai migration baru.

## 🌱 Seeder — Data Produk Contoh

Buat `database/seeders/product_seeder.rs`:

~~~rust
use laravel::db::seeder;
use laravel::model::create;

use crate::models::Product;

#[seeder]
pub async fn products() -> laravel::Result<()> {
    create!([
        Product {
            sku: "BRS-5KG",
            name: "Beras 5kg",
            category: Some("Sembako"),
            price: 65_000,
            stock: 50,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "MYK-2L",
            name: "Minyak Goreng 2L",
            category: Some("Sembako"),
            price: 32_000,
            stock: 30,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "GLA-1KG",
            name: "Gula Pasir 1kg",
            category: Some("Sembako"),
            price: 18_000,
            stock: 40,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "TPG-1KG",
            name: "Tepung Terigu 1kg",
            category: Some("Sembako"),
            price: 12_000,
            stock: 25,
            published_at: Some(laravel::now()),
        },
    ])
    .await?;

    Ok(())
}
~~~

Untuk field nullable seperti `Option<String>`, tulis `Some("Sembako")` secara langsung. Hindari `Some("Sembako".into())` di dalam `create!`: `.into()` tidak menyatakan tipe target secara eksplisit dan dapat membuat compiler menemukan beberapa implementasi `FillValue` yang sama-sama cocok. Macro menerima `Option<&str>` untuk mengisi kolom `Option<String>`.

`create!` mengembalikan model yang sudah tersimpan, termasuk primary key dan timestamps. Field yang dihilangkan menerima nilai NULL atau default database. Karena `id` dan timestamps dikelola oleh framework/database, kita tidak mengisi `id: 0` secara manual.

Daftarkan modul seeder di `database/seeders/mod.rs`:

~~~rust
pub mod product_seeder;
pub use product_seeder::products;
~~~

Direktori `database/seeders` sudah dipasang sebagai modul `seeders` oleh skeleton melalui `src/lib.rs`. Laravel menemukan fungsi yang diberi atribut `#[seeder]` setelah modulnya dikompilasi. Re-export `products` diperlukan jika seeder default akan memanggilnya.

Ada dua cara menjalankan seeder:

1. Jalankan seeder produk secara terpisah dengan `laravel db:seed products`.
2. Jalankan otomatis setiap kali seeder default dipanggil dengan memanggil `products().await?` dari fungsi `database()`.

Contoh jika ingin produk dan user contoh dibuat bersama oleh `laravel db:seed`:

~~~rust
#[seeder(default, without_events)]
pub async fn database() -> laravel::Result<()> {
    products().await?;

    create!(User::factory() {
        name: "Test User",
        email: "test@example.com",
    })
    .await?;

    Ok(())
}
~~~

Pilih salah satu alur sesuai kebutuhan. Jangan memanggil `products()` dari `database()` sekaligus menjalankan `laravel db:seed products` jika tidak ingin seeder produk dieksekusi dua kali.

## 🚀 Jalankan Migration dan Seeder

~~~bash
laravel migrate
laravel db:seed products
~~~

Jika fungsi `database()` sudah memanggil `products()`, gunakan `laravel db:seed` untuk menjalankan seeder default.

## 🔄 Update Handler — Baca dari Database

Ubah `src/http/handlers/products.rs` agar mengambil data dari model:

~~~rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Product;

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .order_by(Product::name.asc())
        .get()
        .await?;

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
    }))
}
~~~

`Product::query()` membuat query builder bertipe. `get().await?` menjalankan query dan menghasilkan `Vec<Product>`. Karena model otomatis mendukung `Serialize`, hasilnya dapat langsung diberikan ke `data!`.

View `resources/views/products/index.html` dari Bab 2 tetap dapat menggunakan `product.name` dan `product.price`. Sumber datanya saja yang berubah.

## 🧯 Catatan Jebakan

- **Trait `Migration` tidak ditemukan** — v0.5.0 menggunakan fungsi `migrate(tx)`.
- **Trait `Seeder` tidak ditemukan** — gunakan fungsi dengan `#[seeder]`.
- **Derive `Serialize` bentrok atau redundant** — `#[model]` sudah menyediakannya.
- **`save()` atau `id: 0` pada contoh lama** — gunakan `create!` untuk insert dan `update!` untuk update.
- **Seeder gagal karena unique SKU** — seeder contoh ini hanya untuk database kosong atau data yang belum pernah dimasukkan.

## ✅ Ringkasan Bab 3

Pada akhir bab ini:

- Model `Product` terdaftar dan terhubung ke tabel `products`.
- Migration menggunakan fungsi `migrate(&mut Transaction)`.
- Seeder menggunakan fungsi `#[seeder]` dan macro `create!`.
- Handler katalog membaca produk melalui `Product::query().get().await?`.
- Tidak ada lagi data produk hardcoded di handler.

Bab berikutnya menambahkan pencarian, filter kategori, dan pagination melalui `#[laravel::query]` serta `Query<T>`.
