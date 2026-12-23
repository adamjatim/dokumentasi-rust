# Bab 02 — Routing, Handler, & View

###### [← Sebelumnya: 01 — Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Model, Database, & Seeder →](./03-model-database-seeder.md)

---

## 🎯 Konteks

Pada Bab 1, proyek dibuat dari skeleton resmi Laravel for Rust v0.4.0. Skeleton tersebut sudah memiliki route awal untuk halaman Welcome. Sekarang kita akan menambahkan halaman katalog produk dengan alur:

**request → route → handler → view MiniJinja → response HTML**

Data produk masih statis dan ditulis di handler. Kita belum menggunakan model maupun query database karena keduanya baru dibahas di Bab 3.

Target akhir bab ini adalah halaman `/katalog` dapat dibuka dan menampilkan empat produk beserta harganya, dengan layout bersama dan styling Tailwind CSS v4.

> **Catatan versi:** contoh pada bab ini mengikuti API crate `laravel-rust 0.4.0`. Jangan mengganti pola bootstrap, routing, atau helper template dengan contoh dari Laravel PHP maupun versi Laravel Rust yang berbeda.

---

## 🧩 Handler Pertama — `src/http/handlers/products.rs`

Buat file baru `src/http/handlers/products.rs`. Handler bertugas menyiapkan data yang dibutuhkan halaman, bukan menulis HTML secara langsung.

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

Handler ini mengembalikan `View`, yaitu objek yang akan dirender oleh framework menjadi response HTML. Karena tidak ada operasi yang dapat gagal di dalam handler ini, return type cukup `View`. Jika nanti handler melakukan operasi fallible seperti query database, kita dapat menggunakan `laravel::Result<View>` dan operator `?`.

### 1. Mengapa ada `Serialize`?

Data yang diberikan kepada `view(...)` harus dapat diserialisasi menjadi map data untuk template. Macro `data!` membantu menyusun pasangan nama dan nilai yang dikirim ke MiniJinja.

Struct `ProductPreview` adalah tipe buatan sendiri, sehingga perlu derive:

~~~rust
#[derive(Serialize)]
struct ProductPreview {
    name: String,
    price: i64,
}
~~~

Tipe umum seperti `String`, `i64`, `bool`, `Vec<T>`, dan `Option<T>` sudah memiliki implementasi serialisasi jika tipe di dalamnya juga mendukung `Serialize`.

### 2. Nama view menggunakan dot notation

Pemanggilan:

~~~rust
view("products.index", data! { products })
~~~

akan mencari file:

~~~text
resources/views/products/index.html
~~~

Nama view tidak menyertakan ekstensi file. Tanda titik digunakan sebagai pemisah direktori.

### 3. Data yang dikirim ke view

Pada contoh handler:

~~~rust
data! {
    title => "Katalog Produk",
    products,
}
~~~

- `title => "Katalog Produk"` mengirim nilai dengan nama variabel template `title`.
- `products` mengirim variabel lokal `products` dengan nama yang sama.

Dengan demikian, template dapat membaca `{{ title }}` dan melakukan iterasi terhadap `products`.

> **Catatan:** `app_name` tidak perlu dikirim berulang dari handler. MiniJinja Laravel for Rust sudah menyediakan global `app_name` dan `app_url` yang bersumber dari konfigurasi aplikasi `APP_NAME` dan `APP_URL`. Nilai yang dikirim sendiri oleh handler akan menimpa global dengan nama yang sama.

### 4. Mengapa data masih hardcoded?

Daftar produk sengaja dibuat langsung di handler agar bab ini fokus pada routing dan rendering view.

Di Bab 3, data statis ini akan diganti dengan data dari model dan database. Struktur alur request → handler → view tetap sama; yang berubah adalah sumber datanya.

---

## 🧩 Daftarkan Handler — `src/http/handlers/mod.rs`

Agar file `products.rs` menjadi bagian dari modul aplikasi, tambahkan deklarasi modul di `src/http/handlers/mod.rs`.

