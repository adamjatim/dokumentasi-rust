# Bab 05 — Autentikasi
###### [← Sebelumnya: 04 — Query, Filter, & Validasi](./04-query-filter-validasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 06: Role, Middleware, & Dashboard →](./06-role-middleware.md)

---

## 🎯 Konteks

Di Bab 4, katalog sudah bisa dicari dan difilter — tapi semua pengunjung melihat hal yang sama. Belum ada cara untuk membedakan "pengunjung biasa" dengan "pelanggan terdaftar". Padahal di toko grosir, member mendapat harga lebih murah, bisa memesan online, dan punya riwayat pesanan.

Bab ini membuka pintu itu dengan **autentikasi**: pengguna bisa mendaftar, masuk, dan keluar. Setelah bab ini selesai:

- Model `User` ada di `src/models/user.rs`, dengan tabel `users` di database.
- Pengunjung bisa register lewat `/register` dan login lewat `/login`.
- Setelah login, session tersimpan — halaman berikutnya tahu siapa yang sedang masuk.
- Middleware `RedirectIfAuthenticated` menjaga halaman login/register dari pengguna yang sudah masuk.
- Middleware `Authenticate` melindungi halaman yang hanya boleh diakses setelah login.

Yang **belum** dilakukan di bab ini: role (`admin`, `editor`, `basic`), pembedaan harga, dan dashboard per role. Itu semua masuk Bab 6–7. Di sini fokusnya adalah **identitas** — siapa yang sedang login — belum **wewenang** — apa yang boleh dia lakukan.

---

## 🧱 Model User

Buat file `src/models/user.rs`:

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
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `#[serde(skip_serializing)]` pada `password`

Password **tidak boleh** ikut terkirim ke view lewat `data!`. Dengan `#[serde(skip_serializing)]`, field ini tidak akan muncul di JSON — bahkan kalau `User` dikirim ke template. Ini lapisan pertahanan yang penting: kalau suatu saat kamu lupa dan mengirim `user` ke `data!`, password tetap tidak bocor ke HTML.

### 2. `password` tetap ada di struct, tapi di-skip saat serialize

Field-nya tetap ada di struct (dibutuhkan saat verifikasi login), tetapi tidak muncul di serialized output. Ini pola yang benar untuk field sensitif.

### 3. Kolom `role` **belum** ada

Role ditambahkan di Bab 6. Di Bab 5, semua user setara — belum ada pembedaan hak akses.

### 4. Belum ada relasi

Nanti di bab-bab lanjutan, `User` akan punya relasi ke `Order` (Bab 9) dan sebagainya. Untuk sekarang, cukup field dasar.

---

## 🧩 Daftarkan Model di `src/models/mod.rs`

Ubah `src/models/mod.rs` menjadi:

```rust
pub mod product;
pub mod user;

pub use product::Product;
pub use user::User;
```

Re-export membuat `use crate::models::User;` bisa dipakai tanpa path panjang.

---

## 🗄️ Migration — Tabel `users`

Buat file `database/migrations/2024_01_01_000001_create_users_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct CreateUsersTable;

impl Migration for CreateUsersTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .create("users", |table| {
                table.id();
                table.string("name");
                table.string("email").unique();
                table.string("password");
                table.timestamps();
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema.drop("users").await
    }
}
```

### 1. Timestamp di nama file lebih besar dari tabel `products`

`2024_01_01_000001` vs `2024_01_01_000000` — ini memberi urutan eksekusi yang benar. Kalau di masa depan tabel `users` punya foreign key ke `products` atau sebaliknya, urutan ini penting.

### 2. `email` unik

Sama seperti `sku` di `Product`: dua user tidak boleh punya email yang sama. Database akan menolak duplikat.

### 3. `password` adalah string — hash, bukan plaintext

Kolom ini akan menyimpan **hash** password (bcrypt/argon2), bukan password asli. Framework yang akan melakukan hash saat register dan verifikasi saat login. Ini penting untuk diingat: **jangan pernah memanggil `password` mentah ke log atau response**.

### 4. Tidak ada kolom role di sini

