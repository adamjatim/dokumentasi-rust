# Bab 06 — Role, Middleware, & Dashboard

###### [← Sebelumnya: 05 — Autentikasi](./05-autentikasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 07: Katalog Harga Member →](./07-katalog-harga-member.md)

---

## 🎯 Konteks

Autentikasi menjawab pertanyaan "siapa yang sedang login?". Otorisasi menjawab "apa yang boleh dilakukan pengguna tersebut?". Toko grosir membutuhkan perbedaan akses antara member, editor, kasir, petugas gudang, dan admin.

Bab ini menambahkan kolom role, middleware untuk membatasi route, dan dashboard sederhana. Role di sini adalah mekanisme otorisasi aplikasi; jangan menganggap autentikasi saja sudah cukup untuk melindungi aksi.

## 🗄️ Migration — Tambah Kolom role

Jangan membuat migration alter baru untuk tabel `users`. Buka migration asal dari skeleton yang membuat tabel `users` (file `create_users_table`), lalu tambahkan kolom `role` di dalam closure `create("users", ...)`, sebelum `timestamps()`:

~~~rust
table.string("role").default("member");
~~~

Pastikan field `role` hanya ditambahkan satu kali. Model `User` juga harus menandai field tersebut dengan `#[default]` agar initializer yang menggunakan macro `create!` dapat menghilangkannya.

Jangan jalankan perintah database pada tahap ini sebelum seeder `demo_users()` selesai didaftarkan. Langkah verifikasi di bagian akhir bab akan menjalankan `cargo check` dan `laravel migrate:fresh --seed` setelah seluruh perubahan migration, model, dan seeder siap.

## 🧱 Update Model User

Tambahkan field role pada `src/models/user.rs`. Pertahankan semua field bawaan, terutama `Authenticatable`, `PasswordHash`, dan `RememberToken`:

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
    #[default]
    pub role: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
~~~

Kolom `role` memiliki default database `member`. Atribut `#[default]` pada field model memberi tahu macro model bahwa database menyediakan nilai default, sehingga field dapat diabaikan saat membuat record baru.

## 🧭 Dashboard

Buat `src/http/handlers/dashboard.rs`:

~~~rust
use laravel::prelude::*;
use laravel::view::View;

#[laravel::auth::page(home)]
pub async fn show() -> View {
    view("dashboard.index", data! {
        title => "Dashboard",
    })
}
~~~

