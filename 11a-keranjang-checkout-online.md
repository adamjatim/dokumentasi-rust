# Bab 11a — Keranjang & Checkout Online

###### [← Sebelumnya: 10b — Operasional Gudang & Etalase](./10b-operasional-gudang-etalase.md) | [Daftar Isi](./README.md) | [Lanjut ke 11b — Detail Pesanan & Kurir →](./11b-detail-pesanan-kurir.md)

---

## 🎯 Konteks

Bab 9 membangun penjualan langsung melalui kasir. Bab ini menambahkan jalur penjualan online: member memilih produk, mengisi alamat pengiriman, lalu kurir mengantarkan pesanan.

Alur bisnis yang dibangun:

1. Member menambahkan produk ke keranjang online.
2. Keranjang menyimpan ID produk dan jumlah, bukan harga tepercaya dari browser.
3. Saat checkout, server membaca ulang harga dan stok dari database.
4. Order, order items, pengurangan stok etalase, dan stock movement disimpan secara atomik.
5. Kurir mengubah status order dari `pending` menjadi `shipping`, lalu `delivered`.

Pembayaran online, ongkos kirim, dan pelacakan GPS belum termasuk. Contoh ini mengasumsikan pembayaran COD.

## 🗄️ Migration — Kolom Pengiriman

Order POS dari Bab 9 dan order online menggunakan tabel `orders` yang sama. Karena tutorial selalu memakai `laravel migrate:fresh --seed`, jangan membuat migration alter baru untuk tabel ini. Buka file migration `create_orders_table` yang dibuat pada Bab 9 dan tambahkan kolom pengiriman di dalam closure `create("orders", ...)`, setelah kolom `total` dan sebelum `timestamps()`:

~~~rust
table.integer("total");
table.string("address").nullable();
table.string("phone").nullable();
table.foreign_id("courier_id").nullable().references("users").null_on_delete();
table.timestamp("shipping_at").nullable();
table.timestamp("delivered_at").nullable();
table.timestamps();
~~~

Jangan membuat file migration terpisah untuk kolom pengiriman karena tutorial menyusun satu definisi akhir `orders` pada migration asal. Field alamat, nomor telepon, kurir, dan timestamp pengiriman nullable karena transaksi POS tidak membutuhkan data tersebut. Primary key `orders.id` tetap menjadi nomor pesanan untuk POS maupun online dan ditampilkan sebagai `#ID`; karena ID dibuat oleh database, tutorial tidak memerlukan counter harian atau kolom nomor transaksi tambahan.

Setelah migration asal dan model `Order` diperbarui, jalankan `cargo check`, lalu `laravel migrate:fresh --seed` pada database development. Perintah ini menghapus seluruh data pada database yang dipilih sebelum membangun ulang skema dan menjalankan seeder. Jangan gunakan pada database produksi atau database yang datanya ingin dipertahankan.

## 🧱 Update Model Order

Sesuaikan `src/models/order.rs` dengan kolom tambahan. Pertahankan field dari Bab 9; bagian berikut menunjukkan field tambahan yang perlu dimasukkan:

```rust
pub order_type: String,
pub address: Option<String>,
pub phone: Option<String>,
pub courier_id: Option<i64>,
pub shipping_at: Option<Timestamp>,
pub delivered_at: Option<Timestamp>,
```

Pastikan tipe field pada model sama dengan kolom pada migration asal. Bagian ini tidak menambahkan field nomor pesanan baru karena `orders.id` menjadi identifier untuk kedua kanal.

## 🛒 Keranjang Online dengan Session

Keranjang online harus terpisah dari keranjang kasir. Gunakan key session berbeda, misalnya `online_cart` dan `pos_cart`.

**Lokasi semua potongan kode pada bagian ini adalah `src/http/handlers/online_cart.rs`.** Buat file tersebut jika belum ada. Urutkan isinya seperti ini: (1) seluruh `use` di bagian paling atas, (2) struct `CartItem`, (3) helper `read_cart` dan `write_cart`, lalu (4) input struct dan handler `show`, `add`, `update`, serta `remove` pada subbagian **Handler keranjang online** di bawah. Jadi, tiga potongan kode pada bagian ini adalah sambungan dari satu file yang sama, bukan file terpisah. Jangan menaruh helper session di `orders.rs`.