Skeleton resmi v0.4.0 sudah memiliki handler Welcome. **Jangan menghapus deklarasi yang sudah ada.** Ubah file tersebut menjadi:

~~~rust
pub mod products;
pub mod welcome;
~~~

Jika urutan modul di file skeleton berbeda, cukup tambahkan `pub mod products;` dan pertahankan deklarasi lainnya.

Aturan Rust yang perlu diingat: deklarasi `pub mod products;` harus memiliki file `products.rs` atau `products/mod.rs` yang sesuai. Deklarasi modul tanpa file akan menyebabkan kompilasi gagal.

---

## 🧩 Route Katalog — `src/routes/web.rs`

Sekarang hubungkan handler dengan URI. Buka `src/routes/web.rs`.

Skeleton v0.4.0 sudah memiliki route Welcome pada URI `/` dan fallback 404. Kita cukup menambahkan route katalog tanpa menghapus route bawaan tersebut:

~~~rust
use laravel::prelude::*;

use crate::http::handlers::{products, welcome};

pub fn routes(route: &mut Router) {
    route.get("/", welcome::show);
    route.get("/katalog", products::index);

    route.fallback(async || laravel::abort(404));
}
~~~

Jika file skeleton sudah berisi route Welcome dan fallback seperti di atas, cukup tambahkan import `products` dan baris `route.get("/katalog", products::index);`.

### 1. Pastikan route file terdaftar di `src/app.rs`

Pada Laravel Rust v0.4.0, route file didaftarkan melalui `Application::configure()` di `src/app.rs`, bukan melalui pemanggilan `.routes(...)` pada `src/main.rs`.

Skeleton resmi sudah memiliki konfigurasi sejenis:

~~~rust
.with_routing(|routing, _| {
    routing
        .web(routes::web::routes)
        .api(routes::api::routes)
        .channels(routes::channels::routes)
        .health("/up");
})
~~~

Untuk Bab 2, kita hanya mengubah isi `src/routes/web.rs`. Pastikan `routing.web(routes::web::routes)` tetap ada. Jangan mengganti seluruh `src/app.rs` dengan potongan contoh di atas karena file tersebut juga mengatur migration, autentikasi, middleware, dan bagian aplikasi lainnya.

Route yang didaftarkan melalui `web` menggunakan middleware group web, termasuk session, encrypted cookies, dan perlindungan CSRF.

### 2. Route dikenali melalui handler

Laravel for Rust tidak menggunakan nama route terpisah seperti sistem named route pada beberapa framework lain. Identitas route terkait dengan fungsi handler yang didaftarkan.

Untuk handler `products::index`, route list akan menampilkan path handler lengkap, kurang lebih:

~~~text
app::http::handlers::products::index
~~~

Di template, helper `route(...)` menerima path handler dalam bentuk string. Bagian akhir path seperti `products::index` cukup digunakan selama tidak ada handler lain dengan akhiran yang sama.

Contoh:

~~~html
<a href="{{ route("products::index") }}">Katalog</a>
~~~

Helper tersebut menghasilkan URL untuk route yang ditangani oleh `products::index`. Jika URI diubah dari `/katalog` menjadi `/produk`, tautan yang menggunakan helper ini akan mengikuti perubahan route.

> **Penting:** string handler pada template diperiksa ketika template dirender, bukan oleh compiler Rust. Jika nama handler salah atau tidak dapat dikenali, halaman dapat gagal dirender. Periksa output `route:list` ketika mengalami masalah.

### 3. URL template merujuk pada handler

Helper template `route(...)` menerima path handler seperti yang ditampilkan oleh `laravel route:list`, bukan URI mentah. Untuk handler ini, `products::index` adalah suffix dari path lengkap `app::http::handlers::products::index`.

