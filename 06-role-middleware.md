# Bab 06 — Role, Middleware, & Dashboard
###### [← Sebelumnya: 05 — Autentikasi](./05-autentikasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 07: Katalog Harga Member →](./07-katalog-harga-member.md)

---

## 🎯 Konteks

Di Bab 5, pengguna sudah bisa register dan login. Tapi setiap pengguna **sama** — belum ada pembedaan antara pelanggan biasa, kasir, gudang, atau manajer. Semua yang login punya akses yang sama ke semua halaman.

Di toko grosir, pembedaan ini penting. Manajer bisa mengelola produk, pelanggan tidak. Kasir bisa membuat transaksi, pelanggan tidak. Kurir bisa melihat daftar antar, pelanggan tidak. Semua ini dimulai dari satu konsep: **role**.

Bab ini menambahkan fondasi **wewenang** di atas fondasi **identitas** yang sudah ada di Bab 5. Setelah bab ini selesai:

- Kolom `role` ada di `users` dan `User`.
- Middleware `require_role` didefinisikan — lengkap dengan `Auth<User>` dan `laravel::Result<Response>`.
- Middleware `share_context` mendistribusikan `user` dan `app_name` ke semua template — sehingga tidak lagi dikirim manual di setiap handler.
- Halaman `/dashboard` ada dan menampilkan konten berdasarkan role.
- Halaman `/admin` dilindungi `require_role(&["admin", "editor"])` — hanya bisa diakses role tersebut.

Yang **belum** dilakukan di bab ini: fitur per role. `/admin` masih placeholder yang menampilkan teks sederhana. CRUD produk oleh admin/editor masuk Bab 8, kasir POS masuk Bab 9, dan seterusnya. Bab ini hanya membangun **infrastruktur role** — fiturnya menempel di atasnya.

---

## 🧱 Migration — Tambah Kolom `role` ke `users`

Buat file `database/migrations/2024_01_01_000002_add_role_to_users_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct AddRoleToUsersTable;

impl Migration for AddRoleToUsersTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("users", |table| {
                table.string("role").default("basic");
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("users", |table| {
                table.drop_column("role");
            })
            .await
    }
}
```

Beberapa hal yang perlu dijelaskan:

### 1. Migration `add_*_to_*` vs `create_*`

Konvensi penamaan: migration untuk **menambah kolom** ke tabel yang sudah ada dimulai dengan `add_..._to_...`. Nama file `add_role_to_users_table` jelas menunjukkan tujuan — menambahkan kolom `role` ke tabel `users`.

### 2. `schema.table(...)` bukan `schema.create(...)`

Untuk migration yang **mengubah** tabel, gunakan `.table(...)` — bukan `.create(...)`. Yang pertama mengubah tabel yang sudah ada, yang kedua membuat tabel baru. Salah pilih akan menggagalkan migration.

### 3. `default("basic")` — default role

Setiap user baru otomatis mendapat role `basic` kalau tidak disebutkan. Ini penting karena handler register di Bab 5 **tidak** menyebut `role` — ia hanya mengisi `name`, `email`, `password`. Kolom `role` akan diisi otomatis oleh database dengan `basic`.

Tanpa `.default("basic")`, migration akan menghasilkan kolom NOT NULL tanpa default — insert dari register akan gagal.

### 4. `drop_column` di `down()`

Rollback akan menghapus kolom `role`. Sama seperti `down()` di migration lain — ini untuk membatalkan perubahan skema saat `laravel migrate:rollback`.

Jalankan:

```bash
laravel migrate
```

Setelah ini, tabel `users` punya kolom baru `role` dengan default `basic`.

---

## 🧱 Update Model `User`

Ubah `src/models/user.rs` untuk menambah field `role`:

```rust
use laravel::model::Model;
use laravel::time::Timestamp;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[model(table = "users")]
pub struct User {
    pub id: i64,
    pub name: String,
    pub email: String,
    #[serde(skip_serializing)]
    pub password: String,
    pub role: String,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

Perubahan kecil: field `role` ditambahkan. Perhatikan:

### 1. `role: String`, bukan enum

Sementara, role adalah `String` yang bisa berisi `"basic"`, `"admin"`, `"editor"`, `"kasir"`, `"gudang"`, `"kurir"`. Ini membuat role fleksibel — bisa ditambah tanpa mengubah tipe struct.

Alternatifnya adalah enum Rust:

```rust
#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum Role {
    Basic,
    Admin,
    Editor,
    // ...
}
```

Tapi enum membutuhkan konversi saat baca/tulis database. Untuk base, `String` lebih sederhana — validasi nilai ada di `require_role`, bukan di tipe.

### 2. `role` tidak `#[serde(skip_serializing)]`

