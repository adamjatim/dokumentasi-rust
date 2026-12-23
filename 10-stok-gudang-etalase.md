# Bab 10 — Stok Gudang & Etalase
###### [← Sebelumnya: 09 — Kasir POS](./09-kasir-pos.md) | [Daftar Isi](./README.md) | [Lanjut ke 11: Pesanan Online & Kurir →](./11-pesanan-online-kurir.md)

---

## 🎯 Konteks

Di Bab 9, kasir sudah bisa menjual — tapi ada satu masalah yang belum terpecahkan: **stok dianggap satu tempat**. Padahal di toko grosir nyata, barang ada di dua lokasi:

- **Gudang** — stok besar, di belakang, untuk persediaan.
- **Etalase** — stok kecil, di depan, yang bisa dilihat dan dijual ke pembeli.

Kalau kasir menjual barang tanpa memperhatikan lokasi, ada dua masalah:

- Kasir bisa menjual barang yang secara fisik ada di gudang — padahal pelanggan tidak bisa mengambilnya.
- Tidak ada catatan **dari mana** barang datang dan **ke mana** pergi — susah melacak kalau ada selisih stok.

Bab ini memisahkan keduanya dan menambahkan **pencatatan pergerakan stok**. Setelah bab ini selesai:

- `Product` punya `stock_gudang` dan `stock_etalase` (menggantikan `stock` tunggal).
- Tabel `stock_movements` mencatat setiap pergerakan stok: masuk dari supplier, pindah gudang → etalase, keluar karena penjualan.
- Role `gudang` dan `penata_barang` ditambahkan.
- Halaman `/gudang` untuk petugas gudang: catat barang masuk, lihat stok gudang, kirim ke etalase.
- Halaman `/etalase` untuk penata barang: lihat stok etalase, catat kerusakan/penarikan.
- Halaman `/stok/riwayat` untuk melihat semua pergerakan stok.
- Kasir (Bab 9) **diubah** untuk mengurangi `stock_etalase`, bukan `stock`.

Ini bab terakhir dari fondasi toko grosir. Setelah bab ini, seluruh siklus barang dari supplier → gudang → etalase → kasir sudah tercatat. Bab 11 (pesanan online) akan menambah jalur lain: pelanggan memesan → kurir mengantar — tapi tetap menggunakan stok etalase sebagai sumber.

---

## 🗄️ Migration — Pisahkan Stok

### Migration 1: tambah `stock_gudang` dan `stock_etalase`

Buat file `database/migrations/2024_01_01_000006_add_split_stock_to_products_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct AddSplitStockToProductsTable;

impl Migration for AddSplitStockToProductsTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("products", |table| {
                table.integer("stock_gudang").default(0);
                table.integer("stock_etalase").default(0);
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("products", |table| {
                table.drop_column("stock_gudang");
                table.drop_column("stock_etalase");
            })
            .await
    }
}
```

### 1. Kenapa dua kolom baru, bukan mengganti `stock`?

Kolom `stock` lama **tidak dihapus** di migration ini. Ada dua alasan:

- **Rollback aman** — kalau migration dibatalkan, data `stock` lama masih ada.
- **Migrasi data bertahap** — kita perlu migration terpisah untuk **memindahkan** nilai `stock` lama ke `stock_gudang` (lihat migration 2 di bawah), baru kemudian boleh dihapus.

Menghapus kolom lama di migration yang sama dengan menambah kolom baru adalah praktik yang rapuh — kalau ada bug, rollback tidak bisa mengembalikan data.

### 2. Default 0

Kolom baru default 0 — produk yang sudah ada akan punya `stock_gudang = 0` dan `stock_etalase = 0` setelah migration, sampai migration data mengisinya.

### Migration 2: isi `stock_gudang` dari `stock` lama

Buat file `database/migrations/2024_01_01_000007_migrate_stock_to_gudang.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct MigrateStockToGudang;

impl Migration for MigrateStockToGudang {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        // Semua stok lama dianggap ada di gudang.
        // Etalase mulai kosong — petugas akan menata nanti.
        schema
            .statement("UPDATE products SET stock_gudang = stock, stock_etalase = 0")
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        // Tidak ada rollback data — stok lama sudah digabung.
        // Kalau perlu restore, restore dari backup.
        Ok(())
    }
}
```

### 1. Kenapa semua stok lama ke gudang?

Karena pada saat migrasi, kita tidak tahu berapa yang ada di etalase dan berapa yang di gudang — datanya selama ini digabung. Yang paling aman: anggap semuanya di gudang, biarkan petugas menata ke etalase setelah aplikasi hidup.

### 2. `schema.statement(...)` — SQL mentah

Framework biasanya punya method `.statement(sql)` untuk menjalankan SQL yang tidak bisa diekspresikan lewat schema builder. Ini diperlukan untuk data migration — mengubah nilai baris, bukan mengubah skema.

Kalau method-nya berbeda di versi kamu, cari nama yang setara (misalnya `raw`, `execute`, `exec`).

### 3. Setelah migration 2, `stock` lama bisa dihapus

Kalau mau bersih, buat migration ketiga untuk menghapus kolom `stock`:

```rust
// 2024_01_01_000008_drop_stock_from_products_table.rs
schema.table("products", |table| {
    table.drop_column("stock");
}).await
```

Tapi ini **opsional**. Kolom `stock` yang tidak dipakai tidak mengganggu — hanya membingungkan saat dibaca. Untuk base, biarkan saja sampai kamu yakin semuanya sudah pindah.

Jalankan:

```bash
laravel migrate
```

Setelah ini, setiap produk punya:

- `stock_gudang` — berisi nilai `stock` lama.
- `stock_etalase` — 0.
- `stock` — masih ada, tapi **tidak dipakai lagi** di kode.

---

## 🗄️ Migration — Tabel `stock_movements`

Buat file `database/migrations/2024_01_01_000009_create_stock_movements_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct CreateStockMovementsTable;

impl Migration for CreateStockMovementsTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .create("stock_movements", |table| {
                table.id();
                table.integer("product_id");
                table.string("type");
                table.integer("quantity");
                table.string("from_location").nullable();
                table.string("to_location").nullable();
                table.string("note").nullable();
                table.integer("user_id").nullable();
                table.timestamp("created_at");
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema.drop("stock_movements").await
    }
}
```