Jika ada beberapa handler dengan suffix yang sama, gunakan path modul yang lebih lengkap agar helper dapat membedakannya. Periksa hasil `route:list ketika link gagal dirender.

## 🎨 Layout — `resources/views/layouts/app.html`

Setiap halaman katalog akan menggunakan layout yang sama. Buat file `resources/views/layouts/app.html`:

~~~html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ title }} — {{ app_name }}</title>
    {{ vite("resources/css/app.css") }}
</head>
<body class="min-h-screen bg-slate-50 text-slate-900">
    <nav class="border-b bg-white">
        <div class="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
            <div class="flex items-center gap-6">
                <a href="{{ route("products::index") }}" class="text-lg font-bold text-slate-900">
                    {{ app_name }}
                </a>
                <a href="{{ route("products::index") }}" class="text-sm text-slate-600 hover:text-slate-900">
                    Katalog
                </a>
            </div>
        </div>
    </nav>

    <main class="mx-auto max-w-6xl px-6 py-8">
        {% block content %}{% endblock %}
    </main>
</body>
</html>
~~~

### 1. Global `app_name` berasal dari `APP_NAME`

Laravel Rust menyediakan global `app_name` dan `app_url` pada MiniJinja. Nilainya diambil dari konfigurasi aplikasi, sehingga layout dapat langsung menggunakan:

~~~html
{{ app_name }}
~~~

Kita tidak perlu mengirim `app_name` dari setiap handler. Jika suatu view memang perlu nama aplikasi yang berbeda, handler dapat mengirim nilai sendiri dengan key `app_name`; nilai lokal tersebut akan menggantikan global pada view itu.

### 2. Template inheritance memakai nama view

Perhatikan bahwa layout dipanggil sebagai:

~~~html
{% extends "layouts.app" %}
~~~

Bukan `layouts/app.html`. Seperti nama view di Rust, referensi template menggunakan dot notation dan tidak menyertakan ekstensi file.

### 3. Memuat Tailwind dengan helper Vite

Skeleton v0.4.0 menggunakan `resources/js/app.tsx` sebagai entry point Vite dan file tersebut mengimpor CSS:

~~~tsx
import '../css/app.css';
~~~

Untuk halaman MiniJinja pada tutorial ini, kita akan mendaftarkan file CSS sebagai entry point tersendiri. Dengan begitu, halaman katalog dapat memuat CSS tanpa harus menjalankan bootstrap React/Inertia.

Ubah bagian `laravel({ ... })` di `vite.config.ts` agar input-nya mencakup kedua entry point:

~~~ts
laravel({
    input: ['resources/js/app.tsx', 'resources/css/app.css'],
    refresh: ['resources/views/**'],
    detectTls: false,
}),
~~~

Pertahankan plugin dan konfigurasi lain dari skeleton. Jangan mengganti seluruh `vite.config.ts` hanya untuk mengubah daftar input.

Kemudian layout memanggil:

~~~html
{{ vite("resources/css/app.css") }}
~~~

Helper Vite menerima path entry point sebagai string. Pastikan path di template sama persis dengan salah satu entry point yang didaftarkan pada konfigurasi Vite.

### 4. Mengapa tidak memanggil `vite("resources/css/app.css")`?

Helper Vite menerima kumpulan entry point. Mengirim satu string secara langsung bukan bentuk contoh API yang digunakan dokumentasi framework. Gunakan daftar seperti `["resources/css/app.css"]` agar bentuk pemanggilannya eksplisit.

---

## 🖼️ View — `resources/views/products/index.html`

Buat file `resources/views/products/index.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3">
    {% for product in products %}
    <article class="rounded-lg border bg-white p-4">
        <h2 class="font-semibold">{{ product.name }}</h2>
        <p class="mt-1 text-slate-600">Rp {{ product.price }}</p>
    </article>
    {% endfor %}
</div>
{% endblock %}
~~~

### 1. `extends` dan `block`

Baris `{% extends "layouts.app" %}` menyatakan bahwa view katalog mewarisi layout. Isi blok `content` akan ditempatkan pada blok bernama sama di layout.

