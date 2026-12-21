###### [← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, & Query →](./03-database-model-query.md)
---

# Routing, Handler, & View MiniJinja

Dokumentasi pribadi untuk membuat rute (*routing*), menulis fungsi *handler* (padanan Controller di Laravel PHP), serta merender tampilan HTML menggunakan **MiniJinja** sambil mengirim data ke dalamnya.

## Daftar Isi Halaman Ini
- [1. Persiapan MiniJinja di Cargo.toml](#1-persiapan-minijinja-di-cargotoml)
- [2. Alur Kerja Modul di Laravel Rust](#2-alur-kerja-modul-di-laravel-rust)
- [3. Membuat Handler](#3-membuat-handler)
- [4. Mendefinisikan Route](#4-mendefinisikan-route)
- [5. Membuat Template View MiniJinja](#5-membuat-template-view-minijinja)
- [6. Perbandingan Cepat: Blade vs MiniJinja](#6-perbandingan-cepat-blade-vs-minijinja)


---

## 1. Persiapan MiniJinja di `Cargo.toml`

Sebelum menggunakan templating MiniJinja (server-side rendering), pastikan *feature* `"views"` sudah diaktifkan pada dependensi `laravel-rust` di dalam `Cargo.toml`:

```toml
[dependencies]
laravel-rust = { version = "0.4", features = ["database-sqlite", "redis", "sqs", "views"] }
```

> **Catatan:** Jika masih menggunakan `"database-postgres"`, cukup tambahkan `"views"` ke dalam daftar *features*-nya.

---

## 2. Alur Kerja Modul di Laravel Rust

Berbeda dengan PHP yang otomatis memuat file baru, di Rust setiap file yang dibuat wajib didaftarkan ke dalam pohon modul (`mod`) agar ikut dikompilasi:

```text
src/
├── lib.rs                      # 1. Daftarkan modul utama (misal: pub mod http;)
├── app.rs                      # 2. Daftarkan file routes ke dalam konfigurasi aplikasi
├── routes/
│   ├── mod.rs                  # 3. Export modul route (pub mod web;)
│   └── web.rs                  # 4. Definisi endpoint URL dan pemanggilan handler
└── http/
    ├── mod.rs                  # 5. Export modul handlers (pub mod handlers;)
    └── handlers/
        ├── mod.rs              # 6. Export file handler (pub mod home_handler;)
        └── home_handler.rs     # 7. Fungsi async yang memproses request & mengembalikan response
```

---

## 3. Membuat Handler 

Di Laravel Rust, *Controller* digantikan oleh fungsi `async` di dalam folder `src/http/handlers/`.

### Langkah 1: Buat file handler baru
Contoh membuat file `src/http/handlers/home_handler.rs`:

```rust
use laravel::http::{Request, Response, View};
use serde::Serialize;

// Struct untuk menampung data yang akan dikirim ke template MiniJinja
// Wajib memiliki derive `Serialize` agar bisa dibaca oleh MiniJinja
#[derive(Serialize)]
struct Produk {
    nama: String,
    harga: u64,
}

#[derive(Serialize)]
struct HomePageData {
    judul: String,
    nama_user: String,
    is_admin: bool,
    daftar_produk: Vec<Produk>,
}

// 1. Handler dasar mengembalikan View tanpa data
pub async fn index(_req: Request) -> Response {
    View::render("home", ())
}

// 2. Handler yang mengirim data ke View MiniJinja
pub async fn katalog(_req: Request) -> Response {
    let data = HomePageData {
        judul: "Katalog Produk".to_string(),
        nama_user: "Budi".to_string(),
        is_admin: true,
        daftar_produk: vec![
            Produk { nama: "Keyboard Mechanical".to_string(), harga: 750000 },
            Produk { nama: "Mouse Wireless".to_string(), harga: 350000 },
        ],
    };

    View::render("katalog", data)
}

// 3. Handler dengan parameter dinamis dari URL (misal: /produk/{id})
pub async fn detail(req: Request) -> Response {
    let id: String = req.param("id").unwrap_or_default();

    View::render("detail", serde_json::json!({
        "id_produk": id
    }))
}
```

### Langkah 2: Daftarkan handler di `mod.rs`
Buka `src/http/handlers/mod.rs` dan ekspor file yang baru dibuat:

```rust
pub mod home_handler;
```

Pastikan juga `src/http/mod.rs` mengekspor `handlers`:

```rust
pub mod handlers;
pub mod middleware;
```

---

## 4. Mendefinisikan Route

Setelah *handler* siap, hubungkan URL dengan fungsi *handler* tersebut di dalam `src/routes/web.rs`.

### Contoh `src/routes/web.rs`

```rust
use laravel::routing::Router;
use crate::http::handlers::home_handler;

pub fn routes(router: &mut Router) {
    // Route GET sederhana
    router.get("/", home_handler::index);

    // Route GET dengan pengiriman data ke view
    router.get("/katalog", home_handler::katalog);

    // Route GET dengan parameter dinamis
    router.get("/produk/{id}", home_handler::detail);

    // Contoh route POST (untuk form submit)
    // router.post("/produk", home_handler::store);

    // Grouping route dengan prefix
    router.group("/admin", |group| {
        group.get("/dashboard", home_handler::katalog);
    });
}
```

### Memeriksa Daftar Route yang Aktif
Gunakan perintah CLI berikut untuk memastikan seluruh route sudah terbaca dengan benar:

```bash
laravel route:list
```

---

## 5. Membuat Template View MiniJinja

Secara default, `View::render("katalog", data)` akan mencari file `resources/views/katalog.html`. Sintaks MiniJinja sangat mirip dengan **Blade** (Laravel) maupun **Twig/Jinja2**.

### Langkah 1: Buat Master Layout (`resources/views/layouts/app.html`)

```html
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}Aplikasi Laravel Rust{% endblock %}</title>
</head>
<body>
    <nav>
        <a href="/">Home</a> |
        <a href="/katalog">Katalog</a>
    </nav>

    <main>
        {% block content %}{% endblock %}
    </main>
</body>
</html>
```

### Langkah 2: Buat Halaman View (`resources/views/katalog.html`)
Gunakan `{% extends %}` untuk mewarisi layout utama dan tampilkan data yang dikirim dari *handler*:

```html
{% extends "layouts/app.html" %}

{% block title %}{{ judul }}{% endblock %}

{% block content %}
    <h1>{{ judul }}</h1>
    <p>Halo, <strong>{{ nama_user }}</strong>!</p>

    {# Contoh pengkondisian (if / else) #}
    {% if is_admin %}
        <p><em>Status: Anda login sebagai Administrator.</em></p>
    {% else %}
        <p>Status: Pengguna Biasa.</p>
    {% endif %}

    {# Contoh perulangan (for loop) #}
    <h2>Daftar Barang</h2>
    {% if daftar_produk | length > 0 %}
        <ul>
            {% for item in daftar_produk %}
                <li>{{ loop.index }}. {{ item.nama }} - Rp {{ item.harga }}</li>
            {% endfor %}
        </ul>
    {% else %}
        <p>Belum ada produk tersedia.</p>
    {% endif %}
{% endblock %}
```

---

## 6. Perbandingan Cepat: Blade vs MiniJinja 

| Fitur | Laravel PHP (Blade) | Laravel Rust (MiniJinja) |
| :--- | :--- | :--- |
| Ekstensi file | `.blade.php` | `.html` |
| Cetak variabel | `{{ $nama }}` | `{{ nama }}` |
| Mewarisi layout | `@extends('layouts.app')` | `{% extends "layouts/app.html" %}` |
| Bagian konten | `@section('content') ... @endsection` | `{% block content %} ... {% endblock %}` |
| Pengkondisian | `@if($kondisi) ... @endif` | `{% if kondisi %} ... {% endif %}` |
| Perulangan | `@foreach($items as $item) ... @endforeach` | `{% for item in items %} ... {% endfor %}` |
| Komentar | `{{-- komentar --}}` | `{# komentar #}` |

---
[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, & Query →](./03-database-model-query.md)