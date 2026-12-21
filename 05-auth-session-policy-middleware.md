[← Kembali ke 04: Validasi & Input Bertipe](./04-validasi-input-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 06: Queues, Workflows, Events, & Scheduling →](./06-queues-workflows-events-scheduling.md)
---

# Autentikasi, Session, CSRF, Policy, & Middleware

Dokumentasi untuk mengonfigurasi autentikasi berbasis session, login dengan *rate-limit throttling*, proteksi CSRF, pengaturan masa aktif session, otorisasi dengan `#[policy]`, serta pembuatan custom middleware `#[middleware]`.

## Daftar Isi Halaman Ini
- [1. Model `User` & Registrasi Session Guard](#1-model-user--registrasi-session-guard)
- [2. Menandai Halaman Auth (`#[laravel::auth::page]`)](#2-menandai-halaman-auth-laravelauthpage)
- [3. Login, Throttling, & Logout](#3-login-throttling--logout)
- [4. Mengambil User yang Login di Handler](#4-mengambil-user-yang-login-di-handler)
- [5. Pengaturan Session & Proteksi CSRF](#5-pengaturan-session--proteksi-csrf)
- [6. Otorisasi dengan `#[policy]`](#6-otorisasi-dengan-policy)
- [7. Custom Middleware (`#[middleware]`) & Route Protection](#7-custom-middleware-middleware--route-protection)

---

## 1. Model `User` & Registrasi Session Guard

Model `User` menurunkan `#[derive(Authenticatable)]`. Karena `PasswordHash` dan `RememberToken` tidak mengimplementasikan `Serialize`, keduanya **wajib** diberi `#[serde(skip)]` agar rahasia tidak pernah bocor ke props Inertia atau JSON response.

```rust
// src/models/user.rs
use laravel::auth::{Authenticatable, RememberToken};
use laravel::hash::PasswordHash;
use laravel::model::model;
use laravel::time::Timestamp;

#[model]
#[derive(Authenticatable)]
pub struct User {
    pub id: u64,
    pub name: String,
    pub email: String,
    pub role: String, // Misal: "admin" atau "user"
    pub email_verified_at: Option<Timestamp>,
    #[serde(skip)]
    pub password: PasswordHash,
    #[serde(skip)]
    pub remember_token: Option<RememberToken>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

> **Catatan Guard & Role:** Daftarkan **satu** session guard untuk satu tipe `User` di `src/app.rs` (`auth.session::<model::Users<User>>()`). Representasikan role (seperti admin) langsung di `User` dan periksa lewat Policy, bukan dengan menambah guard baru.

---

## 2. Menandai Halaman Auth (`#[laravel::auth::page]`)

Tandai handler halaman auth yang benar-benar dipakai aplikasi agar redirect guest, reset password, dan verifikasi email mengarah ke route yang tepat:

```rust
use laravel::inertia::{self, Page, props};

#[laravel::auth::page(login)]
pub async fn show_login() -> Page {
    inertia::render("auth/Login", props! {})
}
```

Atribut yang tersedia: `login`, `home`, `reset_password`, `verification_notice`, dan `verify_email`.

---

## 3. Login, Throttling, & Logout

Gunakan `Auth<User>` dan `auth.attempt(...).throttle(...)` dengan `laravel::rate_limit::Limit`. Laravel otomatis membersihkan hitungan limit saat login berhasil, meregenerasi session ID, dan memvalidasi hash password.

```rust
// src/http/handlers/auth.rs
use laravel::auth::Auth;
use laravel::hash::Password;
use laravel::inertia::Inertia;
use laravel::prelude::*;
use laravel::rate_limit::Limit;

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

pub async fn login(auth: Auth<User>, Valid(form): Valid<Login>) -> laravel::Result<Redirect> {
    auth.attempt(&form.email, &form.password)
        .remember(form.remember)
        .throttle(Limit::per_minute(5))
        .await?;

    Ok(Redirect::intended(dashboard::show, ()))
}

pub async fn logout(auth: Auth<User>, inertia: Inertia) -> laravel::Result<Redirect> {
    auth.logout().await?;
    inertia.clear_history();

    Ok(Redirect::to("/"))
}
```

---

## 4. Mengambil User yang Login di Handler

- **Wajib login:** Gunakan `Authenticated(user): Authenticated<User>` sebagai argumen handler. Jika belum login, Laravel otomatis mengalihkan guest ke halaman login (atau `401` untuk JSON).
- **Opsional (guest diizinkan):** Gunakan `Option<Authenticated<User>>` atau `auth: Auth<User>` (`auth.user().await?`).
- **Di dalam `&Request` (misalnya `HandleInertiaRequests::share`):** Gunakan `let user: Option<User> = request.user().await?;` atau `request.authenticated().await?`.

---

## 5. Pengaturan Session & Proteksi CSRF

### Durasi Session (`SESSION_LIFETIME`)
Session berjalan secara *sliding expiration*. Atur di `.env`:

```env
SESSION_DRIVER=database
SESSION_LIFETIME=30
SESSION_ENCRYPT=false
```

Jika user tidak aktif selama `SESSION_LIFETIME` menit (default `120`), session otomatis kedaluwarsa dan user dianggap *logout*. Tabel `sessions` dibuat lewat makro `laravel::session::table!()` di migrasi.

### Proteksi CSRF
Seluruh route pada grup `web` di `src/routes/web.rs` otomatis dilindungi verifikasi CSRF. Saat menggunakan komponen `<Form>` atau `useForm` dari `@inertiajs/react`, token CSRF ditangani secara otomatis oleh Inertia dan cookie session.

---

## 6. Otorisasi dengan `#[policy]`

**Autentikasi bukanlah otorisasi, dan validasi juga bukan otorisasi.** Selalu periksa izin secara eksplisit pada aksi terproteksi.

- Letakkan policy di file yang sama dengan model (`src/models/post.rs`).
- Setiap fungsi di dalam blok `#[policy]` dianggap sebagai *ability* (letakkan helper privat di blok `impl PostPolicy` terpisah tanpa `#[policy]`).
- Kembalikan `bool` atau `Access` (`Access::allow()` / `Access::deny("pesan")`).
- Gunakan status `404` alih-alih `403` untuk isolasi multi-tenant agar keberadaan record tidak bocor ke pihak lain.

```rust
use laravel::auth::{Access, policy};

pub struct PostPolicy;

#[policy]
impl PostPolicy {
    pub fn update(user: &User, post: &Post) -> Access {
        if user.id == post.user_id || user.role == "admin" {
            Access::allow()
        } else {
            Access::deny("Anda tidak memiliki izin mengubah post ini.")
        }
    }
}
```

Panggil di handler dengan `user.authorize(PostPolicy::update, &post).await?` atau langsung pada form input dengan `#[validate(authorize(PostPolicy::update, route))]`.

---

## 7. Custom Middleware (`#[middleware]`) & Route Protection

Gunakan middleware bawaan `Authenticate` untuk halaman user login, `RedirectIfAuthenticated` untuk halaman khusus guest, dan `#[middleware]` untuk filter kustom di `src/http/middleware/`.

```rust
// src/http/middleware/admin_only.rs
use laravel::auth::Auth;
use laravel::http::{Next, middleware};
use laravel::prelude::*;

use crate::models::User;

#[middleware]
pub async fn admin_only(
    auth: Auth<User>,
    request: Request,
    next: Next,
) -> laravel::Result<Response> {
    let Some(user) = auth.user().await? else {
        return Ok(Redirect::to("/login").into_response());
    };

    if user.role != "admin" {
        laravel::abort!(403);
    }

    Ok(next.run(request).await)
}
```

### Registrasi Middleware di `src/app.rs` & `src/routes/web.rs`
- Untuk grup `web` di `src/app.rs`:
  ```rust
  .with_middleware(|middleware, _| {
      middleware.web(|web| {
          web.append(inertia::middleware(HandleInertiaRequests));
      });
  })
  ```
- Untuk route atau grup route di `src/routes/web.rs`:
  ```rust
  use laravel::auth::{Authenticate, RedirectIfAuthenticated};
  use crate::http::middleware::admin_only;

  route.middleware(RedirectIfAuthenticated).group(|route| {
      route.get("/login", auth::show_login);
      route.post("/login", auth::login);
  });

  route.middleware(Authenticate).group(|route| {
      route.get("/dashboard", dashboard::show);
  });

  route.prefix("/admin").middleware(admin_only).group(|route| {
      route.get("/users", admin_users::index);
  });
  ```

---
[← Kembali ke 04: Validasi & Input Bertipe](./04-validasi-input-query.md) | [Daftar Isi](./README.md) | [Lanjut ke 06: Queues, Workflows, Events, & Scheduling →](./06-queues-workflows-events-scheduling.md)