### 1. `type` — jenis pergerakan

Ada empat jenis pergerakan stok:

| Type | Arti | `from_location` | `to_location` |
|---|---|---|---|
| `in` | Barang masuk dari supplier | null | `gudang` |
| `move` | Pindah gudang → etalase | `gudang` | `etalase` |
| `sale` | Terjual di kasir | `etalase` | null |
| `adjustment` | Koreksi manual (rusak, hilang) | `etalase` atau `gudang` | null |

### 2. `quantity` — jumlah bergerak

Selalu **positif**. Arah pergerakan ditentukan oleh `type` dan `from_location`/`to_location`:

- `in` dengan qty 10 → stok gudang naik 10.
- `move` dengan qty 5 → stok gudang turun 5, etalase naik 5.
- `sale` dengan qty 2 → stok etalase turun 2.

### 3. `from_location` dan `to_location` — nullable

Tidak setiap pergerakan punya keduanya:

- `in` hanya punya `to_location` (`gudang`).
- `sale` hanya punya `from_location` (`etalase`).
- `move` punya keduanya.
- `adjustment` punya `from_location` (lokasi yang disesuaikan).

Nullable karena tidak selalu ada dua ujung.

### 4. `note` — keterangan

Catatan bebas: nomor surat jalan supplier, alasan penarikan (rusak, kadaluarsa), nama pelanggan, dsb. Berguna untuk audit.

### 5. `user_id` — siapa yang melakukan

Nullable — kalau user dihapus, catatan tetap ada. Sama seperti `orders.user_id` di Bab 9.

### 6. `created_at` — tanpa `updated_at`

Stock movement **tidak bisa diubah** — sekali tercatat, itu jadi riwayat permanen. Karena itu tidak ada `updated_at` — hanya `created_at`. Ini pola yang mirip dengan **ledger** atau **audit log**.

---

## 🧱 Update Model `Product`

Ubah `src/models/product.rs`:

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
    pub member_price: Option<i64>,
    pub stock_gudang: i64,
    pub stock_etalase: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

Perhatikan:

### 1. `stock` lama **dihapus** dari struct

Kolom `stock` masih ada di database, tapi **tidak ada lagi di struct**. Ini disengaja:

- Kode baru tidak bisa mengakses `product.stock` — memaksa programmer memilih antara `stock_gudang` atau `stock_etalase`.
- Query yang memilih kolom `stock` (kalau ada) akan error di kompilasi — memaksa perbaikan.

Kalau framework memilih semua kolom saat `SELECT` berdasarkan struct, kolom `stock` di database yang tidak ada di struct akan diabaikan. Kalau framework memilih berdasarkan daftar kolom dari struct, juga tidak masalah — `stock` tidak di-query.

### 2. Method total stok (opsional)

```rust
impl Product {
    pub fn total_stock(&self) -> i64 {
        self.stock_gudang + self.stock_etalase
    }
}
```

Berguna untuk tampilan admin (total keseluruhan). Tapi untuk kasir, yang dipakai selalu `stock_etalase` — bukan total.

---

## 🧱 Model `StockMovement`

Buat file `src/models/stock_movement.rs`:

```rust
use laravel::model::Model;
use laravel::time::Timestamp;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[model(table = "stock_movements")]
pub struct StockMovement {
    pub id: i64,
    pub product_id: i64,
    pub r#type: String,
    pub quantity: i64,
    pub from_location: Option<String>,
    pub to_location: Option<String>,
    pub note: Option<String>,
    pub user_id: Option<i64>,
    pub created_at: Timestamp,
}
```

### 1. `r#type` — raw identifier lagi

Sama seperti `Order` di Bab 9 — kolom `type` adalah keyword Rust.

### 2. Tidak ada `updated_at`

Sesuai migration — stock movement adalah riwayat permanen.

### Daftarkan di `src/models/mod.rs`

```rust
pub mod product;
pub mod user;
pub mod order;
pub mod order_item;
pub mod stock_movement;

pub use product::Product;
pub use user::User;
pub use order::Order;
pub use order_item::OrderItem;
pub use stock_movement::StockMovement;
```

---

## 🌱 Update Seeder — Akun Gudang & Penata Barang

Ubah `database/seeders/user_seeder.rs` untuk menambahkan dua role baru:

```rust
// ... setelah kasir

// Gudang
let gudang = User {
    id: 0,
    name: "Petugas Gudang".into(),
    email: "gudang@tokogrosir.test".into(),
    password: hash::make("password")?,
    role: "gudang".into(),
    created_at: now,
    updated_at: now,
};
gudang.save().await?;

// Penata Barang
let penata = User {
    id: 0,
    name: "Penata Barang".into(),
    email: "etalase@tokogrosir.test".into(),
    password: hash::make("password")?,
    role: "penata_barang".into(),
    created_at: now,
    updated_at: now,
};
penata.save().await?;
```

Jalankan:

```bash
sqlite3 storage/app/database.sqlite "DELETE FROM users;"
laravel db:seed --class=UserSeeder
```

### Update `ProductSeeder` — isi `stock_gudang` dan `stock_etalase`

Karena struct `Product` sekarang punya dua kolom stok, seeder lama dengan `stock` akan gagal kompilasi. Ubah `database/seeders/product_seeder.rs`:

```rust
Product {
    id: 0,
    sku: "BRS-5KG".into(),
    name: "Beras 5kg".into(),
    category: Some("Sembako".into()),
    price: 65_000,
    member_price: Some(60_000),
    stock_gudang: 50,
    stock_etalase: 10,
    published_at: Some(now),
    created_at: now,
    updated_at: now,
},
// ... produk lain sama
```

Aturan praktis: stok etalase 5–15, stok gudang 25–50. Etalase cukup untuk penjualan harian; gudang untuk cadangan.

Jalankan ulang seed produk:

```bash
sqlite3 storage/app/database.sqlite "DELETE FROM products;"
laravel db:seed --class=ProductSeeder
```

