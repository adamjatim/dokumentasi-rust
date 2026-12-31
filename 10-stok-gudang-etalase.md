# Bab 10 — Stok Gudang & Etalase

###### [← Sebelumnya: 09 — Kasir POS](./09-kasir-pos.md) | [Daftar Isi](./README.md)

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
    pub member_discount: i64,
    #[default]
    pub stock_gudang: i64,
    pub stock_etalase: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Pertahankan import `model` dan `Timestamp` serta semua field yang sudah ada. Hapus field `stock` karena kolomnya telah diubah namanya oleh migration.

## 🧾 Model StockMovement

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
    pub user_id: Option<i64>,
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
            table.foreign_id("product_id").constrained().restrict_on_delete();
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

Kolom `product_id` dan `user_id` memakai foreign key. Produk yang memiliki riwayat pergerakan tidak dapat dihapus secara fisik. Unpublish produk yang sudah pernah digunakan dalam transaksi agar ledger historis tetap utuh.

## 📥 Handler Gudang

Buat `src/http/handlers/gudang.rs`:

~~~rust
use laravel::auth::Auth;
use laravel::model::{create, update};
use laravel::prelude::*;
use laravel::view::View;

use crate::models::{Product, StockMovement, User};

#[laravel::input]
#[validate(authenticated)]
pub struct StockInput {
    #[validate(required, min_value(1))]
    pub product_id: i64,
    #[validate(required, min_value(1))]
    pub quantity: i64,
    pub note: Option<String>,
}

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .order_by(Product::name.asc())
        .get()
        .await?;

    Ok(view("gudang.index", data! {
        title => "Stok Gudang",
        products,
    }))
}

