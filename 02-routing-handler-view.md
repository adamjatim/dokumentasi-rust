# Bab 02 — Routing, Handler, & View
###### [← Sebelumnya: 01 — Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Model, Database, & Seeder →](./03-model-database-seeder.md)

---

## 🎯 Konteks

Di akhir Bab 1, proyek sudah bisa dikompilasi dan server sudah hidup — tapi belum ada satu pun halaman yang bisa dibuka. Semua request akan mengembalikan 404, karena belum ada route yang terdaftar.

Bab ini mengisi fondasi itu: **satu route, satu handler, satu view**. Targetnya konkret — halaman `/katalog` bisa dibuka di browser dan menampilkan daftar barang. Datanya masih statis (hardcoded di handler), karena database baru masuk di Bab 3. Tapi halaman **benar-benar hidup**: request masuk, handler jalan, template dirender, HTML keluar.

Setelah bab ini selesai, kamu punya siklus lengkap `request → handler → view → response`. Bab-bab berikutnya tinggal mengganti sumber data dan menambah handler baru di atas pola yang sama.

---

## 🧩 Handler Pertama — `src/http/handlers/products.rs`

Buat file baru di `src/http/handlers/products.rs`. Isinya:

```rust
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

#[derive(Serialize)]
struct ProductPreview {
    name: String,
    price: i64,
}

pub async fn index() -> laravel::Result<View> {
    let products = vec![
        ProductPreview { name: "Beras 5kg".into(), price: 65_000 },
        ProductPreview { name: "Minyak Goreng 2L".into(), price: 32_000 },
        ProductPreview { name: "Gula Pasir 1kg".into(), price: 18_000 },
        ProductPreview { name: "Tepung Terigu 1kg".into(), price: 12_000 },
    ];

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        app_name => "Toko Grosir",
        products,
    }))
}
```
> **Catatan:** `app_name` dikirim dari handler supaya bisa dipakai di layout. Ini memang repetitif — setiap handler harus mengirimnya sendiri. Di Bab 6 kita akan share `app_name` secara global lewat middleware supaya tidak perlu dikirim berulang.

Beberapa hal penting yang perlu kamu perhatikan di sini:

### 1. Return type adalah `laravel::Result<View>`

Handler tidak mengembalikan `String` atau `Response` mentah. Ia mengembalikan **`View`** — objek yang mewakili template yang akan dirender. Framework yang akan mengubahnya menjadi `Response` HTTP.

`laravel::Result<T>` adalah alias generik seperti `Result<T, E>` di Rust standar. **Harus selalu diberi tipe `Ok`-nya.** Menulis `laravel::Result` tanpa parameter akan gagal kompilasi — ini salah satu error yang paling sering muncul saat pertama kali menulis handler.

### 2. `view(...)` menerima nama template

`view("products.index", ...)` artinya framework akan mencari file di `resources/views/products/index.html`. Tanda titik adalah pemisah direktori. Ini konvensi yang sama seperti Laravel PHP, jadi kalau nanti ada `admin/products/create`, file-nya ada di `resources/views/admin/products/create.html`.

### 3. `data!` adalah makro untuk data template

Makro `data!` menerima pasangan `key => value`. Semua nilai yang dimasukkan ke sini **harus bisa di-serialize ke JSON**, karena MiniJinja menerima data dalam bentuk JSON. Itulah sebabnya `ProductPreview` perlu `#[derive(Serialize)]`.

> **Aturan penting:** apa pun yang dikirim ke `data!` harus mengimplementasikan `serde::Serialize`. Struct kustom perlu `#[derive(Serialize)]`. Tipe primitif (`String`, `i64`, `bool`, `Vec<T>`, `Option<T>`) sudah otomatis punya `Serialize`.

### 4. Data masih statis

