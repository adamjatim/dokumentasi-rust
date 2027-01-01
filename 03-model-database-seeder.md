# Bab 03 — Model, Database, & Seeder

###### [← Sebelumnya: 02 — Routing, Handler, & View](./02-routing-handler-view.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Query, Filter, & Validasi →](./04-query-filter-validasi.md)

---

## 🎯 Konteks

Pada Bab 2, katalog memakai data statis yang dibuat langsung di handler. Sekarang kita pindahkan data produk ke database agar produk dapat disimpan dan dikelola tanpa mengubah source code.

Bab ini membangun tiga bagian: model `Product`, migration tabel `products`, dan seeder untuk data contoh. Polanya mengikuti API Laravel for Rust **v0.7.0**.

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

- Migration v0.7.0 adalah fungsi publik bernama `migrate`, bukan struct yang mengimplementasikan trait `Migration`.
- `tx.schema().create(...)` membuat tabel; gunakan `alter(...)` untuk mengubah tabel yang sudah ada.
- `table.timestamps()` menambahkan `created_at` dan `updated_at`.
- Migration menerima `&mut Transaction<'_>` sehingga perubahan skema berjalan di dalam transaksi.
- Migration Laravel Rust bersifat **forward-only**. Tidak ada method `down()` atau rollback. Namun dokumentasi tutorial ini memakai database development yang selalu dibangun ulang dengan `laravel migrate:fresh --seed`: jika tabel yang sudah ada berkembang pada bab berikutnya, edit file migration `create_*_table` asal sebelum menjalankan perintah tersebut. Buat migration baru hanya ketika menambahkan tabel baru.

## 🌱 Seeder — Data Produk Contoh

Buat `database/seeders/product_seeder.rs`:

~~~rust
use laravel::db::seeder;
use laravel::model::create;

use crate::models::Product;

#[seeder]
pub async fn products() -> laravel::Result<()> {
    create!([
        // --- Sembako ---
        Product {
            sku: "BRS-5KG",
            name: "Beras Premium 5kg",
            category: Some("Sembako"),
            price: 68_000,
            stock: 50,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "BRS-10KG",
            name: "Beras Medium 10kg",
            category: Some("Sembako"),
            price: 125_000,
            stock: 20,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "MYK-2L",
            name: "Minyak Goreng 2L",
            category: Some("Sembako"),
            price: 34_000,
            stock: 35,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "MYK-1L",
            name: "Minyak Goreng 1L",
            category: Some("Sembako"),
            price: 17_500,
            stock: 60,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "GLA-1KG",
            name: "Gula Pasir 1kg",
            category: Some("Sembako"),
            price: 17_500,
            stock: 45,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "TPG-1KG",
            name: "Tepung Terigu 1kg",
            category: Some("Sembako"),
            price: 12_500,
            stock: 40,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "TLR-1KG",
            name: "Telur Ayam Negeri 1kg",
            category: Some("Sembako"),
            price: 28_000,
            stock: 30,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "MIE-GRG",
            name: "Mie Instan Goreng (Isi 5)",
            category: Some("Sembako"),
            price: 15_000,
            stock: 80,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "MIE-KUAH",
            name: "Mie Instan Soto (Isi 5)",
            category: Some("Sembako"),
            price: 14_500,
            stock: 75,
            published_at: Some(laravel::now()),
        },

        // --- Bumbu Dapur ---
        Product {
            sku: "GRM-500G",
            name: "Garam Dapur Beryodium 500g",
            category: Some("Bumbu Dapur"),
            price: 5_000,
            stock: 90,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "KCP-550ML",
            name: "Kecap Manis Refill 550ml",
            category: Some("Bumbu Dapur"),
            price: 22_000,
            stock: 40,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "SAUS-335ML",
            name: "Saus Sambal Ekstra Pedas 335ml",
            category: Some("Bumbu Dapur"),
            price: 16_000,
            stock: 50,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "KLD-100G",
            name: "Kaldu Ayam Bubuk 100g",
            category: Some("Bumbu Dapur"),
            price: 6_500,
            stock: 100,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "MRG-200G",
            name: "Margarin Serbaguna 200g",
            category: Some("Bumbu Dapur"),
            price: 8_000,
            stock: 55,
            published_at: Some(laravel::now()),
        },

        // --- Minuman ---
        Product {
            sku: "KPI-165G",
            name: "Kopi Bubuk Hitam 165g",
            category: Some("Minuman"),
            price: 14_000,
            stock: 60,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "TEH-25",
            name: "Teh Celup Isi 25 Kantong",
            category: Some("Minuman"),
            price: 7_500,
            stock: 70,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "SKM-370G",
            name: "Kental Manis Putih Kaleng 370g",
            category: Some("Minuman"),
            price: 12_500,
            stock: 45,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "UHT-1L",
            name: "Susu UHT Full Cream 1L",
            category: Some("Minuman"),
            price: 19_000,
            stock: 30,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "AIR-600ML",
            name: "Air Mineral Botol 600ml",
            category: Some("Minuman"),
            price: 3_500,
            stock: 120,
            published_at: Some(laravel::now()),
        },

        // --- Kebutuhan Rumah Tangga ---
        Product {
            sku: "SBN-CUCI",
            name: "Sabun Cuci Piring Jeruk Nipis 750ml",
            category: Some("Rumah Tangga"),
            price: 13_500,
            stock: 40,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "DTR-800G",
            name: "Deterjen Bubuk 800g",
            category: Some("Rumah Tangga"),
            price: 18_500,
            stock: 35,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "SBN-MND",
            name: "Sabun Mandi Cair Refill 450ml",
            category: Some("Rumah Tangga"),
            price: 21_000,
            stock: 30,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "SHP-170ML",
            name: "Sampo Anti Ketombe 170ml",
            category: Some("Rumah Tangga"),
            price: 19_500,
            stock: 25,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "PST-190G",
            name: "Pasta Gigi Fresh Mint 190g",
            category: Some("Rumah Tangga"),
            price: 11_000,
            stock: 50,
            published_at: Some(laravel::now()),
        },
        Product {
            sku: "TSU-250",
            name: "Tisu Wajah 250 Lembar",
            category: Some("Rumah Tangga"),
            price: 10_500,
            stock: 65,
            published_at: None, // Contoh produk yang belum dipublikasikan (draft)
        },
    ])
    .await?;

    Ok(())
}
~~~