Atribut `#[laravel::auth::page(home)]` menandai halaman tujuan pengguna yang sudah login. Buat view `resources/views/dashboard/index.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div mb-8>
    <p text-sm font-semibold uppercase tracking-wider text-zinc-900>Ringkasan akun</p>
    <h1 mt-1 text-3xl font-bold>{{ title }}</h1>
</div>

{% if user %}
    <section panel>
        <div p-5 space-y-4>
            <div flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between>
                <div>
                    <p text-sm text-zinc-500>Selamat datang kembali,</p>
                    <h2 text-2xl font-bold>{{ user.name }}</h2>
                    <div mt-2 badge badge-neutral>{{ user.role }}</div>
                </div>

                <div flex flex-wrap gap-2>
                    {% if user.role == "admin" or user.role == "editor" %}
                        <a btn btn-primary href="/admin">Panel pengelolaan</a>
                    {% else %}
                        <a btn btn-primary href="{{ route("products::index") }}">Lihat katalog</a>
                    {% endif %}

                    <form method="POST" action="{{ route("auth::logout") }}">
                        {{ csrf_field() }}
                        <button type="submit" btn btn-ghost>Keluar</button>
                    </form>
                </div>
            </div>
        </div>
    </section>
{% endif %}
{% endblock %}

~~~
Tambahkan modul dashboard pada `src/http/handlers/mod.rs`. Pertahankan seluruh deklarasi modul yang sudah ada, lalu pastikan modul dashboard ikut didaftarkan. Belum perlu membuat modul admin atau view admin pada tahap ini; route `/admin` sementara menggunakan handler dashboard sebagai placeholder sampai fitur panel admin dibangun pada bab berikutnya.

~~~rust
// src/http/handlers/mod.rs
pub mod dashboard;
~~~

Tambahkan deklarasi tersebut satu kali saja. Pertahankan deklarasi modul lain yang sudah ada dari bab sebelumnya.

## 🛡️ Middleware require_role

Buat atau ubah `src/http/middleware/require_role.rs`:

~~~rust
use laravel::auth::Auth;
use laravel::http::{middleware, Next, Request, Response};
use crate::models::User;

#[middleware]
pub async fn require_role(
    auth: Auth<User>,
    request: Request,
    next: Next,
    roles: &'static [&'static str],
) -> laravel::Result<Response> {
    let user = auth.user().await?;

    laravel::abort_unless(
        user.is_some_and(|user| roles.contains(&user.role.as_str())),
        403,
    )?;

    Ok(next.run(request).await)
}
~~~

Parameter layanan seperti `Auth<User>` diletakkan sebelum `request`, sedangkan parameter konfigurasi middleware diletakkan setelah `next`. Middleware ini akan dipasang pada route di bagian **Route** setelah handler dashboard dibuat dan seluruh modul terkait didaftarkan. Jangan menulis pemanggilan `dashboard::show` sebelum file `dashboard.rs` serta ekspor modulnya tersedia.

## 🌐 Middleware share_context

Buat `src/http/middleware/share_context.rs`:

~~~rust
use laravel::http::{middleware, Next, Request, Response};

use crate::models::User;

#[middleware]
pub async fn share_context(
    request: Request,
    next: Next,
) -> laravel::Result<Response> {
    let user: Option<User> = request.user().await?;
    laravel::view::share("user", user);

    Ok(next.run(request).await)
}
~~~

`view::share` membagikan data hanya untuk view yang dirender pada request tersebut. `app_name` sudah tersedia sebagai global template, jadi tidak perlu mengirim ulang nama aplikasi dari middleware atau setiap handler.

Daftarkan kedua modul di `src/http/middleware/mod.rs`:

~~~rust
pub mod require_role;
pub mod share_context;
~~~

## 🧭 Navbar Berdasarkan Status Login

Layout utama dibuat pada Bab 2. Sekarang perbarui bagian `<div class="flex-none gap-2">` di dalam navbar pada `resources/views/layouts/app.html` agar membaca variabel global `user` yang dibagikan oleh middleware `share_context`.

Ganti isi bagian tersebut dengan:

~~~html
<div class="flex items-center gap-2">
    <a href="/" class="rounded-md px-2.5 py-1.5 text-sm font-medium text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900">Beranda</a>
    <a href="{{ route("products::index") }}" class="rounded-md px-2.5 py-1.5 text-sm font-medium text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900">Katalog</a>
    {% if user %}
        <a href="{{ route("dashboard::show") }}" class="rounded-md px-2.5 py-1.5 text-sm font-medium text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900">Dashboard</a>
        {% if user.role == "admin" or user.role == "editor" %}
            <a href="/admin" class="rounded-md px-2.5 py-1.5 text-sm font-medium text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900">Panel Pengelolaan</a>
        {% endif %}
        <details class="relative">
            <summary class="btn btn-secondary btn-sm list-none cursor-pointer">{{ user.name }} <span aria-hidden="true">▾</span></summary>
            <div class="absolute right-0 z-40 mt-2 w-52 rounded-lg border border-zinc-200 bg-white p-1.5 shadow-sm">
                <p class="px-3 py-2 text-xs font-medium text-zinc-500">{{ user.role }}</p>
                <a class="block rounded px-3 py-2 text-sm text-zinc-700 hover:bg-zinc-50" href="{{ route("dashboard::show") }}">Dashboard</a>
                <a class="block rounded px-3 py-2 text-sm text-zinc-700 hover:bg-zinc-50" href="{{ route("products::index") }}">Katalog Produk</a>
                <form method="POST" action="{{ route("auth::logout") }}">
                    {{ csrf_field() }}
                    <button type="submit" class="btn btn-ghost btn-sm w-full justify-start">Keluar</button>
                </form>
            </div>
        </details>
    {% else %}
        <a href="{{ route("auth::show_login") }}" class="btn btn-ghost btn-sm">Masuk</a>
        <a href="{{ route("register::create") }}" class="btn btn-primary btn-sm">Daftar</a>
    {% endif %}
</div>
~~~
Kondisi `{% if user %}` membedakan pengguna yang sudah login dari guest. Pengguna login mendapatkan tautan Dashboard dan menu akun, sedangkan guest mendapatkan tombol Masuk dan Daftar. Tautan Panel Pengelolaan hanya muncul untuk role admin/editor. Ini hanya mengatur tampilan; keamanan route tetap wajib dijaga oleh middleware `Authenticate` dan `require_role`.

Logout tetap menggunakan form POST dengan `csrf_field()`, bukan tautan GET, karena logout mengubah session. Jangan menampilkan tombol Keluar sebagai link biasa.

**Catatan nama route:** helper `route(...)` harus memakai path handler yang terdaftar pada aplikasi. Pastikan nama `dashboard::show`, `auth::show_login`, dan `register::create` sesuai output `laravel route:list`. Jika suffix handler berbeda, sesuaikan dengan nama aktualnya.

## 🧩 Route per Modul

Pada Bab 2 kita membuat **src/routes/web.rs** sebagai aggregator, dan Bab 5 menambahkan **src/routes/web/auth.rs**. Sekarang kita pisahkan Dashboard dan grup Admin ke modul masing-masing.

### 1. Buat route Dashboard

Buat **src/routes/web/dashboard.rs**:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::dashboard;

pub fn routes(route: &mut Router) {
    route.middleware(Authenticate).group(|route| {
        route.get("/dashboard", dashboard::show);
    });
}
~~~

### 2. Buat route Admin sementara

Buat **src/routes/web/admin.rs**:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
    route
        .prefix("/admin")
        .middleware(Authenticate)
        .middleware(require_role::require_role(&["admin", "editor"]))
        .group(|route| {
            route.redirect("/", "/dashboard");
        });
}
~~~

Route **/admin** sementara menjadi redirect HTTP 302 ke **/dashboard**. Jangan arahkan kedua URI **/admin** dan **/dashboard** ke handler **dashboard::show**: Laravel Rust v0.7.0 mensyaratkan satu handler hanya terdaftar pada satu route.

### 3. Perbarui aggregator web.rs

Buka **src/routes/web.rs**. Tambahkan deklarasi **mod admin;** dan **mod dashboard;**. Karena middleware **share_context** sekarang berlaku untuk seluruh halaman MiniJinja, panggil modul route di dalam satu group middleware:

~~~rust
mod admin;
mod auth;
mod catalog;
mod dashboard;

use laravel::prelude::*;

use crate::http::middleware::share_context;

pub fn routes(route: &mut Router) {
    route.middleware(share_context::share_context).group(|route| {
        catalog::routes(route);
        auth::routes(route);
        dashboard::routes(route);
        admin::routes(route);
    });

    // Fallback dipasang setelah semua route web.
    route.fallback(async || laravel::abort(404));
}
~~~

Pertahankan setiap deklarasi modul hanya satu kali. Jangan menyalin kembali implementasi route katalog atau autentikasi ke **web.rs**; aggregator hanya memanggil fungsi dari file domain.

### 4. Hubungan dengan src/app.rs

Tidak perlu mengubah registrasi routing di **src/app.rs**. Skeleton tetap mendaftarkan satu fungsi aggregator:

~~~rust
.with_routing(|routing, _| {
    routing
        .web(routes::web::routes)
        .api(routes::api::routes)
        .channels(routes::channels::routes)
        .health("/up");
})
~~~

Dengan demikian, aplikasi tetap mempunyai satu entry point route web, tetapi detail endpoint terbagi dalam **web/catalog.rs**, **web/auth.rs**, **web/dashboard.rs**, dan **web/admin.rs**.

Pemanggilan **require_role::require_role(...)** penting: **require_role** pertama adalah modul, sedangkan **require_role** setelah operator **::** adalah konstruktor middleware yang dihasilkan oleh atribut **#[middleware]**. Jangan memanggil **require_role(...)** tanpa namespace modul dari file route ini.

## 🌱 Akun Uji

Buat file `database/seeders/demo_users.rs`. Untuk akun demo, gunakan fungsi seeder terpisah dengan `#[seeder]` dan `create!`; jangan membuat struct yang mengimplementasikan trait Seeder:

~~~rust
// database/seeders/demo_users.rs
use laravel::db::seeder;
use laravel::model::create;

use crate::models::User;

#[seeder]
pub async fn demo_users() -> laravel::Result<()> {
    create!([
        User { name: "Admin Toko", email: "admin@gmail.com", password: "password", role: "admin" },
        User { name: "Editor Produk", email: "editor@gmail.com", password: "password", role: "editor" },
        User { name: "Member Contoh", email: "member@gmail.com", password: "password", role: "member" },
        User { name: "Kasir Contoh", email: "kasir@gmail.com", password: "password", role: "kasir" },
        User { name: "Petugas Gudang", email: "gudang@gmail.com", password: "password", role: "gudang" },
        User { name: "Penata Barang", email: "etalase@gmail.com", password: "password", role: "penata_barang" },
        User { name: "Kurir Contoh", email: "kurir@gmail.com", password: "password", role: "kurir" },
        User { name: "Manajer Contoh", email: "manajer@gmail.com", password: "password", role: "manajer" },
    ])
    .await?;

    Ok(())
}
~~~

Daftarkan modul dan re-export fungsi seeder di `database/seeders/mod.rs`. **Pertahankan fungsi `database()` bawaan skeleton di file yang sama; jangan membuat `database.rs`, modul `database`, atau fungsi default kedua:**

