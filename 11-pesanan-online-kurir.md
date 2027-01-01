# Bab 11 — Pesanan Online & Kurir

###### [← Sebelumnya: 10 — Stok Gudang & Etalase](./10-stok-gudang-etalase.md) | [Daftar Isi](./README.md) | [Lanjut ke 12: Laporan & Dashboard Manajer →](./12-laporan-dashboard.md)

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
table.string("order_number").nullable();
table.string("address").nullable();
table.string("phone").nullable();
table.foreign_id("courier_id").nullable().references("users").null_on_delete();
table.timestamp("shipping_at").nullable();
table.timestamp("delivered_at").nullable();
table.timestamps();
~~~

Jangan membuat file migration terpisah untuk kolom pengiriman. Field alamat dan waktu pengiriman nullable karena transaksi POS tidak membutuhkan data tersebut. Jika `order_number` akan dipakai sebagai identifier publik, tambahkan unique index melalui schema builder yang tersedia pada versi dependency proyek. Jangan mengandalkan hitungan order harian sebagai nomor unik karena dua checkout yang bersamaan dapat menghasilkan nomor sama.

Setelah migration asal dan model `Order` diperbarui, jalankan `cargo check`, lalu `laravel migrate:fresh --seed` pada database development. Perintah ini menghapus seluruh data pada database yang dipilih sebelum membangun ulang skema dan menjalankan seeder. Jangan gunakan pada database produksi atau database yang datanya ingin dipertahankan.

## 🧱 Update Model Order

Sesuaikan `src/models/order.rs` dengan kolom tambahan. Pertahankan field dari Bab 9; bagian berikut menunjukkan field tambahan yang perlu dimasukkan:

```rust
pub order_type: String,
pub order_number: Option<String>,
pub address: Option<String>,
pub phone: Option<String>,
pub courier_id: Option<i64>,
pub shipping_at: Option<Timestamp>,
pub delivered_at: Option<Timestamp>,
```

Gunakan tipe yang sama dengan model dan schema yang sudah dipakai proyek. Jika `order_number` dibuat wajib setelah data lama dimigrasikan, ubah menjadi `String` setelah migration backfill selesai. Jangan langsung mengubah kolom nullable menjadi wajib ketika masih ada record lama tanpa nilai.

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
                                    <input id="online-quantity-{{ row.product_id }}" class="input input-bordered input-sm w-20" type="number" name="quantity" min="0" max="999" value="{{ row.quantity }}" required>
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
                        <textarea class="textarea textarea-bordered w-full" name="address" rows="3" maxlength="500" required placeholder="Nama jalan, nomor rumah, RT/RW, kelurahan, kecamatan"></textarea>
                    </fieldset>
                    <fieldset class="fieldset">
                        <legend class="fieldset-legend">Nomor telepon</legend>
                        <input class="input input-bordered w-full" type="tel" name="phone" maxlength="30" required placeholder="Nomor yang dapat dihubungi">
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

Implementasi berikut menggunakan model dan ledger dari Bab 9–10. Pastikan migration Bab 9 sudah menambahkan `order_type` dengan default `pos`, dan model `Order` sudah memuat `order_type`, `order_number`, `address`, `phone`, `shipping_at`, serta `delivered_at`.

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
            order_number: None::<String>,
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

### Handler detail order

Tambahkan handler detail pada **src/http/handlers/orders.rs**. Selain order dan item, halaman juga membutuhkan daftar pilihan kurir untuk admin serta flag otorisasi untuk menampilkan tombol transisi status.

Tambahkan DTO kurir dan ganti fungsi `show` sebelumnya dengan implementasi berikut:

~~~rust
#[derive(Debug, db::FromRow, Serialize)]
struct CourierOption {
    id: u64,
    name: String,
}