Dengan pola ini, navigasi, metadata dasar, dan struktur halaman tidak perlu ditulis ulang di setiap view.

### 2. Variabel template berasal dari data view

Handler mengirim `title` dan `products` melalui `data!`. MiniJinja kemudian dapat mengaksesnya dengan nama yang sama:

- `{{ title }}` menampilkan judul katalog.
- `products` menjadi kumpulan data yang dapat diiterasi.
- `product.name` dan `product.price` mengakses field dari setiap produk.

### 3. Loop `for`

MiniJinja menggunakan sintaks Jinja untuk iterasi:

~~~html
{% for product in products %}
    <h2>{{ product.name }}</h2>
{% endfor %}
~~~

Karena `products` merupakan `Vec<ProductPreview>` yang diserialisasi, setiap item tersedia sebagai object dengan field `name` dan `price`.

### 4. Output template di-escape secara otomatis

Nilai yang ditampilkan melalui `{{ ... }}` di-escape untuk HTML secara otomatis. Ini penting ketika data nantinya berasal dari input pengguna atau database.

Jangan menggunakan output HTML mentah untuk data yang tidak dipercaya. Untuk kebutuhan menampilkan markup tepercaya, framework menyediakan mekanisme khusus seperti `Html::raw` dan `View::with_html`; itu bukan kebutuhan katalog statis pada bab ini.

---

## 🚀 Menjalankan dan Verifikasi

Setelah handler, route, layout, dan view selesai dibuat, jalankan pemeriksaan kompilasi:

~~~bash
cargo check
~~~

Lalu periksa daftar route:

~~~bash
laravel route:list
~~~

Jika CLI global tidak tersedia, perintah aplikasi juga dapat dijalankan melalui Cargo:

~~~bash
cargo run -- route:list
~~~

Pastikan route `GET /katalog` mengarah ke handler `app::http::handlers::products::index`.

Untuk menjalankan server dan Vite secara bersamaan, gunakan script pengembangan skeleton:

~~~bash
npm run dev
~~~

Script tersebut menjalankan proses server, queue worker, dan Vite sesuai konfigurasi `package.json`. Buka:

~~~text
http://127.0.0.1:8000/katalog
~~~

Jika hanya ingin menjalankan server Rust tanpa Vite:

~~~bash
cargo run
~~~

Namun, untuk melihat perubahan CSS selama pengembangan, Vite harus berjalan. Karena itu, gunakan `npm run dev` ketika memverifikasi styling halaman.

### Hasil yang diharapkan

Halaman `/katalog` menampilkan:

- Navigasi dengan nama toko dari `APP_NAME`.
- Judul halaman **Katalog Produk**.
- Empat produk: Beras 5kg, Minyak Goreng 2L, Gula Pasir 1kg, dan Tepung Terigu 1kg.
- Harga masing-masing produk.
- Kartu produk dengan styling Tailwind CSS.

Route `/` tetap menampilkan halaman Welcome bawaan skeleton, kecuali kamu memilih menggantinya dengan redirect 302 atau 301 seperti bagian sebelumnya.

---

## 🧯 Masalah yang Sering Ditemui

### `unresolved import crate::http::handlers::products`

Penyebab paling umum adalah file `products.rs` belum dibuat atau modul belum dideklarasikan.

Periksa:

- File `src/http/handlers/products.rs` tersedia.
- `src/http/handlers/mod.rs` memiliki `pub mod products;`.
- `src/http/mod.rs` tetap mendeklarasikan `pub mod handlers;`.

### `the trait bound ProductPreview: Serialize is not satisfied`

Struct yang dikirim melalui `data!` belum memiliki derive `Serialize` atau salah satu field di dalamnya tidak dapat diserialisasi.

Pastikan ada:

~~~rust
use serde::Serialize;

#[derive(Serialize)]
struct ProductPreview {
    name: String,
    price: i64,
}
~~~

### Halaman mengembalikan 404

Periksa apakah `GET /katalog` sudah muncul pada:

