# Bab 10 — Stok Gudang & Etalase

###### [← Sebelumnya: 09 — Kasir POS](./09-kasir-pos.md) | [Daftar Isi](./README.md) | [Lanjut ke 11: Pesanan Online & Kurir →](./11-pesanan-online-kurir.md)

---

## 🎯 Konteks

Pada Bab 9, produk hanya memiliki satu kolom stok. Dalam operasional toko grosir, stok gudang dan stok etalase memiliki fungsi berbeda: gudang menyimpan persediaan, sedangkan etalase menyimpan barang yang siap dijual.

Bab ini memisahkan dua lokasi stok dan membuat ledger `stock_movements` agar setiap barang masuk, pemindahan, penjualan, dan penyesuaian dapat ditelusuri.

## 🗄️ Migration — Pisahkan Stok

Buat migration:

~~~bash
laravel make:migration split_product_stock_locations
~~~

Gunakan `alter` untuk menambahkan stok gudang dan mengganti nama kolom lama `stock` menjadi `stock_etalase`. Dengan demikian nilai stok yang sudah ada tetap menjadi stok etalase:

~~~rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .alter("products", |table| {
            table.integer("stock_gudang").default(0);
            table.rename_column("stock", "stock_etalase");
        })
        .await
}
~~~

## 🧱 Update Model Product

Ubah model `Product`:

~~~rust
#[model]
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
~~~

Pertahankan import `model` dan `Timestamp` serta semua field yang sudah ada. Hapus field `stock` karena kolomnya telah diubah namanya oleh migration.

## 📜 Model StockMovement

Buat `src/models/stock_movement.rs`:

~~~rust
use laravel::model::model;
use laravel::time::Timestamp;

#[model]
pub struct StockMovement {
    pub id: i64,
    pub product_id: i64,
    pub r#type: String,
    pub quantity: i64,
    pub from_location: Option<String>,
    pub to_location: Option<String>,
    pub note: Option<String>,
    pub user_id: Option<u64>,
    pub created_at: Timestamp,
}
~~~

`r#type` memakai raw identifier Rust karena `type` adalah keyword. Model ini sengaja tidak memiliki `updated_at`: catatan pergerakan adalah ledger, bukan record yang diedit berulang kali.

Tambahkan modul dan re-export pada `src/models/mod.rs`:

~~~rust
pub mod stock_movement;
pub use stock_movement::StockMovement;
~~~

## 🗄️ Migration StockMovement

Buat migration:

~~~bash
laravel make:migration create_stock_movements_table
~~~

~~~rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("stock_movements", |table| {
            table.id();
            table.foreign_id("product_id").constrained().cascade_on_delete();
            table.string("type");
            table.integer("quantity");
            table.string("from_location").nullable();
            table.string("to_location").nullable();
            table.text("note").nullable();
            table.foreign_id("user_id").nullable().references("users").null_on_delete();
            table.timestamp("created_at");
        })
        .await
}
~~~

Kolom `product_id` dan `user_id` memakai foreign key. Jika produk dihapus, riwayat pergerakan produk ikut terhapus karena `cascade_on_delete` pada contoh ini. Untuk sistem audit produksi, pertimbangkan kebijakan penghapusan yang lebih ketat—misalnya soft delete atau restrict—agar ledger historis tidak hilang.

## 📥 Barang Masuk dan Pemindahan ke Etalase

Buat `src/http/handlers/gudang.rs`. Dua operasi utama harus mengubah stok dan mencatat ledger dalam transaksi yang sama.

Input:

~~~rust
use laravel::db;
use laravel::model::{create, update};
use laravel::prelude::*;

use crate::models::{Product, StockMovement, User};

#[laravel::input]
#[validate(authenticated)]
pub struct StockInput {
    #[validate(required)]
    pub product_id: i64,
    #[validate(required, min_value(1))]
    pub quantity: i64,
    pub note: Option<String>,
}