Kolom `role` akan ditambahkan lewat migration terpisah di Bab 6, saat fitur role benar-benar dibutuhkan. Alasannya sama seperti di Bab 3: **kolom yang belum dipakai tidak ditambahkan di awal**.

---

## 🔐 Helper Password — Hash & Verifikasi

Framework `laravel-rust` menyediakan helper untuk hashing password — biasanya lewat modul `laravel::hash` atau `laravel::auth::hash`. API-nya kira-kira:

```rust
use laravel::hash;

let hashed = hash::make(&plaintext)?;         // hash password baru
let valid = hash::check(&plaintext, &hashed)?; // verifikasi
```

> **Catatan API:** nama method persisnya bisa berbeda antar versi. Cek dokumentasi `laravel-rust` v0.4 untuk memastikan. Yang penting: **jangan pernah menulis password sebagai plaintext ke database**, dan **jangan pernah membandingkan plaintext dengan plaintext**.

---

## 🧩 Handler Register — `src/http/handlers/register.rs`

Buat file `src/http/handlers/register.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;
use laravel::hash;
use serde::{Deserialize, Serialize};

use crate::models::User;

#[derive(Deserialize)]
pub struct RegisterRequest {
    pub name: String,
    pub email: String,
    pub password: String,
    pub password_confirmation: String,
}

pub async fn create() -> laravel::Result<View> {
    Ok(view("auth.register", data! {
        title => "Daftar",
        app_name => "Toko Grosir",
    }))
}

pub async fn store(Valid(input): Valid<RegisterRequest>) -> laravel::Result<Redirect> {
    // Cek konfirmasi password
    if input.password != input.password_confirmation {
        return Ok(Redirect::back().with_error("password", "Password tidak cocok"));
    }

    // Cek email belum terdaftar
    let existing = User::query()
        .filter(User::email.eq(&input.email))
        .first()
        .await?;

    if existing.is_some() {
        return Ok(Redirect::back().with_error("email", "Email sudah terdaftar"));
    }

    let hashed = hash::make(&input.password)?;

    let now = laravel::now();
    let user = User {
        id: 0,
        name: input.name,
        email: input.email,
        password: hashed,
        created_at: now,
        updated_at: now,
    };

    user.save().await?;

    Ok(Redirect::to("/login").with_message("Registrasi berhasil, silakan masuk."))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. Dua handler: `create` (GET form) dan `store` (POST data)

Ini pola standar Laravel. `create` menampilkan form, `store` memproses data dari form. Nanti di Bab 8 (CRUD produk), pola yang sama akan dipakai untuk `admin_products::create` dan `admin_products::store`.

### 2. `Valid<T>` sebagai parameter handler

Untuk POST, kita pakai `Valid<RegisterRequest>` — bukan `Json<...>` atau `Form<...>` langsung. Framework akan:

- Membaca body request.
- Melakukan deserialisasi ke struct.
- Menjalankan validasi (jika ada `#[validate(...)]`).
- Kalau gagal, mengembalikan error validasi otomatis — kamu tidak perlu mengecek satu per satu.

### 3. `Redirect::back().with_error(...)`

Ini mengembalikan redirect ke halaman sebelumnya (`/register`) sambil membawa pesan error. Pesan ini akan tersedia di template lewat helper sesi (dibahas di bawah). `with_message` untuk pesan sukses.

### 4. Cek konfirmasi password secara manual

`password != password_confirmation` — ini tidak bisa dilakukan oleh framework karena bergantung pada field lain. Cek manual, dan kalau gagal, `Redirect::back().with_error(...)`.

### 5. Cek duplikat email — meskipun database juga punya `unique`

Database sudah punya constraint `unique` pada kolom `email`. Tapi constraint database akan menghasilkan **error 500** kalau duplikat — bukan pesan ramah untuk pengguna. Pengecekan manual di sini memberi pesan yang bisa ditampilkan.

Ini pola yang perlu diingat: **database constraint adalah jaring pengaman; pengecekan di kode adalah pesan untuk pengguna**. Keduanya bukan alternatif satu sama lain.

### 6. Hash password sebelum disimpan

`hash::make(&input.password)` menghasilkan hash yang aman (bcrypt/argon2). Ini yang disimpan ke kolom `password`. Password plaintext tidak pernah keluar dari memori proses.