Berbeda dari `password`, `role` **boleh** dikirim ke view — malah harus. Template akan memakainya untuk menampilkan konten sesuai role:

```html
{% if user.role == "admin" %}...{% endif %}
```

### 3. Semua handler register **tidak perlu diubah**

Handler register di Bab 5 tidak menyebut `role`. Database akan mengisi default `"basic"`. Setelah user baru di-insert dan dibaca kembali, field `role` akan berisi `"basic"` — otomatis.

Ini keuntungan default di level database: **kode yang sudah berjalan tidak perlu diubah** saat kolom baru ditambahkan dengan default.

---

## 🧩 Middleware `require_role`

Ini adalah bagian inti bab ini. Buat file `src/http/middleware/mod.rs` (sebelumnya kosong) menjadi:

```rust
use laravel::auth::Auth;
use laravel::http::{Next, Request, Response, middleware, Redirect};
use laravel::prelude::*;

use crate::models::User;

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

Banyak hal penting di sini. Mari kita bahas satu per satu:

### 1. `#[middleware]` — atribut wajib

Atribut ini memberi tahu framework bahwa fungsi ini adalah middleware. Tanpa itu, fungsi ini hanyalah fungsi async biasa yang tidak bisa dipakai di `route.middleware(...)`.

Atribut juga melakukan **injection otomatis** untuk parameter `auth`, `request`, dan `next` — kamu tidak perlu mengambilnya sendiri dari request. Parameter setelah `next` (`roles`) adalah parameter **bebas** yang kamu tentukan saat mendaftarkan middleware di route.

### 2. `auth: Auth<User>` — parameter generik WAJIB

Sama seperti di handler login di Bab 5: `Auth` butuh parameter generik berisi model user. Menulis `auth: Auth` tanpa `<User>` akan gagal kompilasi dengan error:

> `missing generics for struct Auth`
> `expected 1 generic argument`

**Selalu tulis `Auth<User>`**, di handler maupun middleware.

### 3. `-> laravel::Result<Response>` — parameter generik WAJIB

`laravel::Result` adalah alias generik. Menulisnya tanpa parameter akan gagal dengan:

> `missing generics for type alias laravel::Result`
> `expected at least 1 generic argument`

Middleware selalu mengembalikan **`Response`** — bukan `View`. Karena itu tipenya `laravel::Result<Response>`, bukan `laravel::Result<View>`.

### 4. `let Some(user) = auth.user().await? else { ... }`

Ini adalah **let-else statement** (Rust 1.65+): cara ringkas untuk mengecek `Option` dan keluar lebih awal jika `None`.

Kalau `auth.user().await?` mengembalikan `None` (pengguna tidak login), kita:

- Redirect ke `/login`
- `.into_response()` mengubah `Redirect` menjadi `Response`
- Kembalikan `Ok(...)` sebagai respons

Kenapa perlu ini? Karena `require_role` seharusnya dipasang **di dalam grup `Authenticate`**, sehingga pengguna sudah pasti login saat mencapai middleware ini. Tapi pemeriksaan `Some` tetap penting sebagai **safety net**: kalau suatu saat urutan middleware salah, atau middleware dipasang di luar grup `Authenticate`, kita tetap tidak panic — hanya redirect.

### 5. `roles.contains(&user.role.as_str())`

`roles` adalah slice `&[&str]` — misalnya `&["admin", "editor"]`. `user.role` adalah `String`. `.as_str()` mengubah `String` menjadi `&str` untuk perbandingan.

`roles.contains(&"admin")` → true kalau `roles` berisi `"admin"`. Ini adalah pengecekan keanggotaan dalam slice.

### 6. `laravel::abort_unless(condition, status)?`

Ini shorthand untuk:

```rust
if !condition {
    laravel::abort!(status);
}
```

Kalau `condition` bernilai false (role tidak cocok), fungsi langsung mengembalikan error dengan status HTTP 403 Forbidden. `?` meneruskan error itu.