Contoh struktur data keranjang:

```rust
use laravel::prelude::*;
use laravel::view::View;
use serde::{Deserialize, Serialize};

use crate::models::Product;

#[derive(Clone, Serialize, Deserialize)]
pub struct CartItem {
    pub product_id: i64,
    pub quantity: i64,
}
```

Handler menerima `Session` sebagai extractor dan memakai method `get` serta `put`:

```rust
pub(crate) fn read_cart(session: &Session) -> Vec<CartItem> {
    session.get("online_cart").unwrap_or_default()
}

pub(crate) fn write_cart(session: &Session, cart: Vec<CartItem>) {
    session.put("online_cart", cart);
}
```

Simpan hanya ID produk dan quantity. Harga, nama, status publikasi, dan ketersediaan stok harus dibaca ulang dari database ketika halaman keranjang ditampilkan dan ketika checkout diproses. Jangan menyimpan harga dari request browser sebagai sumber kebenaran.

### Handler keranjang online

**Lanjutkan file `src/http/handlers/online_cart.rs` yang sama.** Setelah import, `CartItem`, `read_cart`, dan `write_cart` di atas, tambahkan input struct dan seluruh handler di bawah ini. Jangan mengulang deklarasi import yang sudah ada di bagian atas file. Session hanya menyimpan ID produk dan jumlah; data harga ditampilkan dari database.

```rust
#[derive(Serialize)]
pub struct OnlineCartRow {
    pub product_id: i64,
    pub name: String,
    pub price: i64,
    pub quantity: i64,
    pub subtotal: i64,
}

#[laravel::input]
#[validate(authenticated)]
pub struct AddOnlineCartItem {
    #[validate(required, min_value(1))]
    pub product_id: i64,
}

#[laravel::input]
#[validate(authenticated)]
pub struct UpdateOnlineCartItem {
    #[validate(required, min_value(1))]
    pub product_id: i64,
    #[validate(required, min_value(0), max_value(999))]
    pub quantity: i64,
}

pub async fn show(session: Session) -> laravel::Result<View> {
    let cart = read_cart(&session);
    let mut rows = Vec::new();
    let mut total = 0_i64;

    for item in cart {
        let Some(product) = Product::find(item.product_id).await? else {
            continue;
        };

        if product.published_at.is_none() || item.quantity <= 0 {
            continue;
        }

        let price = product.price - product.member_discount;
        let subtotal = price * item.quantity;
        total += subtotal;
        rows.push(OnlineCartRow {
            product_id: product.id,
            name: product.name,
            price,
            quantity: item.quantity,
            subtotal,
        });
    }

    Ok(view("online_cart.index", data! {
        title => "Keranjang Belanja",
        rows,
        total,
    }))
}

pub async fn add(
    session: Session,
    Valid(input): Valid<AddOnlineCartItem>,
) -> laravel::Result<Redirect> {
    let Some(product) = Product::find(input.product_id).await? else {
        laravel::abort!(404);
    };

    if product.published_at.is_none() {
        laravel::abort!(404);
    }

    let mut cart = read_cart(&session);
    if let Some(item) = cart.iter_mut().find(|item| item.product_id == product.id) {
        if item.quantity >= 999 {
            laravel::abort!(422, "Jumlah maksimum per produk adalah 999.");
        }
        item.quantity += 1;
    } else {
        cart.push(CartItem {
            product_id: product.id,
            quantity: 1,
        });
    }

    write_cart(&session, cart);
    Ok(Redirect::to("/keranjang"))
}

pub async fn update(
    session: Session,
    Valid(input): Valid<UpdateOnlineCartItem>,
) -> laravel::Result<Redirect> {
    let mut cart = read_cart(&session);

    if input.quantity == 0 {
        cart.retain(|item| item.product_id != input.product_id);
    } else if let Some(item) = cart.iter_mut().find(|item| item.product_id == input.product_id) {
        item.quantity = input.quantity;
    }

    write_cart(&session, cart);
    Ok(Redirect::to("/keranjang"))
}

pub async fn remove(
    session: Session,
    Params(product_id): Params<i64>,
) -> Redirect {
    let mut cart = read_cart(&session);
    cart.retain(|item| item.product_id != product_id);
    write_cart(&session, cart);
    Redirect::to("/keranjang")
}
```

