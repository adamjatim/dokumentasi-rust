# Bab 10 — Stok Gudang & Etalase

###### [← Sebelumnya: 09 — Kasir POS](./09-kasir-pos.md) | [Daftar Isi](./README.md)

---

## 🎯 Konteks

Pada Bab 9, produk hanya memiliki satu kolom stok. Dalam operasional toko grosir, stok gudang dan stok etalase memiliki fungsi berbeda: gudang menyimpan persediaan, sedangkan etalase menyimpan barang yang siap dijual.

Bab ini memisahkan dua lokasi stok dan membuat ledger `stock_movements` agar setiap barang masuk, pemindahan, penjualan, dan penyesuaian dapat ditelusuri.

## 🗄️ Migration — Pisahkan Stok

Pada tutorial ini, perubahan struktur tabel yang sudah ada dilakukan dengan mengedit migration asal, bukan membuat migration alter baru. Buka file `create_products_table` yang dibuat pada Bab 3 dan sudah diperbarui pada Bab 7. Di dalam closure `create("products", ...)`, tambahkan kolom `stock_etalase` setelah `stock`:

~~~rust
table.integer("stock").default(0);
table.integer("stock_etalase").default(0);
~~~

Tidak perlu membuat migration alter baru. Ketika database dibangun ulang, migration `create_products_table` harus langsung menghasilkan kedua kolom: `stock` untuk saldo gudang dan `stock_etalase` untuk saldo etalase.

Kolom `stock` dari Bab 3 tetap dipertahankan sebagai stok gudang. Kolom `stock_etalase` baru dimulai dari nol. Petugas gudang kemudian memindahkan barang ke etalase melalui handler `send_to_etalase`; jangan menyalin atau memindahkan saldo secara otomatis saat migration.