~~~bash
laravel route:list
~~~

Pastikan route file web masih didaftarkan pada `src/app.rs` melalui `routing.web(routes::web::routes)`.

### Template tidak ditemukan

Nama view `products.index` harus cocok dengan file:

~~~text
resources/views/products/index.html
~~~

Untuk layout, gunakan nama `layouts.app` pada `extends`, bukan path file lengkap.

### Halaman gagal dirender karena variabel tidak ditemukan

MiniJinja akan melaporkan error jika template membaca variabel yang tidak diberikan. Pastikan handler mengirim semua variabel yang dipakai view, misalnya `title` dan `products`.

`app_name` dan `app_url` merupakan global bawaan MiniJinja Laravel Rust, sehingga tidak perlu dikirim manual.

### Link route gagal dirender

Pastikan string handler pada template sesuai dengan path yang ditampilkan oleh `laravel route:list`. Untuk contoh ini, gunakan `products::index`.

Jika satu handler dipasang pada beberapa URI berbeda, helper URL tidak dapat menentukan URI tunggal. Pertahankan satu URI kanonis untuk `products::index`.

### CSS tidak muncul

Periksa tiga hal:

1. `vite.config.ts` mendaftarkan `resources/css/app.css` sebagai input Vite.
2. Layout memanggil `vite("resources/css/app.css")`.
3. Vite sedang berjalan melalui `npm run dev` atau aset sudah dibuat dengan `npm run build`.

Jangan hanya memeriksa apakah file CSS ada. File tersebut juga harus diproses dan terdaftar sebagai entry point Vite.

---

## 🗓️ Perintah Harian (Bab 2)

Perintah yang digunakan pada bab ini:

~~~bash
cargo check
laravel route:list
npm run dev
~~~

Gunakan `laravel route:list` setiap kali menambah atau mengubah route. Perintah tersebut membantu memastikan URI dan handler yang didaftarkan sesuai dengan yang dipakai oleh template.

---

## ✅ Ringkasan Bab 2

Di akhir bab ini, proyek sudah:

- Memiliki handler `products::index` yang menyiapkan data statis dan mengembalikan `View`.
- Memiliki route `GET /katalog` yang terhubung ke handler tersebut.
- Memiliki layout `layouts.app` dan view `products.index`.
- Menggunakan MiniJinja untuk merender HTML.
- Menggunakan helper `route(...)` untuk membuat tautan berdasarkan handler.
- Menggunakan helper `vite(...)` untuk memuat entry point CSS.
- Memiliki empat produk contoh yang tampil di halaman katalog.

Aturan yang dipakai selanjutnya:

- **Satu handler, satu URI kanonis.** URL generator tidak dapat memilih jika handler yang sama menangani beberapa URI berbeda.
- **Data view harus dapat diserialisasi.** Struct kustom yang dikirim melalui `data!` perlu derive `Serialize`.
- **Nama view memakai dot notation.** Contoh `products.index` mengarah ke `resources/views/products/index.html`.
- **Template memakai nama handler untuk URL.** Contoh `route("products::index")`.
- **Redirect 302 dan 301 berbeda.** Gunakan `route.redirect` untuk 302 dan `route.permanent_redirect` untuk 301.
- **MiniJinja menyediakan global `app_name` dan `app_url`.** Keduanya berasal dari konfigurasi aplikasi.

Yang belum dibahas:

- Model `Product` dan database (Bab 3).
- Query database dan filter katalog (Bab 4).
- Autentikasi, session, dan role (Bab 5–6).
- Fitur kasir, gudang, dan pengelolaan toko (Bab 7–10).

Bab berikutnya, [`03-model-database-seeder.md`](./03-model-database-seeder.md), mengganti data statis `ProductPreview` dengan model `Product` yang tersimpan di database, lengkap dengan migration dan seeder.

---

###### [← Sebelumnya: 01 — Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Model, Database, & Seeder →](./03-model-database-seeder.md## 🎨 Layout — `resources/views/layouts/app.html`

