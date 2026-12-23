# Bab 03 — Model, Database, & Seeder
###### [← Sebelumnya: 02 — Routing, Handler, & View](./02-routing-handler-view.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Query, Filter, & Validasi →](./04-query-filter-validasi.md)

---

## 🎯 Konteks

Di Bab 2, katalog menampilkan empat produk yang dibuat langsung di handler:

```rust
let products = vec![
    ProductPreview { name: "Beras 5kg".into(), price: 65_000 },
    // ...
];
```

Data ini bukan berasal dari mana-mana — setiap kali server restart, data yang sama muncul lagi karena kodenya bagian dari program. Untuk katalog yang nyata, data harus **tersimpan** di database, bisa **diubah** tanpa mengubah kode, dan bisa **ditambah** tanpa deploy ulang.

Bab ini memindahkan data produk ke database. Setelah bab ini selesai:

- Model `Product` ada di `src/models/product.rs`.
- Tabel `products` dibuat lewat migration.
- Seeder mengisi beberapa barang contoh.
- Handler `products::index` membaca dari database, bukan hardcoded.

Yang **tidak** dilakukan di bab ini: `User`, auth, role. Semua itu masuk Bab 5–6. Fokus di sini adalah satu entitas — `Product` — dan bagaimana ia hidup di database.

---

## 🧱 Model Product

Buat file `src/models/product.rs`:

```rust
use laravel::model::Model;
use laravel::time::Timestamp;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[model(table = "products")]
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
```

Beberapa hal yang perlu dijelaskan:

### 1. `#[model(table = "products")]`

Atribut ini memberi tahu framework bahwa struct ini mewakili tabel `products`. Nama tabel secara default adalah nama struct dalam snake_case dan plural — `Product` jadi `products` — tetapi eksplisit lebih aman.

### 2. Field `id` bertipe `i64`

Konvensi laravel-rust: primary key auto-increment bertipe `i64`. Framework akan mengisinya otomatis saat insert.

### 3. `Option<T>` untuk field nullable

`category` dan `published_at` boleh kosong. Di database, keduanya jadi kolom nullable. Di Rust, keduanya jadi `Option<T>`. Perhatikan pemetaannya:

| Kolom database | Field Rust | Alasan |
|---|---|---|
| `category TEXT NULL` | `Option<String>` | Kategori opsional |
| `published_at DATETIME NULL` | `Option<Timestamp>` | Produk draft belum punya waktu publikasi |

### 4. `Timestamp` untuk kolom waktu

`laravel::time::Timestamp` adalah tipe waktu framework — sepadan dengan `DATETIME` di SQLite atau `TIMESTAMP` di PostgreSQL. Tiga kolom waktu di sini:

- `published_at` nullable — produk draft belum punya waktu publikasi.
- `created_at` tidak nullable — semua record punya waktu dibuat.
- `updated_at` tidak nullable — semua record punya waktu diubah.

### 5. `#[derive(Serialize)]`

Seperti yang sudah dibahas di Bab 2: apa pun yang dikirim ke `data!` harus `Serialize`. Karena nanti `Product` akan dikirim ke view (lewat `products` di `data!`), ia perlu derive ini. `Vec<Product>` juga otomatis `Serialize` karena `Product` sudah.

### 6. `Debug` dan `Clone`

Konvensi praktis. `Debug` untuk logging error (`?` dan `unwrap`), `Clone` untuk situasi di mana data perlu diduplikasi — misalnya mengirim produk ke beberapa view atau menyimpannya di cache.

---

## 🧩 Daftarkan Model di `src/models/mod.rs`

Ubah `src/models/mod.rs` dari kosong menjadi:

```rust
pub mod product;

pub use product::Product;
```

`pub use product::Product;` adalah **re-export** — sekarang `crate::models::Product` bisa dipakai tanpa perlu menyebut `crate::models::product::Product`. Ini membuat import di handler lebih ringkas:

```rust
use crate::models::Product;   // cukup ini, bukan crate::models::product::Product
```

---

## 🗄️ Migration — Tabel `products`