> **Catatan:** kalau ingin mempertahankan data lama, jangan hapus — ubah nilai `stock_gudang` dan `stock_etalase` secara manual lewat SQL:
> ```bash
> sqlite3 storage/app/database.sqlite "UPDATE products SET stock_gudang = 50, stock_etalase = 10 WHERE sku = 'BRS-5KG';"
> ```
> Untuk pengembangan, hapus dan seed ulang jauh lebih cepat.

---

## 🧩 Handler — `gudang`

Buat file `src/http/handlers/gudang.rs`. Handler ini untuk petugas gudang:

```rust
use laravel::auth::Auth;
use laravel::prelude::*;
use laravel::view::View;
use serde::{Deserialize, Serialize};

use crate::models::{Product, StockMovement, User};

#[derive(Deserialize)]
pub struct ReceiveStockRequest {
    pub product_id: i64,
    #[validate(min(1))]
    pub quantity: i64,
    pub note: Option<String>,
}

#[derive(Deserialize)]
pub struct SendToEtalaseRequest {
    pub product_id: i64,
    #[validate(min(1))]
    pub quantity: i64,
}

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .order_by(Product::name.asc())
        .get()
        .await?;

    Ok(view("gudang.index", data! {
        title => "Gudang — Stok",
        products,
    }))
}

pub async fn receive(
    auth: Auth<User>,
    Valid(input): Valid<ReceiveStockRequest>,
) -> laravel::Result<Redirect> {
    let Some(mut product) = Product::query()
        .filter(Product::id.eq(input.product_id))
        .first()
        .await?
    else {
        return Ok(Redirect::back().with_error("product", "Produk tidak ditemukan."));
    };

    let now = laravel::now();
    let user_id = auth.user().await?.map(|u| u.id);

    // Tambah stok gudang
    product.stock_gudang += input.quantity;
    product.updated_at = now;
    product.save().await?;

    // Catat pergerakan
    let movement = StockMovement {
        id: 0,
        product_id: product.id,
        r#type: "in".into(),
        quantity: input.quantity,
        from_location: None,
        to_location: Some("gudang".into()),
        note: input.note,
        user_id,
        created_at: now,
    };
    movement.save().await?;

    Ok(Redirect::to("/gudang").with_message(format!(
        "Stok gudang {} bertambah {}.",
        product.name, input.quantity
    )))
}

pub async fn send_to_etalase(
    auth: Auth<User>,
    Valid(input): Valid<SendToEtalaseRequest>,
) -> laravel::Result<Redirect> {
    let Some(mut product) = Product::query()
        .filter(Product::id.eq(input.product_id))
        .first()
        .await?
    else {
        return Ok(Redirect::back().with_error("product", "Produk tidak ditemukan."));
    };

    if product.stock_gudang < input.quantity {
        return Ok(Redirect::back().with_error(
            "quantity",
            format!("Stok gudang tidak cukup. Tersedia: {}.", product.stock_gudang),
        ));
    }

    let now = laravel::now();
    let user_id = auth.user().await?.map(|u| u.id);

    // Kurangi gudang, tambah etalase
    product.stock_gudang -= input.quantity;
    product.stock_etalase += input.quantity;
    product.updated_at = now;
    product.save().await?;

    // Catat pergerakan
    let movement = StockMovement {
        id: 0,
        product_id: product.id,
        r#type: "move".into(),
        quantity: input.quantity,
        from_location: Some("gudang".into()),
        to_location: Some("etalase".into()),
        note: None,
        user_id,
        created_at: now,
    };
    movement.save().await?;

    Ok(Redirect::to("/gudang").with_message(format!(
        "{} item {} dikirim ke etalase.",
        input.quantity, product.name
    )))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `receive` — barang masuk dari supplier

Ini menangani barang yang datang dari supplier. Alurnya:

1. Cari produk — kalau tidak ada, redirect dengan error.
2. Tambah `stock_gudang`.
3. Simpan produk.
4. Catat `StockMovement` dengan `type: "in"`, `to_location: "gudang"`.
5. Redirect dengan pesan sukses.

### 2. `send_to_etalase` — pindah gudang → etalase

Ini menangani perpindahan stok dari gudang ke etalase. Alurnya:

1. Cari produk.
2. **Cek stok gudang cukup** — kalau tidak, redirect dengan error yang menyebutkan jumlah tersedia.
3. Kurangi `stock_gudang`, tambah `stock_etalase`.
4. Simpan produk.
5. Catat `StockMovement` dengan `type: "move"`, `from_location: "gudang"`, `to_location: "etalase"`.
6. Redirect dengan pesan sukses.

### 3. Pengecekan stok — **sebelum** modifikasi

```rust
if product.stock_gudang < input.quantity {
    return Ok(Redirect::back().with_error(...));
}
```

Pengecekan dilakukan **sebelum** `product.stock_gudang -= input.quantity`. Kalau tidak cukup, kita tidak mengurangi apa pun — tidak ada stok negatif.

Ini berbeda dari pendekatan di Bab 9 (`.max(0)` pada penjualan). Di sini kita **menolak** operasi kalau stok tidak cukup, bukan memaksa jadi 0. Ini lebih benar secara bisnis: mengirim 10 item padahal hanya ada 5 bukan operasi yang valid.

### 4. `format!` dalam pesan error

Pesan error menyebutkan jumlah tersedia:

```rust
format!("Stok gudang tidak cukup. Tersedia: {}.", product.stock_gudang)
```

Pengguna tahu berapa yang bisa dikirim — bukan hanya "tidak cukup".

### 5. `Auth<User>` — untuk `user_id`

Setiap pergerakan stok mencatat siapa yang melakukannya. `auth.user().await?` mengembalikan `Option<User>` — `Some(user)` kalau login, `None` kalau tidak. `.map(|u| u.id)` mengambil id-nya. Ini `Option<i64>` di `StockMovement.user_id`.

---

## 🧩 Handler — `etalase` (Penata Barang)

Buat file `src/http/handlers/etalase.rs`. Handler ini untuk penata barang:

```rust
use laravel::auth::Auth;
use laravel::prelude::*;
use laravel::view::View;
use serde::Deserialize;

use crate::models::{Product, StockMovement, User};