Kalau role cocok, `abort_unless` mengembalikan `Ok(())`, lalu eksekusi berlanjut ke baris berikutnya.

### 7. `Ok(next.run(request).await)`

Jika semua pengecekan lolos, lanjutkan ke handler. `next.run(request).await` menjalankan middleware berikutnya di rantai (atau handler, jika ini middleware terakhir) dan mengembalikan `Response`. Bungkus dengan `Ok(...)` karena fungsi ini mengembalikan `laravel::Result<Response>`.

### 8. Parameter `roles: &'static [&'static str]`

`'static` di sini penting. Karena middleware dipanggil dengan argumen yang **hidup selama program berjalan** — misalnya `&["admin", "editor"]` yang ditulis literal di `routes/web.rs` — tipe `'static` memastikan nilainya bisa disimpan di struktur middleware tanpa terkait umur variabel lokal.

Kalau kamu menulis `roles: &[&str]` tanpa `'static`, compiler akan komplain karena framework perlu menyimpan nilai ini lebih lama dari sekadar durasi pemanggilan fungsi.

---

## 🧩 Middleware `share_context` — Distribusi Data ke Semua View

Di Bab 5, setiap handler mengirim `app_name => "Toko Grosir"` di `data!` — repetitif. Di Bab 5 juga belum ada cara membaca `user` dari template.

Middleware ini menyelesaikan keduanya: **satu kali deklarasi**, `user` dan `app_name` tersedia di **semua** template.

Tambahkan ke `src/http/middleware/mod.rs`:

```rust
use laravel::view;

#[middleware]
pub async fn share_context(
    auth: Auth<User>,
    request: Request,
    next: Next,
) -> laravel::Result<Response> {
    let user = auth.user().await?;

    view::share("user", user);
    view::share("app_name", "Toko Grosir");

    Ok(next.run(request).await)
}
```

Beberapa hal yang perlu dijelaskan:

### 1. Tiga parameter saja, tanpa parameter bebas

Berbeda dari `require_role`, middleware ini tidak punya parameter tambahan — cukup `auth`, `request`, dan `next`. Ia hanya membaca data pengguna, membagikannya ke view, lalu melanjutkan.

### 2. `view::share(key, value)`

Ini adalah mekanisme **share global**: semua template yang dirender setelah middleware ini berjalan akan punya akses ke variabel `key` dengan nilai `value`. Tidak perlu dikirim lewat `data!` di setiap handler.

> **Catatan API:** nama modul dan fungsinya bisa berbeda antar versi `laravel-rust`. Cek dokumentasi untuk nama yang benar — mungkin `laravel::view::share`, mungkin `laravel::View::share`, atau mekanisme lain. Konsepnya sama: **satu nilai yang tersedia di semua template tanpa perlu dikirim per handler**.

### 3. `user` bertipe `Option<User>`

`auth.user().await?` mengembalikan `Option<User>` — `Some(user)` kalau login, `None` kalau guest. Middleware membagikan nilai ini apa adanya.

Di template, `{% if user is defined and user is not none %}` akan:

- `false` untuk guest (karena `user` adalah `None`)
- `true` untuk pengguna yang login (karena `user` adalah `Some(user)` yang di-serialize jadi object)

### 4. `app_name` sebagai konstanta

Berbeda dari `user` yang dinamis, `app_name` adalah nilai tetap. Bisa juga dibaca dari `env("APP_NAME")`, tapi untuk base, konstanta di kode cukup — kalau nanti perlu dinamis, tinggal ganti ke pembacaan env.

### 5. Middleware ini harus dijalankan **sebelum** view dirender

Karena ia mengisi konteks view, ia harus dipasang di **semua route** — baik yang publik maupun yang butuh login. Paling mudah: pasang di grup route tingkat atas di `routes/web.rs` (lihat bagian Update Route di bawah).

### 6. Urutan dengan `require_role`

`share_context` **harus dijalankan sebelum** `require_role` (atau sebaliknya, tidak terlalu penting). Keduanya tidak bergantung satu sama lain. Yang penting: `share_context` harus mencapai view sebelum handler mengembalikan `View`.

---

## 🧩 Handler `dashboard::show`

Buat file `src/http/handlers/dashboard.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;

pub async fn show() -> laravel::Result<View> {
    Ok(view("dashboard.index", data! {
        title => "Dashboard",
    }))
}
```