~~~rust
// database/seeders/mod.rs
pub mod demo_users;
pub mod product_seeder;

pub use demo_users::demo_users;
pub use product_seeder::products;
~~~

Di dalam fungsi `database()` bawaan yang sudah ada pada file `mod.rs`, panggil kedua seeder:

~~~rust
// database/seeders/mod.rs
#[seeder(default, without_events)]
pub async fn database() -> laravel::Result<()> {
    products().await?;
    demo_users().await?;

    Ok(())
}
~~~

Pertahankan import dan kode skeleton lain yang sudah ada. Deklarasi modul dan re-export di atas berada dalam modul yang sama dengan fungsi default, sehingga fungsi tersebut dapat memanggil `products()` dan `demo_users()` secara langsung.

Pastikan import/re-export `products` dan `demo_users` tersedia sesuai struktur modul skeleton. Setelah seluruh perubahan bab ini selesai, jalankan `cargo check`, lalu gunakan `laravel migrate:fresh --seed` untuk membuat ulang database development dan menjalankan seeder default satu kali. Seeder demo memakai email unik dan bukan idempoten; fresh seed memastikan akun contoh dibuat pada database kosong. Gunakan kredensial demo ini hanya untuk lingkungan lokal, dan ganti/hapus sebelum deployment.

## 🧯 Catatan Jebakan

- **Migration gagal karena method `table` tidak ada** — gunakan `tx.schema().alter(...)`.
- **User tidak dapat di-serialize** — pertahankan `#[serde(skip)]` pada password dan remember token.
- **Guest diarahkan ke 403 pada halaman admin** — pasang `Authenticate` sebelum middleware role.
- **Global `user` tidak tersedia di view** — pastikan `share_context` terpasang pada grup route yang mencakup halaman tersebut.
- **`#[default]` hilang pada field role** — model harus mengetahui bahwa kolom tersebut memiliki default database.

## ✅ Ringkasan Bab 6

Aplikasi kini memiliki role dasar, middleware untuk pembatasan akses, data user bersama untuk template, dan dashboard. Fitur bisnis per role akan dibangun pada bab-bab selanjutnya.