`products` di sini adalah `Vec<ProductPreview>` yang dibuat langsung di handler. Ini **disengaja** untuk Bab 2. Di Bab 3, setelah model `Product` ada dan database terisi, baris `let products = vec![...]` akan diganti dengan query:

```rust
let products = Product::query().get().await?;
```

Struktur handler-nya **tidak berubah** — hanya sumber datanya. Itu yang membuat siklus di Bab 2 penting untuk dikunci lebih dulu.

---

## 🧩 Daftarkan Handler di `src/http/handlers/mod.rs`

File handler sudah ada, tapi belum dikompilasi sampai modulnya dideklarasikan. Ubah `src/http/handlers/mod.rs` dari kosong menjadi:

```rust
pub mod products;
```

Aturan yang berlaku: **`pub mod X;` hanya boleh ada jika `X.rs` atau `X/mod.rs` benar-benar ada**. Mendeklarasikan modul tanpa file akan gagal kompilasi. Ini sebabnya di Bab 1 file ini sengaja dibiarkan kosong — handler dan route ditambahkan bersamaan, bukan belakangan.

---

## 🧩 Route Pertama — `src/routes/web.rs`

Sekarang daftarkan handler ke route. Ubah `src/routes/web.rs` dari kosong menjadi:

```rust
use laravel::prelude::*;

use crate::http::handlers::products;

pub fn routes(route: &mut Router) {
    route.get("/katalog", products::index);
}
```

Perhatikan perubahan kecil dari Bab 1: parameter sekarang `route`, bukan `_route`. Underscore di Bab 1 dipakai karena parameter belum dipakai — tanpa itu, compiler akan memberi warning `unused_variables`. Sekarang parameter benar-benar dipakai, jadi underscore-nya dihapus.

### 1. Fungsi `routes` dipanggil dari `src/main.rs`

`src/main.rs` yang ditulis di Bab 1 memanggil:

```rust
.routes(crate::routes::web::routes)
```

Framework akan memanggil fungsi ini saat boot untuk mendaftarkan semua route. Fungsi ini **dipanggil sekali**, bukan per request. Semua route yang ingin didaftarkan masuk ke dalam badan fungsi ini.

### 2. Nama route terbentuk otomatis

Route `route.get("/katalog", products::index)` otomatis mendapat nama **`products::index`** — gabungan modul (`products`) dan nama fungsi (`index`). Nama inilah yang dipakai di template lewat helper `{{ route('products::index') }}` untuk menghasilkan URL `/katalog`.

Ini penting untuk diingat: **mengubah nama fungsi akan mengubah nama route**, dan helper `route(...)` di template harus ikut disesuaikan. Kalau tidak, error baru muncul saat view dirender (bukan saat kompilasi) — jadi lebih baik konsisten sejak awal.

### 3. Aturan: satu handler, satu URI

Setiap handler hanya boleh dipasang ke **satu URI**. Jika kamu menulis:

```rust
route.get("/", products::index);
route.get("/katalog", products::index);   // ← salah
```

maka `route('products::index')` akan ambigu — ia tidak tahu harus mengembalikan `/` atau `/katalog`. Error baru muncul **saat view dirender**, bukan saat kompilasi. Pesan errornya kira-kira:

```
invalid operation: `app::http::handlers::products::index` handles more than one route
```

### 4. Solusi untuk URI alias: `route.redirect`

Kalau ingin `/` juga menampilkan katalog, jangan daftarkan handler dua kali. Gunakan redirect:

```rust
pub fn routes(route: &mut Router) {
    route.redirect("/", "/katalog");
    route.get("/katalog", products::index);
}
```

`route.redirect` menghasilkan **301 Moved Permanently** secara default. Kalau ingin 302 (sementara), framework biasanya punya `route.temporary_redirect` atau method serupa. Di base, `route.redirect` sudah cukup.

Sekarang `products::index` hanya terpasang ke satu URI, dan `route('products::index')` di template tidak ambigu lagi.

---