Buat file migration di `database/migrations/2024_01_01_000000_create_products_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct CreateProductsTable;

impl Migration for CreateProductsTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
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

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema.drop("products").await
    }
}
```

> **Catatan sintaks:** jika trait `Migration` di versi laravel-rust yang kamu pakai membutuhkan `#[async_trait]`, tambahkan `async-trait = "0.1"` ke `Cargo.toml` dan anotasi `#[async_trait::async_trait]` di atas `impl Migration for ...`. Versi Rust modern (1.75+) sudah mendukung `async fn` di dalam trait secara native, jadi seharusnya tanpa anotasi pun jalan.

### 1. Nama file: `YYYY_MM_DD_HHMMSS_<nama>.rs`

Konvensi Laravel: file migration dimulai dengan timestamp. Ini memberi urutan eksekusi yang deterministik — migration dengan timestamp lebih awal dijalankan lebih dulu. Nama deskriptif (`create_products_table`) membantu membaca riwayat perubahan skema.

### 2. Struct `CreateProductsTable` + `impl Migration`

Setiap migration adalah struct yang mengimplementasikan trait `Migration` dengan dua method: `up` (create/alter) dan `down` (rollback). Keduanya async dan mengembalikan `laravel::Result<()>`.

### 3. `schema.create("products", ...)` dengan closure

Closure menerima object yang punya method untuk mendefinisikan kolom. Kolom yang didefinisikan di sini **harus cocok** dengan field struct `Product`:

| Kolom | Definisi di migration | Field struct | Catatan |
|---|---|---|---|
| `id` | `table.id()` | `i64` | Auto-increment |
| `sku` | `table.string("sku").unique()` | `String` | Unik per produk |
| `name` | `table.string("name")` | `String` | |
| `category` | `table.string("category").nullable()` | `Option<String>` | Boleh kosong |
| `price` | `table.integer("price")` | `i64` | Rupiah, tidak pakai desimal |
| `stock` | `table.integer("stock").default(0)` | `i64` | |
| `published_at` | `table.timestamp("published_at").nullable()` | `Option<Timestamp>` | Draft vs published |
| `created_at` | `table.timestamps()` | `Timestamp` | Otomatis |
| `updated_at` | `table.timestamps()` | `Timestamp` | Otomatis |

### 4. `table.timestamps()` adalah shorthand

Ini mendefinisikan dua kolom sekaligus — `created_at` dan `updated_at`. Framework mengisinya otomatis saat insert dan update. Jangan didefinisikan ulang satu per satu.

### 5. `unique()` pada `sku`

Setiap produk punya SKU unik. Di level database, ini mencegah duplikat — kalau ada kode yang mencoba memasukkan SKU yang sudah ada, database akan menolak dengan error. Ini **safety net**: bahkan kalau kode aplikasi lupa mengecek duplikat, database tetap melindungi.

### 6. `nullable()` pada `category` dan `published_at`

Tanpa `.nullable()`, kolom akan default NOT NULL. Karena `Product.category` dan `Product.published_at` bertipe `Option<T>` (nullable di Rust), kolom database-nya juga harus nullable. Kalau tidak, insert dengan `None` akan gagal dengan error `NOT NULL constraint failed`.

---

## 🌱 Seeder — Mengisi Data Contoh

Buat file seeder di `database/seeders/product_seeder.rs`:

```rust
use laravel::seeder::Seeder;

use crate::models::Product;

pub struct ProductSeeder;

impl Seeder for ProductSeeder {
    async fn run(&self) -> laravel::Result<()> {
        let now = laravel::now();

        let products = vec![
            Product {
                id: 0,
                sku: "BRS-5KG".into(),
                name: "Beras 5kg".into(),
                category: Some("Sembako".into()),
                price: 65_000,
                stock: 50,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
            Product {
                id: 0,
                sku: "MYK-2L".into(),
                name: "Minyak Goreng 2L".into(),
                category: Some("Sembako".into()),
                price: 32_000,
                stock: 30,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
            Product {
                id: 0,
                sku: "GLA-1KG".into(),
                name: "Gula Pasir 1kg".into(),
                category: Some("Sembako".into()),
                price: 18_000,
                stock: 40,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
            Product {
                id: 0,
                sku: "TPG-1KG".into(),
                name: "Tepung Terigu 1kg".into(),
                category: Some("Sembako".into()),
                price: 12_000,
                stock: 25,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
        ];

        for product in products {
            product.save().await?;
        }

        Ok(())
    }
}
```