Perhatikan betapa **ringkasnya** handler ini sekarang:

- Tidak ada `Auth<User>` di sini — kita tidak perlu membaca pengguna. `user` sudah dibagikan oleh `share_context`.
- Tidak ada `app_name` di `data!` — sudah dibagikan.
- Handler hanya mengembalikan view dengan `title`.

Inilah tujuan dari `share_context`: **handler menjadi tipis**, hanya berisi logika yang benar-benar spesifik untuk halaman itu. Data yang bersifat global sudah tersedia dari middleware.

---

## 🧩 Handler `admin::index` — Placeholder untuk Demo `require_role`

Untuk mendemonstrasikan `require_role` di bab ini, kita buat handler placeholder yang nanti di Bab 8 akan digantikan dengan fungsionalitas penuh.

Buat file `src/http/handlers/admin.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;

pub async fn index() -> laravel::Result<View> {
    Ok(view("admin.index", data! {
        title => "Panel Admin",
    }))
}
```

Seperti `dashboard::show`, handler ini juga tipis — semua data pengguna sudah dibagikan lewat `share_context`.

---

## 🧩 Daftarkan Handler & Middleware di `mod.rs`

### `src/http/handlers/mod.rs`

```rust
pub mod admin;
pub mod auth;
pub mod dashboard;
pub mod products;
pub mod register;
```

### `src/http/middleware/mod.rs`

File ini sekarang berisi **dua** middleware:

```rust
use laravel::auth::Auth;
use laravel::http::{Next, Request, Response, middleware, Redirect};
use laravel::prelude::*;
use laravel::view;

use crate::models::User;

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

#[middleware]
pub async fn share_context(
    auth: Auth<User>,
    request: Request,
    next: Next,
) -> laravel::Result<Response> {
    let user = auth.user().await?;

    view::share("user", user);
    view::share("app_name", "Toko Grosir");

    Ok(next.run(request).await)
}
```

### `src/main.rs` — tetap sama

Tidak ada perubahan di `main.rs`. Middleware kustom didaftarkan lewat route groups di `routes/web.rs`, bukan di `main.rs`. `main.rs` hanya memanggil `routes`:

```rust
use laravel::prelude::*;

#[tokio::main]
async fn main() {
    laravel::app()
        .routes(crate::routes::web::routes)
        .run()
        .await;
}
```

---

## 🎨 View — `resources/views/dashboard/index.html`

Buat file `resources/views/dashboard/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if user is defined and user is not none %}
    <p class="mb-4 text-slate-700">
        Selamat datang, <strong>{{ user.name }}</strong>
        <span class="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{{ user.role }}</span>
    </p>

    {% if user.role == "admin" %}
        <div class="rounded-lg border bg-white p-6">
            <h2 class="mb-2 font-semibold">Panel Admin</h2>
            <p class="text-sm text-slate-600">Anda dapat mengelola seluruh produk dan pengguna.</p>
            <a href="{{ route('admin::index') }}" class="mt-4 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
                Buka Panel Admin
            </a>
        </div>
    {% elif user.role == "editor" %}
        <div class="rounded-lg border bg-white p-6">
            <h2 class="mb-2 font-semibold">Panel Editor</h2>
            <p class="text-sm text-slate-600">Anda dapat mengelola produk dan mempublikasikannya.</p>
            <a href="{{ route('admin::index') }}" class="mt-4 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
                Buka Panel Editor
            </a>
        </div>
    {% else %}
        <div class="rounded-lg border bg-white p-6">
            <h2 class="mb-2 font-semibold">Selamat Berbelanja</h2>
            <p class="text-sm text-slate-600">Lihat katalog produk terbaru kami.</p>
            <a href="{{ route('products::index') }}" class="mt-4 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
                Lihat Katalog
            </a>
        </div>
    {% endif %}
{% endif %}
{% endblock %}
```

Beberapa hal yang perlu dijelaskan:

### 1. `user` berasal dari `share_context`

Template ini **tidak** menerima `user` dari handler. Nilai `user` datang dari middleware `share_context` yang membagikannya secara global.

### 2. `{% if user.role == "admin" %}` — dispatch di template

Satu template, tiga cabang berdasarkan role. Ini lebih sederhana daripada membuat tiga file `dashboard/admin.html`, `dashboard/editor.html`, `dashboard/basic.html`.