### 7. Setelah register, redirect ke `/login`

Bukan langsung login otomatis. Ini keputusan UX: pengguna melihat halaman login dengan pesan sukses, lalu memasukkan kredensialnya sendiri. Alternatifnya (auto-login setelah register) tidak dipakai di sini untuk menjaga alur sederhana.

### 8. `RegisterRequest` tidak `Serialize`

Struct ini hanya untuk **input** (dari form POST), tidak dikirim balik ke view. Jadi `Deserialize` cukup. Kalau ingin form diisi ulang setelah error, kamu perlu mengirim data terpisah — tapi di base, tidak perlu.

---

## 🧩 Handler Auth — `src/http/handlers/auth.rs`

Buat file `src/http/handlers/auth.rs`:

```rust
use laravel::auth::Auth;
use laravel::prelude::*;
use laravel::view::View;
use laravel::hash;
use serde::Deserialize;

use crate::models::User;

#[derive(Deserialize)]
pub struct LoginRequest {
    pub email: String,
    pub password: String,
}

pub async fn show_login() -> laravel::Result<View> {
    Ok(view("auth.login", data! {
        title => "Masuk",
        app_name => "Toko Grosir",
    }))
}

pub async fn login(
    auth: Auth<User>,
    Valid(input): Valid<LoginRequest>,
) -> laravel::Result<Redirect> {
    let user = User::query()
        .filter(User::email.eq(&input.email))
        .first()
        .await?;

    let Some(user) = user else {
        return Ok(Redirect::back().with_error("email", "Email atau password salah."));
    };

    if !hash::check(&input.password, &user.password)? {
        return Ok(Redirect::back().with_error("password", "Email atau password salah."));
    }

    auth.login(&user).await?;

    Ok(Redirect::to("/dashboard").with_message("Selamat datang kembali!"))
}

pub async fn logout(auth: Auth<User>) -> laravel::Result<Redirect> {
    auth.logout().await?;
    Ok(Redirect::to("/login").with_message("Anda telah keluar."))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `Auth<User>` — parameter generik WAJIB

Ini salah satu error yang paling sering muncul:

> `missing generics for struct Auth`
> `expected 1 generic argument`

`Auth` bukan tipe tunggal. Ia adalah `Auth<User>` — parameter generiknya adalah **model user** aplikasimu. Framework menggunakan ini untuk tahu tabel mana yang harus dicek saat login.

**Selalu tulis `Auth<User>`**, bukan `Auth` saja. Ini berlaku untuk semua handler yang membutuhkan info pengguna yang sedang login.

### 2. `auth.login(&user).await?`

Method `login` menyimpan ID pengguna ke session. Setelah itu, request berikutnya akan tahu siapa yang sedang login — framework membaca session, memuat `User` dari database, dan menyediakan `Auth<User>` yang sudah terisi.

### 3. `auth.logout().await?`

Menghapus session. Setelah ini, request berikutnya dianggap dari guest.

### 4. Pesan error yang **tidak** membocorkan informasi

Perhatikan kedua cabang error di `login`:

- Email tidak ditemukan → `"Email atau password salah."`
- Password salah → `"Email atau password salah."`

Pesannya **sama persis**. Ini disengaja: kalau kita memberi tahu "Email tidak terdaftar" vs "Password salah", penyerang bisa membedakan mana email yang ada di database. Pesan yang seragam memaksa mereka menebak dua hal sekaligus.

### 5. `Redirect::to("/dashboard")` — halaman dashboard belum ada

Di Bab 5, dashboard belum dibuat. Handler `dashboard::show` baru ditambahkan di Bab 6. Untuk sementara, kalau ingin mencoba login **sebelum** Bab 6 selesai, arahkan redirect ke `/katalog` dulu:

```rust
Ok(Redirect::to("/katalog").with_message("Selamat datang kembali!"))
```

Kembalikan ke `/dashboard` setelah Bab 6 selesai.

### 6. Throttling — belum ada di sini

Framework punya fitur throttling login (membatasi percobaan login per menit), tapi konfigurasinya akan dibahas saat middleware `Authenticate` didefinisikan di bawah. Untuk saat ini, login belum dibatasi — cukup untuk tahap pengembangan.

---

## 🧩 Daftarkan Handler di `src/http/handlers/mod.rs`

Ubah `src/http/handlers/mod.rs` menjadi:

```rust
pub mod auth;
pub mod products;
pub mod register;
```

---

## 🎨 View — `resources/views/auth/register.html`

Buat file `resources/views/auth/register.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mx-auto max-w-md">
    <h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

    {% if error %}
    <div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
    {% endif %}

    <form method="POST" action="{{ route('register::store') }}" class="space-y-4">
        <div>
            <label class="block text-sm font-medium">Nama</label>
            <input type="text" name="name" required
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <div>
            <label class="block text-sm font-medium">Email</label>
            <input type="email" name="email" required
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <div>
            <label class="block text-sm font-medium">Password</label>
            <input type="password" name="password" required
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <div>
            <label class="block text-sm font-medium">Konfirmasi Password</label>
            <input type="password" name="password_confirmation" required
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <button type="submit" class="w-full rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
            Daftar
        </button>
    </form>

    <p class="mt-4 text-center text-sm text-slate-600">
        Sudah punya akun?
        <a href="{{ route('auth::show_login') }}" class="text-slate-900 underline">Masuk</a>
    </p>