## 🎨 View Keranjang Online

Handler `online_cart::show` merender `online_cart.index` dan mengirim `rows` serta `total`. Buat `resources/views/online_cart/index.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mx-auto max-w-4xl">
    <div class="mb-6">
        <p class="text-sm font-semibold uppercase tracking-wider text-primary">Belanja online</p>
        <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
        <p class="mt-2 text-sm text-base-content/60">Periksa produk dan jumlah sebelum mengirim pesanan.</p>
    </div>

    <section class="card card-border bg-base-100 shadow-sm">
        <div class="card-body">
            {% if rows %}
                <div class="space-y-4">
                    {% for row in rows %}
                        <div class="flex flex-col justify-between gap-4 border-b border-base-300 pb-4 sm:flex-row sm:items-center">
                            <div class="min-w-0">
                                <h2 class="font-semibold">{{ row.name }}</h2>
                                <p class="mt-1 text-sm text-base-content/60">{{ row.price|idr }} / unit</p>
                                <p class="mt-1 font-semibold">{{ row.subtotal|idr }}</p>
                            </div>

                            <div class="flex flex-wrap items-center gap-2">
                                <form method="POST" action="{{ route("online_cart::update") }}" class="flex items-center gap-2">
                                    {{ csrf_field() }}
                                    <input type="hidden" name="_method" value="PATCH">
                                    <input type="hidden" name="product_id" value="{{ row.product_id }}">
                                    <label class="sr-only" for="online-quantity-{{ row.product_id }}">Jumlah {{ row.name }}</label>
                                    <input id="online-quantity-{{ row.product_id }}" class="input input-sm w-20" type="number" name="quantity" min="0" max="999" value="{{ row.quantity }}" required>
                                    <button type="submit" class="btn btn-outline btn-sm">Ubah</button>
                                </form>

                                <form method="POST" action="{{ route("online_cart::remove", row.product_id) }}">
                                    {{ csrf_field() }}
                                    <input type="hidden" name="_method" value="DELETE">
                                    <button type="submit" class="btn btn-ghost btn-sm text-error">Hapus</button>
                                </form>
                            </div>
                        </div>
                    {% endfor %}
                </div>

                <div class="flex items-center justify-between gap-4 border-t border-base-300 pt-4">
                    <span class="font-semibold">Total sementara</span>
                    <strong class="text-2xl text-primary">{{ total|idr }}</strong>
                </div>

                <form method="POST" action="{{ route("orders::store_order") }}" class="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                    {{ csrf_field() }}
                    <div class="md:col-span-2">
                        <h2 class="text-lg font-semibold">Informasi pengiriman</h2>
                        <p class="mt-1 text-sm text-base-content/60">Pastikan alamat dan nomor telepon dapat digunakan kurir.</p>
                    </div>
                    <fieldset class="fieldset md:col-span-2">
                        <legend class="fieldset-legend">Alamat lengkap</legend>
                        <textarea class="textarea w-full" name="address" rows="3" maxlength="500" required placeholder="Nama jalan, nomor rumah, RT/RW, kelurahan, kecamatan"></textarea>
                    </fieldset>
                    <fieldset class="fieldset">
                        <legend class="fieldset-legend">Nomor telepon</legend>
                        <input class="input w-full" type="tel" name="phone" maxlength="30" required placeholder="Nomor yang dapat dihubungi">
                    </fieldset>
                    <div class="card-actions items-end justify-end md:col-span-2">
                        <button type="submit" class="btn btn-primary">Buat pesanan COD</button>
                    </div>
                </form>
            {% else %}
                <div role="status" class="rounded-box bg-base-200 p-8 text-center">
                    <h2 class="font-semibold">Keranjang masih kosong</h2>
                    <p class="mt-1 text-sm text-base-content/60">Tambahkan produk dari katalog sebelum checkout.</p>
                    <a href="{{ route("products::index") }}" class="btn btn-primary mt-4">Lihat katalog</a>
                </div>
            {% endif %}
        </div>
    </section>
</div>
{% endblock %}
~~~

Form update dan hapus memakai method spoofing karena HTML hanya mengirim POST. Form checkout mengirim alamat dan nomor telepon sebagai input `OnlineCheckout`; harga, subtotal, dan stok tetap dihitung ulang oleh handler dari database.



## 🧾 Checkout — Implementasi Transaksi

Buat atau lengkapi file `src/http/handlers/orders.rs`. Handler checkout dan detail order pada bagian ini berada di file yang sama. Mulai dengan input checkout untuk alamat dan nomor telepon; jangan menerima harga atau total dari browser:

```rust
#[laravel::input]
#[validate(authenticated)]
pub struct OnlineCheckout {
    #[validate(required, max_length(500))]
    pub address: String,
    #[validate(required, max_length(30))]
    pub phone: String,
}
```

Implementasi berikut menggunakan model `Order` dari Bab 9 dan perubahan skema pada Bab 11a. Pastikan model `Order` memuat `order_type`, `address`, `phone`, `courier_id`, `shipping_at`, serta `delivered_at`.

```rust
use laravel::auth::Auth;
use laravel::db::{self, col};
use laravel::model::{create, update};
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

