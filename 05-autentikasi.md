# Bab 05 — Autentikasi

###### [← Sebelumnya: 04 — Query, Filter, & Validasi](./04-query-filter-validasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 06: Role, Middleware, & Dashboard →](./06-role-middleware.md)

---

## 🎯 Konteks

Katalog sudah dapat dilihat siapa saja. Sekarang kita membedakan pengunjung yang belum login dengan pelanggan yang memiliki akun.

Laravel Rust v0.7.0 sudah menyediakan model `User`, migration tabel `users`, dan session guard pada skeleton. Jadi, **jangan membuat tabel users kedua**. Kita akan memakai fondasi tersebut untuk menambahkan halaman register, login, dan logout.

## 🧱 Model User Bawaan

Periksa `src/models/user.rs`. Skeleton v0.7.0 sudah menyediakan model dengan pola berikut:

~~~rust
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
    pub email_verified_at: Option<Timestamp>,
    #[serde(skip)]
    pub password: PasswordHash,
    #[serde(skip)]
    pub remember_token: Option<RememberToken>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Pertahankan model bawaan tersebut. Skeleton juga dapat menyertakan `UserFactory` dan implementasi factory di bawah struct; jangan menghapus bagian itu ketika menambahkan atau memeriksa model. `Authenticatable` menghubungkan model ke sistem autentikasi. `PasswordHash` menyimpan hash, bukan password mentah. `RememberToken` dipakai oleh fitur remember-me. Kedua field sensitif diberi `#[serde(skip)]` agar tidak ikut terserialisasi.

Migration bawaan skeleton juga sudah membuat tabel `users` beserta `email_verified_at`, `password`, `remember_token`, dan timestamps. Tidak perlu membuat migration `create_users_table` lagi.

## 📝 Form Register

Buat `src/http/handlers/register.rs`:

~~~rust
use laravel::auth::Auth;
use laravel::model::create;
use laravel::prelude::*;
use laravel::view::View;
use laravel::hash::Password;

use crate::models::User;

#[laravel::input]
#[validate(anyone)]
pub struct Register {
    #[validate(required, max_length(255))]
    pub name: String,

    #[transform(lowercase)]
    #[validate(required, email, unique(User::email))]
    pub email: String,

    #[validate(required, password, confirmed)]
    pub password: Password,
}

pub async fn create() -> View {
    view("auth.register", data! {
        title => "Daftar Akun",
    })
}

pub async fn store(
    auth: Auth<User>,
    Valid(form): Valid<Register>,
) -> laravel::Result<Redirect> {
    let user = create!(User {
        name: &form.name,
        email: &form.email,
        password: &form.password,
    })
    .await?;

    auth.login(&user).await?;

    Ok(Redirect::to("/dashboard"))
}
~~~

`#[laravel::input]` menghasilkan implementasi deserialisasi dan validasi. `#[validate(anyone)]` menyatakan bahwa form dapat dikirim pengunjung. Field password menggunakan `laravel::hash::Password`, bukan `String`, sehingga output debug disamarkan dan batas panjang bcrypt divalidasi.

Aturan `confirmed` memeriksa field konfirmasi bernama `password_confirmation`. Macro `create!` akan melakukan hash ketika nilai `Password` ditulis ke kolom `PasswordHash`. Jangan melakukan hash manual dua kali.

## 🔐 Form Login dan Logout

Buat `src/http/handlers/auth.rs`:

~~~rust
use laravel::auth::Auth;
use laravel::hash::Password;
use laravel::prelude::*;
use laravel::view::View;

use crate::models::User;

#[laravel::input]
#[validate(anyone)]
pub struct Login {
    #[transform(lowercase)]
    #[validate(required, email)]
    pub email: String,

    #[validate(required)]
    pub password: Password,
}

#[laravel::auth::page(login)]
pub async fn show_login() -> View {
    view("auth.login", data! {
        title => "Masuk",
    })
}

