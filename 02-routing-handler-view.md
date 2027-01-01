# Bab 02 — Routing, Handler, & View

###### [← Sebelumnya: 01 — Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Model, Database, & Seeder →](./03-model-database-seeder.md)

---

## 🎯 Konteks

Skeleton Laravel for Rust v0.7.0 sudah memiliki route Welcome. Pada bab ini kita menambahkan halaman katalog produk dengan alur:

**request → route → handler → view MiniJinja → response HTML**

Data produk masih statis agar fokus bab ini tetap pada routing dan rendering. Model serta database akan dibahas di Bab 3.

## 🧩 Handler Pertama

Buat `src/http/handlers/products.rs`:

~~~rust
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

#[derive(Serialize)]
struct ProductPreview {
    name: String,
    price: i64,
}

pub async fn index() -> View {
    let products = vec![
        ProductPreview { name: "Beras 5kg".into(), price: 65_000 },
        ProductPreview { name: "Minyak Goreng 2L".into(), price: 32_000 },
        ProductPreview { name: "Gula Pasir 1kg".into(), price: 18_000 },
        ProductPreview { name: "Tepung Terigu 1kg".into(), price: 12_000 },
    ];

    view("products.index", data! {
        title => "Katalog Produk",
        products,
    })
}
~~~

Handler mengembalikan `View`, objek yang dirender framework menjadi response HTML. Karena handler ini tidak menjalankan operasi fallible, return type cukup `View`. Handler yang melakukan query database atau operasi lain yang dapat gagal umumnya mengembalikan `laravel::Result<View>`.

### Formatter Mata Uang Rupiah di MiniJinja

Harga disimpan sebagai integer rupiah, misalnya `65_000` pada source Rust (nilainya tetap `65000`). Jangan mengubahnya menjadi string hanya untuk menampilkan pemisah ribuan. Buat custom filter MiniJinja agar semua halaman menggunakan formatter yang sama.

Tambahkan fungsi berikut di `src/app.rs`, di luar fungsi konfigurasi aplikasi:

~~~rust
fn format_idr(amount: i64) -> String {
    let negative = amount < 0;
    let mut digits = amount.unsigned_abs().to_string();

    let mut index = digits.len();
    while index > 3 {
        index -= 3;
        digits.insert(index, '.');
    }

    if negative {
        format!("-Rp{digits}")
    } else {
        format!("Rp{digits}")
    }
}
~~~

Daftarkan filter pada konfigurasi `with_views` yang sudah ada di `Application::configure()`. Gabungkan dengan konfigurasi view lain jika blok tersebut sudah tersedia; jangan membuat konfigurasi aplikasi kedua:

~~~rust
.with_views(|views, _| {
    views.minijinja(|environment| {
        environment.add_filter("idr", format_idr);
    });
})
~~~

Setelah terdaftar, gunakan filter `idr` pada template:

~~~html
{{ product.price|idr }}
~~~

Contoh hasil: `3500` menjadi `Rp3.500`, `17500` menjadi `Rp17.500`, dan `125000` menjadi `Rp125.000`. Nilai negatif ditampilkan sebagai `-Rp...`. Filter ini hanya mengubah representasi saat render; nilai asli tetap integer untuk perhitungan.

### Data untuk template

Macro `data!` mengirim pasangan nama dan nilai ke MiniJinja. Struct buatan sendiri seperti `ProductPreview` harus dapat diserialisasi, sehingga diberi `#[derive(Serialize)]`. Tipe seperti `String`, `i64`, `bool`, dan `Vec<T>` sudah mendukung serialisasi jika tipe di dalamnya juga mendukung.

Nama view `products.index` menunjuk ke file `resources/views/products/index.html`. Dot notation menggantikan pemisah direktori dan ekstensi tidak ditulis dalam pemanggilan `view`.

## 🧩 Daftarkan Modul Handler

Skeleton sudah memiliki handler Welcome. Tambahkan modul baru pada `src/http/handlers/mod.rs` tanpa menghapus deklarasi yang ada:

~~~rust
pub mod products;
pub mod welcome;
~~~

Deklarasi `pub mod products;` harus memiliki file `products.rs` atau `products/mod.rs` yang sesuai.