#[derive(Deserialize)]
pub struct AdjustStockRequest {
    pub product_id: i64,
    #[validate(min(1))]
    pub quantity: i64,
    pub location: String, // "etalase" atau "gudang"
    pub note: Option<String>,
}

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .order_by(Product::name.asc())
        .get()
        .await?;

    Ok(view("etalase.index", data! {
        title => "Etalase — Stok",
        products,
    }))
}

pub async fn adjust(
    auth: Auth<User>,
    Valid(input): Valid<AdjustStockRequest>,
) -> laravel::Result<Redirect> {
    // Validasi lokasi
    if input.location != "etalase" && input.location != "gudang" {
        return Ok(Redirect::back().with_error("location", "Lokasi tidak valid."));
    }

    let Some(mut product) = Product::query()
        .filter(Product::id.eq(input.product_id))
        .first()
        .await?
    else {
        return Ok(Redirect::back().with_error("product", "Produk tidak ditemukan."));
    };

    // Cek stok di lokasi yang dipilih cukup
    let available = if input.location == "etalase" {
        product.stock_etalase
    } else {
        product.stock_gudang
    };

    if available < input.quantity {
        return Ok(Redirect::back().with_error(
            "quantity",
            format!("Stok di {} tidak cukup. Tersedia: {}.", input.location, available),
        ));
    }

    let now = laravel::now();
    let user_id = auth.user().await?.map(|u| u.id);

    // Kurangi stok di lokasi yang dipilih
    if input.location == "etalase" {
        product.stock_etalase -= input.quantity;
    } else {
        product.stock_gudang -= input.quantity;
    }
    product.updated_at = now;
    product.save().await?;

    // Catat pergerakan
    let movement = StockMovement {
        id: 0,
        product_id: product.id,
        r#type: "adjustment".into(),
        quantity: input.quantity,
        from_location: Some(input.location),
        to_location: None,
        note: input.note.or(Some("Penyesuaian stok".into())),
        user_id,
        created_at: now,
    };
    movement.save().await?;

    Ok(Redirect::to("/etalase").with_message(format!(
        "Penyesuaian {} item {} berhasil dicatat.",
        input.quantity, product.name
    )))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `adjust` — penyesuaian stok manual

Penata barang bisa mencatat barang **keluar** dari stok — karena rusak, kadaluarsa, hilang, atau ditarik kembali ke gudang. Operasi ini **hanya mengurangi** stok, tidak menambah. Untuk menambah, gunakan `gudang::receive` atau `gudang::send_to_etalase`.

Kenapa hanya mengurangi? Karena menambah stok secara manual adalah operasi **gudang** — barang masuk dari supplier. Penata barang hanya berhak mengurangi etalase (menarik barang rusak, misalnya).

### 2. `location` — validasi nilai

`location` di request bisa `"etalase"` atau `"gudang"`. Pengecekan:

```rust
if input.location != "etalase" && input.location != "gudang" {
    return Ok(Redirect::back().with_error("location", "Lokasi tidak valid."));
}
```

Tanpa pengecekan ini, kalau request mengirim `"location": "langit"`, kode di bawah akan memilih cabang `else` — mengurangi `stock_gudang` — tanpa disadari. Validasi eksplisit mencegah nilai salah.

### 3. Pesan error menyebutkan lokasi

Pesan error menyebut lokasi yang relevan — "Stok di etalase tidak cukup" atau "Stok di gudang tidak cukup". Pengguna tahu di mana masalahnya.

### 4. `note` default

Kalau `note` kosong, dipakai `"Penyesuaian stok"`. Ini memastikan setiap pergerakan **punya catatan** — tidak ada catatan `None` di database.

---

## 🧩 Handler — `stock_history`

Buat file `src/http/handlers/stock_history.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

use crate::models::StockMovement;

#[derive(Serialize)]
struct StockMovementRow {
    id: i64,
    product_id: i64,
    r#type: String,
    quantity: i64,
    from_location: Option<String>,
    to_location: Option<String>,
    note: Option<String>,
    user_id: Option<i64>,
    created_at: String,
}

pub async fn index() -> laravel::Result<View> {
    let movements = StockMovement::query()
        .order_by(StockMovement::id.desc())
        .limit(100)
        .get()
        .await?;

    let rows: Vec<StockMovementRow> = movements
        .into_iter()
        .map(|m| StockMovementRow {
            id: m.id,
            product_id: m.product_id,
            r#type: m.r#type,
            quantity: m.quantity,
            from_location: m.from_location,
            to_location: m.to_location,
            note: m.note,
            user_id: m.user_id,
            created_at: m.created_at.format("%Y-%m-%d %H:%M"),
        })
        .collect();

    Ok(view("stock_history.index", data! {
        title => "Riwayat Pergerakan Stok",
        movements => rows,
    }))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `limit(100)` — batas

Riwayat bisa sangat panjang. Di base, ambil 100 terbaru. Kalau nanti perlu riwayat lebih banyak, bisa ditambah pagination (seperti Bab 4).

### 2. `StockMovementRow` — `created_at` sebagai string

`created_at` di `StockMovement` adalah `Timestamp`. Di `StockMovementRow`, ia sudah diformat jadi string `YYYY-MM-DD HH:MM` sebelum dikirim ke view. Ini menyederhanakan template — tidak perlu format lagi di MiniJinja.

### 3. `type` di template — `movement.r#type` vs `movement.type`

Di Rust, field-nya `r#type`. Tapi saat **serialize** — seperti yang dilakukan framework saat mengirim ke template — `r#type` di-serialize sebagai `type` (raw identifier hanya berlaku di sisi Rust). Di template MiniJinja, aksesnya `{{ movement.type }}`.

> **Catatan:** tergantung library serialisasi yang dipakai, nama di template bisa `type` atau `r#type`. Kalau template error `undefined`, coba:
> - `{{ movement.type }}`
> - `{{ movement["type"] }}`
> - `{{ movement.r#type }}` (tidak valid di MiniJinja)
>
> Cek dengan `{{ movement }}` untuk melihat struktur JSON-nya.

---

## 🎨 View — `resources/views/gudang/index.html`

Buat file `resources/views/gudang/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if message %}
<div class="mb-4 rounded bg-green-50 p-3 text-sm text-green-700">{{ message }}</div>
{% endif %}
{% if error %}
<div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
{% endif %}

<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">SKU</th>
                <th class="px-4 py-3">Nama</th>
                <th class="px-4 py-3 text-right">Gudang</th>
                <th class="px-4 py-3 text-right">Etalase</th>
                <th class="px-4 py-3">Aksi</th>
            </tr>
        </thead>
        <tbody>
            {% for product in products %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 font-mono text-xs">{{ product.sku }}</td>
                <td class="px-4 py-3 font-medium">{{ product.name }}</td>
                <td class="px-4 py-3 text-right">{{ product.stock_gudang }}</td>
                <td class="px-4 py-3 text-right">{{ product.stock_etalase }}</td>
                <td class="px-4 py-3">
                    <details class="text-xs">
                        <summary class="cursor-pointer text-slate-600 hover:text-slate-900">
                            Barang Masuk
                        </summary>
                        <form method="POST" action="{{ route('gudang::receive') }}" class="mt-2 flex gap-2">
                            <input type="hidden" name="product_id" value="{{ product.id }}">
                            <input type="number" name="quantity" min="1" required placeholder="Qty"
                                   class="w-16 rounded border px-2 py-1">
                            <input type="text" name="note" placeholder="No. surat jalan"
                                   class="flex-1 rounded border px-2 py-1">
                            <button type="submit" class="rounded bg-slate-900 px-3 py-1 text-white hover:bg-slate-700">
                                +
                            </button>
                        </form>
                    </details>
                    <details class="text-xs mt-2">
                        <summary class="cursor-pointer text-slate-600 hover:text-slate-900">
                            Kirim ke Etalase
                        </summary>
                        <form method="POST" action="{{ route('gudang::send_to_etalase') }}" class="mt-2 flex gap-2">
                            <input type="hidden" name="product_id" value="{{ product.id }}">
                            <input type="number" name="quantity" min="1" required placeholder="Qty"
                                   class="w-16 rounded border px-2 py-1">
                            <button type="submit" class="rounded bg-slate-900 px-3 py-1 text-white hover:bg-slate-700">
                                Kirim
                            </button>
                        </form>
                    </details>
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. `<details>` — toggle tanpa JavaScript

`<details>`/`<summary>` adalah elemen HTML native yang membuka/menutup konten saat diklik — tanpa perlu JavaScript. Cocok untuk form yang jarang dipakai.

### 2. Dua `<details>` per baris

Baris tabel punya dua toggle: "Barang Masuk" dan "Kirim ke Etalase". Masing-masing membuka form sendiri. Ini menjaga tabel tetap ringkas — form hanya muncul saat dibutuhkan.

### 3. Form "Barang Masuk" — `note` opsional

Field `note` adalah input teks biasa — pengguna bisa mengisi nomor surat jalan atau mengosongkannya. Handler akan menyimpan `None` kalau kosong.

### 4. `{{ route('gudang::receive') }}` dan `{{ route('gudang::send_to_etalase') }}`

Route tersebut didaftarkan di `routes/web.rs` dengan handler `gudang::receive` dan `gudang::send_to_etalase` (lihat Update Route).

---

## 🎨 View — `resources/views/etalase/index.html`

Buat file `resources/views/etalase/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if message %}
<div class="mb-4 rounded bg-green-50 p-3 text-sm text-green-700">{{ message }}</div>
{% endif %}
{% if error %}
<div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
{% endif %}

