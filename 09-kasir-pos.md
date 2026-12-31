# Bab 09 — Kasir POS

###### [← Sebelumnya: 08 — Kelola Produk](./08-kelola-produk.md) | [Daftar Isi](./README.md) | [Lanjut ke 10: Stok Gudang & Etalase →](./10-stok-gudang-etalase.md)

---

## 🎯 Konteks

Bab ini membangun penjualan langsung melalui halaman kasir. Kasir memilih produk, menyusun keranjang, melihat total, menyimpan transaksi, lalu membuka struk.

Keranjang disimpan pada session. Data harga dan stok tetap dibaca dari database saat transaksi disimpan; jangan mempercayai nilai harga yang dikirim browser.

## 🗄️ Migration Orders

Buat migration:

~~~bash
laravel make:migration create_orders_table
~~~

~~~rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("orders", |table| {
            table.id();
            table.foreign_id("user_id").constrained();
            table.string("order_type").default("pos");
            table.string("status").default("completed");
            table.integer("total");
            table.timestamps();
        })
        .await
}
~~~

Buat migration kedua:

~~~bash
laravel make:migration create_order_items_table
~~~

~~~rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("order_items", |table| {
            table.id();
            table.foreign_id("order_id").constrained().cascade_on_delete();
            table.foreign_id("product_id").constrained().restrict_on_delete();
            table.string("product_name");
            table.integer("price");
            table.integer("quantity");
            table.integer("subtotal");
            table.timestamps();
        })
        .await
}
~~~

`order_items` menyimpan snapshot `product_name` dan `price` agar struk lama tidak berubah ketika nama atau harga produk diperbarui. Foreign key menjaga referensi order dan produk.

## 🧱 Model Order

Buat `src/models/order.rs`:

~~~rust
use laravel::model::model;
use laravel::time::Timestamp;

