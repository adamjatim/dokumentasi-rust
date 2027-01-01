# Bab 09 — Kasir POS

###### [← Sebelumnya: 08 — Kelola Produk](./08-kelola-produk.md) | [Daftar Isi](./README.md) | [Lanjut ke 10a: Pemisahan Stok & Ledger →](./10a-pemisahan-stok-ledger.md)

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

Primary key `orders.id` dibuat sejak migration POS ini dan menjadi nomor transaksi untuk semua kanal. Handler `store_order` mengambil ID dari record `Order` yang dibuat, lalu mengarahkan kasir ke struk; template struk menampilkan `#{{ order.id }}`. Bab 11a memakai tabel dan identifier yang sama untuk checkout online, sehingga POS maupun online tidak memiliki kasus `order_number = NULL` dan tidak memerlukan counter harian terpisah.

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

**Penting: jika fungsi `index` sudah dibuat dari versi sebelumnya, ganti seluruh isi fungsi tersebut dengan implementasi di bawah. Jangan mempertahankan versi lama yang hanya mengirim `cart` ke view.** Template POS yang dibuat pada bab ini membutuhkan tiga variabel bernama tepat `products`, `rows`, dan `total`.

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

    // Session hanya menyimpan ID dan quantity. Ambil ulang detail produk untuk tampilan cart.
    let cart = cart_from(&session);
    let mut rows = Vec::new();
    let mut total = 0_i64;

    for item in cart {
        let Some(product) = Product::find(item.product_id).await? else {
            continue;
        };

        if product.published_at.is_none() || item.quantity <= 0 {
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

    Ok(view("kasir.index", data! {
        title => "Kasir POS",
        products,
        rows,
        total,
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

Route model binding mengambil Order dari parameter {order}. Handler ini merender kasir.receipt; template struk lengkap dibuat pada bagian view di bawah.

## 🎨 View POS

Buat direktori resources/views/kasir/, lalu buat **semua tiga file** berikut. Nama file harus cocok dengan nama view yang dikirim oleh handler:

| Pemanggilan handler | File yang wajib tersedia |
|---|---|
| view("kasir.index", ...) | resources/views/kasir/index.html |
| view("kasir.checkout", ...) | resources/views/kasir/checkout.html |
| view("kasir.receipt", ...) | resources/views/kasir/receipt.html |

Nama kasir.index tidak membuat file secara otomatis. Dot notation hanya memetakan nama view ke direktori dan file HTML.

### 1. Halaman utama kasir

Buat resources/views/kasir/index.html:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-6">
    <p class="text-sm font-semibold uppercase tracking-wider text-primary">Transaksi langsung</p>
    <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
    <p class="mt-2 text-sm text-base-content/60">Pilih produk untuk menambahkannya ke keranjang kasir.</p>
</div>

<div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_24rem]">
    <section aria-labelledby="products-heading">
        <div class="mb-4 flex items-center justify-between gap-3">
            <h2 id="products-heading" class="text-xl font-semibold">Produk tersedia</h2>
            <span class="badge badge-outline">{{ products|length }} produk</span>
        </div>

        {% if products %}
            <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {% for product in products %}
                    <article class="card card-border bg-base-100 shadow-sm">
                        <div class="card-body gap-3">
                            <div>
                                <p class="text-xs font-medium uppercase tracking-wider text-base-content/50">{{ product.sku }}</p>
                                <h3 class="mt-1 font-semibold">{{ product.name }}</h3>
                            </div>

                            <p class="text-lg font-bold text-primary">{{ product.price|idr }}</p>

                            <form method="POST" action="{{ route("kasir::add_to_cart") }}" class="card-actions mt-auto">
                                {{ csrf_field() }}
                                <input type="hidden" name="product_id" value="{{ product.id }}">
                                <button type="submit" class="btn btn-primary btn-sm w-full">
                                    Tambahkan ke keranjang
                                </button>
                            </form>
                        </div>
                    </article>
                {% endfor %}
            </div>
        {% else %}
            <div role="status" class="alert">
                <span>Belum ada produk yang dipublikasikan untuk dijual.</span>
            </div>
        {% endif %}
    </section>

    <aside class="card card-border bg-base-100 shadow-sm lg:sticky lg:top-24" aria-labelledby="cart-heading">
        <div class="card-body gap-4">
            <div class="flex items-center justify-between gap-3">
                <h2 id="cart-heading" class="card-title">Keranjang</h2>
                <span class="badge badge-primary">{{ rows|length }} item</span>
            </div>

            {% if rows %}
                <div class="divide-y divide-base-300">
                    {% for row in rows %}
                        <div class="space-y-3 py-4 first:pt-0">
                            <div class="flex items-start justify-between gap-3">
                                <div class="min-w-0">
                                    <p class="font-medium">{{ row.name }}</p>
                                    <p class="mt-1 text-sm text-base-content/60">{{ row.price|idr }} / unit</p>
                                </div>
                                <strong class="whitespace-nowrap">{{ row.subtotal|idr }}</strong>
                            </div>

                            <div class="flex flex-wrap items-center justify-between gap-2">
                                <form method="POST" action="{{ route("kasir::update_quantity") }}" class="flex items-center gap-2">
                                    {{ csrf_field() }}
                                    <input type="hidden" name="product_id" value="{{ row.product_id }}">
                                    <label class="sr-only" for="quantity-{{ row.product_id }}">Jumlah {{ row.name }}</label>
                                    <input
                                        id="quantity-{{ row.product_id }}"
                                        class="input input-sm w-20"
                                        type="number"
                                        name="quantity"
                                        min="0"
                                        step="1"
                                        value="{{ row.quantity }}"
                                        required
                                    >
                                    <button type="submit" class="btn btn-outline btn-sm">Ubah</button>
                                </form>

                                <form method="POST" action="{{ route("kasir::remove_from_cart", row.product_id) }}">
                                    {{ csrf_field() }}
                                    <button type="submit" class="btn btn-ghost btn-sm text-error">Hapus</button>
                                </form>
                            </div>
                        </div>
                    {% endfor %}
                </div>

                <div class="border-t border-base-300 pt-4">
                    <div class="flex items-center justify-between gap-3">
                        <span class="font-semibold">Total sementara</span>
                        <strong class="text-xl text-primary">{{ total|idr }}</strong>
                    </div>
                    <a href="{{ route("kasir::checkout") }}" class="btn btn-primary mt-4 w-full">
                        Lanjut ke checkout
                    </a>
                </div>
            {% else %}
                <div class="rounded-box bg-base-200 p-5 text-center">
                    <p class="font-medium">Keranjang masih kosong</p>
                    <p class="mt-1 text-sm text-base-content/60">Tambahkan produk dari daftar di sebelah kiri.</p>
                </div>
            {% endif %}
        </div>
    </aside>
</div>
{% endblock %}
~~~

Handler index harus mengirim products, rows, dan total. rows adalah data produk yang sudah dibaca ulang dari database berdasarkan ID di session; jangan mengirim cart mentah karena cart hanya berisi product_id dan quantity. Form tambah, ubah jumlah, dan hapus item semuanya menggunakan CSRF token.

### 2. Halaman konfirmasi checkout

Handler checkout mengirim rows dan total. Buat resources/views/kasir/checkout.html:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mx-auto max-w-3xl">
    <div class="mb-6">
        <p class="text-sm font-semibold uppercase tracking-wider text-primary">Pemeriksaan transaksi</p>
        <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
        <p class="mt-2 text-sm text-base-content/60">Periksa jumlah dan total sebelum transaksi disimpan.</p>
    </div>

    <section class="card card-border bg-base-100 shadow-sm">
        <div class="card-body">
            {% if rows %}
                <div class="overflow-x-auto">
                    <table class="table">
                        <thead>
                            <tr>
                                <th>Produk</th>
                                <th class="text-right">Harga</th>
                                <th class="text-right">Jumlah</th>
                                <th class="text-right">Subtotal</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for row in rows %}
                                <tr>
                                    <td class="font-medium">{{ row.name }}</td>
                                    <td class="text-right whitespace-nowrap">{{ row.price|idr }}</td>
                                    <td class="text-right">{{ row.quantity }}</td>
                                    <td class="text-right whitespace-nowrap font-semibold">{{ row.subtotal|idr }}</td>
                                </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>

                <div class="mt-4 flex items-center justify-between gap-4 border-t border-base-300 pt-4">
                    <span class="text-lg font-semibold">Total pembayaran</span>
                    <strong class="text-2xl text-primary">{{ total|idr }}</strong>
                </div>

                <div class="card-actions mt-6 flex-col-reverse justify-end sm:flex-row">
                    <a href="{{ route("kasir::index") }}" class="btn btn-ghost">Kembali ke keranjang</a>
                    <form method="POST" action="{{ route("kasir::store_order") }}">
                        {{ csrf_field() }}
                        <button type="submit" class="btn btn-primary w-full sm:w-auto">
                            Simpan transaksi
                        </button>
                    </form>
                </div>
            {% else %}
                <div role="status" class="alert">
                    <span>Keranjang kosong atau tidak memiliki produk yang masih tersedia.</span>
                </div>
                <div class="card-actions justify-end">
                    <a href="{{ route("kasir::index") }}" class="btn btn-primary">Kembali ke kasir</a>
                </div>
            {% endif %}
        </div>
    </section>
</div>
{% endblock %}
~~~

Harga dan total pada halaman ini hanya untuk pratinjau. Handler store_order tetap wajib membaca ulang produk, harga, publikasi, dan stok di dalam transaksi database sebelum menyimpan order.

### 3. Halaman struk

Buat resources/views/kasir/receipt.html:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mx-auto max-w-2xl">
    <section class="card card-border bg-base-100 shadow-sm">
        <div class="card-body">
            <div class="text-center">
                <p class="text-sm font-semibold uppercase tracking-wider text-primary">{{ app_name }}</p>
                <h1 class="mt-1 text-2xl font-bold">{{ title }}</h1>
                <p class="mt-1 text-sm text-base-content/60">Nomor transaksi: <span class="font-semibold text-base-content">#{{ order.id }}</span></p>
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
            <div class="flex items-center justify-between gap-4 text-lg">
                <span class="font-semibold">Total pembayaran</span>
                <strong class="text-2xl text-primary">{{ order.total|idr }}</strong>
            </div>

            <div class="card-actions justify-center pt-4 print:hidden">
                <button type="button" class="btn btn-outline" onclick="window.print()">Cetak struk</button>
                <a href="{{ route("kasir::index") }}" class="btn btn-primary">Kembali ke kasir</a>
            </div>
        </div>
    </section>
</div>
{% endblock %}
~~~

Ketiga template mewarisi layouts.app, sehingga menggunakan stylesheet Vite, tema daisyUI, dan navbar yang sama. Filter idr berasal dari Bab 2 dan hanya memformat angka saat ditampilkan.

## 🧭 Update Navbar untuk Kasir

Bab 6 sudah menambahkan navbar berbasis variabel global user. Perbarui navbar yang sama di resources/views/layouts/app.html; jangan membuat layout baru atau navbar kedua.

Di dalam <div class="flex-none gap-2">, tambahkan tautan berikut setelah tautan Katalog dan sebelum tautan Dashboard:

~~~html
{% if user %}
    {% if user.role == "kasir" or user.role == "admin" %}
        <a href="{{ route("kasir::index") }}" class="btn btn-primary btn-sm">Kasir POS</a>
    {% endif %}
{% endif %}
~~~

Agar tautan POS juga tersedia pada dropdown akun, tambahkan item berikut di dalam <ul class="menu dropdown-content ...">, setelah item Katalog Produk:

~~~html
{% if user.role == "kasir" or user.role == "admin" %}
    <li>
        <a href="{{ route("kasir::index") }}">Kasir POS</a>
    </li>
{% endif %}
~~~

Jangan menampilkan tautan ini untuk guest, member, gudang, kurir, atau role lain. Kondisi navbar hanya mengatur visibilitas; perlindungan sebenarnya tetap dilakukan oleh middleware Authenticate dan require_role pada route POS.

## 🧭 Route POS

Handler pada **src/http/handlers/kasir.rs** sudah dibuat pada bagian keranjang dan checkout di atas. Sebelum route memanggil handler tersebut, daftarkan modulnya pada **src/http/handlers/mod.rs**:

~~~rust
// src/http/handlers/mod.rs
pub mod kasir;
~~~

Buat file route domain **src/routes/web/pos.rs**:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::kasir;
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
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
}
~~~

Setelah file route dibuat, buka **src/routes/web.rs**:

1. Tambahkan deklarasi **mod pos;** bersama deklarasi modul route domain lainnya.
2. Di dalam group **share_context** yang sudah ada, tambahkan pemanggilan **pos::routes(route);**.
3. Jangan memindahkan atau menggandakan fallback. Fallback web tetap satu kali di aggregator dan harus berada setelah pemanggilan seluruh modul.

Dengan demikian, **web.rs** tetap menjadi entry point route web, sedangkan seluruh endpoint POS dikelola di **web/pos.rs**. Tidak perlu mengubah **src/app.rs**.

Sebelum menjalankan route, pastikan ketiga template pada bagian **View POS** sudah dibuat dengan path dan nama persis seperti tabel di atas. Setiap form POST di view harus menyertakan CSRF token, termasuk tambah item, ubah jumlah, hapus item, dan simpan transaksi.

## 🚀 Verifikasi

~~~bash
cargo check
laravel migrate:fresh --seed
laravel route:list
npm run dev
~~~

Sebelum smoke test, pastikan file berikut benar-benar ada di aplikasi (bukan hanya tertulis di dokumentasi):

- [ ] `resources/views/kasir/index.html`
- [ ] `resources/views/kasir/checkout.html`
- [ ] `resources/views/kasir/receipt.html`

Uji login sebagai kasir, buka `GET /kasir`, tambahkan produk, ubah jumlah, hapus item, lalu buka `GET /kasir/checkout` dan simpan transaksi. Pastikan halaman struk tampil setelah transaksi berhasil. Periksa tabel `orders`, `order_items`, dan `products`.

## 🧯 Catatan Jebakan

- **View kasir tidak ditemukan (500)** — pastikan direktori `resources/views/kasir/` dan ketiga file `index.html`, `checkout.html`, serta `receipt.html` sudah dibuat dengan ejaan huruf kecil yang tepat. Nama view pada handler harus cocok dengan path file.
- **`rows` undefined pada `kasir/index.html`** — handler `index` masih mengirim `cart` seperti implementasi lama. Ganti seluruh fungsi `index` dengan versi pada bagian Keranjang di atas; pastikan context `kasir.index` mengirim `products`, `rows`, dan `total`. Jangan sekadar mengganti `rows` di template menjadi `cart`, karena setiap `CartItem` hanya berisi ID produk dan quantity, bukan nama, harga, atau subtotal.
- **Keranjang tidak menampilkan nama/harga produk** — halaman index harus memakai `rows` hasil pembacaan ulang database, bukan hanya menampilkan struktur session `CartItem`.
- **Session API tidak ditemukan** — gunakan `Session` extractor dan method `get/put`.
- **Keranjang menyimpan harga yang dapat dimanipulasi** — simpan ID dan quantity saja; baca harga dari database.
- **Order tersimpan tetapi stok tidak berubah** — semua operasi tulis harus berada dalam `laravel::db::transaction`.
- **Foreign key gagal** — pastikan migration parent table dijalankan sebelum child table.
- **Seeder/model lama memakai `save()`** — gunakan `create!` dan `update!`.

## ✅ Ringkasan Bab 9

Kasir sekarang memiliki session cart, checkout, pencatatan order dan item, pengurangan stok, serta struk. Bab berikutnya memisahkan stok gudang dan etalase dan mencatat setiap pergerakannya.
