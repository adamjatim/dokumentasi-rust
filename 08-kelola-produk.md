# Bab 08 — Kelola Produk

###### [← Sebelumnya: 07 — Katalog Harga Member](./07-katalog-harga-member.md) | [Daftar Isi](./README.md) | [Lanjut ke 09: Kasir POS →](./09-kasir-pos.md)

---

## 🎯 Konteks

Produk masih dimasukkan melalui seeder. **Editor** dan **admin** membutuhkan halaman untuk menambah, mengubah, menghapus, serta memublikasikan produk. Role `manajer` tidak termasuk allow-list CRUD produk karena tanggung jawabnya adalah membaca laporan pada Bab 12.

Bab ini memakai `#[laravel::input]`, `Valid<T>`, fill struct, `create!`, dan `update!` sesuai API Laravel Rust v0.7.0.

## 🧾 Input Produk

Buat file `src/http/handlers/admin_products.rs` terlebih dahulu. Deklarasi modul `admin_products` dan `published_products` dilakukan bersama-sama pada bagian Publish dan Unpublish, setelah kedua file handler tersedia dan sebelum route didaftarkan.

Di file handler, definisikan input:

~~~rust
use laravel::model::{create, update};
use laravel::prelude::*;
use laravel::validation::invalid;
use laravel::view::View;

use crate::models::Product;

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

    #[validate(required, min_value(0))]
    pub stock: i64,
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

    #[validate(required, min_value(0))]
    pub stock: i64,
}
~~~

Fill struct membatasi kolom yang dapat diisi dari request. Field seperti `published_at`, `id`, dan timestamps tidak dapat ditentukan pengguna melalui form ini. Handler wajib memvalidasi hubungan kedua field: `member_discount` tidak boleh negatif dan tidak boleh melebihi `price`. Validasi `min_value(0)` saja belum cukup untuk aturan lintas-field.

`#[validate(authenticated)]` memastikan hanya pengguna login yang dapat mengirim input. Pembatasan role tetap dilakukan oleh middleware route. Validasi bukan pengganti otorisasi.

Pada tahap Bab 8, `stock` masih merupakan satu-satunya saldo persediaan produk. Setelah Bab 10a memperkenalkan ledger stok, pertahankan nama properti database `stock` sebagai saldo gudang, tetapi hapus field stok dari input CRUD admin agar perubahan persediaan hanya dilakukan melalui handler Gudang dan tercatat di `stock_movements`. Bab 10a juga mengubah label tampilan menjadi "Stok Gudang"; jangan membuat kolom database baru hanya untuk label tersebut.

## 🧩 Handler CRUD

Tambahkan handler berikut pada file yang sama:

~~~rust
pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .order_by(Product::id.desc())
        .get()
        .await?;

    Ok(view("admin.products.index", data! {
        title => "Kelola Produk",
        products,
    }))
}

pub async fn create() -> View {
    view("admin.products.create", data! {
        title => "Tambah Produk",
    })
}

pub async fn store(Valid(input): Valid<StoreProduct>) -> laravel::Result<Redirect> {
    if input.member_discount > input.price {
        invalid!(member_discount => "Potongan member tidak boleh melebihi harga normal.");
    }

    create!(Product {
        published_at: None,
        ..input
    })
    .await?;

    Ok(Redirect::to("/admin/products"))
}

pub async fn edit(product: Product) -> View {
    view("admin.products.edit", data! {
        title => "Edit Produk",
        product,
    })
}

pub async fn update(
    mut product: Product,
    Valid(input): Valid<UpdateProduct>,
) -> laravel::Result<Redirect> {
    if input.member_discount > input.price {
        invalid!(member_discount => "Potongan member tidak boleh melebihi harga normal.");
    }

    let duplicate = Product::query()
        .filter(Product::sku.eq(&input.sku))
        .filter(Product::id.ne(product.id))
        .exists()
        .await?;

    if duplicate {
        invalid!(sku => "SKU sudah digunakan produk lain.");
    }

    update!(product { ..input }).await?;

    Ok(Redirect::to("/admin/products"))
}

pub async fn destroy(product: Product) -> laravel::Result<Redirect> {
    product.delete().await?;

    Ok(Redirect::to("/admin/products"))
}
~~~

`Valid<T>` harus menjadi parameter handler terakhir karena extractor membaca request body. `create!` memasukkan record baru dan mengembalikan model tersimpan. `update!` hanya menulis field yang diberikan. `delete()` menghapus record dan mengonsumsi model.

Validasi SKU saat create menggunakan `unique(Product::sku)`. Saat update, query manual mengecualikan ID produk yang sedang diubah; jika duplikat ditemukan, `invalid!` mengembalikan error validasi ke form.

## 📣 Publish dan Unpublish

Pisahkan aksi publikasi menjadi sub-resource `published_products`, bukan menambah custom verb ke handler produk. Buat file `src/http/handlers/published_products.rs`:

~~~rust
use laravel::model::update;
use laravel::prelude::*;

use crate::models::Product;

pub async fn store(mut product: Product) -> laravel::Result<Redirect> {
    update!(product { published_at: Some(laravel::now()) }).await?;
    Ok(Redirect::back())
}

pub async fn destroy(mut product: Product) -> laravel::Result<Redirect> {
    update!(product { published_at: None }).await?;
    Ok(Redirect::back())
}
~~~

Setelah kedua file handler dibuat, daftarkan keduanya pada `src/http/handlers/mod.rs` sebelum route di bawah ditulis:

~~~rust
// src/http/handlers/mod.rs
pub mod admin_products;
pub mod published_products;
~~~

Pertahankan deklarasi modul lain yang sudah ada dan jangan menduplikasi deklarasi jika salah satunya sudah terdaftar.

## 🧭 Route Admin

Pada Bab 6, grup **/admin** sementara hanya mengarahkan pengguna admin/editor ke dashboard. Sekarang ganti isi modul **src/routes/web/admin.rs** dengan route CRUD produk berikut. Jangan menambahkan grup **/admin** kedua di aggregator atau membuat fungsi route baru yang menduplikasi prefix tersebut.

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::{admin_products, published_products};
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
    route
        .prefix("/admin")
        .middleware(Authenticate)
        .middleware(require_role::require_role(&["admin", "editor"]))
        .group(|route| {
            route.redirect("/", "/admin/products");
            route.get("/products", admin_products::index);
            route.get("/products/create", admin_products::create);
            route.post("/products", admin_products::store);
            route.get("/products/{product}/edit", admin_products::edit);
            route.patch("/products/{product}", admin_products::update);
            route.delete("/products/{product}", admin_products::destroy);
            route.post("/products/{product}/publish", published_products::store);
            route.delete("/products/{product}/publish", published_products::destroy);
        });
}
~~~

Pertahankan deklarasi **mod admin;** dan pemanggilan **admin::routes(route);** yang sudah ada di **src/routes/web.rs**. Tidak perlu mengubah **src/app.rs** karena file tersebut tetap memanggil aggregator web yang sama.

Route root **/admin** melakukan redirect HTTP 302 ke **/admin/products**. Middleware **Authenticate** menjaga guest, sedangkan **require_role** memeriksa admin/editor. Jangan mempertahankan route redirect lama dari Bab 6 bersamaan dengan grup ini.

## 🎨 Form dan CSRF

Contoh form create di `resources/views/admin/products/create.html`:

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
            <p class="label">Harga member dihitung otomatis: harga normal dikurangi potongan ini. Nilainya tidak disimpan terpisah.</p>
        </fieldset>
        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Stok awal</legend>
            <input class="input w-full" type="number" name="stock" value="{{ old("stock", "0") }}" min="0" required>
        </fieldset>
    </div>
    <div class="card-actions justify-end border-t border-base-300 px-6 py-4">
        <button type="submit" class="btn btn-primary">Simpan produk</button>
    </div>
</form>
{% endblock %}
~~~

### Daftar produk

Handler `admin_products::index` merender `admin.products.index`. Buat `resources/views/admin/products/index.html`:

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
                        <th>Stok</th>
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
                        <td>{{ product.stock }}</td>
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
                    <tr><td colspan="6" class="py-10 text-center text-base-content/60">Belum ada produk.</td></tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
~~~

### Form edit produk

Handler `admin_products::edit` merender `admin.products.edit`. Buat `resources/views/admin/products/edit.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-6">
    <p class="text-sm font-semibold uppercase tracking-wider text-primary">Administrasi katalog</p>
    <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
    <p class="mt-2 text-sm text-base-content/60">{{ product.sku }} — {{ product.name }}</p>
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
        <fieldset class="fieldset w-full">
            <legend class="fieldset-legend">Stok</legend>
            <input class="input w-full" type="number" name="stock" value="{{ old("stock", product.stock) }}" min="0" required>
        </fieldset>
    </div>
    <div class="card-actions justify-end border-t border-base-300 px-6 py-4">
        <a href="{{ route("admin_products::index") }}" class="btn btn-ghost">Batal</a>
        <button type="submit" class="btn btn-primary">Simpan perubahan</button>
    </div>
</form>
{% endblock %}
~~~

Untuk form edit, gunakan action `route("admin_products::update", product)`, sertakan `csrf_field()` dan hidden `_method=PATCH`. Untuk delete dan unpublish, gunakan POST dengan hidden `_method=DELETE`. HTML form hanya mendukung GET dan POST; Laravel menyediakan method spoofing untuk PATCH/DELETE.

Gunakan `old("field", nilai_awal)` dan `error("field")`, bukan akses object seperti `old.field` atau variabel generik `error`.

## 🚀 Verifikasi

~~~bash
cargo check
laravel route:list
npm run dev
~~~

Uji sebagai admin/editor dan pastikan guest maupun member biasa tidak dapat membuka `/admin/products`. Uji SKU duplikat, harga negatif, potongan negatif, potongan lebih besar dari harga normal, serta submit form tanpa CSRF token.

## 🧯 Catatan Jebakan

- **Struct input tidak dikenali** — gunakan `#[laravel::input(fills = Product)]`, bukan hanya `Deserialize`.
- **Validation type missing authorization** — tambahkan `#[validate(authenticated)]` atau kebijakan yang sesuai.
- **Form POST ditolak CSRF** — tambahkan `csrf_field()`.
- **Field yang tidak boleh diedit ikut terisi** — fill struct harus hanya memuat kolom yang boleh diubah.
- **Method model tidak ditemukan** — gunakan `create!`, `update!`, dan `delete()` sesuai API model v0.7.0.

## ✅ Ringkasan Bab 8

Admin/editor sekarang dapat mengelola produk dengan input tervalidasi, fill struct yang membatasi mass assignment, route terlindungi, dan aksi publish/unpublish yang terpisah.