Kalau nanti konten dashboard per role menjadi sangat berbeda (bukan sekadar teks dan tautan), barulah masuk akal memisahkan file. Di base, satu file dengan percabangan sudah cukup.

### 3. `{{ route('admin::index') }}`

Tautan ke `/admin`. Route `/admin` dilindungi `require_role(&["admin", "editor"])` — jadi hanya admin dan editor yang bisa mengakses. Untuk `basic`, tautan ini tidak muncul (karena di cabang `else`).

### 4. `{{ user.role }}` — badge role

Badge kecil menampilkan role saat ini. Berguna untuk debug dan orientasi pengguna.

---

## 🎨 View — `resources/views/admin/index.html`

Buat file `resources/views/admin/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="rounded-lg border bg-white p-6">
    <p class="text-slate-700">Selamat datang di panel admin, <strong>{{ user.name }}</strong>.</p>
    <p class="mt-2 text-sm text-slate-500">
        Halaman ini dilindungi middleware <code>require_role</code> — hanya dapat diakses oleh role
        <code>admin</code> atau <code>editor</code>.
    </p>
    <p class="mt-4 text-sm text-slate-500">
        Fitur CRUD produk akan ditambahkan di Bab 8.
    </p>
</div>
{% endblock %}
```

View sederhana untuk membuktikan `require_role` bekerja. Kalau `basic` mencoba mengakses `/admin`, dia tidak akan sampai ke sini — `require_role` akan mengembalikan 403.

---

## 🧩 Update Route — `src/routes/web.rs`

Ini adalah perubahan paling penting di bab ini. Ubah `src/routes/web.rs` menjadi:

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{admin, auth, dashboard, products, register};
use crate::http::middleware::{require_role, share_context};

pub fn routes(route: &mut Router) {
    // Grup global: share_context berlaku untuk semua route
    route.middleware(share_context).group(|route| {
        // Halaman publik
        route.redirect("/", "/katalog");
        route.get("/katalog", products::index);

        // Halaman khusus guest
        route.middleware(RedirectIfAuthenticated).group(|route| {
            route.get("/login", auth::show_login);
            route.post("/login", auth::login);
            route.get("/register", register::create);
            route.post("/register", register::store);
        });

        // Halaman wajib login
        route.middleware(Authenticate).group(|route| {
            route.post("/logout", auth::logout);
            route.get("/dashboard", dashboard::show);
        });

        // Halaman khusus admin/editor
        route
            .prefix("/admin")
            .middleware(require_role(&["admin", "editor"]))
            .group(|route| {
                route.get("/", admin::index);
            });
    });
}
```

Beberapa hal yang perlu dijelaskan:

### 1. Grup global `share_context` membungkus semuanya

Semua route ada di dalam `route.middleware(share_context).group(|route| { ... })`. Ini memastikan `user` dan `app_name` tersedia di **semua** template — baik yang publik maupun yang butuh login.

### 2. Grup bertingkat

Struktur grup sekarang bertingkat:

```
share_context (global)
├── /katalog (publik)
├── RedirectIfAuthenticated
│   ├── /login (GET, POST)
│   └── /register (GET, POST)
├── Authenticate
│   ├── /logout (POST)
│   └── /dashboard (GET)
└── require_role (admin, editor)
    └── /admin (GET)