Beberapa hal yang perlu dijelaskan:

### 1. Seeder sebagai struct + trait

Sama seperti migration, seeder adalah struct yang mengimplementasikan trait `Seeder`. Method `run` bersifat async dan mengembalikan `laravel::Result<()>`.

### 2. `id: 0` sebagai placeholder

Karena `id` adalah auto-increment, kita isi dengan `0` sebagai placeholder. Framework akan mengabaikan nilai ini saat insert, atau mengisinya dengan id yang di-generate database.

> **Catatan:** jika `save()` menolak `id: 0`, alternatifnya adalah memakai `Product::insert(...)` dengan struct terpisah yang tidak punya field `id`, atau memakai `Product::create(...)` jika API-nya tersedia. Cek dokumentasi `laravel-rust` v0.4 untuk memastikan method yang tersedia.

### 3. `product.save().await?`

Setiap model punya method `save()` yang melakukan INSERT jika record baru, UPDATE jika sudah ada. Karena `id: 0` (bukan id valid), framework menganggap ini record baru dan melakukan INSERT.

### 4. `published_at: Some(now)`

Semua produk contoh **sudah dipublikasikan**, sehingga muncul di katalog publik. Nanti di Bab 4, kita akan menambah filter `published_at is not null` di query katalog — dan produk dengan `published_at: None` tidak akan muncul di sana.

### 5. `now` dibagi ke semua field waktu

`let now = laravel::now();` dihitung sekali di awal, lalu dipakai untuk semua field. Ini membuat keempat produk punya `created_at` yang sama persis — bukan masalah, tetapi rapi.

### 6. Data contoh untuk toko grosir

Empat barang sembako — beras, minyak, gula, tepung — mewakili kategori umum di toko grosir. Jumlah stok (25–50) memberi ruang untuk skenario stok di bab lanjutan (Bab 10).

---

## 🧩 Daftarkan Seeder

Cara seeder didaftarkan tergantung versi `laravel-rust`. Dua pola umum:

**Pola A — seeder didaftarkan di `database/seeders/mod.rs`:**

```rust
pub mod product_seeder;
```

**Pola B — seeder dipanggil langsung dari command:**

```bash
laravel db:seed --class=ProductSeeder
```

Cek `laravel db:seed --help` untuk memastikan. Di base, pola A sudah cukup — cukup satu seeder yang dijalankan sekali saat setup.

---

## 🚀 Menjalankan Migration dan Seeder

Dari direktori kerja:

```bash
laravel migrate
laravel db:seed
```

Atau dalam satu perintah:

```bash
laravel migrate --seed
```

Setelah berhasil:

- Tabel `products` ada di database. Cek dengan:
  ```bash
  sqlite3 storage/app/database.sqlite ".schema products"
  ```
- Empat baris produk sudah terisi. Cek dengan:
  ```bash
  sqlite3 storage/app/database.sqlite "SELECT sku, name, price FROM products;"
  ```

Kalau `laravel migrate` gagal dengan pesan seperti `DATABASE_URL not set` atau `unable to open database file`:

- Cek `.env` — `DATABASE_URL` harus menunjuk ke `storage/app/database.sqlite`.
- Cek file-nya ada — jalankan `mkdir -p storage/app && touch storage/app/database.sqlite` (atau padanan PowerShell: `New-Item -ItemType Directory -Force storage/app; New-Item -ItemType File storage/app/database.sqlite`).
- Cek `src/config/database.rs` sudah benar membaca `DB_CONNECTION` dan `DATABASE_URL` (Bab 1).

