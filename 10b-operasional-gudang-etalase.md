# Bab 10b — Operasional Gudang, Etalase, & Riwayat

###### [← Sebelumnya: 10a — Pemisahan Stok & Ledger](./10a-pemisahan-stok-ledger.md) | [Daftar Isi](./README.md) | [Lanjut ke 11a — Keranjang & Checkout Online →](./11a-keranjang-checkout-online.md)

---

## 🎯 Konteks

Bab 10a telah menyiapkan kolom stok gudang/etalase, model ledger, serta integrasi POS dan form produk. Bagian 10b menyelesaikan proses operasional: penerimaan barang, pemindahan ke etalase, penyesuaian stok etalase, riwayat pergerakan, dan pembatasan route berdasarkan role. Selesaikan Bab 10a lebih dahulu agar seluruh model dan field yang digunakan di sini sudah tersedia.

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
                                <input class="input input-sm" type="number" name="quantity" min="1" step="1" required placeholder="Jumlah diterima">
                                <input class="input input-sm" type="text" name="note" maxlength="500" placeholder="Catatan (opsional)">
                                <button class="btn btn-primary btn-sm" type="submit">Terima barang</button>
                            </form>
                        </td>
                        <td>
                            <form method="POST" action="{{ route("gudang::send_to_etalase") }}" class="flex min-w-48 flex-col gap-2">
                                {{ csrf_field() }}
                                <input type="hidden" name="product_id" value="{{ product.id }}">
                                <input class="input input-sm" type="number" name="quantity" min="1" max="{{ product.stock }}" step="1" required placeholder="Jumlah dipindahkan">
                                <input class="input input-sm" type="text" name="note" maxlength="500" placeholder="Catatan (opsional)">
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
                                <input class="input input-sm" type="number" name="quantity" min="1" max="{{ product.stock_etalase }}" step="1" required placeholder="Jumlah ditarik">
                                <input class="input input-sm" type="text" name="note" maxlength="500" placeholder="Alasan penyesuaian">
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

Urutan ini menjadi standar tutorial: jalankan `cargo check` lebih dahulu, lalu `laravel migrate:fresh --seed` pada database development yang sudah dipastikan boleh dibangun ulang. Sifat destruktif dan batas penggunaan perintah tersebut dijelaskan pada Prinsip Implementasi di README.

Jika masih muncul `can't create a Product without ...`, periksa atribut `#[default]` pada `member_discount` dan `stock_etalase` di `src/models/product.rs`. Seeder tidak perlu ditambahi field tersebut satu per satu.

Uji alur berikut:

- Barang masuk menambah `stock` dan mencatat `in`.
- Pemindahan mengurangi `stock`, menambah `stock_etalase`, dan mencatat `move`.
- Penjualan mengurangi `stock_etalase` dan mencatat `sale`.
- Penyesuaian mengurangi stok etalase dan mencatat `adjustment`.
- Role yang tidak berhak menerima 403.
- Kegagalan insert ledger membatalkan perubahan stok karena keduanya berada dalam transaksi.

## 🧯 Catatan Jebakan

- **Kolom `stock_etalase` tidak ditemukan** — pastikan kolom tersebut sudah ditambahkan pada file migration `create_products_table` asal, lalu ulangi langkah Verifikasi setelah memastikan konfigurasi database development sudah benar.
- **Ledger tidak konsisten** — update stok dan insert `StockMovement` harus berada dalam transaksi yang sama.
- **Stok menjadi negatif** — periksa ketersediaan sebelum update.
- **Foreign key migration gagal** — pastikan tabel `products` dan `users` telah tersedia.
- **Riwayat stok menampilkan tipe salah** — field Rust ditulis `r#type`, sedangkan nama kolom database tetap `type`.

## ✅ Ringkasan Bab 10b

Pada akhir bab ini, stok gudang dan etalase terpisah, penjualan menggunakan stok etalase, dan setiap pergerakan dicatat di `stock_movements`. Fondasi ini menyiapkan alur barang dari supplier ke gudang, etalase, lalu kasir.