pub async fn login(
    auth: Auth<User>,
    Valid(form): Valid<Login>,
) -> laravel::Result<Redirect> {
    auth.attempt(&form.email, &form.password).await?;

    Ok(Redirect::to("/dashboard"))
}

pub async fn logout(auth: Auth<User>) -> laravel::Result<Redirect> {
    auth.logout().await?;

    Ok(Redirect::to("/login"))
}
~~~

Method `attempt` pada extractor `Auth<User>` mencari user berdasarkan kredensial, memverifikasi password, lalu membuat session login. Jika kredensial salah, Laravel mengembalikan error validasi yang aman tanpa mengungkap apakah email atau password yang salah.

`#[laravel::auth::page(login)]` memberi tahu framework handler mana yang menjadi halaman login. Kita akan menandai dashboard sebagai halaman home pada bab berikutnya.

## 🧩 Daftarkan Modul

Tambahkan ke `src/http/handlers/mod.rs`, pertahankan modul lain:

~~~rust
pub mod auth;
pub mod register;
~~~

## 🎨 View Register dan Login

Buat `resources/views/auth/register.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mx-auto max-w-xl">
    <div class="card card-border bg-base-100 shadow-sm">
        <div class="card-body gap-5">
            <div>
                <p class="text-sm font-semibold uppercase tracking-wider text-primary">Mulai bergabung</p>
                <h1 class="card-title mt-1 text-2xl">{{ title }}</h1>
                <p class="mt-1 text-sm text-base-content/60">Buat akun untuk menikmati pengalaman belanja yang lebih mudah.</p>
            </div>

            {% if error("email") %}<div role="alert" class="alert alert-error">{{ error("email") }}</div>{% endif %}
            {% if error("password") %}<div role="alert" class="alert alert-error">{{ error("password") }}</div>{% endif %}

            <form method="POST" action="{{ route("register::store") }}" class="space-y-4">
                {{ csrf_field() }}
                <fieldset class="fieldset w-full">
                    <legend class="fieldset-legend">Nama lengkap</legend>
                    <input class="input w-full" name="name" value="{{ old("name", "") }}" placeholder="Nama kamu" required>
                </fieldset>
                <fieldset class="fieldset w-full">
                    <legend class="fieldset-legend">Email</legend>
                    <input class="input w-full" type="email" name="email" value="{{ old("email", "") }}" placeholder="nama@email.com" required>
                </fieldset>
                <fieldset class="fieldset w-full">
                    <legend class="fieldset-legend">Password</legend>
                    <input class="input w-full" type="password" name="password" placeholder="Minimal sesuai aturan password" required>
                </fieldset>
                <fieldset class="fieldset w-full">
                    <legend class="fieldset-legend">Konfirmasi password</legend>
                    <input class="input w-full" type="password" name="password_confirmation" placeholder="Ulangi password" required>
                </fieldset>
                <button type="submit" class="btn btn-primary w-full">Buat akun</button>
            </form>
        </div>
    </div>
</div>
{% endblock %}
~~~

Buat `resources/views/auth/login.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mx-auto max-w-md">
    <div class="card card-border bg-base-100 shadow-sm">
        <div class="card-body gap-5">
            <div>
                <p class="text-sm font-semibold uppercase tracking-wider text-primary">Selamat datang kembali</p>
                <h1 class="card-title mt-1 text-2xl">{{ title }}</h1>
                <p class="mt-1 text-sm text-base-content/60">Masuk untuk melanjutkan ke akun Toko Grosir.</p>
            </div>

            {% if error("email") %}<div role="alert" class="alert alert-error">{{ error("email") }}</div>{% endif %}

            <form method="POST" action="{{ route("auth::login") }}" class="space-y-4">
                {{ csrf_field() }}
                <fieldset class="fieldset w-full">
                    <legend class="fieldset-legend">Email</legend>
                    <input class="input w-full" type="email" name="email" value="{{ old("email", "") }}" placeholder="nama@email.com" required>
                </fieldset>
                <fieldset class="fieldset w-full">
                    <legend class="fieldset-legend">Password</legend>
                    <input class="input w-full" type="password" name="password" placeholder="Password" required>
                </fieldset>
                <button type="submit" class="btn btn-primary w-full">Masuk</button>
            </form>
        </div>
    </div>