## 🧭 Route Katalog

Kita akan memisahkan definisi route dari route aggregator sejak awal agar file utama tidak tumbuh menjadi satu daftar endpoint yang panjang.

### 1. Buat file route katalog

Buat direktori **src/routes/web/** jika belum tersedia. Di dalamnya, buat **src/routes/web/catalog.rs**:

~~~rust
use laravel::prelude::*;

use crate::http::handlers::{products, welcome};

pub fn routes(route: &mut Router) {
    route.get("/", welcome::show);
    route.get("/katalog", products::index);
}
~~~

Setiap file domain mempunyai satu fungsi publik bernama **routes** yang menerima **&mut Router**. Di sini, route untuk halaman utama dan katalog dikelompokkan sebagai route publik.

### 2. Jadikan web.rs sebagai aggregator

Buka **src/routes/web.rs** dan ganti isi fungsi routes yang sebelumnya mendaftarkan endpoint secara langsung. Bentuk awal file aggregator:

~~~rust
use laravel::prelude::*;

mod catalog;

pub fn routes(route: &mut Router) {
    catalog::routes(route);
    route.fallback(async || laravel::abort(404));
}
~~~

Pilih satu bentuk import, jangan mendefinisikan fungsi routes dua kali. Deklarasi **pub mod web;** pada **src/routes/mod.rs** sudah disediakan skeleton resmi; jangan membuat modul web kedua.

Struktur route sekarang menjadi:

~~~text
src/routes/
├── mod.rs
├── api.rs
├── channels.rs
├── web.rs
└── web/
    └── catalog.rs
~~~

### 3. Route tetap didaftarkan melalui src/app.rs

Laravel Rust v0.7.0 mendaftarkan route file melalui **Application::configure()** di **src/app.rs**. Pertahankan pola skeleton:

~~~rust
.with_routing(|routing, _| {
    routing
        .web(routes::web::routes)
        .api(routes::api::routes)
        .channels(routes::channels::routes)
        .health("/up");
})
~~~

Untuk Bab 2, cukup pastikan **routes::web::routes** menunjuk ke aggregator yang baru dibuat. Jangan mengganti seluruh **src/app.rs** karena file tersebut juga mengatur migration, autentikasi, middleware, dan konfigurasi aplikasi lain.

Route yang didaftarkan melalui **web** berjalan di middleware group web, yang menyediakan session, encrypted cookies, dan perlindungan CSRF.

### 4. Pola penambahan route pada bab berikutnya

Ketika sebuah fitur baru diperkenalkan, buat file route domain sendiri. Misalnya, saat Bab 5 menambahkan autentikasi:

1. Buat **src/routes/web/auth.rs**.
2. Pindahkan route login, register, dan logout ke fungsi **auth::routes** dalam file tersebut.
3. Tambahkan deklarasi **mod auth;** di **src/routes/web.rs**.
4. Panggil **auth::routes(route);** dari fungsi aggregator.

Contoh aggregator setelah modul autentikasi tersedia:

~~~rust
mod auth;
mod catalog;

use laravel::prelude::*;

pub fn routes(route: &mut Router) {
    catalog::routes(route);
    auth::routes(route);
    route.fallback(async || laravel::abort(404));
}
~~~

Nantinya pola yang sama digunakan untuk admin, POS, gudang/etalase, pesanan online, dan transaksi. Jangan mendeklarasikan modul sebelum file-nya dibuat; dalam Rust, deklarasi **mod nama;** harus menunjuk ke file yang benar-benar ada.

Dengan pola ini, setiap file bertanggung jawab pada satu kelompok route, sedangkan **web.rs** hanya mengatur urutan pemanggilan dan fallback. Fungsi **routes** boleh memiliki nama yang sama karena berada di modul yang berbeda, misalnya **catalog::routes**, **auth::routes**, dan **admin::routes**.

### URL berdasarkan handler

Laravel mengidentifikasi route melalui fungsi handler yang didaftarkan. Di template, helper **route(...)** menerima path handler seperti yang ditampilkan oleh **laravel route:list**, bukan URI mentah.

Untuk handler katalog, path lengkapnya kurang lebih **app::http::handlers::products::index**. Suffix **products::index** cukup selama tidak ada handler lain dengan suffix sama. Jika ada nama yang ambigu, gunakan path modul yang lebih lengkap.

~~~html
<a href="{{ route("products::index") }}">Katalog</a>
~~~

Jika URI berubah dari **/katalog** menjadi **/produk**, link yang dibuat melalui helper handler tetap mengikuti route tersebut. Untuk URL yang gagal dibuat, periksa nama handler pada output **laravel route:list**.

