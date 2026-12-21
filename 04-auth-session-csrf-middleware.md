[← Kembali ke 03: Database, Model, & Query](./03-database-model-query.md) | [Kembali ke Daftar Isi](./README.md)
---
# Autentikasi, CSRF, Session Timeout, & Role Middleware

Dokumentasi pribadi untuk membangun sistem login, melindungi form dengan token **CSRF**, mengatur masa aktif **Session** agar akun otomatis *logout* saat tidak aktif (*idle timeout*), serta membuat **Middleware** untuk membatasi akses berdasarkan *role* (misal: halaman khusus Admin).

## Daftar Isi Halaman Ini
- [1. Struktur & Alur Kerja Keamanan](#1-struktur--alur-kerja-keamanan)
- [2. Pengaturan Session & Auto-Logout (Idle Timeout)](#2-pengaturan-session--auto-logout-idle-timeout)
- [3. Persiapan Model User dengan Kolom role](#3-persiapan-model-user-dengan-kolom-role)
- [4. Proteksi Form dengan Token CSRF](#4-proteksi-form-dengan-token-csrf)
- [5. Membuat Custom Middleware](#5-membuat-custom-middleware)
- [6. Mendaftarkan Middleware & Route Terproteksi](#6-mendaftarkan-middleware--route-terproteksi)
- [7. Contoh Penggunaan di Navbar MiniJinja](#7-contoh-penggunaan-di-navbar-minijinja)

---

## 1. Struktur & Alur Kerja Keamanan

```text
.env                            # 1. Konfigurasi durasi session (SESSION_LIFETIME)
src/
├── app.rs                      # 2. Registrasi middleware global (web, csrf, share_user) & error pages
├── models/
│   └── user.rs                 # 3. Model User dengan kolom role & password tersembunyi
├── http/
│   ├── handlers/
│   │   └── auth_handler.rs     # 4. Logika tampilkan form login, proses verifikasi, & logout
│   └── middleware/
│       ├── mod.rs              # 5. Export semua custom middleware
│       ├── share_user.rs       # 6. Bagikan data user yang login ke seluruh view MiniJinja
│       └── admin_only.rs       # 7. Middleware penjaga route khusus role "admin"
├── routes/
│   └── web.rs                  # 8. Pemasangan middleware pada group route /admin
└── resources/views/
    ├── auth/login.html         # 9. Form login dengan input hidden _token (CSRF)
    └── admin/dashboard.html    # 10. Halaman terproteksi khusus admin
```

---

## 2. Pengaturan Session & Auto-Logout (Idle Timeout)

Di Laravel Rust, mekanisme *session* berjalan secara *sliding expiration* (masa aktif diperbarui setiap kali user melakukan aktivitas/request). Jika user diam dan tidak melakukan request melebihi batas waktu yang ditentukan, session otomatis kedaluwarsa dan user dianggap *logout*.

### Konfigurasi di `.env`
Atur `SESSION_LIFETIME` (dalam satuan **menit**):

```env
SESSION_DRIVER=database
SESSION_LIFETIME=30
```

> **Cara Kerja:** Dengan `SESSION_LIFETIME=30`, jika user tidak aktif selama **30 menit**, session akan hangus. Saat user mencoba mengakses halaman terproteksi kembali, sistem otomatis mengarahkannya ke halaman login (atau halaman error `419 Page Expired` jika mengirim form).

---

## 3. Persiapan Model `User` dengan Kolom `role`

Pastikan tabel `users` memiliki kolom `role` (misalnya `"admin"` atau `"user"`) dan field sensitif seperti `password` disembunyikan saat serialisasi.

### Contoh `src/models/user.rs`
```rust
use laravel::auth::PasswordHash;
use laravel::db::model;

#[model]
pub struct User {
    pub id: i64,
    pub name: String,
    pub email: String,
    pub role: String, // Contoh nilai: "admin" atau "user"

    #[serde(skip_serializing)]
    pub password: PasswordHash,

    #[serde(skip_serializing)]
    pub remember_token: Option<String>,
}
```

---

## 4. Proteksi Form dengan Token CSRF

Secara default, grup middleware `web` di Laravel Rust sudah mengaktifkan verifikasi **CSRF** untuk setiap request `POST`, `PUT`, `PATCH`, dan `DELETE`.

### Langkah 1: Kirim Token CSRF ke View (`src/http/handlers/auth_handler.rs`)
Ambil token CSRF aktif dari `req.csrf_token()` (atau melalui helper global view) dan kirimkan ke halaman login:

```rust
use crate::models::user::User;
use laravel::auth::Hash;
use laravel::http::{Redirect, Request, Response, View};
use serde::Deserialize;

#[derive(Deserialize)]
pub struct LoginInput {
    pub email: String,
    pub password: String,
}

// 1. Menampilkan halaman login
pub async fn show_login(req: Request) -> laravel::Result<Response> {
    Ok(View::render("auth/login", serde_json::json!({
        "csrf_token": req.csrf_token(),
        "error": req.session().get_flash::<String>("error"),
    })))
}

// 2. Memproses login
pub async fn login(mut req: Request) -> laravel::Result<Response> {
    let db = req.db();
    let input: LoginInput = req.form().await?;

    // Cari user berdasarkan email
    let user = User::query(db)
        .where_eq("email", &input.email)
        .first()
        .await?;

    if let Some(user) = user {
        // Verifikasi kecocokan password dengan hash di database
        if Hash::verify(&input.password, &user.password) {
            // Regenerasi session ID untuk mencegah session fixation
            req.session_mut().regenerate();
            req.auth_mut().login(user.id);

            return Ok(Redirect::to("/dashboard"));
        }
    }

    // Jika gagal, kembalikan ke halaman login dengan pesan error
    req.session_mut().flash("error", "Email atau password salah.");
    Ok(Redirect::to("/login"))
}

// 3. Proses Logout
pub async fn logout(mut req: Request) -> laravel::Result<Response> {
    req.auth_mut().logout();
    req.session_mut().invalidate();

    Ok(Redirect::to("/login"))
}
```

### Langkah 2: Pasang Input `_token` di Form HTML (`resources/views/auth/login.html`)
Setiap form dengan method `POST` wajib menyertakan `<input type="hidden" name="_token" value="{{ csrf_token }}">`:

```html
{% extends "layouts/app.html" %}

{% block title %}Login{% endblock %}

{% block content %}
    <h1>Masuk ke Akun</h1>

    {% if error %}
        <p style="color: red;">{{ error }}</p>
    {% endif %}

    <form method="POST" action="/login">
        {# Token CSRF wajib ada agar request POST tidak ditolak (419) #}
        <input type="hidden" name="_token" value="{{ csrf_token }}">

        <div>
            <label>Email:</label>
            <input type="email" name="email" required>
        </div>

        <div>
            <label>Password:</label>
            <input type="password" name="password" required>
        </div>

        <button type="submit">Login</button>
    </form>
{% endblock %}
```

---

## 5. Membuat Custom Middleware

Middleware berfungsi sebagai penyaring *request* sebelum masuk ke *handler* (seperti `auth` dan `role:admin` di Laravel PHP).

### A. Middleware Penjaga Role Admin (`src/http/middleware/admin_only.rs`)
Mengecek apakah user sudah login **dan** memiliki `role == "admin"`. Jika belum login, arahkan ke `/login`. Jika sudah login tetapi bukan admin, kembalikan status `403 Forbidden`.

```rust
use crate::models::user::User;
use laravel::http::{Next, Redirect, Request, Response, StatusCode};

pub async fn handle(req: Request, next: Next) -> laravel::Result<Response> {
    // 1. Cek apakah user sudah login di session
    let Some(user_id) = req.auth().id() else {
        return Ok(Redirect::to("/login"));
    };

    // 2. Ambil data user dari database dan cek role-nya
    let db = req.db();
    let user = User::find(db, user_id).await?;

    match user {
        Some(u) if u.role == "admin" => {
            // Izinkan lanjut ke handler tujuan
            Ok(next.run(req).await)
        }
        Some(_) => {
            // Sudah login, tapi bukan admin -> tolak dengan 403 Forbidden
            Ok(Response::status(StatusCode::FORBIDDEN)
                .body("Akses ditolak: Halaman ini khusus Administrator."))
        }
        None => {
            // User tidak ditemukan di DB -> arahkan ke login
            Ok(Redirect::to("/login"))
        }
    }
}
```

### B. Middleware Berbagi Data User ke View (`src/http/middleware/share_user.rs`)
Agar template MiniJinja (misalnya *navbar*) selalu mengetahui status login user di setiap halaman (termasuk halaman publik seperti `/`), buat middleware untuk menyisipkan data `user` ke global view context:

```rust
use crate::models::user::User;
use laravel::http::{Next, Request, Response, View};

pub async fn handle(req: Request, next: Next) -> laravel::Result<Response> {
    if let Some(user_id) = req.auth().id() {
        let db = req.db();
        if let Some(user) = User::find(db, user_id).await? {
            // Karena password memakai #[serde(skip_serializing)], aman dibagikan ke view
            View::share("current_user", &user);
        }
    } else {
        View::share("current_user", serde_json::Value::Null);
    }

    Ok(next.run(req).await)
}
```

### C. Daftarkan Semua Middleware di `src/http/middleware/mod.rs`
```rust
pub mod admin_only;
pub mod share_user;
```

---

## 6. Mendaftarkan Middleware & Route Terproteksi

### Langkah 1: Pasang `share_user` pada grup `web` di `src/app.rs`
```rust
use crate::http::middleware::share_user;
use laravel::foundation::Application;

pub fn configure() -> Application {
    Application::configure()
        .with_middleware(|middleware| {
            // Dijalankan pada seluruh route web agar status login terbaca di navbar
            middleware.web_append(share_user::handle);
        })
        // ... konfigurasi routes dan exceptions lainnya
}
```

### Langkah 2: Terapkan Middleware pada Route (`src/routes/web.rs`)
Gunakan middleware bawaan `auth` untuk halaman user biasa, dan custom middleware `admin_only::handle` untuk grup halaman khusus admin:

```rust
use crate::http::handlers::{auth_handler, dashboard_handler, home_handler};
use crate::http::middleware::admin_only;
use laravel::middleware::auth;
use laravel::routing::Router;

pub fn routes(router: &mut Router) {
    // 1. Halaman Publik
    router.get("/", home_handler::index);

    // 2. Halaman Autentikasi (Login & Logout)
    router.get("/login", auth_handler::show_login);
    router.post("/login", auth_handler::login);
    router.post("/logout", auth_handler::logout);

    // 3. Halaman User yang Sudah Login (Semua Role)
    router.group_with_middleware("/dashboard", &[auth::handle], |group| {
        group.get("/", dashboard_handler::index);
    });

    // 4. Halaman Khusus Role Admin
    router.group_with_middleware("/admin", &[admin_only::handle], |group| {
        group.get("/users", dashboard_handler::manage_users);
        group.get("/settings", dashboard_handler::settings);
    });
}
```

## 7. Contoh Penggunaan di Navbar MiniJinja 

Karena middleware `share_user` sudah aktif, kamu bisa langsung mengatur tampilan tombol Login / Logout / Menu Admin di template:
```html

Home
{% if current_user %}
Dashboard
{% if current_user.role == "admin" %}
Panel Admin
{% endif %}
Halo, {{ current_user.name }}
Logout

{% else %}
Login
{% endif %}

```
---
[← Kembali ke 03: Database, Model, & Query](./03-database-model-query.md) | [Kembali ke Daftar Isi](./README.md)