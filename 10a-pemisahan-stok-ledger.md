# Bab 10a — Pemisahan Stok, Ledger, & Integrasi POS

###### [← Sebelumnya: 09 — Kasir POS](./09-kasir-pos.md) | [Daftar Isi](./README.md) | [Lanjut ke 10b — Operasional Gudang & Etalase →](./10b-operasional-gudang-etalase.md)

---

## 🎯 Konteks

Pada Bab 9, produk hanya memiliki satu kolom stok. Dalam operasional toko grosir, stok gudang dan stok etalase memiliki fungsi berbeda: gudang menyimpan persediaan, sedangkan etalase menyimpan barang yang siap dijual.

Bab 10a menetapkan dua lokasi stok, membuat ledger `stock_movements`, lalu menyelaraskan transaksi POS dan form produk dengan skema tersebut. Bab 10b melanjutkan dengan handler penerimaan/pemindahan barang, penyesuaian etalase, tampilan riwayat, dan route operasional.

## 🗄️ Migration — Pisahkan Stok

Tambahkan `stock_etalase` ke migration `create_products_table` yang dibuat pada Bab 3 dan diperbarui pada Bab 7. Letakkan kolom di dalam closure `create("products", ...)`, setelah `stock`. Strategi umum pengembangan skema tutorial dirangkum pada README:

~~~rust
table.integer("stock").default(0);
table.integer("stock_etalase").default(0);
~~~

Setelah diperbarui, migration `create_products_table` menghasilkan kedua kolom: `stock` untuk saldo gudang dan `stock_etalase` untuk saldo etalase.

Kolom `stock` dari Bab 3 tetap dipertahankan sebagai stok gudang. Kolom `stock_etalase` baru dimulai dari nol. Petugas gudang kemudian memindahkan barang ke etalase melalui handler `send_to_etalase`; jangan menyalin atau memindahkan saldo secara otomatis saat migration.

Selesaikan migration, model, dan integrasi transaksi POS/admin pada bagian 10a. Handler serta view operasional Gudang/Etalase dibuat pada Bab 10b; verifikasi database dilakukan setelah kedua bagian selesai.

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
- Bab 10a menambahkan `#[default]` pada `stock_etalase`.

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

### E. Perbarui stok pada detail produk publik

Halaman detail produk pada Bab 7 dibuat sebelum stok gudang dan etalase dipisahkan, sehingga pada tahap itu template masih membaca `product.stock`. Setelah perubahan skema di Bab 10a, nilai tersebut adalah saldo gudang dan tidak boleh ditampilkan sebagai ketersediaan kepada pembeli. Perbarui **resources/views/products/show.html** agar halaman publik hanya menampilkan saldo etalase:

~~~html
<span class="badge badge-success badge-outline">Stok etalase {{ product.stock_etalase }}</span>

<div class="stat px-0">
    <div class="stat-title">Stok etalase</div>
    <div class="stat-value text-primary">{{ product.stock_etalase }}</div>
    <div class="stat-desc">Unit siap dijual</div>
</div>
~~~

Ganti kedua ekspresi `product.stock` pada template detail Bab 7 dengan `product.stock_etalase`, termasuk badge ketersediaan dan nilai pada panel informasi. Setelah perubahan, pastikan tidak ada akses properti `product.stock` secara langsung pada **resources/views/products/show.html**; properti stok yang boleh dirujuk di template publik hanya `product.stock_etalase`. Nilai `stock` hanya ditampilkan pada antarmuka internal dengan label **Stok Gudang**; halaman publik memakai **Stok etalase**.


## ✅ Ringkasan Bab 10a

Bagian ini menetapkan kontrak dua lokasi stok: `stock` tetap menjadi saldo gudang dan `stock_etalase` menjadi saldo siap jual. Model serta migration `StockMovement` menjadi ledger, sementara POS dan CRUD produk diperbarui agar setiap penjualan mencatat pergerakan stok dan perubahan persediaan tidak lagi dilakukan melalui form identitas produk. Lanjutkan ke Bab 10b untuk handler dan antarmuka operasional Gudang/Etalase.