<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">SKU</th>
                <th class="px-4 py-3">Nama</th>
                <th class="px-4 py-3 text-right">Gudang</th>
                <th class="px-4 py-3 text-right">Etalase</th>
                <th class="px-4 py-3">Aksi</th>
            </tr>
        </thead>
        <tbody>
            {% for product in products %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 font-mono text-xs">{{ product.sku }}</td>
                <td class="px-4 py-3 font-medium">{{ product.name }}</td>
                <td class="px-4 py-3 text-right text-slate-500">{{ product.stock_gudang }}</td>
                <td class="px-4 py-3 text-right font-semibold">{{ product.stock_etalase }}</td>
                <td class="px-4 py-3">
                    <details class="text-xs">
                        <summary class="cursor-pointer text-red-600 hover:text-red-800">
                            Catat Penarikan
                        </summary>
                        <form method="POST" action="{{ route('etalase::adjust') }}" class="mt-2 space-y-2">
                            <input type="hidden" name="product_id" value="{{ product.id }}">
                            <div class="flex gap-2">
                                <select name="location" required class="rounded border px-2 py-1">
                                    <option value="etalase">Etalase</option>
                                    <option value="gudang">Gudang</option>
                                </select>
                                <input type="number" name="quantity" min="1" required placeholder="Qty"
                                       class="w-16 rounded border px-2 py-1">
                            </div>
                            <input type="text" name="note" placeholder="Alasan (rusak, kadaluarsa, dll)"
                                   class="w-full rounded border px-2 py-1">
                            <button type="submit" class="rounded bg-red-600 px-3 py-1 text-white hover:bg-red-800">
                                Catat
                            </button>
                        </form>
                    </details>
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. `stock_etalase` ditonjolkan

`text-right font-semibold` membuat angka etalase lebih menonjol dari `stock_gudang` — karena penata barang bekerja di etalase.

### 2. Tombol "Catat Penarikan" berwarna merah

Penarikan stok adalah operasi **pengurangan** — warna merah memberi isyarat bahwa ini mengurangi aset. Kebalikan dari form barang masuk di halaman gudang yang memakai tombol hitam.

### 3. `select location` — pilihan lokasi

Penata barang bisa menarik dari etalase atau gudang. Dropdown dengan dua pilihan.

### 4. `note` — alasan wajib secara UX

Meskipun tidak `required` di HTML, field ini sebaiknya diisi — untuk audit. Kalau kosong, handler akan mengisi default `"Penyesuaian stok"`.

---

## 🎨 View — `resources/views/stock_history/index.html`

Buat file `resources/views/stock_history/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">Waktu</th>
                <th class="px-4 py-3">Produk</th>
                <th class="px-4 py-3">Tipe</th>
                <th class="px-4 py-3 text-right">Qty</th>
                <th class="px-4 py-3">Dari → Ke</th>
                <th class="px-4 py-3">Catatan</th>
            </tr>
        </thead>
        <tbody>
            {% for m in movements %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 text-xs text-slate-600">{{ m.created_at }}</td>
                <td class="px-4 py-3 font-mono text-xs">#{{ m.product_id }}</td>
                <td class="px-4 py-3">
                    {% if m.type == "in" %}
                        <span class="rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">Masuk</span>
                    {% elif m.type == "move" %}
                        <span class="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-700">Pindah</span>
                    {% elif m.type == "sale" %}
                        <span class="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">Terjual</span>
                    {% elif m.type == "adjustment" %}
                        <span class="rounded bg-red-100 px-2 py-0.5 text-xs text-red-700">Penyesuaian</span>
                    {% else %}
                        <span class="text-xs text-slate-400">{{ m.type }}</span>
                    {% endif %}
                </td>
                <td class="px-4 py-3 text-right">{{ m.quantity }}</td>
                <td class="px-4 py-3 text-xs text-slate-600">
                    {{ m.from_location or "—" }} → {{ m.to_location or "—" }}
                </td>
                <td class="px-4 py-3 text-xs text-slate-500">{{ m.note or "" }}</td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Badge warna berdasarkan tipe

Setiap tipe pergerakan punya badge warna sendiri — hijau untuk masuk, biru untuk pindah, abu-abu untuk terjual, merah untuk penyesuaian. Ini membuat riwayat mudah dipindai secara visual.

### 2. `{% elif %}` — MiniJinja mendukung

MiniJinja mendukung `{% if ... %}{% elif ... %}{% else %}{% endif %}`.

### 3. `m.type` — akses field `r#type` di template

Kalau template error di `m.type`, coba `m["type"]`. Seperti dijelaskan di handler `stock_history`.

### 4. `{{ m.from_location or "—" }}`

Untuk `None`, tampilkan em-dash `—` sebagai penanda "tidak ada".

---

## 🧩 Update Handler `kasir` — Kurangi `stock_etalase`

Ini perubahan penting. Di Bab 9, kasir mengurangi `product.stock`. Sekarang `stock` sudah tidak ada di struct — harus `stock_etalase`.

Buka `src/http/handlers/kasir.rs` dan ubah bagian pengurangan stok:

```rust
// Di dalam `store_order`, di loop untuk setiap item keranjang:

// Kurangi stok etalase
if let Some(mut product) = Product::query()
    .filter(Product::id.eq(item.product_id))
    .first()
    .await?
{
    if product.stock_etalase < item.quantity {
        // Stok tidak cukup — tolak transaksi
        return Ok(Redirect::to("/kasir/checkout")
            .with_error("stock", format!("Stok etalase {} tidak cukup. Tersedia: {}.", product.name, product.stock_etalase)));
    }

    product.stock_etalase -= item.quantity;
    product.updated_at = now;
    product.save().await?;

    // Catat pergerakan stok
    let movement = StockMovement {
        id: 0,
        product_id: product.id,
        r#type: "sale".into(),
        quantity: item.quantity,
        from_location: Some("etalase".into()),
        to_location: None,
        note: Some(format!("Order {}", saved_order.order_number)),
        user_id: kasir_id,
        created_at: now,
    };
    movement.save().await?;
}
```

Perhatikan:

### 1. Cek stok sebelum kurangi

Jika `stock_etalase < item.quantity`, transaksi ditolak. Ini berbeda dari pendekatan `.max(0)` di Bab 9 — sekarang tolak, bukan paksa 0.

### 2. Catat pergerakan `sale`

Setiap penjualan menghasilkan `StockMovement` dengan `type: "sale"`, `from_location: "etalase"`, dan `note` berisi nomor order — sehingga bisa dilacak kembali ke order tertentu.

### 3. Import `StockMovement` di `kasir.rs`

Tambahkan di bagian `use`:

```rust
use crate::models::{Order, OrderItem, Product, StockMovement};
```

### 4. Perhitungan `order_number` di `store_order`

Kode dari Bab 9 masih valid — tidak ada perubahan di `order_number` generation.

### 5. Rekomendasi: tambahkan `transaction`

Untuk produksi, seluruh operasi `store_order` (simpan order, simpan item, kurangi stok, simpan movement) harus dibungkus **transaction database** — kalau salah satu gagal, semuanya di-rollback. Kalau tidak ada transaction, kegagalan di tengah bisa membuat data tidak konsisten (misalnya order sudah tersimpan, tapi stok tidak berkurang).

Framework `laravel-rust` biasanya punya `database::transaction(async { ... }).await?`. Ini topik yang layak dibahas di lampiran atau bab tersendiri — untuk base, kita biarkan dulu.

---

## 🧩 Update Handler `products::index` — Tampilkan Stok Etalase

Katalog publik menampilkan produk yang tersedia. Sekarang stok ada di dua tempat — katalog sebaiknya menampilkan **stok etalase** (yang bisa dijual), bukan stok gudang.

Ubah `resources/views/products/index.html`:

```html
<!-- Di dalam kartu produk, setelah harga: -->
<p class="mt-1 text-xs text-slate-400">
    Stok: {{ product.stock_etalase }}
</p>
```

Dan di `products/show.html`:

```html
<p class="text-sm text-slate-600">
    Stok tersedia: <strong>{{ product.stock_etalase }}</strong>
</p>
```

Stok gudang **tidak ditampilkan** ke publik — itu informasi internal.

> **Catatan:** kalau ingin menyembunyikan produk yang stok etalasenya 0 dari katalog, tambahkan filter di `products::index`:
> ```rust
> .filter(Product::stock_etalase.gt(0))
> ```
> Untuk base, produk dengan stok 0 tetap ditampilkan dengan label "Stok habis". Filter bisa ditambahkan kalau perlu.

---

## 🧩 Update Handler `admin_products` — Stok Gudang dan Etalase

Form CRUD produk di Bab 8 mengelola `stock`. Sekarang `stock` sudah tidak ada — harus dua kolom baru.

Ubah `src/http/requests/product.rs`:

```rust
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
    pub stock_gudang: i64,
}

#[derive(Deserialize, Serialize)]
pub struct UpdateProduct {
    // ... field yang sama, dengan stock_gudang
    #[validate(required, min(0))]
    pub stock_gudang: i64,
}
```

Perhatikan: **hanya `stock_gudang`** yang bisa diedit lewat form CRUD produk. `stock_etalase` tidak boleh diubah dari form admin — itu wewenang gudang dan penata barang lewat halaman `/gudang` dan `/etalase`.

Ini keputusan desain: **setiap role punya wewenang atas stoknya sendiri**.

- Admin/editor mengatur **produk** (harga, nama, kategori) + stok gudang awal.
- Petugas gudang mengatur **gudang** (barang masuk, kirim ke etalase).
- Penata barang mengatur **etalase** (penarikan barang rusak, dll).
- Kasir **mengurangi** etalase saat penjualan.

Kalau admin perlu mengubah `stock_etalase`, itu dilakukan lewat halaman etalase — atau dengan menambah fitur "reset etalase" di bab lanjutan.

Ubah `src/http/handlers/admin_products.rs`:

```rust
// Di `index` — AdminProductRow sekarang punya dua field stok

#[derive(Serialize)]
struct AdminProductRow {
    id: i64,
    sku: String,
    name: String,
    category: Option<String>,
    price: i64,
    stock_gudang: i64,
    stock_etalase: i64,
    is_published: bool,
}

// Di `store` — hanya stock_gudang dari input
let product = Product {
    id: 0,
    sku: input.sku,
    name: input.name,
    category: input.category,
    price: input.price,
    member_price: input.member_price,
    stock_gudang: input.stock_gudang,
    stock_etalase: 0,  // Produk baru mulai dengan etalase kosong
    published_at: None,
    created_at: now,
    updated_at: now,
};

// Di `update` — sama, hanya stock_gudang
updated.stock_gudang = input.stock_gudang;
```

Perhatikan: produk baru mulai dengan `stock_etalase: 0`. Petugas gudang yang akan mengirim ke etalase setelah produk siap.

Update view `admin/products/index.html` untuk menampilkan dua kolom stok:

```html
<th class="px-4 py-3 text-right">Gudang</th>
<th class="px-4 py-3 text-right">Etalase</th>
<!-- ... di baris: -->
<td class="px-4 py-3 text-right">{{ product.stock_gudang }}</td>
<td class="px-4 py-3 text-right">{{ product.stock_etalase }}</td>
```

Update `admin/products/create.html` dan `edit.html`:

```html
<div>
    <label class="block text-sm font-medium">Stok Gudang</label>
    <input type="number" name="stock_gudang" required min="0"
           value="{{ old.stock_gudang or product.stock_gudang or 0 }}"
           class="mt-1 w-full rounded border px-3 py-2">
    <p class="mt-1 text-xs text-slate-500">
        Stok etalase dikelola melalui halaman Gudang dan Etalase.
    </p>
</div>
```

---

## 🧩 Update Route — `src/routes/web.rs`

Tambahkan grup `/gudang`, `/etalase`, dan `/stok`:

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{
    admin, admin_products, auth, dashboard, etalase, gudang, kasir, products,
    published_products, register, stock_history,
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

        // Halaman kasir
        route
            .prefix("/kasir")
            .middleware(require_role(&["kasir", "admin"]))
            .group(|route| {
                route.get("/", kasir::index);
                route.post("/add", kasir::add_to_cart);
                route.post("/update-quantity", kasir::update_quantity);
                route.post("/remove/{product_id}", kasir::remove_from_cart);
                route.get("/checkout", kasir::checkout);
                route.post("/checkout", kasir::store_order);
                route.get("/struk/{order}", kasir::show_receipt);
            });

        // Halaman gudang
        route
            .prefix("/gudang")
            .middleware(require_role(&["gudang", "admin"]))
            .group(|route| {
                route.get("/", gudang::index);
                route.post("/receive", gudang::receive);
                route.post("/send-to-etalase", gudang::send_to_etalase);
            });

        // Halaman etalase (penata barang)
        route
            .prefix("/etalase")
            .middleware(require_role(&["penata_barang", "admin"]))
            .group(|route| {
                route.get("/", etalase::index);
                route.post("/adjust", etalase::adjust);
            });

        // Riwayat pergerakan stok (gudang, penata, admin)
        route
            .prefix("/stok")
            .middleware(require_role(&["gudang", "penata_barang", "admin"]))
            .group(|route| {
                route.get("/riwayat", stock_history::index);
            });
    });
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Grup role untuk `/stok/riwayat`