</div>
{% endblock %}
```

## 🎨 View — `resources/views/auth/login.html`

Buat file `resources/views/auth/login.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mx-auto max-w-md">
    <h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

    {% if error %}
    <div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
    {% endif %}

    {% if message %}
    <div class="mb-4 rounded bg-green-50 p-3 text-sm text-green-700">{{ message }}</div>
    {% endif %}

    <form method="POST" action="{{ route('auth::login') }}" class="space-y-4">
        <div>
            <label class="block text-sm font-medium">Email</label>
            <input type="email" name="email" required
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <div>
            <label class="block text-sm font-medium">Password</label>
            <input type="password" name="password" required
                   class="mt-1 w-full rounded border px-3 py-2">
        </div>
        <button type="submit" class="w-full rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
            Masuk
        </button>
    </form>

    <p class="mt-4 text-center text-sm text-slate-600">
        Belum punya akun?
        <a href="{{ route('register::create') }}" class="text-slate-900 underline">Daftar</a>
    </p>
</div>
{% endblock %}
```

Beberapa hal tentang kedua view:

### 1. `{% if error %}` dan `{% if message %}`

Pesan dari `Redirect::back().with_error(...)` dan `with_message(...)` perlu dibaca di template. Bagaimana caranya tergantung konfigurasi session/flash — biasanya framework menyediakan helper global yang mengisi variabel `error` dan `message` di template. Kalau template menampilkan error "undefined variable: error", ada dua kemungkinan:

- Framework **tidak** mengisi otomatis — kamu perlu memanggil helper sesi secara eksplisit di handler.
- Nama variabelnya berbeda (misalnya `errors` untuk multiple errors).

> **Catatan:** cek dokumentasi `laravel-rust` v0.4 untuk nama helper flash yang tepat. Kalau ternyata framework memakai nama yang berbeda, sesuaikan `{% if error %}` / `{% if message %}` dengan yang benar.

### 2. CSRF token

Form POST idealnya memuat token CSRF untuk perlindungan dari serangan CSRF. Framework biasanya menyediakan helper `{{ csrf_field() }}` atau middleware CSRF yang aktif otomatis. Untuk base, form tanpa token akan tetap jalan — tapi ini perlu dipastikan sebelum produksi.

> **Catatan:** cek apakah CSRF middleware aktif secara default di `laravel-rust` v0.4. Kalau aktif, tambahkan `{{ csrf_field() }}` di dalam setiap `<form method="POST">`. Kalau tidak aktif, topik CSRF sebaiknya dibahas di bab lanjutan.

### 3. Nama route dari handler

- `register::store` → `POST /register`
- `auth::show_login` → `GET /login`
- `auth::login` → `POST /login`
- `register::create` → `GET /register`

Nama ini terbentuk dari `modul::fungsi` — aturan yang sama seperti di Bab 2.

---

## 🧩 Middleware — `RedirectIfAuthenticated` & `Authenticate`

Framework menyediakan kedua middleware ini secara bawaan. Kamu tidak perlu membuatnya — cukup mendaftarkannya di route.

### `RedirectIfAuthenticated`

Mencegah pengguna yang **sudah login** membuka halaman login/register. Kalau sudah login, dia akan di-redirect ke dashboard (atau halaman default).

### `Authenticate`

Mencegah pengguna yang **belum login** membuka halaman yang butuh login. Kalau belum login, dia di-redirect ke `/login`.

### `src/http/middleware/mod.rs` — tetap kosong

Di Bab 5, **belum ada middleware kustom**. `RedirectIfAuthenticated` dan `Authenticate` berasal dari framework, diimpor dari `laravel::auth`, bukan didefinisikan sendiri. `src/http/middleware/mod.rs` tetap kosong:

```rust
// Middleware kustom (require_role) ditambahkan di Bab 6.
```

Ini konsisten dengan prinsip: **modul yang isinya belum ada dibiarkan kosong dengan komentar**, bukan diisi stub yang membingungkan.

---

## 🧩 Update Route — `src/routes/web.rs`

Ubah `src/routes/web.rs` menjadi:

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{auth, products, register};

pub fn routes(route: &mut Router) {
    // Halaman publik
    route.redirect("/", "/katalog");
    route.get("/katalog", products::index);

    // Halaman khusus guest (login & register)
    route.middleware(RedirectIfAuthenticated).group(|route| {
        route.get("/login", auth::show_login);
        route.post("/login", auth::login);
        route.get("/register", register::create);
        route.post("/register", register::store);
    });

    // Halaman wajib login
    route.middleware(Authenticate).group(|route| {
        route.post("/logout", auth::logout);
    });
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `route.middleware(...).group(|route| { ... })`

Ini mendefinisikan **grup route** — semua route di dalam closure akan mendapat middleware yang sama. Pola ini akan dipakai lagi di Bab 6 (grup role) dan Bab 8 (grup admin).

Keuntungannya: middleware tidak perlu ditulis ulang di setiap route. Cukup sekali di grup.

### 2. `use laravel::auth::{Authenticate, RedirectIfAuthenticated};`

Kedua middleware ini berasal dari framework. Nama di kode harus sama persis dengan yang diekspor oleh modul `laravel::auth`. Kalau di versi tertentu namanya berbeda, sesuaikan dengan yang tertulis di dokumentasi resmi.

### 3. `/logout` adalah POST, bukan GET

Logout mengubah state (menghapus session), jadi sesuai konvensi HTTP, ia harus POST. GET untuk logout adalah praktik yang dihindari karena: tautan `<a href="/logout">` bisa di-*prefetch* oleh browser, atau di-*crawl* oleh mesin pencari, dan tiba-tiba pengguna ter-logout tanpa sengaja.

Di view, tombol logout harus berupa `<form method="POST" action="{{ route('auth::logout') }}">` dengan `<button type="submit">`, bukan tautan biasa.

### 4. `/dashboard` belum terdaftar di route

Handler `auth::login` melakukan redirect ke `/dashboard`, tapi route `/dashboard` baru didaftarkan di Bab 6 bersama handler `dashboard::show`. **Untuk sementara**, setelah login kamu akan melihat halaman 404 (karena redirect menuju route yang belum ada). Ini wajar — bukan bug. Kembali ke catatan di handler login: untuk sementara arahkan ke `/katalog` dulu kalau ingin menguji alur login sebelum Bab 6.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

Coba skenario berikut:

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/register` | Form register muncul |
| Submit form dengan password yang cocok | Redirect ke `/login` dengan pesan sukses |
| Submit form dengan password tidak cocok | Tetap di `/register` dengan pesan error |
| Submit form dengan email yang sudah terdaftar | Tetap di `/register` dengan pesan error |
| Buka `/login` setelah register | Form login muncul |
| Login dengan kredensial benar | Redirect ke `/dashboard` (404 dulu, sesuai catatan) |
| Login dengan password salah | Tetap di `/login` dengan pesan error |
| Buka `/login` setelah berhasil login | Di-redirect ke dashboard (dari `RedirectIfAuthenticated`) |
| Logout lewat POST `/logout` | Redirect ke `/login` dengan pesan sukses |