#[model]
pub struct Order {
    pub id: i64,
    pub user_id: i64,
    pub order_type: String,
    pub status: String,
    pub total: i64,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Buat `src/models/order_item.rs`:

~~~rust
use laravel::model::model;
use laravel::time::Timestamp;

#[model]
pub struct OrderItem {
    pub id: i64,
    pub order_id: i64,
    pub product_id: i64,
    pub product_name: String,
    pub price: i64,
    pub quantity: i64,
    pub subtotal: i64,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Tambahkan modul dan re-export pada `src/models/mod.rs`:

~~~rust
pub mod order;
pub mod order_item;

pub use order::Order;
pub use order_item::OrderItem;
~~~

Pertahankan deklarasi `Product` dan `User` yang sudah ada.

## 🛒 Keranjang di Session

Buat atau tambahkan ke `src/http/handlers/kasir.rs`:

~~~rust
use laravel::auth::Auth;
use laravel::model::{create, update};
use laravel::prelude::*;
use laravel::view::View;
use serde::{Deserialize, Serialize};

use crate::models::{Order, OrderItem, Product, User};

#[derive(Clone, Serialize, Deserialize)]
pub struct CartItem {
    pub product_id: i64,
    pub quantity: i64,
}

#[derive(Serialize)]
pub struct CartRow {
    pub product_id: i64,
    pub name: String,
    pub price: i64,
    pub quantity: i64,
    pub subtotal: i64,
}

#[laravel::input]
#[validate(authenticated)]
pub struct AddToCart {
    #[validate(required, min_value(1))]
    pub product_id: i64,
}

#[laravel::input]
#[validate(authenticated)]
pub struct UpdateCartQuantity {
    #[validate(required, min_value(1))]
    pub product_id: i64,
    #[validate(required, min_value(0))]
    pub quantity: i64,
}

fn cart_from(session: &Session) -> Vec<CartItem> {
    session.get("pos_cart").unwrap_or_default()
}

pub async fn index(session: Session) -> laravel::Result<View> {
    let products = Product::query()
        .filter(Product::published_at.is_not_null())
        .order_by(Product::name.asc())
        .get()
        .await?;

    let cart = cart_from(&session);

    Ok(view("kasir.index", data! {
        title => "Kasir",
        products,
        cart,
    }))
}

pub async fn add_to_cart(
    session: Session,
    Valid(input): Valid<AddToCart>,
) -> laravel::Result<Redirect> {
    let Some(product) = Product::find(input.product_id).await? else {
        laravel::abort!(404);
    };

    if product.published_at.is_none() {
        laravel::abort!(404);
    }

    let mut cart = cart_from(&session);

    if let Some(item) = cart.iter_mut().find(|item| item.product_id == product.id) {
        item.quantity += 1;
    } else {
        cart.push(CartItem {
            product_id: product.id,
            quantity: 1,
        });
    }

    session.put("pos_cart", cart);

    Ok(Redirect::to("/kasir"))
}

pub async fn update_quantity(
    session: Session,
    Valid(input): Valid<UpdateCartQuantity>,
) -> laravel::Result<Redirect> {
    let mut cart = cart_from(&session);

    if input.quantity == 0 {
        cart.retain(|item| item.product_id != input.product_id);
    } else if let Some(item) = cart.iter_mut().find(|item| item.product_id == input.product_id) {
        item.quantity = input.quantity;
    }

    session.put("pos_cart", cart);

    Ok(Redirect::to("/kasir"))
}

pub async fn remove_from_cart(
    session: Session,
    Params(product_id): Params<i64>,
) -> Redirect {
    let mut cart = cart_from(&session);
    cart.retain(|item| item.product_id != product_id);
    session.put("pos_cart", cart);

    Redirect::to("/kasir")
}
~~~

`Session` adalah extractor resmi untuk membaca/menulis session. Gunakan `session.get` dan `session.put`; jangan memakai fungsi global `session::get` atau `session::put`.

Cart hanya menyimpan ID produk dan jumlah. Dengan begitu, harga selalu diambil ulang dari database ketika checkout.

## 🧾 Checkout dan Simpan Transaksi

Tambahkan handler checkout:

~~~rust
pub async fn checkout(session: Session) -> laravel::Result<View> {
    let cart = cart_from(&session);
    let mut rows = Vec::new();
    let mut total = 0_i64;

    for item in cart {
        let Some(product) = Product::find(item.product_id).await? else {
            continue;
        };

        if product.published_at.is_none() {
            continue;
        }

        let subtotal = product.price * item.quantity;
        total += subtotal;
        rows.push(CartRow {
            product_id: product.id,
            name: product.name,
            price: product.price,
            quantity: item.quantity,
            subtotal,
        });
    }

    Ok(view("kasir.checkout", data! {
        title => "Konfirmasi Penjualan",
        rows,
        total,
    }))
}
~~~

Handler simpan order melakukan seluruh penulisan di dalam transaksi database:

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

    // Kunci baris produk dalam urutan ID yang konsisten untuk mengurangi deadlock.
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

            if item.quantity <= 0 || product.published_at.is_none() || product.stock < item.quantity {
                laravel::abort!(422, "Produk tidak tersedia atau stok tidak cukup.");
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

            update!(product { stock -= item.quantity }).await?;
        }

        Ok(order.id)
    })
    .await?;

    session.put("pos_cart", Vec::<CartItem>::new());

    Ok(Redirect::to(format!("/kasir/struk/{order_id}")))
}
~~~

Transaksi memastikan pembuatan order, item order, dan pengurangan stok berhasil bersama-sama atau di-rollback bersama-sama. Harga dihitung dari model database yang dibaca di dalam transaksi, bukan dari input browser atau data lama di keranjang.

> **Catatan integrasi:** setelah tabel `order_items` dibuat, foreign key produk memakai `restrict_on_delete`. Produk yang sudah pernah terjual tidak dapat dihapus secara fisik selama item order masih merujuk kepadanya. Untuk produk dengan riwayat transaksi, gunakan unpublish agar tidak muncul lagi di katalog; pertahankan data historisnya.

## 🧾 Struk

Tambahkan handler:

~~~rust
pub async fn show_receipt(order: Order) -> laravel::Result<View> {
    let items = OrderItem::query()
        .filter(OrderItem::order_id.eq(order.id))
        .get()
        .await?;

    Ok(view("kasir.receipt", data! {
        title => "Struk Penjualan",
        order,
        items,
    }))
}
~~~