Riwayat pergerakan stok bisa dilihat oleh **tiga role**: gudang, penata_barang, dan admin. Ini masuk akal — ketiganya berkepentingan dengan pergerakan stok. Kasir dan editor tidak.

### 2. Admin ada di semua grup

Admin selalu masuk dalam daftar role — karena admin bisa melakukan apa saja. Ini konsisten dengan Bab 6: admin punya akses penuh.

### 3. Role baru: `gudang` dan `penata_barang`

Ditambahkan ke sistem role di Bab ini. Nanti di Bab 11 akan ada role `kurir`.

### 4. `/etalase` dengan role `penata_barang`

Nama role `penata_barang` (snake_case) — sesuai dengan nama di `UserSeeder`. Pastikan konsisten antara seeder, handler, dan route.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

### Skenario pengujian

Login sebagai **petugas gudang** (`gudang@tokogrosir.test` / `password`):

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/gudang` | Tabel produk dengan stok gudang & etalase |
| Klik "Barang Masuk" pada beras, isi qty 20, note "SJ-001" | Stok gudang bertambah 20, pesan sukses |
| Klik "Kirim ke Etalase" pada beras, isi qty 5 | Stok gudang -5, etalase +5 |
| Coba kirim ke etalase qty 100 (melebihi stok gudang) | Error "Stok gudang tidak cukup" |
| Buka `/stok/riwayat` | Dua pergerakan tercatat — `in` dan `move` |

Login sebagai **penata barang** (`etalase@tokogrosir.test` / `password`):

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/etalase` | Tabel produk dengan stok |
| Catat penarikan etalase qty 2, note "Rusak" | Stok etalase -2, pesan sukses |
| Catat penarikan qty 100 (melebihi stok) | Error "Stok etalase tidak cukup" |
| Coba akses `/gudang` | **403** — penata barang bukan role gudang |