pub async fn receive(
    auth: Auth<User>,
    Valid(input): Valid<StockInput>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    laravel::db::transaction_with_attempts(3, async |tx| {
        let Some(mut product) = Product::query()
            .filter(Product::id.eq(input.product_id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        update!(product {
            stock_gudang += input.quantity,
        })
        .await?;

        create!(StockMovement {
            product_id: product.id,
            r#type: "in",
            quantity: input.quantity,
            from_location: None::<String>,
            to_location: Some("gudang"),
            note: input.note.clone(),
            user_id: Some(user.id as i64),
            created_at: laravel::now(),
        })
        .await?;

        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}

pub async fn send_to_etalase(
    auth: Auth<User>,
    Valid(input): Valid<StockInput>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    laravel::db::transaction_with_attempts(3, async |tx| {
        let Some(mut product) = Product::find(input.product_id).await? else {
            laravel::abort!(404);
        };

        if product.stock_gudang < input.quantity {
            laravel::abort!(422, "Stok gudang tidak cukup.");
        }

        update!(product {
            stock_gudang -= input.quantity,
            stock_etalase += input.quantity,
        })
        .await?;

        create!(StockMovement {
            product_id: product.id,
            r#type: "move",
            quantity: input.quantity,
            from_location: Some("gudang"),
            to_location: Some("etalase"),
            note: input.note.clone(),
            user_id: Some(user.id as i64),
            created_at: laravel::now(),
        })
        .await?;

        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}
~~~

`receive` menambah stok gudang. `send_to_etalase` memindahkan stok dari gudang ke etalase. Kedua operasi memakai `laravel::db::transaction` agar perubahan stok dan catatan ledger berhasil atau gagal bersama-sama.

## 📦 Handler Penyesuaian Etalase

Buat `src/http/handlers/etalase.rs`:

~~~rust
use laravel::auth::Auth;
use laravel::db;
use laravel::model::{create, update};
use laravel::prelude::*;
use laravel::view::View;

use crate::models::{Product, StockMovement, User};
use crate::http::handlers::gudang::StockInput;

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .order_by(Product::name.asc())
        .get()
        .await?;

    Ok(view("etalase.index", data! {
        title => "Stok Etalase",
        products,
    }))
}

pub async fn adjust(
    auth: Auth<User>,
    Valid(input): Valid<StockInput>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    db::transaction(async |_tx| {
        let Some(mut product) = Product::find(input.product_id).await? else {
            laravel::abort!(404);
        };

        if product.stock_etalase < input.quantity {
            laravel::abort!(422, "Stok etalase tidak cukup.");
        }

        update!(product {
            stock_etalase -= input.quantity,
        })
        .await?;

        create!(StockMovement {
            product_id: product.id,
            r#type: "adjustment",
            quantity: input.quantity,
            from_location: Some("etalase"),
            to_location: None::<String>,
            note: input.note.clone(),
            user_id: Some(user.id as i64),
            created_at: laravel::now(),
        })
        .await?;

        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}
~~~

Contoh ini mencatat penarikan stok dari etalase, misalnya barang rusak. Jika kelak perlu penyesuaian stok gudang, buat operasi terpisah dengan otorisasi dan lokasi yang eksplisit; jangan menerima nama kolom atau lokasi sembarang dari request.

## 📉 Update Kasir — Kurangi Stok Etalase

Di `kasir::store_order` dari Bab 9, ubah pemeriksaan stok menjadi `stock_etalase`. Pada loop item order, pola intinya:

~~~rust
if product.stock_etalase < item.quantity {
    laravel::abort!(422, "Stok etalase tidak cukup.");
}

update!(product {
    stock_etalase -= item.quantity,
})
.await?;

create!(StockMovement {
    product_id: product.id,
    r#type: "sale",
    quantity: item.quantity,
    from_location: Some("etalase"),
    to_location: None::<String>,
    note: Some(format!("Order {}", order.id)),
    user_id: Some(user.id as i64),
            created_at: laravel::now(),
})
.await?;
~~~

Letakkan operasi ini di dalam transaksi yang sama dengan pembuatan order dan order items. Jangan mengurangi `stock_gudang` saat transaksi kasir. Jika stok etalase tidak cukup, tolak transaksi; jangan memaksa stok menjadi nol menggunakan `max(0)`.

## 🌱 Update Seeder Produk

Karena model `Product` tidak lagi memiliki field `stock`, perbarui semua ekspresi `create!` pada `database/seeders/product_seeder.rs`. Nilai stok awal yang sebelumnya disimpan pada `stock` kini menjadi stok etalase:

~~~rust
Product {
    sku: "BRS-5KG",
    name: "Beras 5kg",
    category: Some("Sembako"),
    price: 68_000,
    member_discount: 0,
    stock_gudang: 0,
    stock_etalase: 50,
    published_at: Some(laravel::now()),
}
~~~

Terapkan perubahan yang sama pada produk contoh lainnya. Field `stock_gudang` memiliki default database nol; ditulis eksplisit di sini agar pembagian stok awal terlihat jelas.

## 🧾 Update Form Admin Produk

Form CRUD Bab 8 sebelumnya mengelola field `stock`. Setelah perubahan model, ubah field input admin menjadi `stock_gudang`. Produk baru mulai dengan stok etalase nol:

~~~rust
#[laravel::input(fills = Product)]
#[validate(authenticated)]
pub struct StoreProduct {
    // field SKU, nama, kategori, harga normal, dan potongan member tetap sama
    #[validate(required, min_value(0))]
    pub stock_gudang: i64,
}
~~~

Pada handler create, isi `stock_etalase` secara eksplisit dan gunakan fill struct untuk field yang diizinkan:

~~~rust
create!(Product {
    stock_etalase: 0,
    published_at: None,
    ..input
})
.await?;
~~~

Untuk form edit, gunakan `stock_gudang`. Jangan izinkan form admin mengubah stok etalase karena itu dikelola oleh alur gudang/etalase.

Pada view katalog dan detail produk, ganti tampilan `product.stock` menjadi `product.stock_etalase`.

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


## 🧭 Route dan Role

Ketiga file handler (`gudang.rs`, `etalase.rs`, dan `stock_history.rs`) harus sudah dibuat sebelum route didaftarkan. Setelah itu, ekspor modul pada `src/http/handlers/mod.rs`:

~~~rust
// src/http/handlers/mod.rs
pub mod gudang;
pub mod etalase;
pub mod stock_history;
~~~

Pertahankan deklarasi modul lain dan jangan menduplikasi deklarasi yang sudah ada.

Tambahkan route ke `src/routes/web.rs`. Pastikan `Authenticate` dipasang sebelum middleware role:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::{etalase, gudang, stock_history};
use crate::http::middleware::require_role;

route
    .prefix("/gudang")
    .middleware(Authenticate)
    .middleware(require_role::require_role(&["gudang", "admin"]))
    .group(|route| {
        route.get("/", gudang::index);
        route.post("/receive", gudang::receive);
        route.post("/send-to-etalase", gudang::send_to_etalase);
    });

route
    .prefix("/etalase")
    .middleware(Authenticate)
    .middleware(require_role::require_role(&["penata_barang", "admin"]))
    .group(|route| {
        route.get("/", etalase::index);
        route.post("/adjust", etalase::adjust);
    });

route
    .prefix("/stok")
    .middleware(Authenticate)
    .middleware(require_role::require_role(&["gudang", "penata_barang", "admin"]))
    .group(|route| {
        route.get("/riwayat", stock_history::index);
    });
~~~

Tambahkan modul handler `gudang`, `etalase`, dan `stock_history` pada `src/http/handlers/mod.rs`. Pastikan nilai role yang dibuat oleh seeder sama persis dengan nilai yang diperiksa middleware.

View dapat membaca `m.type` untuk nilai kolom yang berasal dari field Rust `r#type`. Jika akses atribut tersebut bentrok dengan parser template, gunakan akses item `m["type"]`.

Buat `resources/views/stock_history/index.html` dengan komponen tabel daisyUI:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-6">
    <p class="text-sm font-semibold uppercase tracking-wider text-primary">Operasional persediaan</p>
    <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
    <p class="mt-2 text-sm text-base-content/60">Catatan penerimaan, pemindahan, penjualan, penyesuaian, dan retur.</p>
</div>

<div class="card card-border bg-base-100 shadow-sm">
    <div class="card-body p-0">
        <div class="overflow-x-auto">
            <table class="table table-zebra">
                <thead>
                    <tr>
                        <th>Produk</th>
                        <th>Aktivitas</th>
                        <th>Jumlah</th>
                        <th>Dari</th>
                        <th>Ke</th>
                        <th>Catatan</th>
                    </tr>
                </thead>
                <tbody>
                    {% for movement in movements %}
                    <tr>
                        <td class="font-medium">{{ movement.product_id }}</td>
                        <td><span class="badge badge-outline">{{ movement.type }}</span></td>
                        <td class="font-semibold">{{ movement.quantity }}</td>
                        <td>{{ movement.from_location or "—" }}</td>
                        <td>{{ movement.to_location or "—" }}</td>
                        <td class="max-w-xs truncate">{{ movement.note or "—" }}</td>
                    </tr>
                    {% else %}
                    <tr>
                        <td colspan="6" class="py-10 text-center text-base-content/60">Belum ada pergerakan stok.</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
~~~

Jika query hanya mengambil 100 catatan terbaru, tampilkan keterangan batas tersebut atau tambahkan pagination pada tahap berikutnya. Untuk production, sebaiknya tampilkan nama/SKU produk melalui relasi atau query join, bukan hanya ID produk. Komponen `table`, `table-zebra`, `badge`, dan `card` hanya mengatur tampilan; query, pembatasan data, dan otorisasi tetap menjadi tanggung jawab handler.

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
- Penyesuaian mengurangi stok etalase dan mencatat `adjustment`.
- Role yang tidak berhak menerima 403.
- Kegagalan insert ledger membatalkan perubahan stok karena keduanya berada dalam transaksi.

## 🧯 Catatan Jebakan

- **Field `stock` tidak ditemukan** — update seluruh handler/view ke `stock_gudang` atau `stock_etalase`.
- **Ledger tidak konsisten** — update stok dan insert `StockMovement` harus berada dalam transaksi yang sama.
- **Stok menjadi negatif** — periksa ketersediaan sebelum update.
- **Foreign key migration gagal** — pastikan tabel `products` dan `users` telah tersedia.
- **Riwayat stok menampilkan tipe salah** — field Rust ditulis `r#type`, sedangkan nama kolom database tetap `type`.

## ✅ Ringkasan Bab 10

Pada akhir bab ini, stok gudang dan etalase terpisah, penjualan menggunakan stok etalase, dan setiap pergerakan dicatat di `stock_movements`. Fondasi ini menyiapkan alur barang dari supplier ke gudang, etalase, lalu kasir.