### Kalau ada error

- **`missing generics for struct Auth`** → tulis `Auth<User>`, bukan `Auth`.
- **`the trait bound LoginRequest: Deserialize is not satisfied`** → lupa `#[derive(Deserialize)]` di struct request.
- **`no function hash::make`** atau **`no module hash`** → nama modul mungkin berbeda di versi `laravel-rust` yang kamu pakai. Cek dokumentasi.
- **Template error `undefined variable: error`** → flash message belum dibaca framework. Cek helper sesi di dokumentasi, atau untuk sementara hapus `{% if error %}` di template.
- **Setelah login, `/katalog` tetap menampilkan halaman tanpa info user** → ini wajar. Di Bab 5 belum ada cara membaca user dari template — itu dibahas di Bab 6.

### Tentang `app_name` yang masih dikirim manual

Setiap handler di Bab 5 masih mengirim `app_name => "Toko Grosir"` di `data!`. Ini repetitif, dan di Bab 6 akan diganti dengan mekanisme **share** global — satu kali deklarasi, otomatis tersedia di semua template. Sampai saat itu, tetap tulis manual di setiap handler.

---

## 🗓️ Perintah Harian (Bab 5)

Tidak ada perintah baru. Yang sudah ada masih berlaku:

```bash
cargo check
cargo run
laravel migrate
laravel route:list
```

