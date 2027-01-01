# Bab 11b — Detail Pesanan & Kurir

###### [← Sebelumnya: 11a — Keranjang & Checkout Online](./11a-keranjang-checkout-online.md) | [Daftar Isi](./README.md) | [Lanjut ke 12 — Laporan & Dashboard Manajer →](./12-laporan-dashboard.md)

---

## 🎯 Konteks

Bagian ini melanjutkan model Order dan checkout dari Bab 11a. Detail pesanan memakai identifier yang sama dengan POS, yaitu `orders.id` yang ditampilkan sebagai `#ID`. Fokusnya adalah pemeriksaan hak akses, snapshot item order, penugasan kurir, dan transisi status pengiriman.

## 🧾 Detail Pesanan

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
                Nomor pesanan: <span class="font-semibold text-base-content">#{{ order.id }}</span>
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
                                <select class="select w-full" name="courier_id" required>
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

Kolom `courier_id` pada migration `create_orders_table` menjadi foreign key nullable ke `users`: nilainya `NULL` sampai admin menetapkan kurir. Handler `courier_orders::assign` mencari user yang dipilih, memastikan `courier.role == "kurir"`, lalu menulis `Some(courier.id as i64)` ke `current.courier_id` di dalam transaksi setelah mengunci order. Order hanya dapat ditugaskan ketika bertipe `online` dan berstatus `pending`. Handler `mark_shipping` dan `mark_delivered` kemudian membandingkan `current.courier_id` dengan ID pengguna yang sedang login, sehingga kurir lain atau order yang belum ditugaskan tidak dapat menjalankan transisi.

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
- **kasir** untuk melihat order POS yang selesai atau order online yang telah diterima ketika memproses retur; handler menentukan apakah aksi retur tersedia.
- **kurir** untuk petugas pengiriman dan hanya dapat membuka order yang ditugaskan kepadanya.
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

        // Satu route detail dipakai oleh member, kasir, kurir, dan admin.
        // Allow-list berada di route; orders::show tetap memvalidasi kepemilikan,
        // penugasan kurir, serta status transaksi sebelum menampilkan data.
        route
            .prefix("/pesanan")
            .middleware(require_role::require_role(&["member", "kasir", "kurir", "admin"]))
            .group(|route| {
                route.get("/{order}", orders::show);
            });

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
- **Nomor pesanan tidak konsisten antara kanal** — tampilkan `#orders.id` pada POS dan online; jangan membuat counter harian berbasis `count + 1`.
- **API lama `.save()`** — gunakan macro model `create!` dan `update!` sesuai operasi.

## ✅ Ringkasan Bab 11b

Bagian ini menyelesaikan halaman detail pesanan, pemeriksaan kepemilikan/penugasan, penugasan kurir oleh admin, dan transisi status pengiriman. Harga serta stok tetap diverifikasi pada saat checkout di Bab 11a; handler detail dan pengiriman memeriksa role, pemilik order, kurir yang ditugaskan, dan status order di server.