pub async fn show(
    auth: Auth<User>,
    order: Order,
) -> laravel::Result<View> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    let allowed = match user.role.as_str() {
        "admin" => true,
        "member" => order.user_id == user.id as i64,
        "kurir" => order.courier_id == Some(user.id as i64),
        "kasir" => {
            (order.order_type == "pos" && order.status == "completed")
                || (order.order_type == "online" && order.status == "delivered")
        }
        _ => false,
    };

    if !allowed {
        laravel::abort!(403);
    }

    let items = OrderItem::query()
        .filter(OrderItem::order_id.eq(order.id))
        .get()
        .await?;

    let can_assign_courier =
        user.role == "admin"
            && order.order_type == "online"
            && order.status == "pending";

    let can_manage_delivery =
        order.order_type == "online"
            && (user.role == "admin"
                || (user.role == "kurir" && order.courier_id == Some(user.id as i64)));

    let can_cancel =
        order.order_type == "online"
            && order.status == "pending"
            && (user.role == "admin"
                || (user.role == "member" && order.user_id == user.id as i64));

    let return_eligible =
        (order.order_type == "pos" && order.status == "completed")
            || (order.order_type == "online" && order.status == "delivered");

    let can_receive_return =
        return_eligible && (user.role == "admin" || user.role == "kasir");

    let couriers: Vec<CourierOption> = if can_assign_courier {
        db::table("users")
            .select(["id", "name"])
            .filter(col("role").eq("kurir"))
            .order_by("name")
            .get()
            .await?
    } else {
        Vec::new()
    };

    Ok(view("orders.show", data! {
        title => "Detail Pesanan",
        order,
        items,
        couriers,
        can_assign_courier,
        can_manage_delivery,
        can_cancel,
        can_receive_return,
    }))
}
~~~

DTO `CourierOption` hanya mengambil kolom `id` dan `name`; jangan mengirim seluruh record User ke template hanya untuk membuat pilihan kurir. Daftar kurir hanya diambil ketika admin membuka order online yang masih `pending`. Flag `can_assign_courier` dan `can_manage_delivery` dihitung di server; template hanya menggunakannya untuk menampilkan kontrol, sedangkan handler route tetap memvalidasi role, penugasan, dan status.

### View detail order

