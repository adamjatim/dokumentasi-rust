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

Buka `src/routes/web.rs`. Pertahankan route Welcome dan fallback bawaan, lalu tambahkan route katalog:

~~~rust
use laravel::prelude::*;

use crate::http::handlers::{products, welcome};

pub fn routes(route: &mut Router) {
    route.get("/", welcome::show);
    route.get("/katalog", products::index);

    route.fallback(async || laravel::abort(404));
}
~~~

Jika file skeleton sudah memiliki route Welcome dan fallback tersebut, cukup tambahkan import `products` dan baris route katalog.

### Route didaftarkan melalui src/app.rs

Laravel Rust v0.7.0 mendaftarkan route file melalui `Application::configure()` di `src/app.rs`, bukan melalui pemanggilan `.routes(...)` pada `src/main.rs`.

Skeleton resmi sudah memiliki pola:

~~~rust
.with_routing(|routing, _| {
    routing
        .web(routes::web::routes)
        .api(routes::api::routes)
        .channels(routes::channels::routes)
        .health("/up");
})
~~~

Untuk bab ini, ubah hanya isi `src/routes/web.rs`. Jangan mengganti seluruh `src/app.rs` karena file itu juga mengatur migration, autentikasi, middleware, dan konfigurasi aplikasi lain.

Route yang didaftarkan melalui `web` berjalan di middleware group web, yang menyediakan session, encrypted cookies, dan perlindungan CSRF.

### URL berdasarkan handler

Laravel mengidentifikasi route melalui fungsi handler yang didaftarkan. Di template, helper `route(...)` menerima path handler seperti yang ditampilkan oleh `laravel route:list`, bukan URI mentah.

Untuk handler katalog, path lengkapnya kurang lebih `app::http::handlers::products::index`. Suffix `products::index` cukup selama tidak ada handler lain dengan suffix sama. Jika ada nama yang ambigu, gunakan path modul yang lebih lengkap.

~~~html
<a href="{{ route("products::index") }}">Katalog</a>
~~~

Jika URI berubah dari `/katalog` menjadi `/produk`, link yang dibuat melalui helper handler tetap mengikuti route tersebut. Untuk URL yang gagal dibuat, periksa nama handler pada output `laravel route:list`.

### Redirect route

Route yang hanya mengarahkan pengunjung ke URI lain tidak membutuhkan handler:

~~~rust
route.redirect("/", "/katalog"); // 302 Found
route.permanent_redirect("/lama", "/katalog"); // 301 Moved Permanently
~~~

`redirect` menghasilkan 302, sedangkan `permanent_redirect` menghasilkan 301. Jika memilih redirect untuk halaman utama, hapus route Welcome pada URI `/` agar tidak mendaftarkan dua route dengan method dan URI yang sama.

## 🎨 Layout MiniJinja

Buat `resources/views/layouts/app.html`:

~~~html
<!DOCTYPE html>
<html lang="id" data-theme="light">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#f8fafc">
    <title>{{ title }} — {{ app_name }}</title>
    {{ vite("resources/css/app.css") }}
</head>
<body class="min-h-screen bg-base-200 text-base-content">
    <div class="min-h-screen">
        <header class="sticky top-0 z-30 border-b border-base-300 bg-base-100/95 backdrop-blur">
            <nav class="navbar mx-auto max-w-7xl px-4 sm:px-6" aria-label="Navigasi utama">
                <div class="flex-1">
                    <a href="{{ route("products::index") }}" class="btn btn-ghost gap-2 px-2 text-lg font-bold">
                        <span class="text-primary">▦</span>
                        <span>{{ app_name }}</span>
                    </a>
                </div>
                <div class="flex-none gap-2">
                    <a href="{{ route("products::index") }}" class="btn btn-ghost btn-sm">Katalog</a>
                </div>
            </nav>
        </header>

        <main class="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:py-10">
            {% block content %}{% endblock %}
        </main>

        <footer class="border-t border-base-300 bg-base-100">
            <div class="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-6 text-sm text-base-content/60 sm:flex-row sm:items-center sm:justify-between sm:px-6">
                <span class="font-semibold text-base-content">{{ app_name }}</span>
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

Setiap entry point yang dipanggil oleh helper harus tercantum di `input` konfigurasi Vite. Pada Bab 2 navbar sengaja hanya menampilkan tautan publik Katalog karena route autentikasi belum dibuat. Setelah Bab 5 dan Bab 6, navbar akan diperbarui untuk menampilkan Masuk/Daftar bagi guest, serta Dashboard, menu akun, dan Keluar bagi pengguna yang sudah login. Kondisi tersebut membaca variabel `user` dari middleware `share_context`, bukan dari setiap handler.

## 🖼️ View Katalog

Buat `resources/views/products/index.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-8 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
    <div>
        <p class="mb-2 text-sm font-medium uppercase tracking-wider text-primary">Pilihan kebutuhan harian</p>
        <h1 class="text-3xl font-bold tracking-tight">{{ title }}</h1>
        <p class="mt-2 text-base-content/60">Temukan produk kebutuhan grosir dengan mudah.</p>
    </div>
    <span class="badge badge-outline badge-lg">{{ products | length }} produk</span>
</div>

<div class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
    {% for product in products %}
    <article class="card border border-base-300 bg-base-100 shadow-sm transition-shadow hover:shadow-md">
        <div class="card-body gap-3">
            <div class="flex items-start justify-between gap-3">
                <div>
                    <h2 class="card-title text-lg">{{ product.name }}</h2>
                    <p class="text-sm text-base-content/60">Produk pilihan Toko Grosir</p>
                </div>
                <span class="badge badge-primary badge-outline">Tersedia</span>
            </div>
            <div class="divider my-0"></div>
            <div class="flex items-end justify-between gap-3">
                <div>
                    <p class="text-xs text-base-content/60">Harga satuan</p>
                    <p class="text-xl font-bold text-primary">{{ product.price|idr }}</p>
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

Buka `http://127.0.0.1:8000/katalog`. Halaman seharusnya menampilkan empat produk dengan komponen daisyUI dan utility Tailwind. Tema terang digunakan sebagai default melalui `data-theme="light"`. Jika ingin menjalankan server Rust saja, gunakan `cargo run`, tetapi Vite tetap harus berjalan agar CSS dapat diperbarui selama development.

## 🧯 Masalah yang Sering Ditemui

- **`unresolved import crate::http::handlers::products`** — file `products.rs` atau deklarasi modul belum ada.
- **`ProductPreview: Serialize is not satisfied`** — tambahkan `#[derive(Serialize)]`.
- **404 pada `/katalog`** — periksa `laravel route:list` dan pastikan `routing.web(routes::web::routes)` masih terdaftar di `src/app.rs`.
- **Template tidak ditemukan** — pastikan `view("products.index", ...)` cocok dengan `resources/views/products/index.html`.
- **CSS tidak muncul** — periksa entry point Vite, helper `vite("resources/css/app.css")`, dan proses `npm run dev`.

## ✅ Ringkasan Bab 2

Pada akhir bab ini:

- Handler `products::index` mengirim data statis ke view.
- Route `GET /katalog` terdaftar di route file web.
- `src/app.rs` tetap menggunakan registrasi routing dari skeleton resmi.
- Layout dan view menggunakan MiniJinja serta template inheritance.
- Tailwind CSS v4 dan plugin daisyUI 5 dimuat melalui entry point CSS Vite.
- URL internal dibuat berdasarkan path handler melalui helper `route(...)`.

Bab berikutnya mengganti data statis dengan model `Product` dan database.