Untuk field nullable seperti `Option<String>`, tulis `Some("Sembako")` secara langsung. Hindari `Some("Sembako".into())` di dalam `create!`: `.into()` tidak menyatakan tipe target secara eksplisit dan dapat membuat compiler menemukan beberapa implementasi `FillValue` yang sama-sama cocok. Macro menerima `Option<&str>` untuk mengisi kolom `Option<String>`.

`create!` mengembalikan model yang sudah tersimpan, termasuk primary key dan timestamps. Field yang dihilangkan menerima nilai NULL atau default database. Karena `id` dan timestamps dikelola oleh framework/database, kita tidak mengisi `id: 0` secara manual.

Seeder pada bab ini menjadi satu-satunya sumber 25 data produk contoh. Pada Bab 7 dan Bab 10, field baru `member_discount` dan `stock_etalase` ditandai `#[default]` pada model serta memiliki default database nol. Karena itu, initializer `Product { ... }` di seeder tidak perlu ditambah field tersebut satu per satu. Pertahankan seluruh data produk; cukup pastikan atribut default pada model dan definisi kolom pada migration sama-sama diperbarui.

Daftarkan modul seeder di `database/seeders/mod.rs` tanpa menghapus fungsi default `database()` bawaan skeleton:

~~~rust
pub mod product_seeder;
pub use product_seeder::products;
~~~

Direktori `database/seeders` sudah dipasang sebagai modul `seeders` oleh skeleton melalui `src/lib.rs`. Laravel menemukan fungsi yang diberi atribut `#[seeder]` setelah modulnya dikompilasi. Re-export `products` diperlukan jika seeder default akan memanggilnya.

Seeder produk dapat dijalankan secara terpisah dengan `laravel db:seed products`, atau dipanggil dari seeder default. Untuk alur tutorial yang konsisten, gunakan seeder default: fungsi `database()` memanggil `products().await?`. Akun uji akan ditambahkan pada Bab 6 ke fungsi `database()` yang sama melalui `demo_users().await?`; jangan membuat fungsi `database()` kedua.

Buka `database/seeders/mod.rs` yang sudah disediakan skeleton. **Jangan membuat `database.rs` atau fungsi `database()` kedua.** Setelah modul produk didaftarkan dan fungsi `products` di-re-export, tambahkan pemanggilannya ke fungsi default yang sudah ada:

~~~rust
// Tambahkan hanya isi ini ke fungsi database() yang sudah ada.
// Deklarasi pub mod product_seeder dan re-export products di atas
// tetap dipakai; jangan ditulis ulang untuk kedua kalinya.
pub async fn database() -> laravel::Result<()> {
    products().await?;

    Ok(())
}
~~~

Untuk alur utama tutorial, jalankan `laravel db:seed` setelah fungsi default didaftarkan. Perintah terpisah `laravel db:seed products` hanya digunakan jika memang ingin menjalankan seeder produk saja, bukan setelah seeder default yang sudah memanggilnya.

## 🚀 Jalankan Migration dan Seeder

~~~bash
laravel migrate:fresh --seed
~~~

Perintah tersebut membangun ulang database development dari seluruh migration lalu menjalankan seeder default `database()`, yang memanggil `products()`. Karena `products` di-re-export pada `database/seeders/mod.rs` yang sama, fungsi default dapat memanggilnya langsung tanpa import tambahan. **Perintah ini menghapus seluruh data pada database yang dipilih. Gunakan hanya untuk database tutorial/development, bukan database produksi atau database yang datanya ingin dipertahankan.**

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

View `resources/views/products/index.html` dari Bab 2 tetap dapat menggunakan `product.name` dan `product.price|idr`. Filter `idr` didaftarkan sekali pada Bab 2 melalui konfigurasi MiniJinja, sehingga tetap tersedia setelah sumber data berpindah dari handler statis ke database. Harga tetap disimpan dan dihitung sebagai integer rupiah. Template katalog mewarisi `layouts.app`, sehingga navbar, tema, dan komponen daisyUI dari layout utama otomatis digunakan tanpa menyalin CSS ke setiap view. Terapkan pola `{% extends "layouts.app" %}` pada template baru agar seluruh halaman tetap konsisten.

## 🧯 Catatan Jebakan

- **Trait `Migration` tidak ditemukan** — v0.7.0 menggunakan fungsi `migrate(tx)`.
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