### Redirect route

Route yang hanya mengarahkan pengunjung ke URI lain tidak membutuhkan handler:

~~~rust
route.redirect("/", "/katalog"); // 302 Found
route.permanent_redirect("/lama", "/katalog"); // 301 Moved Permanently
~~~

**redirect** menghasilkan 302, sedangkan **permanent_redirect** menghasilkan 301. Jika memilih redirect untuk halaman utama, hapus route Welcome pada URI **/** agar tidak mendaftarkan dua route dengan method dan URI yang sama.

## 🎨 Layout MiniJinja

Buat `resources/views/layouts/app.html`:

~~~html
<!DOCTYPE html>
<html lang="id" data-theme="light">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#f6f6f4">
    <title>{{ title }} — {{ app_name }}</title>
    <link rel="preconnect" href="https://fonts.bunny.net">
    <link rel="stylesheet" href="https://fonts.bunny.net/css?family=instrument-sans:400,500,600,700">
    {{ vite("resources/css/app.css") }}
</head>
<body class="min-h-screen bg-base-200 font-sans text-base-content">
    <div class="flex min-h-screen flex-col">
        <header class="border-b border-base-300 bg-base-100">
            <nav class="navbar mx-auto max-w-7xl px-4 sm:px-6" aria-label="Navigasi utama">
                <div class="flex-1">
                    <a href="{{ route("products::index") }}" class="btn btn-ghost gap-2 px-2 text-base font-semibold tracking-tight">
                        <span class="text-base-content" aria-hidden="true">▦</span>
                        <span>{{ app_name }}</span>
                    </a>
                </div>
                <div class="flex-none gap-1">
                    <a href="{{ route("products::index") }}" class="btn btn-primary btn-sm">Katalog</a>
                </div>
            </nav>
        </header>

        <main class="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6">
            {% block content %}{% endblock %}
        </main>

        <footer class="border-t border-base-300 bg-base-100">
            <div class="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-4 text-xs text-base-content/60 sm:flex-row sm:items-center sm:justify-between sm:px-6">
                <span class="font-medium text-base-content">{{ app_name }}</span>
                <span>Sistem Informasi Toko Grosir</span>
            </div>
        </footer>
    </div>
</body>
</html>
~~~
`app_name` dan `app_url` tersedia sebagai global template dari konfigurasi aplikasi. Nilai `app_name` berasal dari `APP_NAME`; tidak perlu dikirim berulang dari setiap handler.

Template anak mewarisi layout dengan dot notation:

~~~html
{% extends "layouts.app" %}

{% block content %}
    <h1>{{ title }}</h1>
{% endblock %}
~~~

Nama layout `layouts.app` menunjuk ke file `resources/views/layouts/app.html`.

### Memuat CSS melalui Vite dan daisyUI

Skeleton v0.7.0 memakai `resources/js/app.tsx` sebagai entry point Vite dan file tersebut mengimpor `resources/css/app.css`. Jika halaman MiniJinja memuat CSS secara langsung, daftarkan file CSS itu sebagai entry point tambahan pada `vite.config.ts`:

~~~ts
laravel({
    input: ['resources/js/app.tsx', 'resources/css/app.css'],
    refresh: ['resources/views/**'],
    detectTls: false,
}),
~~~

Pertahankan plugin dan konfigurasi lain dari skeleton. Di layout, helper menerima path entry point sebagai string:

~~~html
{{ vite("resources/css/app.css") }}
~~~

Setiap entry point yang dipanggil oleh helper harus tercantum di `input` konfigurasi Vite. **daisyUI sudah dipakai sejak view pertama pada bab ini**: kelas `card`, `card-body`, `card-title`, dan `badge` pada katalog membentuk kartu produk, sedangkan `btn btn-primary` pada tautan Katalog di navbar menjadi aksi navigasi utama. Utility seperti `grid`, `gap-4`, dan `sm:grid-cols-2` tetap mengatur layout.

Pada Bab 2 navbar sengaja hanya menampilkan tautan publik Katalog karena route autentikasi belum dibuat. Setelah Bab 5 dan Bab 6, navbar akan diperbarui untuk menampilkan Masuk/Daftar bagi guest, serta Dashboard, menu akun, dan Keluar bagi pengguna yang sudah login. Kondisi tersebut membaca variabel `user` dari middleware `share_context`, bukan dari setiap handler.

## 🖼️ View Katalog

Buat `resources/views/products/index.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
    <div>
        <h1 class="text-2xl font-semibold tracking-tight">{{ title }}</h1>
        <p class="mt-1 text-sm text-base-content/60">Temukan produk kebutuhan grosir dengan mudah.</p>
    </div>
    <span class="badge badge-neutral">{{ products | length }} produk</span>
</div>

<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
    {% for product in products %}
    <article class="card card-border bg-base-100 shadow-sm transition-shadow hover:shadow-md">
        <div class="card-body gap-3">
            <div class="flex items-start justify-between gap-3">
                <div>
                    <h2 class="card-title text-lg">{{ product.name }}</h2>
                    <p class="text-sm text-base-content/60">Produk pilihan Toko Grosir</p>
                </div>
                <span class="badge badge-success badge-outline">Tersedia</span>
            </div>
            <div class="divider my-0"></div>
            <div class="flex items-end justify-between gap-3">
                <div>
                    <p class="text-xs text-base-content/60">Harga satuan</p>
                    <p class="text-xl font-semibold tabular-nums">{{ product.price|idr }}</p>
                </div>
                <span class="badge badge-outline">Produk katalog</span>
            </div>
        </div>
    </article>
    {% endfor %}
</div>
{% endblock %}
~~~
Variabel `title` dan `products` berasal dari `data!` di handler. MiniJinja dapat melakukan iterasi terhadap `Vec<ProductPreview>` dan mengakses field melalui notasi titik seperti `product.name`.

Template meng-escape nilai output secara otomatis. Jangan menampilkan input pengguna sebagai HTML mentah tanpa sanitasi.

## 🚨 Halaman Error Kustom

Halaman error adalah bagian dari tampilan global aplikasi, bukan halaman bisnis seperti katalog atau dashboard. Karena itu, setup-nya diletakkan di Bab 2 setelah layout dan view MiniJinja diperkenalkan. Tidak perlu membuat handler dan route baru untuk setiap kode status.

### Memahami kelompok HTTP status

- **4xx — kesalahan permintaan/client.** Contoh: 400 Bad Request, 401 Unauthorized, 403 Forbidden, 404 Not Found, 419 Page Expired, 422 Unprocessable Content, dan 429 Too Many Requests.
- **5xx — kegagalan server.** Contoh: 500 Internal Server Error, 502 Bad Gateway, dan 503 Service Unavailable.
- **3xx — redirect, bukan halaman error.** Contoh 301, 302, 303, 307, dan 308 mengarahkan client ke URL lain. Gunakan route redirect/response, bukan membuat template **3xx.html**.

Laravel Rust mencari view berdasarkan kode spesifik terlebih dahulu, lalu menggunakan view fallback berdasarkan kelompok status jika view spesifik tidak tersedia. Contohnya, **errors/404.html** mengalahkan **errors/4xx.html** untuk respons 404.

### 1. Buat halaman 404

Buat direktori **resources/views/errors/** jika belum tersedia. Lalu buat **resources/views/errors/404.html**:

~~~html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#f6f6f4">
    <title>{{ status }} — {{ message }}</title>
    <style>
        * { box-sizing: border-box; }
        body {
            min-height: 100vh;
            margin: 0;
            display: grid;
            place-items: center;
            padding: 24px;
            background: #f6f6f4;
            color: #18181b;
            font-family: "Instrument Sans", ui-sans-serif, system-ui, sans-serif;
            -webkit-font-smoothing: antialiased;
        }
        main {
            width: min(100%, 560px);
            padding: 40px 32px;
            border: 1px solid #e4e4e7;
            border-radius: 8px;
            background: #fff;
            text-align: center;
        }
        .brand {
            color: #71717a;
            font-size: 12px;
            font-weight: 600;
            letter-spacing: .08em;
        }
        .status {
            margin: 24px 0 8px;
            color: #18181b;
            font-size: clamp(56px, 15vw, 88px);
            font-weight: 600;
            line-height: 1;
        }
        h1 { margin: 16px 0 8px; font-size: 24px; font-weight: 600; }
        p { color: #71717a; line-height: 1.6; }
        a {
            display: inline-flex;
            margin-top: 20px;
            padding: 9px 14px;
            border-radius: 6px;
            background: #18181b;
            color: #fff;
            font-size: 14px;
            font-weight: 500;
            text-decoration: none;
        }
        a:hover { background: #27272a; }
    </style>
</head>
<body>
    <main>
        <p class="brand">Toko Grosir</p>
        <div class="status">{{ status }}</div>
        <h1>{{ message }}</h1>
        <p>Halaman yang kamu cari tidak ditemukan atau alamatnya sudah berubah.</p>
        <a href="/">Kembali ke halaman utama</a>
    </main>
</body>
</html>
~~~
Template ini sengaja berdiri sendiri dan tidak mewarisi **layouts.app**. Dengan demikian, halaman error tidak bergantung pada variabel **title**, navbar, route helper, atau komponen layout yang mungkin justru menjadi sumber error. CSS sederhana ditulis langsung agar halaman tetap bisa ditampilkan tanpa menunggu entry point Vite.

### 2. Buat fallback untuk seluruh 4xx dan 5xx

Salin template 404 di atas menjadi dua file tambahan:

- **resources/views/errors/4xx.html** — fallback untuk status 4xx yang tidak memiliki template spesifik. Ganti kalimat penjelas menjadi pesan bahwa permintaan tidak dapat diproses atau akses tidak diizinkan.
- **resources/views/errors/5xx.html** — fallback untuk status 5xx yang tidak memiliki template spesifik. Ganti kalimat penjelas menjadi pesan bahwa layanan sedang mengalami gangguan dan pengunjung dapat mencoba kembali nanti.

Keduanya tetap menerima variabel **status** dan **message** dari Laravel Rust. Jangan menampilkan detail exception, query SQL, path file, atau stack trace secara manual di template publik. Laravel sudah menyaring pesan kegagalan server ketika debug mode dinonaktifkan.

Jika ingin desain berbeda untuk satu status tertentu, tambahkan file spesifik seperti **errors/403.html**, **errors/500.html**, atau **errors/503.html**. File spesifik tersebut akan dipilih sebelum fallback **4xx.html** atau **5xx.html**.

### 3. Pastikan middleware Inertia tidak mengambil alih error view

Skeleton Laravel Rust v0.7.0 membawa **HandleInertiaRequests** yang method **error_page()**-nya mengembalikan **Some("Error")**. Pengaturan itu membuat error pada route yang memakai middleware Inertia dirender melalui komponen React **resources/js/pages/Error.tsx**, bukan melalui template MiniJinja.

Karena blueprint Toko Grosir menggunakan MiniJinja untuk halaman server-rendered, buka **src/http/middleware/handle_inertia_requests.rs**. Cari method berikut:

~~~rust
fn error_page(&self) -> Option<&str> {
    Some("Error")
}
~~~

Ganti isi method tersebut menjadi:

~~~rust
fn error_page(&self) -> Option<&str> {
    None
}
~~~

Jangan mengganti seluruh implementasi middleware atau method **share**. Perubahan ini hanya menonaktifkan override halaman error Inertia. Bila suatu saat halaman aplikasi benar-benar dipindahkan ke Inertia, kembalikan komponen error Inertia dan sesuaikan dokumentasi halaman error agar tidak mencampur dua mekanisme tersebut.

### 4. Perhatikan APP_DEBUG dan respons API

- Saat **APP_DEBUG=true**, Laravel Rust menampilkan halaman debug terperinci untuk kegagalan server 5xx. Ini berguna saat pengembangan, tetapi bukan tampilan yang ditujukan kepada pengunjung.
- Saat production, atur **APP_DEBUG=false**. Kegagalan server akan menyembunyikan detail internal dan template **5xx.html** dapat digunakan.
- Request yang mengharapkan JSON dan route di grup **api** akan menerima error dalam format JSON, bukan template HTML. Ini perilaku yang benar untuk API.

Contoh konfigurasi production:

~~~env
APP_ENV=production
APP_DEBUG=false
~~~

Kita tidak perlu mendaftarkan renderer khusus hanya untuk mengganti tampilan HTML. Konfigurasi lanjutan seperti pelaporan ke error tracker atau renderer untuk tipe error tertentu dilakukan melalui **with_errors** di **src/app.rs** pada Laravel Rust v0.7.0. Untuk kebutuhan halaman 404/4xx/5xx biasa, file view di atas sudah cukup.

### 5. Verifikasi halaman error

Jalankan aplikasi lalu akses URI yang belum terdaftar, misalnya:

~~~text
http://127.0.0.1:8000/halaman-yang-tidak-ada
~~~

Browser seharusnya menerima status HTTP 404 dengan konten dari **errors/404.html**. Untuk memeriksa fallback kelompok, hapus sementara view spesifik di lingkungan pengembangan atau uji melalui test yang mengembalikan status terkait. Uji halaman 5xx dengan **APP_DEBUG=false** pada konfigurasi pengujian terpisah; jangan mematikan debug tanpa sengaja pada lingkungan development yang sedang dipakai untuk diagnosis.

Fallback route web di **src/routes/web.rs** tetap dipertahankan:

~~~rust
route.fallback(async || laravel::abort(404));
~~~

Fallback tersebut menangani URI web yang tidak cocok dengan route dan mengembalikan 404 sehingga custom view dapat dipilih. Route fallback bukan pengganti template error. Untuk grup API, Laravel Rust sudah mengembalikan JSON 404 secara otomatis.


## 🚀 Menjalankan dan Verifikasi

Jalankan pemeriksaan dan daftar route:

~~~bash
cargo check
laravel route:list
~~~

Untuk menjalankan server, queue worker, dan Vite sesuai script skeleton:

~~~bash
npm run dev
~~~

Buka `http://127.0.0.1:8000/katalog`. Halaman seharusnya menampilkan empat produk dengan komponen DaisyUI dan utility Tailwind. Tema `light` menggunakan latar warm-neutral, surface putih, teks zinc gelap, dan aksen primary hampir hitam. Jika ingin menjalankan server Rust saja, gunakan `cargo run`, tetapi Vite tetap harus berjalan agar CSS dapat diperbarui selama development.

## 🧯 Masalah yang Sering Ditemui

- **`unresolved import crate::http::handlers::products`** — file `products.rs` atau deklarasi modul belum ada.
- **`ProductPreview: Serialize is not satisfied`** — tambahkan `#[derive(Serialize)]`.
- **404 pada `/katalog`** — periksa `laravel route:list` dan pastikan `routing.web(routes::web::routes)` masih terdaftar di `src/app.rs`.
- **Template tidak ditemukan** — pastikan `view("products.index", ...)` cocok dengan `resources/views/products/index.html`.
- **CSS tidak muncul** — periksa entry point Vite, helper `vite("resources/css/app.css")`, dan proses `npm run dev`.

## ✅ Ringkasan Bab 2

Pada akhir bab ini:

- Handler `products::index` mengirim data statis ke view.
- Route katalog didaftarkan dari modul domain `src/routes/web/catalog.rs`, lalu dipanggil oleh aggregator `src/routes/web.rs`.
- `src/app.rs` tetap menggunakan registrasi routing resmi melalui `routes::web::routes`.
- Halaman error HTML menggunakan view spesifik seperti `errors/404.html` serta fallback `errors/4xx.html` dan `errors/5xx.html`.
- Request API/JSON tetap menerima error JSON, sedangkan status 3xx merupakan redirect dan bukan halaman error.
- Layout dan view menggunakan MiniJinja serta template inheritance.
- Tailwind CSS v4 dan plugin daisyUI 5 dimuat melalui entry point CSS Vite.
- URL internal dibuat berdasarkan path handler melalui helper `route(...)`.

Bab berikutnya mengganti data statis dengan model `Product` dan database.
