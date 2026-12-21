[← Kembali ke 04: Validasi & Input Bertipe](./04-validasi-input-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 06: Queues, Workflows, Events, & Scheduling →](./06-queues-workflows-events-scheduling.md)
---

# Autentikasi, Registrasi (`basic`), Role Dashboard, Policy, & Middleware

Dokumentasi lengkap untuk membangun autentikasi berbasis session, **halaman registrasi yang otomatis membuat akun dengan role `"basic"`**, **penanganan role berbeda (`admin`, `editor`, `basic`) dengan dashboard berbeda**, matriks hak akses, proteksi CSRF di MiniJinja, otorisasi `#[policy]`, dan custom middleware `#[middleware]`.

## Daftar Isi Halaman Ini
- [1. Model `User` dengan Kolom `role`, Helper, & Relasi](#1-model-user-dengan-kolom-role-helper--relasi)
- [2. Halaman Registrasi (Otomatis Role `basic`)](#2-halaman-registrasi-otomatis-role-basic)
- [3. Halaman Login, Throttling, & Logout](#3-halaman-login-throttling--logout)
- [4. Matriks Akses Role & Dashboard Berbeda](#4-matriks-akses-role--dashboard-berbeda)
- [5. Custom Middleware (`share_user` & `require_role`)](#5-custom-middleware-share_user--require_role)
- [6. Pengaturan Session, Keamanan, & Proteksi CSRF](#6-pengaturan-session-keamanan--proteksi-csrf)
- [7. Otorisasi dengan `#[policy]`](#7-otorisasi-dengan-policy)

---

## 1. Model `User` dengan Kolom `role`, Helper, & Relasi

Model `User` menurunkan `#[derive(Authenticatable)]`. Karena `PasswordHash` dan `RememberToken` tidak mengimplementasikan `Serialize`, keduanya **wajib** diberi `#[serde(skip)]` agar tidak pernah bocor ke template MiniJinja atau JSON response.

```rust
// src/models/user.rs
use laravel::auth::{Authenticatable, RememberToken};
use laravel::hash::PasswordHash;
use laravel::model::{Faker, HasMany, IntoCreate, create, factory, model};
use laravel::time::Timestamp;

use crate::models::Product;

#[model]
#[derive(Authenticatable)]
pub struct User {
    pub id: u64,
    pub name: String,
    pub email: String,
    #[default]
    pub role: String, // "admin", "editor", atau "basic"
    pub email_verified_at: Option<Timestamp>,
    #[serde(skip)]
    pub password: PasswordHash,
    #[serde(skip)]
    pub remember_token: Option<RememberToken>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[has_many]
    pub products: HasMany<Product>,
}

impl User {
    pub fn is_admin(&self) -> bool {
        self.role == "admin"
    }

    pub fn can_manage_products(&self) -> bool {
        self.role == "admin" || self.role == "editor"
    }
}

#[factory(User)]
pub struct UserFactory;

impl UserFactory {
    fn definition(fake: &mut Faker) -> impl IntoCreate<User> {
        create!(User {
            name: fake.name(),
            email: fake.unique().email(),
            role: "basic",
            email_verified_at: laravel::now(),
            password: "password",
        })
    }

    pub fn admin(self) -> Self {
        self.state(|user, _| user.role("admin"))
    }

    pub fn editor(self) -> Self {
        self.state(|user, _| user.role("editor"))
    }
}
```

> **Catatan Guard:** Daftarkan **satu** session guard di `src/app.rs` (`auth.session::<model::Users<User>>()`). Representasikan role (`admin`, `editor`, `basic`) langsung pada `User` dan periksa di middleware/policy.

---

## 2. Halaman Registrasi (Otomatis Role `basic`)

Saat user mendaftar melalui form registrasi, handler otomatis menetapkan `role: "basic"`, mengenkripsi password lewat `create!`, langsung me-login-kan user (`auth.login(&user).await?`), dan mengarahkan ke `/dashboard`.

### Handler Registrasi (`src/http/handlers/register.rs`)
```rust
use laravel::auth::Auth;
use laravel::hash::Password;
use laravel::model::create;
use laravel::prelude::*;
use laravel::view::View;

use crate::http::handlers::dashboard;
use crate::models::User;

#[laravel::input]
#[validate(anyone)]
pub struct RegisterInput {
    #[validate(required, max_length(255))]
    pub name: String,

    #[transform(lowercase)]
    #[validate(required, email, unique(User::email))]
    pub email: String,

    #[validate(required, password, confirmed)]
    pub password: Password,
}

pub async fn create() -> View {
    view("auth.register", ())
}

pub async fn store(
    auth: Auth<User>,
    Valid(form): Valid<RegisterInput>,
) -> laravel::Result<Redirect> {
    let user = create!(User {
        name: &form.name,
        email: &form.email,
        role: "basic",
        password: &form.password,
    })
    .await?;

    auth.login(&user).await?;

    Ok(redirect!(dashboard::show)
        .with("status", "Registrasi berhasil! Akun Anda aktif dengan role basic."))
}
```

### Template Registrasi (`resources/views/auth/register.html`)
```html
{% extends "layouts.app" %}

{% block title %}Daftar Akun - {{ app_name }}{% endblock %}

{% block content %}
<div class="mx-auto max-w-md rounded-xl border bg-white p-6 shadow-sm">
    <h1 class="mb-1 text-2xl font-bold text-slate-900">Buat Akun Baru</h1>
    <p class="mb-6 text-sm text-slate-500">Akun baru otomatis terdaftar sebagai member <strong>basic</strong>.</p>

    <form method="POST" action="{{ route('register::store') }}" class="space-y-4">
        {{ csrf_field() }}

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Nama Lengkap</label>
            <input type="text" name="name" value="{{ old('name', '') }}" required
                class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {% if error("name") %}
                <p class="mt-1 text-xs text-red-600">{{ error("name") }}</p>
            {% endif %}
        </div>

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Email</label>
            <input type="email" name="email" value="{{ old('email', '') }}" required
                class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {% if error("email") %}
                <p class="mt-1 text-xs text-red-600">{{ error("email") }}</p>
            {% endif %}
        </div>

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Password</label>
            <input type="password" name="password" required
                class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {% if error("password") %}
                <p class="mt-1 text-xs text-red-600">{{ error("password") }}</p>
            {% endif %}
        </div>

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Konfirmasi Password</label>
            <input type="password" name="password_confirmation" required
                class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
        </div>

        <button type="submit" class="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500">
            Daftar Sekarang
        </button>
    </form>
</div>
{% endblock %}
```

---

## 3. Halaman Login, Throttling, & Logout

Tandai halaman login dengan `#[laravel::auth::page(login)]` agar middleware `Authenticate` tahu ke mana harus mengarahkan guest.

```rust
// src/http/handlers/auth.rs
use laravel::auth::Auth;
use laravel::hash::Password;
use laravel::prelude::*;
use laravel::rate_limit::Limit;
use laravel::view::View;

use crate::http::handlers::dashboard;
use crate::models::User;

#[laravel::input]
#[validate(anyone)]
pub struct Login {
    #[transform(lowercase)]
    #[validate(required, email)]
    pub email: String,
    #[validate(required)]
    pub password: Password,
    #[serde(default)]
    pub remember: bool,
}

#[laravel::auth::page(login)]
pub async fn show_login() -> View {
    view("auth.login", ())
}

pub async fn login(auth: Auth<User>, Valid(form): Valid<Login>) -> laravel::Result<Redirect> {
    auth.attempt(&form.email, &form.password)
        .remember(form.remember)
        .throttle(Limit::per_minute(5))
        .await?;

    Ok(Redirect::intended(dashboard::show, ()))
}

pub async fn logout(auth: Auth<User>) -> laravel::Result<Redirect> {
    auth.logout().await?;

    Ok(Redirect::to("/"))
}
```

Template `resources/views/auth/login.html`:
```html
{% extends "layouts.app" %}

{% block title %}Login - {{ app_name }}{% endblock %}

{% block content %}
<div class="mx-auto max-w-md rounded-xl border bg-white p-6 shadow-sm">
    <h1 class="mb-6 text-2xl font-bold text-slate-900">Masuk ke Akun</h1>

    <form method="POST" action="{{ route('auth::login') }}" class="space-y-4">
        {{ csrf_field() }}

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Email</label>
            <input type="email" name="email" value="{{ old('email', '') }}" required
                class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {% if error("email") %}
                <p class="mt-1 text-xs text-red-600">{{ error("email") }}</p>
            {% endif %}
        </div>

        <div>
            <label class="mb-1 block text-sm font-medium text-slate-700">Password</label>
            <input type="password" name="password" required
                class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
            {% if error("password") %}
                <p class="mt-1 text-xs text-red-600">{{ error("password") }}</p>
            {% endif %}
        </div>

        <label class="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" name="remember" value="true"> Ingat saya
        </label>

        <button type="submit" class="w-full rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700">
            Login
        </button>
    </form>
</div>
{% endblock %}
```

---

## 4. Matriks Akses Role & Dashboard Berbeda

### Matriks Hak Akses Route

| Route | `guest` | `basic` | `editor` | `admin` |
| :--- | :---: | :---: | :---: | :---: |
| `GET /`, `/katalog`, `/katalog/{product}` (terbit) | ✅ | ✅ | ✅ | ✅ |
| `GET/POST /login`, `/register` | ✅ | Redirect `/dashboard` | Redirect `/dashboard` | Redirect `/dashboard` |
| `GET /dashboard` | Redirect `/login` | `dashboard.basic` | `dashboard.editor` | `dashboard.admin` |
| `GET /member/katalog` | Redirect `/login` | ✅ | ✅ | ✅ |
| `GET /admin/products`, `create`, `POST /admin/products` | Redirect `/login` | `403` | ✅ | ✅ |
| `edit`, `PATCH`, `publish`/`unpublish` produk | Redirect `/login` | `403` | ✅ (milik sendiri) | ✅ (semua) |
| `DELETE /admin/products/{product}` | Redirect `/login` | `403` | `403` | ✅ |

### Handler Dashboard (`src/http/handlers/dashboard.rs`)
Gunakan `#[laravel::auth::page(home)]` dan jalankan query agregat secara paralel dengan `laravel::task::try_join!` pada cabang admin:

```rust
use laravel::prelude::*;
use laravel::task;
use laravel::view::View;

use crate::models::{Product, User};

#[laravel::auth::page(home)]
pub async fn show(Authenticated(user): Authenticated<User>) -> laravel::Result<View> {
    match user.role.as_str() {
        "admin" => {
            let (total_users, total_products, recent_products) = task::try_join!(
                User::query().count(),
                Product::query().count(),
                Product::query()
                    .with(Product::user)
                    .order_by(Product::id.desc())
                    .limit(5)
                    .get(),
            )?;

            Ok(view("dashboard.admin", data! {
                total_users,
                total_products,
                recent_products,
            }))
        }
        "editor" => {
            let my_products = Product::query()
                .filter(Product::user_id.eq(user.id))
                .order_by(Product::id.desc())
                .get()
                .await?;

            Ok(view("dashboard.editor", data! { my_products }))
        }
        _ => {
            let featured_products = Product::query()
                .filter(Product::published_at.is_not_null() & Product::is_featured.eq(true))
                .order_by(Product::id.desc())
                .get()
                .await?;

            Ok(view("dashboard.basic", data! { featured_products }))
        }
    }
}
```

### Template Dashboard Admin (`resources/views/dashboard/admin.html`)
```html
{% extends "layouts.app" %}

{% block title %}Dashboard Admin - {{ app_name }}{% endblock %}

{% block content %}
<div class="mb-6 flex items-center justify-between">
    <div>
        <h1 class="text-2xl font-bold text-slate-900">Dashboard Administrator</h1>
        <p class="text-sm text-slate-500">Ringkasan seluruh pengguna dan katalog produk.</p>
    </div>
    <a href="{{ route('admin_products::index') }}" class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white">
        Kelola Produk
    </a>
</div>

<div class="mb-8 grid gap-4 sm:grid-cols-2">
    <div class="rounded-xl border bg-white p-5">
        <p class="text-sm text-slate-500">Total Pengguna</p>
        <p class="mt-1 text-3xl font-bold text-slate-900">{{ total_users }}</p>
    </div>
    <div class="rounded-xl border bg-white p-5">
        <p class="text-sm text-slate-500">Total Produk</p>
        <p class="mt-1 text-3xl font-bold text-slate-900">{{ total_products }}</p>
    </div>
</div>

<section class="overflow-hidden rounded-xl border bg-white">
    <div class="border-b px-5 py-3">
        <h2 class="text-sm font-semibold text-slate-900">Produk Terbaru</h2>
    </div>
    <table class="w-full text-left text-sm">
        <thead class="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
                <th class="px-5 py-2.5">SKU</th>
                <th class="px-5 py-2.5">Nama</th>
                <th class="px-5 py-2.5">Dibuat Oleh</th>
                <th class="px-5 py-2.5">Status</th>
            </tr>
        </thead>
        <tbody class="divide-y">
            {% for product in recent_products %}
                <tr>
                    <td class="px-5 py-2.5 font-mono text-xs">{{ product.sku }}</td>
                    <td class="px-5 py-2.5 font-medium text-slate-900">{{ product.name }}</td>
                    <td class="px-5 py-2.5 text-slate-500">
                        {{ product.user.name if product.user is defined and product.user is not none else "-" }}
                    </td>
                    <td class="px-5 py-2.5">
                        {{ "Terbit" if product.published_at else "Draft" }}
                    </td>
                </tr>
            {% else %}
                <tr>
                    <td colspan="4" class="px-5 py-4 text-center text-slate-500">Belum ada produk.</td>
                </tr>
            {% endfor %}
        </tbody>
    </table>
</section>
{% endblock %}
```

### Template Dashboard Editor (`resources/views/dashboard/editor.html`)
```html
{% extends "layouts.app" %}

{% block title %}Dashboard Editor - {{ app_name }}{% endblock %}

{% block content %}
<div class="mb-6 flex items-center justify-between">
    <div>
        <h1 class="text-2xl font-bold text-slate-900">Dashboard Editor</h1>
        <p class="text-sm text-slate-500">Daftar produk yang Anda kelola.</p>
    </div>
    <a href="{{ route('admin_products::create') }}" class="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white">
        + Tambah Produk
    </a>
</div>

<div class="grid gap-4 sm:grid-cols-2">
    {% for product in my_products %}
        <div class="rounded-xl border bg-white p-5">
            <h2 class="font-semibold text-slate-900">{{ product.name }}</h2>
            <p class="mt-1 text-sm text-slate-500">SKU: {{ product.sku }} · Stok: {{ product.stock }}</p>
            <a href="{{ route('admin_products::edit', product) }}" class="mt-3 inline-block text-xs font-medium text-indigo-600 hover:underline">
                Edit Produk →
            </a>
        </div>
    {% else %}
        <p class="text-sm text-slate-500">Anda belum memiliki produk.</p>
    {% endfor %}
</div>
{% endblock %}
```

### Template Dashboard Member Basic (`resources/views/dashboard/basic.html`)
```html
{% extends "layouts.app" %}

{% block title %}Dashboard Member - {{ app_name }}{% endblock %}

{% block content %}
<div class="mb-6 flex items-center justify-between">
    <div>
        <h1 class="text-2xl font-bold text-slate-900">Dashboard Member</h1>
        <p class="text-sm text-slate-500">Selamat datang! Berikut produk unggulan terbaru untuk Anda.</p>
    </div>
    <a href="{{ route('member_products::index') }}" class="rounded-lg border px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
        Lihat Katalog Member
    </a>
</div>

<div class="grid gap-4 sm:grid-cols-3">
    {% for product in featured_products %}
        <div class="rounded-xl border bg-white p-5">
            <h2 class="font-semibold text-slate-900">{{ product.name }}</h2>
            <p class="mt-1 text-sm font-bold text-indigo-600">Rp {{ product.price }}</p>
            <a href="{{ route('products::show', product) }}" class="mt-3 inline-block text-xs text-slate-600 hover:underline">
                Lihat Produk →
            </a>
        </div>
    {% else %}
        <p class="text-sm text-slate-500">Belum ada produk unggulan saat ini.</p>
    {% endfor %}
</div>
{% endblock %}
```

---

## 5. Custom Middleware (`share_user` & `require_role`)

```rust
// src/http/middleware/mod.rs
use laravel::auth::Auth;
use laravel::http::{Next, middleware};
use laravel::prelude::*;

use crate::models::User;

#[middleware]
pub async fn share_user(
    auth: Auth<User>,
    request: Request,
    next: Next,
) -> laravel::Result<Response> {
    let user = auth.user().await?;
    laravel::view::share("user", user);

    Ok(next.run(request).await)
}

#[middleware]
pub async fn require_role(
    auth: Auth<User>,
    request: Request,
    next: Next,
    roles: &'static [&'static str],
) -> laravel::Result<Response> {
    let Some(user) = auth.user().await? else {
        return Ok(Redirect::to("/login").into_response());
    };

    laravel::abort_unless(roles.contains(&user.role.as_str()), 403)?;

    Ok(next.run(request).await)
}
```

Pasang `share_user` pada grup `web` di `src/app.rs`, dan pasang `require_role(&["admin", "editor"])` atau `require_role(&["admin"])` di `src/routes/web.rs`.

---

## 6. Pengaturan Session, Keamanan, & Proteksi CSRF

Atur variabel berikut di `.env`:

```env
APP_DEBUG=true
SESSION_DRIVER=database
SESSION_LIFETIME=30
SESSION_ENCRYPT=false
BCRYPT_ROUNDS=12
```

- **Idle Timeout Session:** Jika user tidak aktif selama `SESSION_LIFETIME` menit (default `120`), session otomatis hangus dan user dianggap logout.
- **Proteksi CSRF:** Grup `web` otomatis memverifikasi CSRF token untuk `POST`, `PUT`, `PATCH`, dan `DELETE`. Selalu sertakan `{{ csrf_field() }}` di dalam setiap tag `<form>` MiniJinja.
- **Production:** Ubah `APP_DEBUG=false` agar pesan error internal tidak bocor ke browser.

---

## 7. Otorisasi dengan `#[policy]`

**Autentikasi bukanlah otorisasi.** Selain middleware `require_role`, selalu periksa kepemilikan atau izin aksi spesifik lewat `#[policy]`:
- Gunakan `user.authorize(ProductPolicy::update, &product).await?` di handler, atau `#[validate(authorize(ProductPolicy::update, route))]` pada struct `#[laravel::input]`.
- Untuk isolasi multi-tenant, kembalikan `404` alih-alih `403` agar keberadaan data tenant lain tidak bocor.

---
[← Kembali ke 04: Validasi & Input Bertipe](./04-validasi-input-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 06: Queues, Workflows, Events, & Scheduling →](./06-queues-workflows-events-scheduling.md)