Login sebagai **kasir**:

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/kasir`, tambah beras qty 3, checkout, simpan | Transaksi berhasil |
| Cek stok etalase beras | Berkurang 3 dari sebelumnya |
| Coba jual beras qty 100 (melebihi etalase) | Error "Stok etalase tidak cukup" |
| Buka `/stok/riwayat` | Tercatat pergerakan `sale` dengan note "Order POS-..." |

Login sebagai **admin**:

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/admin/products`, edit beras | Form edit menampilkan stok gudang (bukan etalase) |
| Ubah stok gudang jadi 100, simpan | Stok gudang berubah, etalase tetap |
| Buka `/gudang`, `/etalase`, `/stok/riwayat` | Semua bisa diakses (admin) |

### Kalau ada error

- **`no field stock on Product`** → kode lama masih memakai `product.stock`. Cari dan ganti semua jadi `stock_gudang` atau `stock_etalase`.
- **`no StockMovement in models`** → `pub mod stock_movement;` belum ditambahkan di `src/models/mod.rs`.
- **`schema.statement` tidak ada** → method untuk SQL mentah mungkin bernama lain (`raw`, `execute`). Cek dokumentasi.
- **`StockMovement::created_at.format` tidak ada** → format manual atau cek API `Timestamp`.
- **`movement.type` di template error** → coba `movement["type"]`. Seperti dijelaskan di handler `stock_history`.
- **`role` di seeder tidak cocok dengan `require_role`** → pastikan string role konsisten: `"gudang"`, `"penata_barang"`. Bukan `"Gudang"` atau `"penata-barang"`.
- **Stok tidak berkurang setelah penjualan** → cek apakah handler `kasir::store_order` sudah diubah ke `stock_etalase`. Cek apakah loop per item benar-benar jalan.