Route model binding mengambil `Order` dari parameter `{order}`. Buat view `resources/views/kasir/receipt.html` untuk menampilkan `order.total` dan setiap item dari `items`. Gunakan filter `idr` dari Bab 2 agar semua nominal konsisten:

~~~html
<section class="card card-border mx-auto max-w-2xl bg-base-100 shadow-sm">
    <div class="card-body">
        <div class="text-center">
            <p class="text-sm font-semibold uppercase tracking-wider text-primary">{{ app_name }}</p>
            <h1 class="mt-1 text-2xl font-bold">Struk Penjualan</h1>
            <p class="mt-1 text-sm text-base-content/60">Terima kasih telah berbelanja.</p>
        </div>

        <div class="divider"></div>

        <div class="space-y-4">
            {% for item in items %}
                <div class="flex items-start justify-between gap-4">
                    <div>
                        <p class="font-medium">{{ item.product_name }}</p>
                        <p class="text-sm text-base-content/60">{{ item.quantity }} × {{ item.price|idr }}</p>
                    </div>
                    <strong class="whitespace-nowrap">{{ item.subtotal|idr }}</strong>
                </div>
            {% endfor %}
        </div>

        <div class="divider"></div>
        <div class="flex items-center justify-between text-lg">
            <span class="font-semibold">Total pembayaran</span>
            <strong class="text-2xl text-primary">{{ order.total|idr }}</strong>
        </div>
        <div class="card-actions justify-center pt-4">
            <button type="button" class="btn btn-outline" onclick="window.print()">Cetak struk</button>
        </div>
    </div>
</section>
~~~

Filter hanya untuk tampilan. Jangan mengubah `order.total`, `item.price`, atau `item.subtotal` menjadi string ketika menghitung transaksi.

## 🧭 Route POS

Handler pada `src/http/handlers/kasir.rs` sudah dibuat pada bagian keranjang dan checkout di atas. Sebelum route memanggil handler tersebut, daftarkan modulnya pada `src/http/handlers/mod.rs`:

~~~rust
// src/http/handlers/mod.rs
pub mod kasir;
~~~

Setelah modul terdaftar, tambahkan ke route yang dilindungi `Authenticate` dan role kasir/admin:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::kasir;
use crate::http::middleware::require_role;

route
    .prefix("/kasir")
    .middleware(Authenticate)
    .middleware(require_role::require_role(&["kasir", "admin"]))
    .group(|route| {
        route.get("/", kasir::index);
        route.post("/add", kasir::add_to_cart);
        route.post("/update-quantity", kasir::update_quantity);
        route.post("/remove/{product_id}", kasir::remove_from_cart);
        route.get("/checkout", kasir::checkout);
        route.post("/checkout", kasir::store_order);
        route.get("/struk/{order}", kasir::show_receipt);
    });
~~~


Setiap form POST di view harus menyertakan `{{ csrf_field() }}`. Form perubahan jumlah dan hapus item juga harus memakai CSRF token.

## 🚀 Verifikasi

~~~bash
laravel migrate
cargo check
laravel route:list
npm run dev
~~~

Uji login sebagai kasir, tambahkan produk ke keranjang, ubah jumlah, lalu checkout. Periksa tabel `orders`, `order_items`, dan `products`.

## 🧯 Catatan Jebakan

- **Session API tidak ditemukan** — gunakan `Session` extractor dan method `get/put`.
- **Keranjang menyimpan harga yang dapat dimanipulasi** — simpan ID dan quantity saja; baca harga dari database.
- **Order tersimpan tetapi stok tidak berubah** — semua operasi tulis harus berada dalam `laravel::db::transaction`.
- **Foreign key gagal** — pastikan migration parent table dijalankan sebelum child table.
- **Seeder/model lama memakai `save()`** — gunakan `create!` dan `update!`.

## ✅ Ringkasan Bab 9

Kasir sekarang memiliki session cart, checkout, pencatatan order dan item, pengurangan stok, serta struk. Bab berikutnya memisahkan stok gudang dan etalase dan mencatat setiap pergerakannya.