Perhatikan `laravel route:list` sekarang harusnya menampilkan:

```
GET    /katalog    products::index
GET    /login      auth::show_login
POST   /login      auth::login
GET    /register   register::create
POST   /register   register::store
POST   /logout     auth::logout
```

Route `/login` dan `/register` sekarang punya middleware `RedirectIfAuthenticated`, sedangkan `/logout` punya `Authenticate`. Kalau ada yang tidak muncul sesuai daftar ini, cek grup middleware di `routes/web.rs`.

---

## ✅ Ringkasan Bab 5

Di akhir bab ini:

- Model `User` ada di `src/models/user.rs` dengan `#[serde(skip_serializing)]` pada `password`.
- Migration `create_users_table` mendefinisikan tabel `users`.
- Handler `register::create` / `register::store` untuk registrasi.
- Handler `auth::show_login` / `auth::login` / `auth::logout` untuk login dan logout.
- View `auth/register.html` dan `auth/login.html` dengan form dan pesan error/sukses.
- Middleware `RedirectIfAuthenticated` melindungi halaman login/register.
- Middleware `Authenticate` melindungi `/logout`.
- Session bekerja: setelah login, request berikutnya tahu siapa yang masuk.

Aturan yang sudah berlaku dan akan terus dipakai:

- **`Auth<User>` wajib parameter generik.** Tidak pernah `Auth` tanpa tipe.
- **Password selalu di-hash.** `hash::make` saat simpan, `hash::check` saat verifikasi.
- **Pesan error login seragam.** "Email atau password salah" untuk kedua kasus.
- **`#[serde(skip_serializing)]` untuk field sensitif** seperti password.
- **Logout adalah POST, bukan GET.**
- **Middleware grup memakai `route.middleware(...).group(|route| { ... })`.**

Yang **belum** ada dan akan muncul di bab berikutnya:

- Kolom `role` di `User` dan middleware `require_role` (Bab 6).
- Dashboard per role (Bab 6).
- Share `app_name` dan `user` secara global lewat middleware (Bab 6) — sehingga tidak perlu dikirim manual di setiap handler.
- Harga member (Bab 7) — untuk saat ini semua pengguna melihat harga yang sama.
- CRUD produk oleh admin (Bab 8).

Bab berikutnya, [`06-role-middleware.md`](./06-role-middleware.md), mulai membedakan **wewenang**: setiap user punya role, dan halaman tertentu hanya bisa diakses oleh role tertentu. Di sinilah `require_role` didefinisikan lengkap — lengkap dengan `Auth<User>` dan `laravel::Result<Response>` yang benar.

---
###### [← Sebelumnya: 04 — Query, Filter, & Validasi](./04-query-filter-validasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 06: Role, Middleware, & Dashboard →](./06-role-middleware.md)