## 🎨 Layout — `resources/views/layouts/app.html`

Semua halaman akan berbagi layout dasar (navigasi, styling, footer). Buat file `resources/views/layouts/app.html`:

```html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title><title>{{ title }} — {{ app_name }}</title></title>
    {{ vite("resources/css/app.css") }}
</head>
<body class="min-h-screen bg-slate-50 text-slate-900">
    <nav class="border-b bg-white">
        <div class="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
            <div class="flex items-center gap-6">
                <a href="{{ route('products::index') }}" class="text-lg font-bold text-slate-900">
                    {{ app_name }}
                </a>
                <a href="{{ route('products::index') }}" class="text-sm text-slate-600 hover:text-slate-900">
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
```

Beberapa hal yang perlu dijelaskan:

### 1. `{{ app_name }}` berasal dari `.env`

`APP_NAME` di `.env` yang diisi di Bab 1 (`APP_NAME="Toko Grosir"`) dibaca oleh framework dan tersedia di template sebagai `app_name`. Kalau kosong, judul halaman akan kosong atau menampilkan `APP_NAME` literal — jadi pastikan sudah terisi.

### 2. `{{ vite("resources/css/app.css") }}` memuat CSS

Helper `vite(...)` menghasilkan tag `<link rel="stylesheet">` (atau `<script>` untuk JS) dengan URL yang benar, termasuk cache busting di produksi. Ini yang menghubungkan Tailwind CSS v4 yang sudah dikonfigurasi di Bab 1 ke halaman.

### 3. `{{ route('products::index') }}` menghasilkan URL

Helper `route(...)` menerima **nama route** (bukan path) dan mengembalikan URL-nya. Di sini hasilnya `/katalog`. Helper ini penting karena kalau suatu saat URL diubah (misal dari `/katalog` menjadi `/produk`), kamu hanya perlu mengubah satu baris di `routes/web.rs` — semua tautan di template ikut menyesuaikan otomatis.

### 4. `{% block content %}{% endblock %}` adalah placeholder

Ini sintaks MiniJinja untuk template inheritance. Halaman anak (seperti `products/index.html`) akan mengisi blok ini dengan kontennya sendiri.

---

## 🖼️ View — `resources/views/products/index.html`

Buat file `resources/views/products/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3">
    {% for product in products %}
    <div class="rounded-lg border bg-white p-4">
        <h2 class="font-semibold">{{ product.name }}</h2>
        <p class="mt-1 text-slate-600">Rp {{ product.price }}</p>
    </div>
    {% endfor %}
</div>
{% endblock %}
```

Beberapa hal:

### 1. `{% extends "layouts/app.html" %}`

Baris ini menyatakan bahwa template ini **mewarisi** layout `app.html`. Semua konten di dalam `{% block content %}` akan diisikan ke `{% block content %}` milik layout. Ini yang membuat navigasi dan styling konsisten di semua halaman tanpa duplikasi.

### 2. `{{ title }}` dan `{{ products }}` berasal dari `data!`

Semua yang dikirim lewat `data!` di handler tersedia di template dengan nama yang sama. `title` menjadi `{{ title }}`, `products` menjadi `{{ products }}`.

### 3. Iterasi `{% for product in products %}`

MiniJinja bisa mengiterasi `Vec` yang di-serialize menjadi array JSON. Setiap item adalah object dengan field `name` dan `price`, sesuai struct `ProductPreview`.

### 4. Akses `product.name` dan `product.price`

Di template, akses field struct memakai titik (`.`) — sama seperti di Rust. Kalau struct-nya `ProductPreview { name, price }`, maka di template jadi `{{ product.name }}` dan `{{ product.price }}`.

---

## 🚀 Menjalankan dan Verifikasi

Setelah semua file di atas ada, jalankan:

```bash
cargo check
```

Kalau lolos, lanjut:

```bash
cargo run
```

Buka `http://localhost:8000/katalog` di browser. Yang seharusnya terlihat:

- Navigasi dengan nama toko (`Toko Grosir`) dan tautan `Katalog`.
- Judul `Katalog Produk`.
- Empat kartu produk: Beras 5kg, Minyak Goreng 2L, Gula Pasir 1kg, Tepung Terigu 1kg — masing-masing dengan harga.
- Styling Tailwind aktif: kartu berwarna putih, sudut membulat, teks abu-abu, layout grid.

Buka `http://localhost:8000/` — kalau kamu menambahkan `route.redirect("/", "/katalog")`, browser akan langsung diarahkan ke `/katalog`. Kalau tidak, akan mengembalikan 404. Keduanya valid.

### Kalau halaman tidak tampil seperti yang diharapkan

Beberapa gejala umum dan penyebabnya, langsung dari setup ini:

- **404 di `/katalog`** → route belum terdaftar. Cek `laravel route:list` apakah `GET /katalog → products::index` muncul.
- **Template tidak ditemukan** → path `view("products.index", ...)` tidak cocok dengan lokasi file. Pastikan file ada di `resources/views/products/index.html`.
- **`the trait bound ProductPreview: Serialize is not satisfied`** → lupa `#[derive(Serialize)]`. Ini terjadi pada **struct apa pun** yang dikirim ke `data!`, bukan hanya `ProductPreview`.
- **CSS tidak aktif** → `{{ vite("resources/css/app.css") }}` belum dipakai di layout, atau `vite.config.ts` belum mendaftarkan `resources/css/app.css` di `input`. Cek ulang setup Tailwind di Bab 1.
- **`handles more than one route`** → satu handler dipasang ke dua URI. Hapus salah satu, ganti dengan `route.redirect`.

---

## 🗓️ Perintah Harian (Bab 2)

Selain perintah dari Bab 1:

```bash
laravel route:list     # lihat semua route terdaftar (harusnya sudah ada /katalog)
```

Perintah ini penting setiap kali menambah route baru — membantu memastikan route benar-benar terdaftar, tidak ambigu, dan nama handler sesuai dengan yang dipakai di template.

---

## ✅ Ringkasan Bab 2

Di akhir bab ini, proyek sudah:

- Punya handler pertama `products::index` yang mengembalikan `View`.
- Punya route `/katalog` yang mengarah ke handler tersebut.
- Punya layout `layouts/app.html` yang dipakai bersama.
- Punya view `products/index.html` dengan iterasi `{% for %}`.
- Bisa diakses di browser di `http://localhost:8000/katalog` dengan data statis 4 produk.

Aturan yang sudah berlaku dan akan terus dipakai:

- **Satu handler, satu URI.** URI alias memakai `route.redirect`.
- **Semua nilai di `data!` harus `Serialize`.** Struct kustom perlu `#[derive(Serialize)]`.
- **Nama route berasal dari `modul::fungsi`.** Mengubah nama fungsi berarti mengubah nama route di template.
- **Return type handler adalah `laravel::Result<View>`** (atau `laravel::Result<Response>` untuk yang mengembalikan response mentah). Jangan pernah `laravel::Result` tanpa parameter.

Yang **belum** ada dan akan muncul di bab berikutnya:

- Model `Product` dan database (Bab 3) — data statis di handler diganti dengan query.
- `Query<ProductFilters>`, `#[derive(Serialize)]` pada struct query, validasi input (Bab 4).
- Auth, login, session, role (Bab 5–6).
- Handler untuk admin, member, kasir, gudang (Bab 7–10).

Bab berikutnya, [`03-model-database-seeder.md`](./03-model-database-seeder.md), mengganti data statis `ProductPreview` dengan model `Product` yang benar-benar tersimpan di database, lengkap dengan migration dan seeder barang contoh.

---
###### [← Sebelumnya: 01 — Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Model, Database, & Seeder →](./03-model-database-seeder.md)