Buat **resources/views/orders/show.html**. Ganti seluruh isi template lama dengan kode berikut:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mx-auto max-w-5xl">
    <div class="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
            {% if order.order_type == "online" %}
                <p class="text-sm font-semibold uppercase tracking-wider text-primary">Pesanan online</p>
            {% else %}
                <p class="text-sm font-semibold uppercase tracking-wider text-primary">Transaksi kasir</p>
            {% endif %}
            <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
            <p class="mt-2 text-sm text-base-content/60">
                Nomor pesanan:
                {% if order.order_number %}
                    <span class="font-semibold text-base-content">{{ order.order_number }}</span>
                {% else %}
                    <span class="font-semibold text-base-content">#{{ order.id }}</span>
                {% endif %}
            </p>
        </div>

        {% if order.status == "pending" %}
            <span class="badge badge-warning badge-lg">Menunggu diproses</span>
        {% elif order.status == "shipping" %}
            <span class="badge badge-info badge-lg">Dalam pengiriman</span>
        {% elif order.status == "delivered" %}
            <span class="badge badge-success badge-lg">Telah diterima</span>
        {% elif order.status == "cancelled" %}
            <span class="badge badge-error badge-lg">Dibatalkan</span>
        {% else %}
            <span class="badge badge-ghost badge-lg">{{ order.status }}</span>
        {% endif %}
    </div>

    <div class="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <section class="card card-border bg-base-100 shadow-sm lg:col-span-2">
            <div class="card-body">
                <div class="flex items-center justify-between gap-3">
                    <h2 class="card-title">Item pesanan</h2>
                    <span class="badge badge-outline">{{ items | length }} item</span>
                </div>

                <div class="overflow-x-auto">
                    <table class="table">
                        <thead>
                            <tr>
                                <th>Produk</th>
                                <th class="text-right">Harga</th>
                                <th class="text-center">Jumlah</th>
                                <th class="text-right">Subtotal</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for item in items %}
                            <tr>
                                <td class="min-w-40">
                                    <span class="font-medium">{{ item.product_name }}</span>
                                </td>
                                <td class="whitespace-nowrap text-right">{{ item.price|idr }}</td>
                                <td class="text-center">{{ item.quantity }}</td>
                                <td class="whitespace-nowrap text-right font-semibold">{{ item.subtotal|idr }}</td>
                            </tr>
                            {% else %}
                            <tr>
                                <td colspan="4" class="py-8 text-center text-base-content/60">
                                    Tidak ada item pada pesanan ini.
                                </td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>

                <div class="divider my-1"></div>
                <div class="flex items-center justify-between gap-4">
                    <span class="font-semibold">Total pesanan</span>
                    <strong class="text-2xl text-primary">{{ order.total|idr }}</strong>
                </div>
                {% if order.order_type == "online" %}
                    <p class="text-xs text-base-content/60">Pembayaran: Cash on Delivery (COD)</p>
                {% else %}
                    <p class="text-xs text-base-content/60">Jenis transaksi: Penjualan langsung melalui POS</p>
                {% endif %}
            </div>
        </section>

        <div class="space-y-5">
            {% if order.order_type == "online" %}
            <section class="card card-border bg-base-100 shadow-sm">
                <div class="card-body">
                    <h2 class="card-title">Informasi pengiriman</h2>

                    <div>
                        <p class="text-xs font-semibold uppercase tracking-wider text-base-content/50">Alamat</p>
                        {% if order.address %}
                            <p class="mt-1 whitespace-pre-line">{{ order.address }}</p>
                        {% else %}
                            <p class="mt-1 text-sm text-base-content/60">Tidak ada alamat pengiriman.</p>
                        {% endif %}
                    </div>

                    <div>
                        <p class="text-xs font-semibold uppercase tracking-wider text-base-content/50">Nomor telepon</p>
                        {% if order.phone %}
                            <p class="mt-1 font-medium">{{ order.phone }}</p>
                        {% else %}
                            <p class="mt-1 text-sm text-base-content/60">Tidak tersedia.</p>
                        {% endif %}
                    </div>

                    <div>
                        <p class="text-xs font-semibold uppercase tracking-wider text-base-content/50">Kurir</p>
                        {% if order.courier_id %}
                            <p class="mt-1 font-medium">ID pengguna #{{ order.courier_id }}</p>
                        {% else %}
                            <p class="mt-1 text-sm text-base-content/60">Belum ditugaskan.</p>
                        {% endif %}
                    </div>
                </div>
            </section>
            {% else %}
            <section class="card card-border bg-base-100 shadow-sm">
                <div class="card-body">
                    <h2 class="card-title">Informasi transaksi</h2>
                    <p class="text-sm text-base-content/60">Transaksi ini dibuat melalui kasir POS dan tidak memerlukan alamat pengiriman maupun penugasan kurir.</p>
                </div>
            </section>
            {% endif %}

            {% if can_assign_courier %}
            <section class="card card-border bg-base-100 shadow-sm">
                <div class="card-body">
                    <h2 class="card-title">Tugaskan kurir</h2>
                    {% if couriers %}
                        <form method="POST" action="{{ route("courier_orders::assign", order) }}" class="space-y-3">
                            {{ csrf_field() }}
                            <fieldset class="fieldset">
                                <legend class="fieldset-legend">Pilih kurir</legend>
                                <select class="select select-bordered w-full" name="courier_id" required>
                                    <option value="" disabled selected>Pilih akun kurir</option>
                                    {% for courier in couriers %}
                                        <option value="{{ courier.id }}">{{ courier.name }}</option>
                                    {% endfor %}
                                </select>
                            </fieldset>
                            <button type="submit" class="btn btn-primary w-full">Simpan penugasan</button>
                        </form>
                    {% else %}
                        <p class="text-sm text-base-content/60">Belum ada akun dengan role kurir.</p>
                    {% endif %}
                </div>
            </section>
            {% endif %}

            {% if can_manage_delivery and order.status == "pending" %}
            <section class="card card-border bg-base-100 shadow-sm">
                <div class="card-body">
                    <h2 class="card-title">Proses pengiriman</h2>
                    <p class="text-sm text-base-content/60">Mulai pengiriman setelah pesanan siap dibawa.</p>
                    <form method="POST" action="{{ route("courier_orders::mark_shipping", order) }}">
                        {{ csrf_field() }}
                        <button type="submit" class="btn btn-primary w-full">Mulai pengiriman</button>
                    </form>
                </div>
            </section>
            {% elif can_manage_delivery and order.status == "shipping" %}
            <section class="card card-border bg-base-100 shadow-sm">
                <div class="card-body">
                    <h2 class="card-title">Konfirmasi penerimaan</h2>
                    <p class="text-sm text-base-content/60">Tandai pesanan setelah barang diterima pelanggan.</p>
                    <form method="POST" action="{{ route("courier_orders::mark_delivered", order) }}">
                        {{ csrf_field() }}
                        <button type="submit" class="btn btn-success w-full">Tandai telah diterima</button>
                    </form>
                </div>
            </section>
            {% endif %}
        </div>
    </div>

    <div class="mt-6">
        <a href="{{ route("products::index") }}" class="btn btn-ghost">Kembali ke katalog</a>
    </div>
