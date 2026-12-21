[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, Seeder, & Query →](./03-database-model-query.md)
[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, Seeder, & Query →](./03-database-model-query.md)
---

# Routing, Handler, & View MiniJinja + Tailwind CSS + Tailwind CSS

Dokumentasi untuk mendefinisikan *route*, menulis *handler* yang ramping dan berorientasi resource (*resource-oriented*), mengekstrak *sub-resource* dan *action functions*, serta merender template HTML menggunakan **MiniJinja** dan **Tailwind CSS v4**.
Dokumentasi untuk mendefinisikan *route*, menulis *handler* yang ramping dan berorientasi resource (*resource-oriented*), mengekstrak *sub-resource* dan *action functions*, serta merender template HTML menggunakan **MiniJinja** dan **Tailwind CSS v4**.

## Daftar Isi Halaman Ini
- [1. Alur Kerja Modul & Konfigurasi di `src/app.rs`](#1-alur-kerja-modul--konfigurasi-di-srcapprs)
- [2. Mendefinisikan Route (`src/routes/web.rs`)](#2-mendefinisikan-route-srcrouteswebrs)
- [3. Resource-Oriented & Lean Handlers](#3-resource-oriented--lean-handlers)
- [4. Sub-Resource Handlers & Action Functions](#4-sub-resource-handlers--action-functions)
- [5. Template View MiniJinja & Tailwind CSS v4](#5-template-view-minijinja--tailwind-css-v4)
- [6. Custom Error Pages (`404`, `403`, `5xx`) & `abort!` di Handler](#6-custom-error-pages-404-403-5xx--abort-di-handler)

---

## 1. Alur Kerja Modul & Konfigurasi di `src/app.rs`

Di Rust, setiap file baru wajib didaftarkan ke pohon modul (`mod`) agar ikut dikompilasi—jika lupa menulis baris `mod`, Rust melewati file tersebut tanpa peringatan.

```text
src/
├── lib.rs                      # Deklarasi modul tingkat crate (http, models, routes, actions, ...)
├── app.rs                      # Registrasi routes, middleware, auth, migrations, & views
├── lib.rs                      # Deklarasi modul tingkat crate (http, models, routes, actions, ...)
├── app.rs                      # Registrasi routes, middleware, auth, migrations, & views
├── routes/
│   ├── mod.rs
│   └── web.rs                  # Definisi route web (session, cookie, CSRF)
│   ├── mod.rs
│   └── web.rs                  # Definisi route web (session, cookie, CSRF)
└── http/
    ├── mod.rs
    ├── middleware/
    │   └── mod.rs              # share_user, require_role, dll.
    ├── mod.rs
    ├── middleware/
    │   └── mod.rs              # share_user, require_role, dll.
    └── handlers/
        ├── mod.rs
        └── products.rs         # Handler resource Product
```

Pada `src/app.rs`, daftarkan `migrations`, `auth`, `routing`, `middleware`, dan data global `views`:

```rust
use laravel::foundation::ApplicationBuilder;
use laravel::{Application, model};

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
}

pub fn create() -> Application {
    configure().create()
}
        ├── mod.rs
        └── products.rs         # Handler resource Product
```

Pada `src/app.rs`, daftarkan `migrations`, `auth`, `routing`, `middleware`, dan data global `views`:

```rust
use laravel::foundation::ApplicationBuilder;
use laravel::{Application, model};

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
}

pub fn create() -> Application {
    configure().create()
}
```

---

## 2. Mendefinisikan Route (`src/routes/web.rs`)
## 2. Mendefinisikan Route (`src/routes/web.rs`)

Route didefinisikan menggunakan `&mut Router` dengan `use laravel::prelude::*;`.
Route didefinisikan menggunakan `&mut Router` dengan `use laravel::prelude::*;`.

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{auth, dashboard, products, published_products, register};
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
    // Halaman publik
    route.get("/", products::index);
    route.get("/katalog", products::index);
    route.get("/katalog/{product}", products::show);

    // Halaman khusus guest (login & registrasi)
    route.middleware(RedirectIfAuthenticated).group(|route| {
        route.get("/login", auth::show_login);
        route.post("/login", auth::login);
        route.get("/register", register::create);
        route.post("/register", register::store);
    });

    // Halaman yang wajib login (semua role)
    route.middleware(Authenticate).group(|route| {
        route.post("/logout", auth::logout);
        route.get("/dashboard", dashboard::show);
        route.get("/member/katalog", products::member_catalog);
    });

    // Halaman khusus role "admin" atau "editor"
    route
        .prefix("/admin")
        .middleware(require_role(&["admin", "editor"]))
        .group(|route| {
            route.get("/products", products::manage);
            route.get("/products/create", products::create);
            route.post("/products", products::store);
            route.get("/products/{product}/edit", products::edit);
            route.patch("/products/{product}", products::update);
            route.delete("/products/{product}", products::destroy);
            route.post("/products/{product}/publish", published_products::store);
        });

    route.fallback(async || laravel::abort(404));
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{auth, dashboard, products, published_products, register};
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
    // Halaman publik
    route.get("/", products::index);
    route.get("/katalog", products::index);
    route.get("/katalog/{product}", products::show);

    // Halaman khusus guest (login & registrasi)
    route.middleware(RedirectIfAuthenticated).group(|route| {
        route.get("/login", auth::show_login);
        route.post("/login", auth::login);
        route.get("/register", register::create);
        route.post("/register", register::store);
    });

    // Halaman yang wajib login (semua role)
    route.middleware(Authenticate).group(|route| {
        route.post("/logout", auth::logout);
        route.get("/dashboard", dashboard::show);
        route.get("/member/katalog", products::member_catalog);
    });

    // Halaman khusus role "admin" atau "editor"
    route
        .prefix("/admin")
        .middleware(require_role(&["admin", "editor"]))
        .group(|route| {
            route.get("/products", products::manage);
            route.get("/products/create", products::create);
            route.post("/products", products::store);
            route.get("/products/{product}/edit", products::edit);
            route.patch("/products/{product}", products::update);
            route.delete("/products/{product}", products::destroy);
            route.post("/products/{product}/publish", published_products::store);
        });

    route.fallback(async || laravel::abort(404));
}
```

### Menghubungkan Route Berdasarkan Handler (`route!` & `redirect!`)
Di Rust, `route!` dan `redirect!` merujuk langsung ke fungsi *handler* sehingga perubahan URI langsung terdeteksi oleh compiler:
### Menghubungkan Route Berdasarkan Handler (`route!` & `redirect!`)
Di Rust, `route!` dan `redirect!` merujuk langsung ke fungsi *handler* sehingga perubahan URI langsung terdeteksi oleh compiler:

```rust
let url = route!(products::show, &product)?;
return Ok(redirect!(products::show, &product));
let url = route!(products::show, &product)?;
return Ok(redirect!(products::show, &product));
```

Periksa daftar route aktif lewat CLI:
```bash
laravel route:list
Periksa daftar route aktif lewat CLI:
```bash
laravel route:list
```

---

## 3. Resource-Oriented & Lean Handlers

Organisasikan `src/http/handlers/` per resource dengan maksimal 7 aksi CRUD standar:
- `index` — daftar resource
- `create` — tampilkan form pembuatan
- `store` — validasi dan simpan resource baru
- `show` — tampilkan satu resource
- `edit` — tampilkan form edit
- `update` — validasi dan perbarui resource
- `destroy` — hapus resource

Di handler, kembalikan `View` menggunakan fungsi `view("nama.template", data! { ... })` dari `laravel::prelude::*` dan `laravel::view::View`:
## 3. Resource-Oriented & Lean Handlers

Organisasikan `src/http/handlers/` per resource dengan maksimal 7 aksi CRUD standar:
- `index` — daftar resource
- `create` — tampilkan form pembuatan
- `store` — validasi dan simpan resource baru
- `show` — tampilkan satu resource
- `edit` — tampilkan form edit
- `update` — validasi dan perbarui resource
- `destroy` — hapus resource

Di handler, kembalikan `View` menggunakan fungsi `view("nama.template", data! { ... })` dari `laravel::prelude::*` dan `laravel::view::View`:

```rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Product;
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Product;

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .filter(Product::published_at.is_not_null())
        .order_by(Product::created_at.desc())
        .get()
        .await?;

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
    }))
}

pub async fn show(product: Product) -> View {
    view("products.show", data! { product })
}
```

> **Catatan:** View di dalam subdirektori dipanggil memakai *dot notation*. Contohnya `view("products.index", ...)` merender file `resources/views/products/index.html`. Untuk view tanpa data, gunakan `view("about", ())`.

---

## 4. Sub-Resource Handlers & Action Functions

### Ekstrak Sub-Resource untuk Aksi Non-CRUD
Alih-alih menambah fungsi verb kustom (`publish`, `archive`, `resend`) ke handler yang sudah ada, buat modul sub-resource baru:
- Menerbitkan produk → `src/http/handlers/published_products.rs` (`store`, `destroy`)
- Mengarsipkan proyek → `src/http/handlers/project_archives.rs` (`store`, `destroy`)

### Action Functions (`src/actions/`)
Ekstrak operasi multi-langkah yang dipakai ulang menjadi fungsi `async` biasa di `src/actions/`:

```rust
// src/actions/products.rs
use laravel::model::update;

use crate::models::Product;

pub async fn publish(mut product: Product) -> laravel::Result<Product> {
    update!(product { published_at: laravel::now() }).await?;

    Ok(product)
pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .filter(Product::published_at.is_not_null())
        .order_by(Product::created_at.desc())
        .get()
        .await?;

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
    }))
}

pub async fn show(product: Product) -> View {
    view("products.show", data! { product })
}
```

> **Catatan:** View di dalam subdirektori dipanggil memakai *dot notation*. Contohnya `view("products.index", ...)` merender file `resources/views/products/index.html`. Untuk view tanpa data, gunakan `view("about", ())`.

---

## 4. Sub-Resource Handlers & Action Functions

### Ekstrak Sub-Resource untuk Aksi Non-CRUD
Alih-alih menambah fungsi verb kustom (`publish`, `archive`, `resend`) ke handler yang sudah ada, buat modul sub-resource baru:
- Menerbitkan produk → `src/http/handlers/published_products.rs` (`store`, `destroy`)
- Mengarsipkan proyek → `src/http/handlers/project_archives.rs` (`store`, `destroy`)

### Action Functions (`src/actions/`)
Ekstrak operasi multi-langkah yang dipakai ulang menjadi fungsi `async` biasa di `src/actions/`:

```rust
// src/actions/products.rs
use laravel::model::update;

use crate::models::Product;

pub async fn publish(mut product: Product) -> laravel::Result<Product> {
    update!(product { published_at: laravel::now() }).await?;

    Ok(product)
}
```

Lalu panggil dari sub-resource handler:

```rust
// src/http/handlers/published_products.rs
use laravel::prelude::*;

use crate::actions;
use crate::http::handlers::products;
use crate::models::Product;

pub async fn store(product: Product) -> laravel::Result<Redirect> {
    let product = actions::products::publish(product).await?;

    Ok(redirect!(products::manage))
}
Lalu panggil dari sub-resource handler:

```rust
// src/http/handlers/published_products.rs
use laravel::prelude::*;

use crate::actions;
use crate::http::handlers::products;
use crate::models::Product;

pub async fn store(product: Product) -> laravel::Result<Redirect> {
    let product = actions::products::publish(product).await?;

    Ok(redirect!(products::manage))
}
```

---

## 5. Template View MiniJinja & Tailwind CSS v4
## 5. Template View MiniJinja & Tailwind CSS v4

### Master Layout (`resources/views/layouts/app.html`)
Gunakan `{{ vite("resources/css/app.css") }}` untuk memuat Tailwind CSS v4, `{{ route(...) }}` untuk tautan, dan `{{ session("status") }}` untuk pesan flash:
### Master Layout (`resources/views/layouts/app.html`)
Gunakan `{{ vite("resources/css/app.css") }}` untuk memuat Tailwind CSS v4, `{{ route(...) }}` untuk tautan, dan `{{ session("status") }}` untuk pesan flash:

```html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}{{ app_name }}{% endblock %}</title>
    {{ vite("resources/css/app.css") }}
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
                    {% if user.role in ["admin", "editor"] %}
                        <a href="{{ route('products::manage') }}" class="text-sm font-medium text-indigo-600 hover:text-indigo-800">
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
                    {% if user.role in ["admin", "editor"] %}
                        <a href="{{ route('products::manage') }}" class="text-sm font-medium text-indigo-600 hover:text-indigo-800">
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

### Helper Penting MiniJinja di Laravel for Rust
- **URL Route:** `{{ route("products::show", product) }}`
- **CSRF Token di Form:** `{{ csrf_field() }}` (wajib pada setiap form `POST`, `PUT`, `PATCH`, `DELETE` di grup `web`)
- **Method Spoofing:** `<input type="hidden" name="_method" value="PATCH">` atau `"DELETE"`
- **Error Validasi & Old Input:** `{{ error("email") }}` dan `{{ old("email", "") }}`
- **Escaping Otomatis:** `{{ ... }}` otomatis melakukan HTML-escaping. Jangan gunakan `|safe` untuk input user yang tidak tepercaya.

---

## 6. Custom Error Pages (`404`, `403`, `5xx`) & `abort!` di Handler

Secara default, Laravel merender halaman error HTML untuk browser (dan JSON untuk request API / `Accept: application/json`). Anda dapat membuat tampilan error kustom dengan MiniJinja + Tailwind CSS.

### A. Memicu Error dari Handler (`abort!`, `abort_if`, `abort_unless`)
Gunakan makro `laravel::abort!` atau helper kondisional untuk langsung menghentikan handler dengan status HTTP tertentu:

```rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::{Product, User};

// Contoh 404: produk masih draft dan diakses oleh pengunjung publik
pub async fn show(product: Product) -> laravel::Result<View> {
    if product.published_at.is_none() {
        laravel::abort!(404, "Produk tidak ditemukan atau belum dipublikasikan.");
    }

    Ok(view("products.show", data! { product }))
}

// Contoh 403: hanya admin atau pemilik produk yang boleh mengedit
pub async fn edit(
    Authenticated(user): Authenticated<User>,
    product: Product,
) -> laravel::Result<View> {
    laravel::abort_unless(
        user.role == "admin" || product.user_id == user.id,
        403,
    )?;

    Ok(view("admin.products.edit", data! { product }))
}
```

> **Catatan:** Untuk `403`, pesan dari `abort!(403, "...")` atau dari `Access::deny("...")` pada `#[policy]` otomatis diteruskan ke variabel `{{ message }}` di halaman error HTML. Saat `APP_DEBUG=true` di `.env`, error `5xx` tetap menampilkan halaman debug agar mudah ditelusuri; ubah `APP_DEBUG=false` di production untuk menampilkan halaman `5xx` kustom.

### B. Membuat Template Custom Error Pages
Buat file view di `resources/views/errors/` sesuai kode statusnya (`404.html`, `403.html`), atau gunakan fallback `4xx.html` dan `5xx.html`. Setiap template error otomatis menerima variabel `status` dan `message`.

1. **Halaman `404` (`resources/views/errors/404.html`):**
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

2. **Halaman `403` (`resources/views/errors/403.html`):**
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

3. **Fallback `5xx` (`resources/views/errors/5xx.html`):**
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

### C. Kustomisasi Lanjutan di `src/app.rs` (`with_errors`)
Jika Anda punya error struct sendiri yang menurunkan `Status` (`#[status(409)]`) atau ingin merender response khusus untuk tipe error tertentu:

```rust
Application::configure()
    // ...
    .with_errors(|errors, _config| {
        errors.render(|error: &BookingConflict, request, status| {
            if request.wants_json() {
                return Some((status, Json(serde_json::json!({ "message": error.to_string() }))).into_response());
            }
            None // Jatuh kembali ke halaman error HTML standar / errors/4xx.html
        });
    })
```

---
[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, Seeder, & Query →](./03-database-model-query.md)

[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, Seeder, & Query →](./03-database-model-query.md)