pub async fn receive(
    auth: Auth<User>,
    Valid(input): Valid<StockInput>,
) -> laravel::Result<Redirect> {
    let user = auth.user().await?.ok_or_else(|| laravel::abort(401))?;

    db::transaction(async |_tx| {
        let Some(mut product) = Product::find(input.product_id).await? else {
            laravel::abort!(404);
        };

        update!(product { stock_gudang: product.stock_gudang + input.quantity }).await?;

        create!(StockMovement {
            product_id: product.id,
            r#type: "in",
            quantity: input.quantity,
            from_location: None::<String>,
            to_location: Some("gudang".into()),
            note: input.note.clone(),
            user_id: Some(user.id),
        })
        .await?;

        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}
~~~

Untuk `send_to_etalase`, validasi stok gudang sebelum mengurangi gudang dan menambah etalase. Di dalam transaksi yang sama:

~~~rust
update!(product {
    stock_gudang: product.stock_gudang - input.quantity,
    stock_etalase: product.stock_etalase + input.quantity,
}).await?;

create!(StockMovement {
    product_id: product.id,
    r#type: "move",
    quantity: input.quantity,
    from_location: Some("gudang".into()),
    to_location: Some("etalase".into()),
    note: input.note.clone(),
    user_id: Some(user.id),
}).await?;
~~~

Jangan menjalankan update stok dan insert ledger di luar transaksi yang sama. Jika salah satunya gagal, database harus membatalkan keduanya.

## 📉 Penjualan Mengurangi Stok Etalase

Kembali ke handler `kasir::store_order` dari Bab 9. Ubah pemeriksaan dan pengurangan stok dari `stock` menjadi `stock_etalase`. Saat transaksi disimpan:

1. Periksa `product.stock_etalase >= item.quantity`.
2. Kurangi `stock_etalase`.
3. Buat `StockMovement` bertipe `sale` dengan `from_location = Some("etalase")`.
4. Lakukan semuanya di dalam transaksi order yang sudah dibuat pada Bab 9.

Jangan mengurangi `stock_gudang` saat transaksi kasir. Jika stok etalase tidak cukup, kasir harus menolak transaksi; jangan memaksa stok menjadi nol menggunakan `max(0)`.

## 🧾 Riwayat Pergerakan Stok

Buat handler `stock_history::index`:

~~~rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::StockMovement;

pub async fn index() -> laravel::Result<View> {
    let movements = StockMovement::query()
        .order_by(StockMovement::id.desc())
        .limit(100)
        .get()
        .await?;

    Ok(view("stock_history.index", data! {
        title => "Riwayat Pergerakan Stok",
        movements,
    }))
}
~~~

Buat view `resources/views/stock_history/index.html` untuk menampilkan waktu, produk, tipe, jumlah, lokasi asal, lokasi tujuan, dan catatan. Gunakan `m.r#type` pada Rust; field hasil serialisasi tetap bernama `type` dalam template, sehingga dapat diakses sebagai `m.type` atau `m["type"]` jika parser template memerlukannya.

## 🧭 Route dan Role

Tambahkan route dengan middleware role:

~~~rust
route
    .prefix("/gudang")
    .middleware(Authenticate)
    .middleware(require_role(&["gudang", "admin"]))
    .group(|route| {
        route.get("/", gudang::index);
        route.post("/receive", gudang::receive);
        route.post("/send-to-etalase", gudang::send_to_etalase);
    });

route
    .prefix("/stok")
    .middleware(Authenticate)
    .middleware(require_role(&["gudang", "penata_barang", "admin"]))
    .group(|route| {
        route.get("/riwayat", stock_history::index);
    });
~~~

Buat handler dan route `etalase` tersendiri untuk penata barang. Pastikan route-role, data seeder, dan string role pada model `User` konsisten.

## 🚀 Verifikasi

~~~bash
laravel migrate
cargo check
laravel route:list
npm run dev
~~~

Uji alur berikut:

- Barang masuk menambah `stock_gudang` dan mencatat `in`.
- Pemindahan mengurangi `stock_gudang`, menambah `stock_etalase`, dan mencatat `move`.
- Penjualan mengurangi `stock_etalase` dan mencatat `sale`.
- Penyesuaian stok mencatat `adjustment`.
- Role yang tidak berhak menerima 403.

## 🧯 Catatan Jebakan

- **Field `stock` tidak ditemukan** — update seluruh handler/view ke `stock_gudang` atau `stock_etalase`.
- **Ledger tidak konsisten** — update stok dan insert `StockMovement` harus berada dalam transaksi yang sama.
- **Stok menjadi negatif** — periksa ketersediaan sebelum update.
- **Foreign key migration gagal** — pastikan tabel `products` dan `users` telah tersedia.
- **Riwayat stok menampilkan tipe salah** — field Rust ditulis `r#type`, sedangkan nama kolom database tetap `type`.

## ✅ Ringkasan Bab 10

Pada akhir bab ini, stok gudang dan etalase terpisah, penjualan menggunakan stok etalase, dan setiap pergerakan dicatat di `stock_movements`. Fondasi ini menyiapkan alur barang dari supplier ke gudang, etalase, lalu kasir.