Selesaikan seluruh perubahan model, migration tabel ledger, handler, view, dan integrasi POS pada bab ini sebelum menjalankan verifikasi database. Perintah `laravel migrate:fresh --seed` dijalankan pada bagian Verifikasi di akhir bab agar seluruh tabel baru ikut dibuat.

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
    #[default]
    pub member_discount: i64,
    pub stock: i64,
    #[default]
    pub stock_etalase: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Pertahankan field `stock` dari Bab 3; field tersebut adalah saldo gudang. Tambahkan `stock_etalase` sebagai kolom baru dengan default nol. Frasa "Stok Gudang" hanya label pada antarmuka; properti model dan kolom database tetap bernama `stock`.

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

    laravel::db::transaction_with_attempts(3, async |_tx| {
        let Some(mut product) = Product::query()
            .filter(Product::id.eq(input.product_id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        update!(product {
            stock += input.quantity,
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

    laravel::db::transaction_with_attempts(3, async |_tx| {
        let Some(mut product) = Product::query()
            .filter(Product::id.eq(input.product_id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        if product.stock < input.quantity {
            laravel::abort!(422, "Stok gudang tidak cukup.");
        }

        update!(product {
            stock -= input.quantity,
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

    db::transaction_with_attempts(3, async |_tx| {
        let Some(mut product) = Product::query()
            .filter(Product::id.eq(input.product_id))
            .lock_for_update()
            .first()
            .await?
        else {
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

## 🖥️ View Gudang dan Etalase

Handler `gudang::index` dan `etalase::index` mengirim variabel `products`. Buat kedua template berikut. Saldo gudang dibaca dari `product.stock`, tetapi label yang ditampilkan adalah **Stok Gudang**.

### Halaman gudang

Buat `resources/views/gudang/index.html`:

~~~html
{% extends "layouts.app" %}
{% block content %}
<div class="mb-6">
    <h1 class="text-3xl font-bold">{{ title }}</h1>
    <p class="mt-2 text-sm text-base-content/60">Terima barang ke gudang dan pindahkan persediaan ke etalase.</p>
</div>
<div class="card card-border bg-base-100 shadow-sm">
    <div class="card-body p-0">
        <div class="overflow-x-auto">
            <table class="table">
                <thead><tr><th>Produk</th><th>Stok Gudang</th><th>Stok Etalase</th><th>Penerimaan</th><th>Pemindahan</th></tr></thead>
                <tbody>
                {% for product in products %}
                    <tr>
                        <td><div class="font-semibold">{{ product.name }}</div><div class="text-xs text-base-content/60">{{ product.sku }}</div></td>
                        <td class="font-semibold">{{ product.stock }}</td>
                        <td>{{ product.stock_etalase }}</td>
                        <td>
                            <form method="POST" action="{{ route("gudang::receive") }}" class="flex min-w-48 flex-col gap-2">
                                {{ csrf_field() }}
                                <input type="hidden" name="product_id" value="{{ product.id }}">
                                <input class="input input-bordered input-sm" type="number" name="quantity" min="1" step="1" required placeholder="Jumlah diterima">
                                <input class="input input-bordered input-sm" type="text" name="note" maxlength="500" placeholder="Catatan (opsional)">
                                <button class="btn btn-primary btn-sm" type="submit">Terima barang</button>
                            </form>
                        </td>
                        <td>
                            <form method="POST" action="{{ route("gudang::send_to_etalase") }}" class="flex min-w-48 flex-col gap-2">
                                {{ csrf_field() }}
                                <input type="hidden" name="product_id" value="{{ product.id }}">
                                <input class="input input-bordered input-sm" type="number" name="quantity" min="1" max="{{ product.stock }}" step="1" required placeholder="Jumlah dipindahkan">
                                <input class="input input-bordered input-sm" type="text" name="note" maxlength="500" placeholder="Catatan (opsional)">
                                <button class="btn btn-outline btn-sm" type="submit">Pindahkan ke etalase</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="py-10 text-center text-base-content/60">Belum ada produk.</td></tr>
                {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
~~~

### Halaman etalase

Buat `resources/views/etalase/index.html`:

~~~html
{% extends "layouts.app" %}
{% block content %}
<div class="mb-6">
    <h1 class="text-3xl font-bold">{{ title }}</h1>
    <p class="mt-2 text-sm text-base-content/60">Pantau stok etalase dan catat barang yang ditarik dari area penjualan.</p>
</div>
<div class="card card-border bg-base-100 shadow-sm">
    <div class="card-body p-0">
        <div class="overflow-x-auto">
            <table class="table">
                <thead><tr><th>Produk</th><th>Stok Gudang</th><th>Stok Etalase</th><th>Penyesuaian</th></tr></thead>
                <tbody>
                {% for product in products %}
                    <tr>
                        <td><div class="font-semibold">{{ product.name }}</div><div class="text-xs text-base-content/60">{{ product.sku }}</div></td>
                        <td>{{ product.stock }}</td>
                        <td class="font-semibold">{{ product.stock_etalase }}</td>
                        <td>
                            <form method="POST" action="{{ route("etalase::adjust") }}" class="flex min-w-48 flex-col gap-2">
                                {{ csrf_field() }}
                                <input type="hidden" name="product_id" value="{{ product.id }}">
                                <input class="input input-bordered input-sm" type="number" name="quantity" min="1" max="{{ product.stock_etalase }}" step="1" required placeholder="Jumlah ditarik">
                                <input class="input input-bordered input-sm" type="text" name="note" maxlength="500" placeholder="Alasan penyesuaian">
                                <button class="btn btn-warning btn-sm" type="submit">Catat penyesuaian</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="4" class="py-10 text-center text-base-content/60">Belum ada produk.</td></tr>
                {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
~~~

Kedua template mewarisi `layouts.app`, menggunakan nama properti model yang sebenarnya, dan menyertakan CSRF token pada setiap form POST. `product.stock` selalu diberi label "Stok Gudang"; teks label tidak mengubah nama properti database.

## 📉 Update Kasir — Kurangi Stok Etalase

Perubahan ini dilakukan pada fungsi yang sudah ada, bukan membuat handler baru.

1. Buka `src/http/handlers/kasir.rs`.
2. Cari deklarasi `pub async fn store_order(`.
3. Ganti seluruh fungsi `store_order` dari baris deklarasi sampai kurung kurawal penutupnya dengan implementasi lengkap berikut. Jangan menempelkan kode ini di dalam fungsi lama.
4. Pada bagian import di paling atas file yang sama, tambahkan `StockMovement` ke daftar model yang sudah diimpor. Contoh: `use crate::models::{Order, OrderItem, Product, StockMovement, User};`.

~~~rust
pub async fn store_order(
    auth: Auth<User>,
    session: Session,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    let mut cart = cart_from(&session);
    if cart.is_empty() {
        return Ok(Redirect::to("/kasir"));
    }

    cart.sort_by_key(|item| item.product_id);

    let order_id = laravel::db::transaction_with_attempts(3, async |_tx| {
        let mut lines = Vec::new();
        let mut total = 0_i64;

        for item in &cart {
            let Some(product) = Product::query()
                .filter(Product::id.eq(item.product_id))
                .lock_for_update()
                .first()
                .await?
            else {
                laravel::abort!(404, "Produk tidak ditemukan.");
            };

            if item.quantity <= 0
                || product.published_at.is_none()
                || product.stock_etalase < item.quantity
            {
                laravel::abort!(422, "Produk tidak tersedia atau stok etalase tidak cukup.");
            }

            let subtotal = product.price * item.quantity;
            total += subtotal;
            lines.push((item.clone(), product, subtotal));
        }

        let order = create!(Order {
            user_id: user.id as i64,
            order_type: "pos",
            status: "completed",
            total,
        })
        .await?;

        for (item, mut product, subtotal) in lines {
            create!(OrderItem {
                order_id: order.id,
                product_id: product.id,
                product_name: &product.name,
                price: product.price,
                quantity: item.quantity,
                subtotal,
            })
            .await?;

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
        }

        Ok(order.id)
    })
    .await?;

    session.put("pos_cart", Vec::<CartItem>::new());
    Ok(Redirect::to(format!("/kasir/struk/{order_id}")))
}
~~~

Perubahan yang terjadi pada fungsi tersebut:

- Pemeriksaan ketersediaan memakai `product.stock_etalase`, bukan `product.stock`.
- Pengurangan saldo memakai `stock_etalase -= item.quantity`.
- Setiap penjualan membuat satu `StockMovement` bertipe `sale` dari lokasi `etalase`.
- Pembuatan order, order item, pengurangan stok, dan ledger berada dalam satu transaksi.

Jangan mengurangi `stock` saat transaksi kasir. Properti itu merupakan saldo gudang.

## 🌱 Sinkronisasi Seeder Produk

**Tidak perlu mengubah 25 initializer produk di `database/seeders/product_seeder.rs`.** Kedua field tambahan menggunakan default model dan database:

- Bab 7 menambahkan `#[default]` pada `member_discount`.
- Bab 10 menambahkan `#[default]` pada `stock_etalase`.

Karena initializer seeder menggunakan macro `create!`, field yang ditandai `#[default]` dapat dihilangkan dari initializer. Database mengisi nilai default `0`. Dengan demikian, data produk dari Bab 3 tetap menjadi satu sumber data dan tidak perlu terus diedit setiap kali field default baru ditambahkan.

Pastikan atribut `#[default]` benar-benar ada pada kedua field di `src/models/product.rs`. Jangan menambahkan field secara eksplisit ke setiap produk hanya untuk mengatasi error compile; jika macro masih meminta field tersebut, periksa atribut model dan pastikan perubahan model sudah tersimpan.

Nilai `stock` dari 25 produk tetap menjadi stok gudang. `stock_etalase` dimulai dari nol, sehingga sebelum menguji POS atau checkout online, pindahkan sebagian stok ke etalase melalui menu Gudang.

## 🧾 Update Handler dan Form Admin Produk

Bagian ini mengubah handler CRUD yang sudah dibuat pada Bab 8. Jangan membuat file handler kedua atau menempelkan potongan kode di luar struct/fungsi yang disebutkan.

### A. Perbarui input struct di handler

Buka `src/http/handlers/admin_products.rs`. Cari dua deklarasi `pub struct StoreProduct` dan `pub struct UpdateProduct`. Ganti kedua struct secara utuh dengan definisi berikut. Field `stock` dihapus dari input karena stok hanya boleh berubah melalui handler Gudang:

~~~rust
#[laravel::input(fills = Product)]
#[validate(authenticated)]
pub struct StoreProduct {
    #[validate(required, max_length(50), unique(Product::sku))]
    pub sku: String,
    #[validate(required, max_length(200))]
    pub name: String,
    #[validate(max_length(100))]
    pub category: Option<String>,
    #[validate(required, min_value(100))]
    pub price: i64,
    #[validate(min_value(0))]
    pub member_discount: i64,
}

#[laravel::input(fills = Product)]
#[validate(authenticated)]
pub struct UpdateProduct {
    #[validate(required, max_length(50))]
    pub sku: String,
    #[validate(required, max_length(200))]
    pub name: String,
    #[validate(max_length(100))]
    pub category: Option<String>,
    #[validate(required, min_value(100))]
    pub price: i64,
    #[validate(min_value(0))]
    pub member_discount: i64,
}
~~~

Jangan menghapus validasi harga dan diskon. Validasi lintas-field `member_discount <= price` yang sudah ada tetap dipertahankan.

### B. Ganti fungsi store

Masih di `src/http/handlers/admin_products.rs`, cari `pub async fn store(`. Ganti seluruh fungsi tersebut dengan:

~~~rust
pub async fn store(Valid(input): Valid<StoreProduct>) -> laravel::Result<Redirect> {
    if input.member_discount > input.price {
        invalid!(member_discount => "Potongan member tidak boleh melebihi harga normal.");
    }

    create!(Product {
        stock: 0,
        published_at: None,
        ..input
    })
    .await?;

    Ok(Redirect::to("/admin/products"))
}
~~~

Saldo gudang dibuat nol saat produk baru dibuat. `stock_etalase` tidak perlu ditulis karena sudah memiliki `#[default]` pada model dan default database nol.

### C. Periksa fungsi update

Cari `pub async fn update(` pada file yang sama. Pertahankan fungsi update Bab 8 termasuk pemeriksaan diskon dan SKU duplikat. Pastikan bagian akhirnya tetap:

~~~rust
update!(product { ..input }).await?;

Ok(Redirect::to("/admin/products"))
~~~

Karena `UpdateProduct` tidak lagi memiliki field `stock`, form edit tidak dapat mengubah saldo persediaan.

### D. Sesuaikan tiga template admin

Pada Bab 8, ketiga template dibuat ketika produk masih memiliki satu saldo stok dan form CRUD admin masih boleh mengirim field stok. Sekarang aturan tersebut berubah: admin hanya mengelola identitas dan harga produk, sedangkan saldo stok hanya berubah melalui proses Gudang/Etalase.

**Buka setiap file lalu ganti seluruh isinya** dengan versi di bawah. Jangan hanya menambahkan potongan baru ke template lama, karena field stok lama harus benar-benar dihapus.

#### 1. Form tambah produk

Buka **resources/views/admin/products/create.html** dan ganti seluruh isinya:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-6">
    <p class="text-sm font-semibold uppercase tracking-wider text-primary">Administrasi katalog</p>
    <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
    <p class="mt-2 text-sm text-base-content/60">Lengkapi informasi produk sebelum menyimpannya.</p>
</div>

{% if error("sku") %}<div role="alert" class="alert alert-error mb-3">{{ error("sku") }}</div>{% endif %}
{% if error("name") %}<div role="alert" class="alert alert-error mb-3">{{ error("name") }}</div>{% endif %}
{% if error("price") %}<div role="alert" class="alert alert-error mb-3">{{ error("price") }}</div>{% endif %}
{% if error("member_discount") %}<div role="alert" class="alert alert-error mb-3">{{ error("member_discount") }}</div>{% endif %}

<form method="POST" action="{{ route("admin_products::store") }}" class="card card-border max-w-3xl bg-base-100 shadow-sm">
    {{ csrf_field() }}
    <div class="card-body grid grid-cols-1 gap-4 md:grid-cols-2">
        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">SKU</legend>
            <input class="input w-full" name="sku" value="{{ old("sku", "") }}" required placeholder="SKU produk">
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Nama produk</legend>
            <input class="input w-full" name="name" value="{{ old("name", "") }}" required placeholder="Nama produk">
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Kategori</legend>
            <input class="input w-full" name="category" value="{{ old("category", "") }}" placeholder="Kategori">
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Harga normal (Rupiah)</legend>
            <input class="input w-full" type="number" name="price" value="{{ old("price", "") }}" min="100" required>
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Potongan member (Rupiah)</legend>
            <input class="input w-full" type="number" name="member_discount" value="{{ old("member_discount", "0") }}" min="0" required>
            <p class="label">Harga member dihitung dari harga normal dikurangi potongan ini.</p>
        </fieldset>

        <div role="status" class="alert alert-info md:col-span-2">
            <span>Saldo awal Stok Gudang dan Stok Etalase dimulai dari 0. Catat penerimaan barang melalui menu Gudang agar perubahan stok masuk ke ledger.</span>
        </div>
    </div>

    <div class="card-actions justify-end border-t border-base-300 px-6 py-4">
        <button type="submit" class="btn btn-primary">Simpan produk</button>
    </div>
</form>
{% endblock %}
~~~

Perhatikan bahwa form ini **tidak memiliki input bernama stock maupun stock_etalase**. Nilai awal gudang diatur oleh handler create produk menjadi nol, sedangkan etalase memakai default model/database nol.

#### 2. Form edit produk

Buka **resources/views/admin/products/edit.html** dan ganti seluruh isinya:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-6">
    <p class="text-sm font-semibold uppercase tracking-wider text-primary">Administrasi katalog</p>
    <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
    <p class="mt-2 text-sm text-base-content/60">{{ product.sku }} — {{ product.name }}</p>
</div>

<div class="mb-6 grid max-w-3xl grid-cols-1 gap-4 sm:grid-cols-2">
    <div class="stat rounded-box border border-base-300 bg-base-100 shadow-sm">
        <div class="stat-title">Stok Gudang</div>
        <div class="stat-value text-2xl">{{ product.stock }}</div>
        <div class="stat-desc">Dikelola melalui menu Gudang</div>
    </div>

    <div class="stat rounded-box border border-base-300 bg-base-100 shadow-sm">
        <div class="stat-title">Stok Etalase</div>
        <div class="stat-value text-2xl">{{ product.stock_etalase }}</div>
        <div class="stat-desc">Dikelola melalui pemindahan/penyesuaian stok</div>
    </div>
</div>

<form method="POST" action="{{ route("admin_products::update", product) }}" class="card card-border max-w-3xl bg-base-100 shadow-sm">
    {{ csrf_field() }}
    <input type="hidden" name="_method" value="PATCH">

    <div class="card-body grid grid-cols-1 gap-4 md:grid-cols-2">
        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">SKU</legend>
            <input class="input w-full" name="sku" value="{{ old("sku", product.sku) }}" required>
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Nama produk</legend>
            <input class="input w-full" name="name" value="{{ old("name", product.name) }}" required>
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Kategori</legend>
            <input class="input w-full" name="category" value="{{ old("category", product.category or "") }}">
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Harga normal (Rupiah)</legend>
            <input class="input w-full" type="number" name="price" value="{{ old("price", product.price) }}" min="100" required>
        </fieldset>

        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Potongan member (Rupiah)</legend>
            <input class="input w-full" type="number" name="member_discount" value="{{ old("member_discount", product.member_discount) }}" min="0" required>
        </fieldset>
    </div>

    <div class="card-actions justify-end border-t border-base-300 px-6 py-4">
        <a href="{{ route("admin_products::index") }}" class="btn btn-ghost">Batal</a>
        <button type="submit" class="btn btn-primary">Simpan perubahan</button>
    </div>
</form>
{% endblock %}
~~~

Saldo stok ditampilkan **di luar form** dan tidak memakai elemen input. Dengan begitu, request update produk tidak mengirim nilai stok meskipun seseorang mengubah HTML dari browser.

#### 3. Daftar produk admin

Buka **resources/views/admin/products/index.html** dan ganti seluruh isinya:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-6 flex flex-wrap items-center justify-between gap-3">
    <div>
        <p class="text-sm font-semibold uppercase tracking-wider text-primary">Administrasi katalog</p>
        <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
    </div>
    <a href="{{ route("admin_products::create") }}" class="btn btn-primary">Tambah produk</a>
</div>

<div class="card card-border bg-base-100 shadow-sm">
    <div class="card-body p-0">
        <div class="overflow-x-auto">
            <table class="table">
                <thead>
                    <tr>
                        <th>Produk</th>
                        <th>Harga Normal</th>
                        <th>Potongan Member</th>
                        <th>Stok Gudang</th>
                        <th>Stok Etalase</th>
                        <th>Status</th>
                        <th>Aksi</th>
                    </tr>
                </thead>
                <tbody>
                    {% for product in products %}
                    <tr>
                        <td>
                            <div class="font-semibold">{{ product.name }}</div>
                            <div class="text-xs text-base-content/60">{{ product.sku }}</div>
                        </td>
                        <td class="whitespace-nowrap">{{ product.price|idr }}</td>
                        <td class="whitespace-nowrap">{{ product.member_discount|idr }}</td>
                        <td class="font-semibold">{{ product.stock }}</td>
                        <td>{{ product.stock_etalase }}</td>
                        <td>
                            {% if product.published_at %}
                                <span class="badge badge-success">Published</span>
                            {% else %}
                                <span class="badge badge-ghost">Draft</span>
                            {% endif %}
                        </td>
                        <td>
                            <div class="flex flex-wrap gap-2">
                                <a href="{{ route("admin_products::edit", product) }}" class="btn btn-ghost btn-sm">Edit</a>
                                {% if product.published_at %}
                                    <form method="POST" action="{{ route("published_products::destroy", product) }}">
                                        {{ csrf_field() }}
                                        <input type="hidden" name="_method" value="DELETE">
                                        <button type="submit" class="btn btn-outline btn-sm">Unpublish</button>
                                    </form>
                                {% else %}
                                    <form method="POST" action="{{ route("published_products::store", product) }}">
                                        {{ csrf_field() }}
                                        <button type="submit" class="btn btn-outline btn-sm">Publish</button>
                                    </form>
                                {% endif %}
                                <form method="POST" action="{{ route("admin_products::destroy", product) }}">
                                    {{ csrf_field() }}
                                    <input type="hidden" name="_method" value="DELETE">
                                    <button type="submit" class="btn btn-ghost btn-sm text-error">Hapus</button>
                                </form>
                            </div>
                        </td>
                    </tr>
                    {% else %}
                    <tr><td colspan="7" class="py-10 text-center text-base-content/60">Belum ada produk.</td></tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
~~~

Perubahan penting pada tabel adalah dua kolom terpisah:

- **Stok Gudang** membaca nilai dari **product.stock**.
- **Stok Etalase** membaca nilai dari **product.stock_etalase**.

Sesudah mengganti ketiga file, cari teks **name="stock"** pada direktori template admin produk. Hasil pencarian seharusnya kosong. Stok tidak lagi dapat dimodifikasi melalui form CRUD produk; gunakan menu Gudang dan Etalase agar setiap perubahannya tercatat di **stock_movements**.

## 🧾 Riwayat Pergerakan Stok

Buat file `src/http/handlers/stock_history.rs`, lalu definisikan handler `index` di dalamnya:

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

Buat file route domain **src/routes/web/inventory.rs**:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::{etalase, gudang, stock_history};
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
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
}
~~~

Setelah itu, buka **src/routes/web.rs**:

1. Tambahkan deklarasi **mod inventory;** di antara deklarasi modul route domain lainnya.
2. Di dalam group **share_context** yang sudah ada, tambahkan pemanggilan **inventory::routes(route);**.
3. Pastikan pemanggilan tersebut hanya satu kali dan fallback tetap berada di bagian paling akhir aggregator.

Contoh ini memindahkan seluruh route Gudang, Etalase, dan Riwayat Stok ke satu modul domain. **src/app.rs** tetap memanggil **routes::web::routes** sehingga tidak perlu diubah.

Pastikan nilai role yang dibuat oleh seeder sama persis dengan nilai yang diperiksa middleware.

Perbarui navbar pada `resources/views/layouts/app.html` (layout Bab 2 yang diperbarui pada Bab 6). Tambahkan tautan dalam blok `{% if user %}` sesuai role:

~~~html
{% if user.role == "gudang" or user.role == "admin" %}
    <a href="{{ route("gudang::index") }}" class="btn btn-ghost btn-sm">Gudang</a>
{% endif %}
{% if user.role == "penata_barang" or user.role == "admin" %}
    <a href="{{ route("etalase::index") }}" class="btn btn-ghost btn-sm">Etalase</a>
{% endif %}
{% if user.role == "gudang" or user.role == "penata_barang" or user.role == "admin" %}
    <a href="{{ route("stock_history::index") }}" class="btn btn-ghost btn-sm">Riwayat Stok</a>
{% endif %}
~~~

Ini hanya mengatur visibilitas tautan; otorisasi tetap ditegakkan oleh middleware pada masing-masing route.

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
cargo check
laravel migrate:fresh --seed
laravel route:list
npm run dev
~~~

Urutan ini menjadi standar tutorial: jalankan `cargo check` lebih dahulu, lalu bangun ulang seluruh database dan isi data contoh dengan `laravel migrate:fresh --seed`. Perintah ini menghapus seluruh tabel/data pada database yang dipilih sebelum menjalankan ulang migration dan seeder. Gunakan hanya pada database development/tutorial, **jangan pernah pada database produksi atau database yang datanya ingin dipertahankan**.

Jika masih muncul `can't create a Product without ...`, periksa atribut `#[default]` pada `member_discount` dan `stock_etalase` di `src/models/product.rs`. Seeder tidak perlu ditambahi field tersebut satu per satu.

Uji alur berikut:

- Barang masuk menambah `stock` dan mencatat `in`.
- Pemindahan mengurangi `stock`, menambah `stock_etalase`, dan mencatat `move`.
- Penjualan mengurangi `stock_etalase` dan mencatat `sale`.
- Penyesuaian mengurangi stok etalase dan mencatat `adjustment`.
- Role yang tidak berhak menerima 403.
- Kegagalan insert ledger membatalkan perubahan stok karena keduanya berada dalam transaksi.

## 🧯 Catatan Jebakan

- **Kolom `stock_etalase` tidak ditemukan** — pastikan kolom tersebut sudah ditambahkan pada file migration `create_products_table` yang asli, lalu jalankan `laravel migrate:fresh --seed` pada database development yang benar.
- **Ledger tidak konsisten** — update stok dan insert `StockMovement` harus berada dalam transaksi yang sama.
- **Stok menjadi negatif** — periksa ketersediaan sebelum update.
- **Foreign key migration gagal** — pastikan tabel `products` dan `users` telah tersedia.
- **Riwayat stok menampilkan tipe salah** — field Rust ditulis `r#type`, sedangkan nama kolom database tetap `type`.

## ✅ Ringkasan Bab 10

Pada akhir bab ini, stok gudang dan etalase terpisah, penjualan menggunakan stok etalase, dan setiap pergerakan dicatat di `stock_movements`. Fondasi ini menyiapkan alur barang dari supplier ke gudang, etalase, lalu kasir.