---

## 🔄 Update Handler — Baca dari Database

Sekarang ganti data statis di handler `products::index` dengan query. Ubah `src/http/handlers/products.rs` menjadi:

```rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Product;

pub async fn index() -> laravel::Result<View> {
    let products = Product::query().get().await?;

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        app_name => "Toko Grosir",
        products,
    }))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `Product::query()` mengembalikan query builder

Query builder adalah objek yang mengumpulkan operasi (`filter`, `order_by`, `limit`) sebelum benar-benar dieksekusi. `.get().await?` adalah eksekusi akhirnya — mengembalikan `Vec<Product>`.

### 2. `.get()` mengembalikan `Vec<Product>`

Kalau `Product` ber-derive `Serialize`, maka `Vec<Product>` juga otomatis `Serialize` — sehingga bisa langsung dikirim ke `data!`.

### 3. Struct `ProductPreview` tidak lagi dibutuhkan

`ProductPreview` di Bab 2 hanya placeholder. Setelah `Product` dari database ada, kita kirim `Product` langsung ke view. **Hapus** struct `ProductPreview` dan `#[derive(Serialize)]`-nya dari `products.rs` — tidak ada yang memakainya lagi.

### 4. View tidak perlu diubah

`resources/views/products/index.html` saat ini mengakses `product.name` dan `product.price`. Keduanya masih ada di `Product`, jadi view **tidak perlu diubah**. Kalau nanti ingin menampilkan `sku` atau `category`, tinggal tambahkan `{{ product.sku }}` dan `{{ product.category }}` di view.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

Buka `http://localhost:8000/katalog`. Yang seharusnya terlihat:

- Empat produk yang sama seperti di Bab 2 — tetapi sekarang berasal dari database.
- Kalau kamu menambah baris di database (via `sqlite3` atau query lain), produk baru akan muncul setelah reload — tanpa mengubah kode.

Coba juga: hapus semua baris dari tabel `products`:

```bash
sqlite3 storage/app/database.sqlite "DELETE FROM products;"
```

Reload halaman — katalog akan kosong. Ini bukti bahwa data benar-benar berasal dari database, bukan hardcoded. Jalankan `laravel db:seed` lagi untuk mengembalikan data contoh.

---

## 🗓️ Perintah Harian (Bab 3)

```bash
laravel migrate                      # jalankan migration baru
laravel migrate:rollback             # rollback migration terakhir
laravel db:seed                      # jalankan seeder
laravel migrate --seed               # migrate + seed sekaligus
sqlite3 storage/app/database.sqlite  # buka SQLite shell untuk inspeksi
```

---

## ✅ Ringkasan Bab 3

Di akhir bab ini:

- Model `Product` ada di `src/models/product.rs` dengan `#[model(table = "products")]`.
- `src/models/mod.rs` mengekspor `Product` (re-export).
- Migration `create_products_table` mendefinisikan skema tabel.
- Seeder `ProductSeeder` mengisi empat barang contoh.
- Handler `products::index` membaca dari database lewat `Product::query().get().await?`.
- `ProductPreview` sudah dihapus dari handler.
- Katalog `/katalog` menampilkan data dari database — bisa berubah tanpa mengubah kode.

Yang **belum** ada dan akan muncul di bab berikutnya:

- `Query<ProductFilters>` untuk pencarian dan filter kategori (Bab 4).
- Validasi input untuk form tambah/edit produk (Bab 4).
- `User` model, auth, login, session (Bab 5).
- Role middleware `require_role` (Bab 6).
- Halaman admin untuk CRUD produk (Bab 8).

Bab berikutnya, [`04-query-filter-validasi.md`](./04-query-filter-validasi.md), menambahkan filter pencarian dan kategori di katalog — menggunakan `Query<ProductFilters>` dengan `#[derive(Serialize)]`, dan validasi input untuk form.

---
###### [← Sebelumnya: 02 — Routing, Handler, & View](./02-routing-handler-view.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Query, Filter, & Validasi →](./04-query-filter-validasi.md)