</div>
{% endblock %}
~~~

Template menggunakan layout utama sehingga navbar dan konteks pengguna tetap konsisten. Alamat dan telepon hanya ditampilkan jika tersedia; ini juga membuat halaman aman ketika dibuka untuk order yang tidak menggunakan pengiriman. Nilai uang diambil dari snapshot `order_items.price` dan `order_items.subtotal`, bukan dihitung ulang dari harga produk terkini.

Semua form POST menyertakan CSRF token. Form penugasan dan tombol status hanya ditampilkan berdasarkan flag yang dihitung handler, tetapi validasi pada `courier_orders::assign`, `mark_shipping`, dan `mark_delivered` tetap menjadi lapisan keamanan utama.


## 🚚 Status Pengiriman

Kolom `courier_id` pada migration `create_orders_table` menjadi foreign key nullable ke `users`. Admin menetapkan kurir; kurir hanya dapat mengubah status order yang ditugaskan kepadanya.

Tambahkan handler berikut pada `src/http/handlers/courier_orders.rs`:

```rust
use laravel::auth::Auth;
use laravel::model::update;
use laravel::prelude::*;

use crate::models::{Order, User};

pub async fn assign(
    auth: Auth<User>,
    order: Order,
    Valid(input): Valid<AssignCourierInput>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };
    if user.role != "admin" {
        laravel::abort!(403);
    }

    let Some(courier) = User::find(input.courier_id).await? else {
        laravel::abort!(404, "Kurir tidak ditemukan.");
    };
    if courier.role != "kurir" {
        laravel::abort!(422, "User yang dipilih bukan kurir.");
    }

    laravel::db::transaction_with_attempts(3, async |_tx| {
        let Some(mut current) = Order::query()
            .filter(Order::id.eq(order.id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        if current.order_type != "online" || current.status != "pending" {
            laravel::abort!(422, "Hanya order online pending yang dapat ditugaskan.");
        }

        update!(current { courier_id: Some(courier.id as i64) }).await?;
        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}

#[laravel::input]
#[validate(authenticated)]
pub struct AssignCourierInput {
    #[validate(required, min_value(1))]
    pub courier_id: u64,
}

pub async fn mark_shipping(
    auth: Auth<User>,
    order: Order,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    laravel::db::transaction_with_attempts(3, async |_tx| {
        let Some(mut current) = Order::query()
            .filter(Order::id.eq(order.id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        if current.courier_id != Some(user.id as i64) && user.role != "admin" {
            laravel::abort!(403);
        }
        if current.order_type != "online" || current.status != "pending" {
            laravel::abort!(422, "Hanya order online berstatus pending yang dapat mulai dikirim.");
        }

        update!(current {
            status: "shipping",
            shipping_at: Some(laravel::now()),
        })
        .await?;
        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}

pub async fn mark_delivered(
    auth: Auth<User>,
    order: Order,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    laravel::db::transaction_with_attempts(3, async |_tx| {
        let Some(mut current) = Order::query()
            .filter(Order::id.eq(order.id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        if current.courier_id != Some(user.id as i64) && user.role != "admin" {
            laravel::abort!(403);
        }
        if current.order_type != "online" || current.status != "shipping" {
            laravel::abort!(422, "Hanya order online berstatus shipping yang dapat ditandai diterima.");
        }

        update!(current {
            status: "delivered",
            delivered_at: Some(laravel::now()),
        })
        .await?;
        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}
```

## 🧭 Route dan Role

Gunakan role konsisten yang diperkenalkan pada Bab 6:

- **member** untuk pembeli yang login.
- **kurir** untuk petugas pengiriman.
- **admin** untuk pengawasan dan penugasan kurir.