---

## 🗓️ Perintah Harian (Bab 10)

```bash
cargo check
cargo run
laravel migrate
laravel db:seed --class=UserSeeder
laravel db:seed --class=ProductSeeder
laravel route:list
```

Inspeksi stok dan pergerakan:

```bash
sqlite3 storage/app/database.sqlite "SELECT sku, name, stock_gudang, stock_etalase FROM products;"
sqlite3 storage/app/database.sqlite "SELECT id, product_id, type, quantity, from_location, to_location, note FROM stock_movements ORDER BY id DESC LIMIT 20;"
```

---

## ✅ Ringkasan Bab 10

Di akhir bab ini:

- Kolom `stock_gudang` dan `stock_etalase` ada di `products`.
- Kolom `stock` lama masih ada di database tapi tidak dipakai — sudah dihapus dari struct `Product`.
- Tabel `stock_movements` mencatat setiap pergerakan stok: `in`, `move`, `sale`, `adjustment`.
- Model `StockMovement` (dengan `r#type`) didefinisikan dan didaftarkan.
- Role `gudang` dan `penata_barang` ditambahkan ke `UserSeeder`.
- Handler `gudang::index`, `gudang::receive`, `gudang::send_to_etalase`.
- Handler `etalase::index`, `etalase::adjust`.
- Handler `stock_history::index`.
- Handler `kasir::store_order` diubah: kurangi `stock_etalase`, catat `sale` movement, tolak transaksi kalau stok etalase tidak cukup.
- Handler `admin_products` diubah: form mengelola `stock_gudang` saja; `stock_etalase` tidak lewat admin form.
- Katalog publik menampilkan `stock_etalase` (stok yang bisa dijual), bukan stok gudang.
- Route `/gudang`, `/etalase`, `/stok/riwayat` dilindungi role yang sesuai.

Aturan yang sudah berlaku dan akan terus dipakai:

- **Stok terpisah: gudang vs etalase.** Jangan pernah mencampur keduanya — setiap operasi harus jelas menyentuh yang mana.
- **Setiap pergerakan stok dicatat di `stock_movements`.** Tidak ada perubahan stok tanpa catatan.
- **Operasi stok: cek dulu, baru modifikasi.** Kalau tidak cukup, tolak — jangan dipaksa 0.
- **Role memegang wewenang stok masing-masing.** Gudang mengatur gudang, penata mengatur etalase, kasir menjual dari etalase, admin mengawasi semuanya.
- **Penjualan mengurangi etalase, bukan gudang.** Kalau etalase kosong tapi gudang penuh, kasir tidak bisa menjual — petugas harus mengirim ke etalase dulu.
- **Setiap `StockMovement` punya `note` default** — tidak ada catatan kosong yang membingungkan saat audit.
- **`StockMovement` tidak punya `updated_at`.** Sekali tercatat, tidak berubah — pola ledger.
- **Form admin hanya mengelola `stock_gudang`.** `stock_etalase` diatur lewat halaman khusus.

Yang **belum** ada dan menjadi bagian dari bab terakhir rencana:

- **Pesanan online + kurir** (Bab 11) — pelanggan memesan dari rumah, kurir mengantar. Ini melibatkan `Order` dengan `type: "online"`, role `kurir`, dan alur status pengiriman.
- **Laporan penjualan** — daftar order, total per hari/bulan, produk terlaris.
- **Pembatalan dan retur** — transaksi yang sudah tersimpan belum bisa diubah, dan stok belum dikembalikan.
- **Transaksi database** untuk `store_order` — pembungkusan agar semua operasi atomik.
- **Pagination riwayat stok** — untuk saat ini dibatasi 100 terbaru.
- **Filter riwayat** — berdasarkan produk, tipe, atau tanggal.

Bab 10 adalah **bab terakhir dari fondasi toko grosir**. Setelah ini, seluruh siklus barang telah tercatat:

```
Supplier → Gudang → Etalase → Kasir → Pembeli
              ↓         ↓
           Movement  Movement
           (in)      (sale)
```

Bab berikutnya, [`11-pesanan-online-kurir.md`](./11-pesanan-online-kurir.md), membuka jalur **penjualan online**: pelanggan memesan dari rumah, kurir mengantar. Setelah bab itu, toko grosir punya dua jalur penjualan — kasir langsung dan pesanan online.

---
###### [← Sebelumnya: 09 — Kasir POS](./09-kasir-pos.md) | [Daftar Isi](./README.md) | [Lanjut ke 11: Pesanan Online & Kurir →](./11-pesanan-online-kurir.md)