</div>
{% endblock %}
~~~

Form yang dikirim ke route `web` wajib menyertakan `csrf_field()`. Untuk menampilkan error, gunakan `error("nama_field")`; untuk mengisi kembali input, gunakan `old("nama_field", nilai_default)`.

## 🧩 Route Autentikasi

Route autentikasi dipisahkan ke modul domain tersendiri. Buat **src/routes/web/auth.rs**:

~~~rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{auth, register};

pub fn routes(route: &mut Router) {
    route.middleware(RedirectIfAuthenticated).group(|route| {
        route.get("/login", auth::show_login);
        route.post("/login", auth::login);
        route.get("/register", register::create);
        route.post("/register", register::store);
    });

    route.middleware(Authenticate).group(|route| {
        route.post("/logout", auth::logout);
    });
}
~~~

Setelah file tersebut dibuat, buka **src/routes/web.rs**. Tambahkan deklarasi **mod auth;** di dekat **mod catalog;**, lalu panggil **auth::routes(route);** dari aggregator yang sudah dibuat pada Bab 2. Bentuk aggregator untuk tahap ini:

~~~rust
mod auth;
mod catalog;

use laravel::prelude::*;

pub fn routes(route: &mut Router) {
    catalog::routes(route);
    auth::routes(route);

    // Fallback harus tetap menjadi pendaftaran terakhir.
    route.fallback(async || laravel::abort(404));
}
~~~

Jika modul katalog atau fallback sudah ada, jangan menyalin ulang deklarasinya. Cukup tambahkan modul autentikasi satu kali dan panggil fungsinya satu kali. Bab berikutnya akan menambahkan modul route Dashboard dan Admin dengan pola yang sama.

Logout menggunakan POST, bukan GET, karena mengubah state session. Form logout harus menyertakan CSRF token.

## 🚀 Verifikasi

~~~bash
cargo check
laravel route:list
npm run dev
~~~

Coba alur berikut:

1. Buka `/register` lalu buat akun.
2. Setelah berhasil, aplikasi mengarahkan pengguna ke `/dashboard`. Halaman dashboard akan dibuat di Bab 6.
3. Logout melalui form POST.
4. Login kembali melalui `/login`.
5. Saat sudah login, `/login` dan `/register` diarahkan oleh `RedirectIfAuthenticated`.

## 🧯 Catatan Jebakan

- **Login terkena throttling** — Laravel Rust v0.7.0 mewarisi default throttling v0.6.0: pemanggilan `auth.attempt(...)` membatasi lima percobaan per menit per identitas login dan jaringan client. Jangan menambahkan penghitung percobaan manual yang menduplikasi mekanisme framework. Jika kebutuhan bisnis mengharuskan batas berbeda, konfigurasi throttle secara eksplisit sesuai dokumentasi autentikasi v0.7.0.
- **Jangan membuat tabel users kedua.** Skeleton v0.7.0 sudah menyediakannya.
- **Jangan menyimpan password sebagai String biasa.** Gunakan `Password` untuk input dan `PasswordHash` pada model.
- **Jangan memakai `hash::make` dan `hash::check` sebagai alur login utama.** `auth.attempt(...)` adalah method autentikasi bawaan pada extractor `Auth<User>`.
- **Form POST gagal CSRF** — tambahkan `{{ csrf_field() }}`.
- **Input tidak tervalidasi** — setiap struct `Valid<T>` harus memakai `#[laravel::input]` dan menentukan `#[validate(anyone)]`, `authenticated`, atau otorisasi khusus.

## ✅ Ringkasan Bab 5

Aplikasi sekarang menggunakan model dan guard autentikasi bawaan, memiliki register/login/logout, dan melindungi route berdasarkan status login. Bab berikutnya menambahkan role dan middleware otorisasi.