Setelah ketiga file handler selesai dibuat, daftarkan modul pada **src/http/handlers/mod.rs**:

~~~rust
// src/http/handlers/mod.rs
pub mod online_cart;
pub mod orders;
pub mod courier_orders;
~~~

Tempatkan helper session dan handler keranjang pada **online_cart.rs**, handler checkout/detail pada **orders.rs**, serta penugasan/status kurir pada **courier_orders.rs**. Pertahankan deklarasi modul lain yang sudah ada.

Buat route domain **src/routes/web/online.rs**:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::{courier_orders, online_cart, orders};
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
    route.middleware(Authenticate).group(|route| {
        route
            .prefix("/keranjang")
            .middleware(require_role::require_role(&["member"]))
            .group(|route| {
                route.get("/", online_cart::show);
                route.post("/items", online_cart::add);
                route.patch("/items", online_cart::update);
                route.delete("/items/{product_id}", online_cart::remove);
            });

        // Satu route detail dipakai oleh member, kurir, dan admin.
        // orders::show memvalidasi hak akses berdasarkan role dan kepemilikan.
        route.get("/pesanan/{order}", orders::show);

        route
            .prefix("/pesanan")
            .middleware(require_role::require_role(&["member"]))
            .group(|route| {
                route.post("/checkout", orders::store_order);
            });

        route
            .prefix("/kurir")
            .middleware(require_role::require_role(&["kurir", "admin"]))
            .group(|route| {
                route.post("/pesanan/{order}/shipping", courier_orders::mark_shipping);
                route.post("/pesanan/{order}/delivered", courier_orders::mark_delivered);
            });

        route
            .prefix("/admin")
            .middleware(require_role::require_role(&["admin"]))
            .group(|route| {
                route.post("/pesanan/{order}/kurir", courier_orders::assign);
            });
    });
}
~~~

Setelah file route dibuat, buka **src/routes/web.rs**:

1. Tambahkan deklarasi **mod online;** bersama deklarasi route domain lainnya.
2. Di dalam group **share_context** yang sudah ada, tambahkan pemanggilan **online::routes(route);**.
3. Jangan menambahkan route detail **GET /pesanan/{order}** di modul lain; handler detail harus didaftarkan tepat satu kali.
4. Pertahankan fallback web pada bagian paling akhir aggregator.

Handler **orders::show** didaftarkan tepat satu kali pada **GET /pesanan/{order}** di dalam grup **Authenticate**, bukan diulang pada grup member, kurir, dan admin. Handler tersebut harus memeriksa hak akses sebelum menampilkan data: member hanya dapat membaca order dengan **order.user_id == user.id as i64**; kurir hanya dapat membaca order dengan **order.courier_id == Some(user.id as i64)**; admin dapat membaca semua order. Jangan hanya menyembunyikan link di template. Route detail dapat diakses oleh role yang sudah login, tetapi handler menolak role atau pemilik yang tidak sesuai.

Setiap form POST/PATCH/DELETE pada route web wajib menyertakan CSRF token. Handler **orders::show** menggunakan route model binding dan pemeriksaan kepemilikan sebelum data dikirim ke view.

## 🧯 Catatan Jebakan

- **Harga berubah setelah produk masuk keranjang** — hitung ulang dari database saat checkout; member selalu membayar `price - member_discount`, bukan harga yang disimpan di session atau dikirim browser.
- **Stok tidak cukup** — validasi seluruh item dalam transaksi sebelum menulis order.
- **Order tercipta sebagian** — seluruh insert dan update stok harus atomik.
- **Keranjang kasir dan online bercampur** — gunakan key session berbeda.
- **Member dapat membuka order orang lain** — periksa `order.user_id` terhadap user aktif.
- **Dua nomor order sama** — gunakan ID/sequence database atau unique constraint; jangan mengandalkan `count + 1`.
- **API lama `.save()`** — gunakan macro model `create!` dan `update!` sesuai operasi.

## ✅ Ringkasan Bab 11

Bab ini menambahkan keranjang online, checkout, dan alur kurir. Prinsip utamanya: harga dan stok diverifikasi di server, perubahan multi-tabel dilakukan dalam transaksi, dan setiap akses order diperiksa berdasarkan kepemilikan serta role.