```

Framework menjalankan middleware **dari luar ke dalam**. Untuk `/admin` yang diakses admin:

1. `share_context` → bagikan `user` dan `app_name`
2. `Authenticate` → cek login
3. `require_role` → cek role `admin` atau `editor`
4. Handler `admin::index` → render view
5. View dirender dengan `user` dan `app_name` sudah tersedia

Urutan ini penting: `share_context` harus jalan sebelum `Authenticate` dan `require_role`, sehingga ketika handler mengembalikan view, `user` sudah tersedia di template.

### 3. `.prefix("/admin").middleware(require_role(...))`

Dua modifier digabung:

- `.prefix("/admin")` → semua route di grup ini mendapat prefix `/admin`. Route `/` di dalam grup berarti `/admin`, route `/products` berarti `/admin/products`.
- `.middleware(require_role(...))` → semua route di grup ini dilindungi middleware ini.

Keduanya bekerja bersama — middleware dicek **setelah** path cocok dengan prefix.

### 4. `require_role(&["admin", "editor"])` — parameter bebas

Parameter slice `&["admin", "editor"]` adalah parameter tambahan yang diterima `require_role` setelah `next`. Ini yang membuat middleware fleksibel: satu definisi middleware, bisa dipakai dengan role berbeda di grup berbeda:

```rust
route.prefix("/gudang").middleware(require_role(&["gudang", "admin"])).group(...);
route.prefix("/kasir").middleware(require_role(&["kasir", "admin"])).group(...);
```

Nanti di Bab 9–10, grup seperti ini akan ditambahkan untuk kasir, gudang, kurir.

### 5. `/admin` dengan route `"/"` di dalam grup

Route `/` di dalam grup `.prefix("/admin")` menjadi `/admin`. Ini **bukan** `/admin/` dengan trailing slash — handler `admin::index` melayani `GET /admin`. Nama route-nya adalah `admin::index` (dari `modul::fungsi`).

---

## 🌱 Seeder Admin untuk Pengujian

Setelah register, semua user baru mendapat role `"basic"`. Untuk menguji `/admin`, kamu butuh setidaknya satu akun dengan role `admin` atau `editor`.

Buat file `database/seeders/user_seeder.rs`:

```rust
use laravel::hash;
use laravel::seeder::Seeder;

use crate::models::User;

pub struct UserSeeder;

