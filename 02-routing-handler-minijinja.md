[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, Seeder, & Query →](./03-database-model-query.md)
---

# Routing, Handler, Action, & View MiniJinja + Tailwind CSS

Dokumentasi alur proses program end-to-end: penempatan seluruh file & registrasi modul (`src/app.rs`, `src/http/mod.rs`, `src/routes/*`, `src/actions/mod.rs`), routing di `src/routes/web.rs`, *resource-oriented lean handlers*, ekstraksi *sub-resource* & *action functions*, seluruh template **MiniJinja + Tailwind CSS v4**, serta *custom error pages* & custom error type.

## Daftar Isi Halaman Ini
- [1. Alur Proses Program & Penempatan File](#1-alur-proses-program--penempatan-file)
- [2. Konfigurasi Inti & Registrasi Modul (`src/app.rs`, `src/routes/*`, `src/http/*`)](#2-konfigurasi-inti--registrasi-modul-srcapprs-srcroutes-srchttp)
- [3. Mendefinisikan Route (`src/routes/web.rs`)](#3-mendefinisikan-route-srcrouteswebrs)
- [4. Resource-Oriented Lean Handlers (Semua Handler Terpakai)](#4-resource-oriented-lean-handlers-semua-handler-terpakai)
- [5. Sub-Resource Handlers & Action Functions (`src/actions/`)](#5-sub-resource-handlers--action-functions-srcactions)
- [6. Template View MiniJinja & Tailwind CSS v4 (Lengkap)](#6-template-view-minijinja--tailwind-css-v4-lengkap)
- [7. Custom Error Pages (`404`, `403`, `5xx`), `abort!`, & `with_errors`](#7-custom-error-pages-404-403-5xx-abort--with_errors)

---

## 1. Alur Proses Program & Penempatan File

Setiap HTTP request di aplikasi web Laravel for Rust mengalir melalui urutan berikut:

```text
Browser Request
  └─▶ Middleware Group `web` (Session, Cookie, CSRF, share_user)
        └─▶ Route Matching (`src/routes/web.rs`)
              └─▶ Route Middleware (`Authenticate`, `RedirectIfAuthenticated`, `require_role`)
                    └─▶ Handler (`src/http/handlers/*.rs` — ramping, hanya 7 verb CRUD)
                          ├─▶ Valid<T> / Query<T> & Policy (`#[policy]`)
                          ├─▶ Model (`#[model]`) atau Action (`src/actions/*.rs`)
                          └─▶ Response: `view("...", data! { ... })` atau `redirect!(...)`
```

### Peta Penempatan File & Tanggung Jawabnya

| Komponen | Lokasi File | Fungsi |
| --- | --- | --- |
| Deklarasi modul | `src/lib.rs` | Mendaftarkan `actions`, `http`, `models`, `routes`, `rules`, `jobs`, `workflows`, `events`, `listeners`, `console`, `testing` |
| Konfigurasi aplikasi | `src/app.rs` | Mengatur migrations, auth guard, routing, middleware, views, & error handler |
| Route files | `src/routes/{mod,web,api,channels}.rs` | Memetakan URI + HTTP method / channel ke fungsi handler |
| HTTP module | `src/http/mod.rs` | Mengekspor `handlers` dan `middleware` |
| Handler publik | `src/http/handlers/products.rs` | `index`, `show` untuk katalog publik |
| Handler member | `src/http/handlers/member_products.rs` | `index` untuk katalog khusus user yang sudah login |
| Handler admin/editor | `src/http/handlers/admin_products.rs` | `index`, `create`, `store`, `edit`, `update`, `destroy` kelola produk |
| Sub-resource handler | `src/http/handlers/published_products.rs` | `store` (publish), `destroy` (unpublish) tanpa menambah verb kustom di `admin_products` |
| Auth, Register, Dashboard | `src/http/handlers/{auth,register,dashboard}.rs` | Login/logout, registrasi role `basic`, dan dashboard berbeda per role |
| Domain Action | `src/actions/products.rs` | Logika bisnis multi-langkah (`publish`, `unpublish`) agar handler tetap ramping |
| Template HTML | `resources/views/**/*.html` | Tampilan MiniJinja + Tailwind CSS v4 |

---

## 2. Konfigurasi Inti & Registrasi Modul (`src/app.rs`, `src/routes/*`, `src/http/*`)

Setiap file baru **wajib** didaftarkan di `mod.rs` folder masing-masing (dan folder utamanya di `src/lib.rs`).

```rust
// src/http/mod.rs
pub mod handlers;
pub mod middleware;
```

```rust
// src/http/handlers/mod.rs
pub mod admin_products;
pub mod auth;
pub mod dashboard;
pub mod member_products;
pub mod products;
pub mod published_products;
pub mod register;
```

```rust
// src/actions/mod.rs
pub mod products;
```

```rust
// src/routes/mod.rs
pub mod api;
pub mod channels;
pub mod web;
```

```rust
// src/routes/api.rs (route stateless dengan prefix otomatis /api)
use laravel::prelude::*;
use serde_json::json;

pub fn routes(route: &mut Router) {
    route.get("/version", async || Json(json!({ "laravel": laravel::VERSION })));
}
```

```rust
// src/routes/channels.rs (channel broadcasting / WebSockets)
use laravel::broadcast::Channels;

pub fn routes(channel: &mut Channels) {
    channel.private("example-channel", async || true);
}
```

Pada `src/app.rs`, daftarkan `migrations`, `auth`, `routing`, `middleware`, `views`, dan `errors`:

```rust
// src/app.rs
use laravel::foundation::ApplicationBuilder;
use laravel::{Application, model};
use serde_json::json;

use crate::actions::products::ProductLockedError;
use crate::http::middleware::share_user;
use crate::models::User;
use crate::routes;

laravel::db::migrations!(fn migrations = "database/migrations");

pub fn configure() -> ApplicationBuilder {
    Application::configure()
        .with_migrations(migrations())
        .with_schema(laravel::db::schema!("database/schema"))
        .with_auth(|auth, _| {
            auth.session::<model::Users<User>>();
        })
        .with_routing(|routing, _| {
            routing
                .web(routes::web::routes)
                .api(routes::api::routes)
                .channels(routes::channels::routes)
                .health("/up");
        })
        .with_middleware(|middleware, _| {
            middleware.web(|web| {
                web.append(share_user);
            });
        })
        .with_views(|views, config| {
            views.share("app_name", config.app.name.clone());
        })
        .with_errors(|errors, _config| {
            errors.render(|error: &ProductLockedError, request, status| {
                if request.wants_json() {
                    let body = json!({ "message": error.to_string() });
                    return Some((status, Json(body)).into_response());
                }
                None // Jatuh kembali ke template resources/views/errors/4xx.html
            });
        })
}

pub fn create() -> Application {
    configure().create()
}
```

---

## 3. Mendefinisikan Route (`src/routes/web.rs`)

Seluruh route di bawah ini **konsisten** memanggil modul handler yang memakai verb CRUD standar (`index`, `create`, `store`, `show`, `edit`, `update`, `destroy`):

```rust
// src/routes/web.rs
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{
    admin_products, auth, dashboard, member_products, products, published_products, register,
};
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
    // 1. Halaman publik
    route.get("/", products::index);
    route.get("/katalog", products::index);
    route.get("/katalog/{product}", products::show);

    // 2. Halaman khusus guest (login & registrasi)
    route.middleware(RedirectIfAuthenticated).group(|route| {
        route.get("/login", auth::show_login);
        route.post("/login", auth::login);
        route.get("/register", register::create);
        route.post("/register", register::store);
    });

    // 3. Halaman wajib login (semua role: admin, editor, basic)
    route.middleware(Authenticate).group(|route| {
        route.post("/logout", auth::logout);
        route.get("/dashboard", dashboard::show);
        route.get("/member/katalog", member_products::index);
    });

    // 4. Halaman khusus role "admin" atau "editor"
    route
        .prefix("/admin")
        .middleware(require_role(&["admin", "editor"]))
        .group(|route| {
            route.get("/products", admin_products::index);
            route.get("/products/create", admin_products::create);
            route.post("/products", admin_products::store);
            route.get("/products/{product}/edit", admin_products::edit);
            route.patch("/products/{product}", admin_products::update);
            route.delete("/products/{product}", admin_products::destroy);

            // Sub-resource: publish & unpublish produk
            route.post("/products/{product}/publish", published_products::store);
            route.delete("/products/{product}/publish", published_products::destroy);
        });

    route.fallback(async || laravel::abort(404));
}
```

> **Catatan Route Model Binding:** Secara default, parameter `{product}` mencocokkan kolom primary key `id` pada `Product` (misal `/katalog/1`). Jika ingin memakai `slug`, tulis `{product:slug}` pada route.

Periksa daftar route aktif lewat CLI:
```bash
laravel route:list
```

---

## 4. Resource-Oriented Lean Handlers (Semua Handler Terpakai)

Prinsip utama: **handler harus ramping**. Handler hanya bertugas menerima input bertipe, mengecek otorisasi, memanggil query model atau *action function*, lalu mengembalikan `View` atau `Redirect`.

### A. Katalog Publik (`src/http/handlers/products.rs`)
```rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Product;

#[laravel::query]
pub struct ProductFilters {
    pub search: Option<String>,
    pub category: Option<String>,
}

pub async fn index(Query(filters): Query<ProductFilters>) -> laravel::Result<View> {
    let mut query = Product::query()
        .with(Product::user)
        .filter(Product::published_at.is_not_null())
        .order_by(Product::is_featured.desc())
        .order_by(Product::id.desc());

    if let Some(category) = filters.category.as_deref().filter(|c| !c.is_empty()) {
        query = query.filter(Product::category.eq(category));
    }

    if let Some(search) = filters.search.as_deref().filter(|s| !s.is_empty()) {
        query = query.filter(Product::name.contains(search));
    }

    let products = query.get().await?;

    Ok(view("products.index", data! { title => "Katalog Produk", products, filters }))
}

pub async fn show(product: Product) -> laravel::Result<View> {
    if product.published_at.is_none() {
        laravel::abort!(404, "Produk tidak ditemukan atau belum dipublikasikan.");
    }

    Ok(view("products.show", data! { product }))
}
```

### B. Katalog Member (`src/http/handlers/member_products.rs`)
```rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::{Product, User};

pub async fn index(Authenticated(user): Authenticated<User>) -> laravel::Result<View> {
    let products = Product::query()
        .filter(Product::published_at.is_not_null())
        .order_by(Product::id.desc())
        .get()
        .await?;

    Ok(view("member.products.index", data! {
        title => "Katalog Member",
        member_name => user.name,
        products,
    }))
}
```

### C. Manajemen Produk Admin/Editor (`src/http/handlers/admin_products.rs`)
Definisi lengkap `StoreProduct` dan `UpdateProduct` (dengan pesan Bahasa Indonesia & rule `SkuFormat` dari `src/rules.rs`) dijelaskan di [04-validasi-input-query.md](./04-validasi-input-query.md):

```rust
use laravel::model::{create, update};
use laravel::prelude::*;
use laravel::view::View;

use crate::models::{Product, ProductPolicy, User};
// Definisi lengkap StoreProduct & UpdateProduct ada di bab 04

pub async fn index(Authenticated(user): Authenticated<User>) -> laravel::Result<View> {
    user.authorize(ProductPolicy::manage, ()).await?;

    let products = Product::query()
        .with(Product::user)
        .order_by(Product::id.desc())
        .get()
        .await?;

    Ok(view("admin.products.index", data! { title => "Kelola Produk", products }))
}

pub async fn create(Authenticated(user): Authenticated<User>) -> laravel::Result<View> {
    user.authorize(ProductPolicy::manage, ()).await?;

    Ok(view("admin.products.create", ()))
}

pub async fn store(
    Authenticated(user): Authenticated<User>,
    Valid(form): Valid<StoreProduct>,
) -> laravel::Result<Redirect> {
    user.authorize(ProductPolicy::manage, ()).await?;

    create!(Product { user: &user, ..form }).await?;

    Ok(redirect!(index).with("status", "Produk baru berhasil disimpan sebagai draft."))
}

pub async fn edit(
    Authenticated(user): Authenticated<User>,
    product: Product,
) -> laravel::Result<View> {
    user.authorize(ProductPolicy::update, &product).await?;

    Ok(view("admin.products.edit", data! { product }))
}

pub async fn update(
    mut product: Product,
    Valid(form): Valid<UpdateProduct>,
) -> laravel::Result<Redirect> {
    update!(product { ..form }).await?;

    Ok(redirect!(index).with("status", "Perubahan produk berhasil disimpan."))
}

pub async fn destroy(
    Authenticated(user): Authenticated<User>,
    product: Product,
) -> laravel::Result<Redirect> {
    user.authorize(ProductPolicy::delete, &product).await?;

    Product::query().filter(Product::id.eq(product.id)).delete().await?;

    Ok(redirect!(index).with("status", "Produk berhasil dihapus."))
}
```
*(Handler `auth`, `register`, dan `dashboard` dijelaskan lengkap di [05-auth-session-policy-middleware.md](./05-auth-session-policy-middleware.md)).*

---

## 5. Sub-Resource Handlers & Action Functions (`src/actions/`)

### Mengapa Sub-Resource & Action Function Dipisahkan?
1. **Menjaga Handler Tetap CRUD Murni:** Saat ada operasi non-CRUD seperti *publish* / *unpublish*, jangan menambah verb `products::publish` ke `admin_products.rs`. Buat modul sub-resource baru `published_products.rs` dengan aksi standar `store` (publish) dan `destroy` (unpublish).
2. **Menghindari Duplikasi & Handler Gemuk:** Logika bisnis multi-langkah (ubah status, catat waktu, dispatch event/job) diletakkan sebagai fungsi `async` biasa di `src/actions/` (bukan struct kosong) agar bisa dipakai ulang dari handler, job, maupun console command.

### Langkah 1: Buat Action Function (`src/actions/products.rs`)
```rust
// src/actions/products.rs
use laravel::model::update;
use laravel::time::Timestamp;

use crate::events::ProductPublished;
use crate::models::Product;

pub async fn publish(mut product: Product) -> laravel::Result<Product> {
    update!(product { published_at: Some(laravel::now()) }).await?;

    ProductPublished {
        product_id: product.id,
        sku: product.sku.clone(),
    }
    .dispatch()
    .await?;

    Ok(product)
}

pub async fn unpublish(mut product: Product) -> laravel::Result<Product> {
    update!(product { published_at: None::<Timestamp> }).await?;

    Ok(product)
}
```

### Langkah 2: Buat Sub-Resource Handler (`src/http/handlers/published_products.rs`)
```rust
// src/http/handlers/published_products.rs
use laravel::prelude::*;

use crate::actions;
use crate::http::handlers::admin_products;
use crate::models::{Product, ProductPolicy, User};

pub async fn store(
    Authenticated(user): Authenticated<User>,
    product: Product,
) -> laravel::Result<Redirect> {
    user.authorize(ProductPolicy::update, &product).await?;

    actions::products::publish(product).await?;

    Ok(redirect!(admin_products::index).with("status", "Produk berhasil dipublikasikan."))
}

pub async fn destroy(
    Authenticated(user): Authenticated<User>,
    product: Product,
) -> laravel::Result<Redirect> {
    user.authorize(ProductPolicy::update, &product).await?;

    actions::products::unpublish(product).await?;

    Ok(redirect!(admin_products::index).with("status", "Produk dikembalikan ke draft."))
}
```

---

## 6. Template View MiniJinja & Tailwind CSS v4 (Lengkap)

### A. Master Layout (`resources/views/layouts/app.html`)
```html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}{{ app_name }}{% endblock %}</title>
    {{ vite("resources/css/app.css") }}
</head>
<body class="min-h-screen bg-slate-50 text-slate-900">
    <nav class="border-b bg-white">
        <div class="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
            <div class="flex items-center gap-6">
                <a href="{{ route('products::index') }}" class="text-lg font-bold text-slate-900">
                    {{ app_name }}
                </a>
                <a href="{{ route('products::index') }}" class="text-sm text-slate-600 hover:text-slate-900">
                    Katalog
                </a>
                {% if user is defined and user is not none %}
                    <a href="{{ route('dashboard::show') }}" class="text-sm text-slate-600 hover:text-slate-900">
                        Dashboard
                    </a>
                    <a href="{{ route('member_products::index') }}" class="text-sm text-slate-600 hover:text-slate-900">
                        Katalog Member
                    </a>
                    {% if user.role in ["admin", "editor"] %}
                        <a href="{{ route('admin_products::index') }}" class="text-sm font-medium text-indigo-600 hover:text-indigo-800">
                            Kelola Produk
                        </a>
                    {% endif %}
                {% endif %}
            </div>

            <div class="flex items-center gap-4">
                {% if user is defined and user is not none %}
                    <span class="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
                        {{ user.name }} ({{ user.role }})
                    </span>
                    <form method="POST" action="{{ route('auth::logout') }}">
                        {{ csrf_field() }}
                        <button type="submit" class="rounded bg-slate-900 px-3 py-1.5 text-sm text-white hover:bg-slate-700">
                            Logout
                        </button>
                    </form>
                {% else %}
                    <a href="{{ route('auth::show_login') }}" class="text-sm text-slate-700 hover:underline">
                        Login
                    </a>
                    <a href="{{ route('register::create') }}" class="rounded bg-indigo-600 px-3 py-1.5 text-sm text-white hover:bg-indigo-500">
                        Daftar
                    </a>
                {% endif %}
            </div>
        </div>
    </nav>

    <main class="mx-auto max-w-6xl px-6 py-8">
        {% if session("status") %}
            <div class="mb-6 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
                {{ session("status") }}
            </div>
        {% endif %}

        {% block content %}{% endblock %}
    </main>
</body>
</html>
```

### B. Detail Produk Publik (`resources/views/products/show.html`)
```html
{% extends "layouts.app" %}

{% block title %}{{ product.name }} - {{ app_name }}{% endblock %}

{% block content %}
<div class="mx-auto max-w-3xl rounded-xl border bg-white p-8 shadow-sm">
    <div class="mb-4 flex items-center justify-between text-xs text-slate-500">
        <span class="rounded bg-slate-100 px-2.5 py-1 font-medium">{{ product.category }}</span>
        <span>SKU: {{ product.sku }}</span>
    </div>

    <h1 class="text-3xl font-bold text-slate-900">{{ product.name }}</h1>
    <p class="mt-2 text-2xl font-bold text-indigo-600">Rp {{ product.price }}</p>

    <p class="mt-6 leading-relaxed text-slate-600">{{ product.description }}</p>

    <div class="mt-8 flex items-center justify-between border-t pt-6">
        <span class="text-sm text-slate-500">Stok tersedia: <strong>{{ product.stock }}</strong></span>
        <a href="{{ route('products::index') }}" class="text-sm font-medium text-indigo-600 hover:underline">
            ← Kembali ke Katalog
        </a>
    </div>
</div>
{% endblock %}
```

### C. Katalog Khusus Member (`resources/views/member/products/index.html`)
```html
{% extends "layouts.app" %}

{% block title %}{{ title }} - {{ app_name }}{% endblock %}

{% block content %}
<div class="mb-6">
    <h1 class="text-2xl font-bold text-slate-900">{{ title }}</h1>
    <p class="text-sm text-slate-500">Halo {{ member_name }}, halaman ini hanya dapat diakses oleh user yang sudah login.</p>
</div>

<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
    {% for product in products %}
        <div class="rounded-xl border bg-white p-5">
            <h2 class="font-semibold text-slate-900">{{ product.name }}</h2>
            <p class="mt-1 text-sm font-bold text-indigo-600">Rp {{ product.price }}</p>
            <a href="{{ route('products::show', product) }}" class="mt-3 inline-block text-xs text-slate-600 hover:underline">
                Lihat detail →
            </a>
        </div>
    {% endfor %}
</div>
{% endblock %}
```

### D. Manajemen Produk Admin/Editor (`resources/views/admin/products/index.html`)
```html
{% extends "layouts.app" %}

{% block title %}{{ title }} - {{ app_name }}{% endblock %}

{% block content %}
<div class="mb-6 flex items-center justify-between">
    <h1 class="text-2xl font-bold text-slate-900">{{ title }}</h1>
    <a href="{{ route('admin_products::create') }}" class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500">
        + Tambah Produk
    </a>
</div>

<div class="overflow-hidden rounded-xl border bg-white">
    <table class="w-full text-left text-sm">
        <thead class="border-b bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">SKU</th>
                <th class="px-4 py-3">Nama Produk</th>
                <th class="px-4 py-3">Dibuat Oleh</th>
                <th class="px-4 py-3">Harga</th>
                <th class="px-4 py-3">Status</th>
                <th class="px-4 py-3 text-right">Aksi</th>
            </tr>
        </thead>
        <tbody class="divide-y">
            {% for product in products %}
                <tr>
                    <td class="px-4 py-3 font-mono text-xs">{{ product.sku }}</td>
                    <td class="px-4 py-3 font-medium text-slate-900">{{ product.name }}</td>
                    <td class="px-4 py-3 text-slate-500">
                        {{ product.user.name if product.user is defined and product.user is not none else "-" }}
                    </td>
                    <td class="px-4 py-3">Rp {{ product.price }}</td>
                    <td class="px-4 py-3">
                        {% if product.published_at %}
                            <span class="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs text-emerald-700">Terbit</span>
                        {% else %}
                            <span class="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs text-amber-700">Draft</span>
                        {% endif %}
                    </td>
                    <td class="flex justify-end gap-2 px-4 py-3">
                        <a href="{{ route('admin_products::edit', product) }}" class="rounded border px-2.5 py-1 text-xs hover:bg-slate-50">
                            Edit
                        </a>
                        {% if product.published_at %}
                            <form method="POST" action="{{ route('published_products::destroy', product) }}">
                                {{ csrf_field() }}
                                <input type="hidden" name="_method" value="DELETE">
                                <button type="submit" class="rounded border border-amber-300 px-2.5 py-1 text-xs text-amber-700">
                                    Unpublish
                                </button>
                            </form>
                        {% else %}
                            <form method="POST" action="{{ route('published_products::store', product) }}">
                                {{ csrf_field() }}
                                <button type="submit" class="rounded border border-emerald-300 px-2.5 py-1 text-xs text-emerald-700">
                                    Publish
                                </button>
                            </form>
                        {% endif %}
                        {% if user.role == "admin" %}
                            <form method="POST" action="{{ route('admin_products::destroy', product) }}">
                                {{ csrf_field() }}
                                <input type="hidden" name="_method" value="DELETE">
                                <button type="submit" class="rounded border border-red-300 px-2.5 py-1 text-xs text-red-700">
                                    Hapus
                                </button>
                            </form>
                        {% endif %}
                    </td>
                </tr>
            {% else %}
                <tr>
                    <td colspan="6" class="px-4 py-6 text-center text-slate-500">Belum ada data produk.</td>
                </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

### E. Form Edit Produk (`resources/views/admin/products/edit.html`)
*(Template lengkap `resources/views/admin/products/create.html` dengan seluruh 7 field dan pesan error validasi ada di [04-validasi-input-query.md](./04-validasi-input-query.md#6-menampilkan-error-validasi-lengkap-di-form-minijinja-createhtml)).*

```html
{# resources/views/admin/products/edit.html #}
{% extends "layouts.app" %}

{% block title %}Edit {{ product.name }} - {{ app_name }}{% endblock %}

{% block content %}
<div class="mx-auto max-w-2xl rounded-xl border bg-white p-6 shadow-sm">
    <h1 class="mb-4 text-xl font-bold text-slate-900">Edit Produk ({{ product.sku }})</h1>

    {% if errors %}
        <div class="mb-5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            <p class="font-semibold">Periksa kembali input Anda:</p>
            <ul class="mt-1 list-disc pl-5">
                {% for field, messages in errors|items %}
                    {% for msg in messages %}
                        <li>{{ msg }}</li>
                    {% endfor %}
                {% endfor %}
            </ul>
        </div>
    {% endif %}

    <form method="POST" action="{{ route('admin_products::update', product) }}" class="space-y-4">
        {{ csrf_field() }}
        <input type="hidden" name="_method" value="PATCH">

        <div class="grid gap-4 sm:grid-cols-2">
            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Nama Produk</label>
                <input
                    type="text"
                    name="name"
                    value="{{ old('name', product.name) }}"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('name') else 'border-slate-300' }}"
                >
                {% if error("name") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("name") }}</p>
                {% endif %}
            </div>

            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Kategori</label>
                <input
                    type="text"
                    name="category"
                    value="{{ old('category', product.category) }}"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('category') else 'border-slate-300' }}"
                >
                {% if error("category") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("category") }}</p>
                {% endif %}
            </div>
        </div>

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Deskripsi</label>
            <textarea
                name="description"
                rows="3"
                class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('description') else 'border-slate-300' }}"
            >{{ old('description', product.description) }}</textarea>
            {% if error("description") %}
                <p class="mt-1 text-xs text-red-600">{{ error("description") }}</p>
            {% endif %}
        </div>

        <div class="grid gap-4 sm:grid-cols-2">
            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Harga</label>
                <input
                    type="text"
                    name="price"
                    value="{{ old('price', product.price) }}"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('price') else 'border-slate-300' }}"
                >
                {% if error("price") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("price") }}</p>
                {% endif %}
            </div>

            <div>
                <label class="mb-1 block text-sm font-medium text-slate-700">Stok</label>
                <input
                    type="number"
                    name="stock"
                    value="{{ old('stock', product.stock) }}"
                    class="w-full rounded-lg border px-3 py-2 text-sm {{ 'border-red-500 bg-red-50' if error('stock') else 'border-slate-300' }}"
                >
                {% if error("stock") %}
                    <p class="mt-1 text-xs text-red-600">{{ error("stock") }}</p>
                {% endif %}
            </div>
        </div>

        <div class="flex items-center justify-end gap-3 pt-2">
            <a href="{{ route('admin_products::index') }}" class="rounded-lg border px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">
                Batal
            </a>
            <button type="submit" class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500">
                Simpan Perubahan
            </button>
        </div>
    </form>
</div>
{% endblock %}
```

---

## 7. Custom Error Pages (`404`, `403`, `5xx`), `abort!`, & `with_errors`

Secara default, Laravel merender halaman error HTML untuk browser (dan JSON untuk request API / `Accept: application/json`).

### A. Memicu Error dari Handler (`abort!`, `abort_if`, `abort_unless`)
```rust
// Contoh 404
if product.published_at.is_none() {
    laravel::abort!(404, "Produk tidak ditemukan atau belum dipublikasikan.");
}

// Contoh 403
laravel::abort_unless(
    user.is_admin() || product.user_id == user.id,
    403,
)?;
```

> **Catatan:** Untuk `403`, pesan dari `abort!(403, "...")` atau `Access::deny("...")` pada `#[policy]` otomatis diteruskan ke `{{ message }}` di halaman error HTML. Saat `APP_DEBUG=true` di `.env`, error `5xx` menampilkan halaman debug; ubah `APP_DEBUG=false` di production untuk menampilkan `errors/5xx.html`.

### B. Template Custom Error Pages (`resources/views/errors/`)
Setiap template error otomatis menerima variabel `status` dan `message`:

1. **`resources/views/errors/404.html`:**
   ```html
   {% extends "layouts.app" %}

   {% block title %}404 Halaman Tidak Ditemukan - {{ app_name }}{% endblock %}

   {% block content %}
   <div class="mx-auto max-w-lg py-16 text-center">
       <p class="text-6xl font-extrabold text-indigo-600">{{ status }}</p>
       <h1 class="mt-4 text-2xl font-bold text-slate-900">Halaman Tidak Ditemukan</h1>
       <p class="mt-2 text-sm text-slate-600">{{ message }}</p>
       <a href="{{ route('products::index') }}"
          class="mt-6 inline-block rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-slate-700">
           Kembali ke Beranda
       </a>
   </div>
   {% endblock %}
   ```

2. **`resources/views/errors/403.html`:**
   ```html
   {% extends "layouts.app" %}

   {% block title %}403 Akses Ditolak - {{ app_name }}{% endblock %}

   {% block content %}
   <div class="mx-auto max-w-lg py-16 text-center">
       <p class="text-6xl font-extrabold text-amber-500">{{ status }}</p>
       <h1 class="mt-4 text-2xl font-bold text-slate-900">Akses Ditolak</h1>
       <p class="mt-2 text-sm text-slate-600">{{ message }}</p>
       <a href="{{ route('dashboard::show') }}"
          class="mt-6 inline-block rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500">
           Kembali ke Dashboard
       </a>
   </div>
   {% endblock %}
   ```

3. **Fallback `resources/views/errors/5xx.html`:**
   ```html
   {% extends "layouts.app" %}

   {% block title %}{{ status }} Gangguan Server - {{ app_name }}{% endblock %}

   {% block content %}
   <div class="mx-auto max-w-lg py-16 text-center">
       <p class="text-6xl font-extrabold text-red-600">{{ status }}</p>
       <h1 class="mt-4 text-2xl font-bold text-slate-900">Terjadi Gangguan pada Server</h1>
       <p class="mt-2 text-sm text-slate-600">Silakan coba beberapa saat lagi.</p>
   </div>
   {% endblock %}
   ```

### C. Definisi Custom Error Type dengan Status HTTP (`#[derive(Status)]`)
Error kustom seperti `ProductLockedError` yang dipakai di `src/app.rs` (`with_errors`) dapat didefinisikan dengan `thiserror` dan `laravel::errors::Status`:

```rust
// Contoh di src/actions/products.rs (atau src/support/errors.rs jika dipakai lintas modul)
use laravel::errors::Status;

#[derive(Debug, thiserror::Error, Status)]
#[error("Produk sedang dikunci untuk audit stok dan tidak dapat diubah.")]
#[status(409)]
pub struct ProductLockedError;
```

---
[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, Seeder, & Query →](./03-database-model-query.md)