use crate::http::handlers::online_cart::{read_cart, write_cart, CartItem};
use crate::models::{Order, OrderItem, Product, StockMovement, User};

pub async fn store_order(
    auth: Auth<User>,
    session: Session,
    Valid(input): Valid<OnlineCheckout>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    let mut cart = read_cart(&session);
    if cart.is_empty() {
        return Ok(Redirect::to("/keranjang"));
    }

    // Gunakan urutan lock produk yang konsisten untuk mengurangi deadlock.
    cart.sort_by_key(|item| item.product_id);

    let order_id = laravel::db::transaction_with_attempts(3, async |_tx| {
        let mut lines = Vec::new();
        let mut total = 0_i64;

        // Semua produk dan stok dibaca ulang dari database di dalam transaksi.
        for item in &cart {
            if item.quantity <= 0 {
                laravel::abort!(422, "Jumlah produk tidak valid.");
            }

            let Some(product) = Product::query()
                .filter(Product::id.eq(item.product_id))
                .lock_for_update()
                .first()
                .await?
            else {
                laravel::abort!(404, "Produk tidak ditemukan.");
            };

            if product.published_at.is_none() || product.stock_etalase < item.quantity {
                laravel::abort!(422, "Produk tidak tersedia atau stok tidak cukup.");
            }

            let price = product.price - product.member_discount;
            let subtotal = price * item.quantity;
            total += subtotal;
            lines.push((item.clone(), product, price, subtotal));
        }

        let order = create!(Order {
            user_id: user.id as i64,
            order_type: "online",
            status: "pending",
            total,
            address: Some(input.address.clone()),
            phone: Some(input.phone.clone()),
            shipping_at: None::<laravel::time::Timestamp>,
            delivered_at: None::<laravel::time::Timestamp>,
        })
        .await?;

        for (item, mut product, price, subtotal) in lines {
            create!(OrderItem {
                order_id: order.id,
                product_id: product.id,
                product_name: &product.name,
                price,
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
                note: Some(format!("Online order {}", order.id)),
                user_id: Some(user.id as i64),
                created_at: laravel::now(),
            })
            .await?;
        }

        Ok(order.id)
    })
    .await?;

    // Session bukan bagian dari transaksi database. Hapus cart hanya setelah commit.
    write_cart(&session, Vec::<CartItem>::new());

    Ok(Redirect::to(format!("/pesanan/{order_id}")))
}
```

Jika satu produk tidak tersedia atau satu insert/update gagal, error keluar dari closure dan seluruh perubahan database di-rollback. Keranjang tetap ada karena baru dikosongkan setelah transaksi sukses. Query model dan macro model di dalam closure bergabung dengan transaksi aktif pada koneksi default.

**Catatan:** nilai total di atas menggunakan integer rupiah. Untuk sistem dengan batas nilai transaksi besar, tambahkan validasi batas kuantitas dan total sebelum operasi perkalian/penjumlahan agar tidak terjadi overflow integer.



## ✅ Ringkasan Bab 11a

Bagian 11a membangun keranjang online berbasis session dan checkout yang membaca ulang harga serta stok dari database. Order, item, pengurangan stok etalase, dan stock movement ditulis dalam satu transaksi. Nomor transaksi tetap memakai `orders.id`, sama seperti POS pada Bab 9. Lanjutkan ke Bab 11b untuk detail order, otorisasi, dan alur kurir.