impl Seeder for UserSeeder {
    async fn run(&self) -> laravel::Result<()> {
        let now = laravel::now();

        // Admin
        let admin = User {
            id: 0,
            name: "Admin Toko".into(),
            email: "admin@tokogrosir.test".into(),
            password: hash::make("password")?,
            role: "admin".into(),
            created_at: now,
            updated_at: now,
        };
        admin.save().await?;

        // Editor
        let editor = User {
            id: 0,
            name: "Editor Produk".into(),
            email: "editor@tokogrosir.test".into(),
            password: hash::make("password")?,
            role: "editor".into(),
            created_at: now,
            updated_at: now,
        };
        editor.save().await?;

        // Basic (member)
        let basic = User {
            id: 0,
            name: "Member Contoh".into(),
            email: "member@tokogrosir.test".into(),
            password: hash::make("password")?,
            role: "basic".into(),
            created_at: now,
            updated_at: now,
        };
        basic.save().await?;

        Ok(())
    }
}
```

Jalankan:

```bash
laravel db:seed --class=UserSeeder
```

Atau kalau semua seeder dijalankan bersamaan, cukup `laravel db:seed`.

> **Catatan keamanan:** semua akun contoh memakai password `"password"`. Ini **hanya untuk pengembangan**. Jangan pernah ada akun dengan password default di produksi.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

Coba skenario berikut:

| Skenario | Yang seharusnya terjadi |
|---|---|
| Login sebagai `admin@tokogrosir.test` (password: `password`) | Redirect ke `/dashboard`, tampil panel Admin |
| Klik "Buka Panel Admin" | Masuk ke `/admin`, tampil "Selamat datang di panel admin" |
| Logout, login sebagai `editor@tokogrosir.test` | Dashboard tampil panel Editor |
| Buka `/admin` sebagai editor | Bisa masuk, tampil panel admin |
| Logout, login sebagai `member@tokogrosir.test` | Dashboard tampil "Selamat Berbelanja" |
| Buka `/admin` sebagai member | **403 Forbidden** — `require_role` menolak |
| Buka `/admin` tanpa login (guest) | Redirect ke `/login` — `Authenticate` menolak lebih dulu |
| Buka `/dashboard` tanpa login | Redirect ke `/login` |
| Buka `/katalog` tanpa login | Tetap bisa lihat katalog |

### Yang perlu dicek di template

Buka `/katalog` sebagai guest — navigasi di layout `app.html`:

```html
{% if user is defined and user is not none %}
    <a href="{{ route('dashboard::show') }}">Dashboard</a>
{% endif %}
```

`user` sekarang berasal dari `share_context`. Untuk guest, `user` adalah `None`, sehingga tautan "Dashboard" tidak muncul. Untuk pengguna login, tautan muncul.

### Kalau ada error

- **`no require_role in http::middleware`** → `require_role` belum didefinisikan atau belum `pub` di `src/http/middleware/mod.rs`, atau modul `middleware` belum diekspor di `src/http/mod.rs`.
- **`missing generics for struct Auth`** → tulis `Auth<User>`, bukan `Auth`.
- **`missing generics for type alias laravel::Result`** → tulis `laravel::Result<Response>` untuk middleware, bukan `laravel::Result`.
- **`cannot find function share` di modul `view`** → nama API `view::share` mungkin berbeda di versi kamu. Cek dokumentasi. Alternatif sementara: kirim `user` dan `app_name` manual lewat `data!` di setiap handler (kembali ke pola Bab 5) — meskipun repetitif, ini berfungsi.
- **403 saat akses `/admin` meskipun role admin** → cek `roles.contains(&user.role.as_str())`. Pastikan `user.role` benar-benar `"admin"`, bukan `"Admin"` (case-sensitive).
- **`undefined variable: user` di template** → `share_context` belum dijalankan. Cek apakah grup global `route.middleware(share_context).group(...)` sudah membungkus semua route.
- **`type annotations needed` pada `view::share`** → coba tambahkan tipe eksplisit: `let user: Option<User> = auth.user().await?;` sebelum `view::share`.

---

## 🗓️ Perintah Harian (Bab 6)

```bash
cargo check
cargo run
laravel migrate
laravel db:seed --class=UserSeeder
laravel route:list
```

`laravel route:list` sekarang harusnya menunjukkan middleware untuk setiap route. Cek apakah `/admin` punya `require_role` dan `/dashboard` punya `Authenticate`.

Untuk mengubah role pengguna tertentu secara manual (tanpa seeder):

```bash
sqlite3 storage/app/database.sqlite "UPDATE users SET role = 'admin' WHERE email = 'member@tokogrosir.test';"
```

---

## ✅ Ringkasan Bab 6

Di akhir bab ini:

- Kolom `role` ada di `users` dengan default `"basic"`.
- `User` model punya field `role: String`.
- Middleware `require_role` didefinisikan dengan `Auth<User>`, `laravel::Result<Response>`, dan parameter `roles: &'static [&'static str]`.
- Middleware `share_context` membagikan `user` dan `app_name` ke semua template.
- Handler `dashboard::show` dan `admin::index` sudah tipis — tidak perlu mengirim data pengguna atau `app_name`.
- View `dashboard/index.html` menampilkan konten berbeda berdasarkan role.
- Route `/admin` dilindungi `require_role(&["admin", "editor"])`.
- Route `/dashboard` dilindungi `Authenticate`.
- Semua route berada dalam grup `share_context`.
- Seeder `UserSeeder` menyediakan akun admin, editor, dan basic untuk pengujian.

Aturan yang sudah berlaku dan akan terus dipakai:

- **`Auth<User>` wajib parameter generik.** Tidak pernah `Auth` tanpa tipe — baik di handler maupun di middleware.
- **`laravel::Result<Response>` untuk middleware**, `laravel::Result<View>` untuk handler view.
- **`#[middleware]` adalah atribut wajib** untuk fungsi middleware.
- **Parameter setelah `next` adalah parameter bebas** yang ditentukan saat middleware didaftarkan di route.
- **Urutan middleware adalah dari luar ke dalam.** `share_context` harus sebelum `Authenticate`/`require_role`.
- **`user` dan `app_name` berasal dari `share_context`**, bukan dari `data!` di handler.

Yang **belum** ada dan akan muncul di bab berikutnya:

- Harga member (Bab 7) — saat ini semua pengunjung melihat harga yang sama.
- CRUD produk di `/admin/products` (Bab 8) — handler, form, validasi POST.
- Kasir POS (Bab 9), stok gudang-etalase (Bab 10).
- Role `kasir`, `gudang`, `kurir` — saat ini hanya ada `basic`, `admin`, `editor`. Nilai role baru ditambahkan saat fiturnya masuk.

Bab berikutnya, [`07-katalog-harga-member.md`](./07-katalog-harga-member.md), mulai memanfaatkan `user` dari `share_context` untuk **membedakan harga**: guest melihat harga normal, member melihat harga lebih murah. Ini juga menjadi dasar untuk menampilkan "harga grosir" di bab-bab lanjutan.

---
###### [← Sebelumnya: 05 — Autentikasi](./05-autentikasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 07: Katalog Harga Member →](./07-katalog-harga-member.md)