Setiap halaman katalog akan menggunakan layout yang sama. Buat file `resources/views/layouts/app.html`:

~~~html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ title }} — {{ app_name }}</title>
    {{ vite("resources/css/app.css") }}
</head>
<body class="min-h-screen bg-slate-50 text-slate-900">
    <nav class="border-b bg-white">
        <div class="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
            <div class="flex items-center gap-6">
                <a href="{{ route("products::index") }}" class="text-lg font-bold text-slate-900">
                    {{ app_name }}
                </a>
                <a href="{{ route("products::index") }}" class="text-sm text-slate-600 hover:text-slate-900">
                    Katalog
                </a>
            </div>
        </div>
    </nav>

    <main class="mx-auto max-w-6xl px-6 py-8">
        {% block content %}{% endblock %}
    </main>
</body>
</html>
~~~

### 1. Global `app_name` berasal dari `APP_NAME`

Laravel Rust menyediakan global `app_name` dan `app_url` pada MiniJinja. Nilainya diambil dari konfigurasi aplikasi, sehingga layout dapat langsung menggunakan:

~~~html
{{ app_name }}
~~~

Kita tidak perlu mengirim `app_name` dari setiap handler. Jika suatu view memang perlu nama aplikasi yang berbeda, handler dapat mengirim nilai sendiri dengan key `app_name`; nilai lokal tersebut akan menggantikan global pada view itu.

### 2. Template inheritance memakai nama view

Perhatikan bahwa layout dipanggil sebagai:

~~~html
{% extends "layouts.app" %}
~~~

Bukan `layouts/app.html`. Seperti nama view di Rust, referensi template menggunakan dot notation dan tidak menyertakan ekstensi file.

### 3. Memuat Tailwind dengan helper Vite

Skeleton v0.4.0 menggunakan `resources/js/app.tsx` sebagai entry point Vite dan file tersebut mengimpor CSS:

~~~tsx
import '../css/app.css';
~~~

Untuk halaman MiniJinja pada tutorial ini, kita akan mendaftarkan file CSS sebagai entry point tersendiri. Dengan begitu, halaman katalog dapat memuat CSS tanpa harus menjalankan bootstrap React/Inertia.

Ubah bagian `laravel({ ... })` di `vite.config.ts` agar input-nya mencakup kedua entry point:

~~~ts
laravel({
    input: ['resources/js/app.tsx', 'resources/css/app.css'],
    refresh: ['resources/views/**'],
    detectTls: false,
}),
~~~

Pertahankan plugin dan konfigurasi lain dari skeleton. Jangan mengganti seluruh `vite.config.ts` hanya untuk mengubah daftar input.

Kemudian layout memanggil:

~~~html
{{ vite("resources/css/app.css") }}
~~~

Helper Vite menerima path entry point sebagai string. Pastikan path di template sama persis dengan salah satu entry point yang didaftarkan pada konfigurasi Vite.

### 4. Mengapa tidak memanggil `vite("resources/css/app.css")`?

Helper Vite menerima kumpulan entry point. Mengirim satu string secara langsung bukan bentuk contoh API yang digunakan dokumentasi framework. Gunakan daftar seperti `["resources/css/app.css"]` agar bentuk pemanggilannya eksplisit.

---

## 🖼️ View — `resources/views/products/index.html`

Buat file `resources/views/products/index.html`:

~~~html
{% extends "layouts.app" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3">
    {% for product in products %}
    <article class="rounded-lg border bg-white p-4">
        <h2 class="font-semibold">{{ product.name }}</h2>
        <p class="mt-1 text-slate-600">Rp {{ product.price }}</p>
    </article>
    {% endfor %}
</div>
{% endblock %}
~~~

### 1. `extends` dan `block`

Baris `{% extends "layouts.app" %}` menyatakan bahwa view katalog mewarisi layout. Isi blok `content` akan ditempatkan pada blok bernama sama di layout.

Dengan pola ini, navigasi, metadata dasar, dan struktur halaman tidak perlu ditulis ulang di setiap view.

### 2. Variabel template berasal dari data view

Handler mengirim `title` dan `products` melalui `data!`. MiniJinja kemudian dapat mengaksesnya dengan nama yang sama:

- `{{ title }}` menampilkan judul katalog.
- `products` menjadi kumpulan data yang dapat diiterasi.
- `product.name` dan `product.price` mengakses field dari setiap produk.

### 3. Loop `for`

MiniJinja menggunakan sintaks Jinja untuk iterasi:

~~~html
{% for product in products %}
    <h2>{{ product.name }}</h2>
{% endfor %}
~~~

Karena `products` merupakan `Vec<ProductPreview>` yang diserialisasi, setiap item tersedia sebagai object dengan field `name` dan `price`.

### 4. Output template di-escape secara otomatis

Nilai yang ditampilkan melalui `{{ ... }}` di-escape untuk HTML secara otomatis. Ini penting ketika data nantinya berasal dari input pengguna atau database.

Jangan menggunakan output HTML mentah untuk data yang tidak dipercaya. Untuk kebutuhan menampilkan markup tepercaya, framework menyediakan mekanisme khusus seperti `Html::raw` dan `View::with_html`; itu bukan kebutuhan katalog statis pada bab ini.

---

## 🚀 Menjalankan dan Verifikasi

Setelah handler, route, layout, dan view selesai dibuat, jalankan pemeriksaan kompilasi:

~~~bash
cargo check
~~~

Lalu periksa daftar route:

~~~bash
laravel route:list
~~~

Jika CLI global tidak tersedia, perintah aplikasi juga dapat dijalankan melalui Cargo:

~~~bash
cargo run -- route:list
~~~

Pastikan route `GET /katalog` mengarah ke handler `app::http::handlers::products::index`.

Untuk menjalankan server dan Vite secara bersamaan, gunakan script pengembangan skeleton:

~~~bash
npm run dev
~~~

Script tersebut menjalankan proses server, queue worker, dan Vite sesuai konfigurasi `package.json`. Buka:

~~~text
http://127.0.0.1:8000/katalog
~~~

Jika hanya ingin menjalankan server Rust tanpa Vite:

~~~bash
cargo run
~~~

Namun, untuk melihat perubahan CSS selama pengembangan, Vite harus berjalan. Karena itu, gunakan `npm run dev` ketika memverifikasi styling halaman.

### Hasil yang diharapkan

Halaman `/katalog` menampilkan:

- Navigasi dengan nama toko dari `APP_NAME`.
- Judul halaman **Katalog Produk**.
- Empat produk: Beras 5kg, Minyak Goreng 2L, Gula Pasir 1kg, dan Tepung Terigu 1kg.
- Harga masing-masing produk.
- Kartu produk dengan styling Tailwind CSS.

Route `/` tetap menampilkan halaman Welcome bawaan skeleton, kecuali kamu memilih menggantinya dengan redirect 302 atau 301 seperti bagian sebelumnya.

---

## 🧯 Masalah yang Sering Ditemui

### `unresolved import crate::http::handlers::products`

Penyebab paling umum adalah file `products.rs` belum dibuat atau modul belum dideklarasikan.

Periksa:

- File `src/http/handlers/products.rs` tersedia.
- `src/http/handlers/mod.rs` memiliki `pub mod products;`.
- `src/http/mod.rs` tetap mendeklarasikan `pub mod handlers;`.

### `the trait bound ProductPreview: Serialize is not satisfied`

Struct yang dikirim melalui `data!` belum memiliki derive `Serialize` atau salah satu field di dalamnya tidak dapat diserialisasi.

Pastikan ada:

~~~rust
use serde::Serialize;

#[derive(Serialize)]
struct ProductPreview {
    name: String,
    price: i64,
}
~~~

### Halaman mengembalikan 404

Periksa apakah `GET /katalog` sudah muncul pada:

~~~bash
laravel route:list
~~~

Pastikan route file web masih didaftarkan pada `src/app.rs` melalui `routing.web(routes::web::routes)`.

### Template tidak ditemukan

Nama view `products.index` harus cocok dengan file:

~~~text
resources/views/products/index.html
~~~

Untuk layout, gunakan nama `layouts.app` pada `extends`, bukan path file lengkap.

### Halaman gagal dirender karena variabel tidak ditemukan

MiniJinja akan melaporkan error jika template membaca variabel yang tidak diberikan. Pastikan handler mengirim semua variabel yang dipakai view, misalnya `title` dan `products`.

`app_name` dan `app_url` merupakan global bawaan MiniJinja Laravel Rust, sehingga tidak perlu dikirim manual.

### Link route gagal dirender

Pastikan string handler pada template sesuai dengan path yang ditampilkan oleh `laravel route:list`. Untuk contoh ini, gunakan `products::index`.

Jika satu handler dipasang pada beberapa URI berbeda, helper URL tidak dapat menentukan URI tunggal. Pertahankan satu URI kanonis untuk `products::index`.

### CSS tidak muncul

Periksa tiga hal:

1. `vite.config.ts` mendaftarkan `resources/css/app.css` sebagai input Vite.
2. Layout memanggil `vite("resources/css/app.css")`.
3. Vite sedang berjalan melalui `npm run dev` atau aset sudah dibuat dengan `npm run build`.

Jangan hanya memeriksa apakah file CSS ada. File tersebut juga harus diproses dan terdaftar sebagai entry point Vite.

---

## 🗓️ Perintah Harian (Bab 2)

Perintah yang digunakan pada bab ini:

~~~bash
cargo check
laravel route:list
npm run dev
~~~

Gunakan `laravel route:list` setiap kali menambah atau mengubah route. Perintah tersebut membantu memastikan URI dan handler yang didaftarkan sesuai dengan yang dipakai oleh template.

---

## ✅ Ringkasan Bab 2

Di akhir bab ini, proyek sudah:

- Memiliki handler `products::index` yang menyiapkan data statis dan mengembalikan `View`.
- Memiliki route `GET /katalog` yang terhubung ke handler tersebut.
- Memiliki layout `layouts.app` dan view `products.index`.
- Menggunakan MiniJinja untuk merender HTML.
- Menggunakan helper `route(...)` untuk membuat tautan berdasarkan handler.
- Menggunakan helper `vite(...)` untuk memuat entry point CSS.
- Memiliki empat produk contoh yang tampil di halaman katalog.

Aturan yang dipakai selanjutnya:

- **Satu handler, satu URI kanonis.** URL generator tidak dapat memilih jika handler yang sama menangani beberapa URI berbeda.
- **Data view harus dapat diserialisasi.** Struct kustom yang dikirim melalui `data!` perlu derive `Serialize`.
- **Nama view memakai dot notation.** Contoh `products.index` mengarah ke `resources/views/products/index.html`.
- **Template memakai nama handler untuk URL.** Contoh `route("products::index")`.
- **Redirect 302 dan 301 berbeda.** Gunakan `route.redirect` untuk 302 dan `route.permanent_redirect` untuk 301.
- **MiniJinja menyediakan global `app_name` dan `app_url`.** Keduanya berasal dari konfigurasi aplikasi.

Yang belum dibahas:

- Model `Product` dan database (Bab 3).
- Query database dan filter katalog (Bab 4).
- Autentikasi, session, dan role (Bab 5–6).
- Fitur kasir, gudang, dan pengelolaan toko (Bab 7–10).

Bab berikutnya, [`03-model-database-seeder.md`](./03-model-database-seeder.md), mengganti data statis `ProductPreview` dengan model `Product` yang tersimpan di database, lengkap dengan migration dan seeder.

---

###### [← Sebelumnya: 01 — Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Model, Database, & Seeder →](./03-model-database-seeder.md)