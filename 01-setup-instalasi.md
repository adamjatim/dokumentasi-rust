# Bab 01 — Setup & Instalasi
###### [← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & View →](./02-routing-handler-view.md)

---

## 🎯 Konteks

Sebelum ada katalog, sebelum ada login, sebelum ada kasir — ada satu hal yang harus beres dulu: **proyek yang bisa dijalankan**. Bab ini adalah tentang membuat fondasi itu, tanpa menyentuh fitur apa pun.

Target di akhir bab ini sederhana: **`cargo check` lolos, `cargo run` berhasil, dan server hidup di `http://localhost:8000`**. Tidak ada model, tidak ada auth, tidak ada role, bahkan belum ada handler. Semua itu menyusul di bab berikutnya. Yang penting di sini adalah semua prasyarat terpasang, struktur direktori benar, `.env` terisi, dan tidak ada modul yang disiapkan sebelum waktunya.

> **Catatan penting:** Bab ini sengaja **tidak** membuat folder `actions/`, `events/`, `listeners/`, `jobs/`, atau `workflows/`. Folder-folder itu baru dibuat ketika fiturnya benar-benar dipakai, karena folder kosong hanya menjadi kode mati yang membingungkan saat dibaca ulang.

> **Catatan pembaca:** Semua perintah shell di bab ini ditulis untuk **Git Bash** (Linux/macOS) atau **PowerShell** (Windows). Jika memakai CMD, gunakan `copy` sebagai ganti `cp`, dan `mkdir` tanpa `-p`. Alternatif PowerShell disertakan di bagian yang relevan.

---

## 🔧 Prasyarat

Pastikan semua ini sudah terpasang sebelum mulai. Bab ini memuat perintah untuk Linux dan Windows sekaligus — pilih sesuai sistem operasi yang dipakai.

### Git

Dibutuhkan untuk Git Bash di Windows dan untuk mengelola riwayat proyek.

- **Linux:**
  ```bash
  sudo apt update && sudo apt install git
  git config --global user.name "Your Name"
  git config --global user.email "you@example.com"
  ```
- **Windows:** Unduh dan pasang melalui [Git for Windows](https://git-scm.com/install/windows).

### Rust (stable)

- **Linux / macOS:**
  ```bash
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
  source "$HOME/.cargo/env"
  ```
- **Windows:** unduh installer dari [rustup.rs](https://rustup.rs), lalu pastikan `%USERPROFILE%\.cargo\bin` ada di `Path` sistem.

Verifikasi setelah pemasangan:

```bash
cargo --version
rustc --version
rustup update
```

### C compiler

Dibutuhkan beberapa dependensi native.

- **Linux:** `sudo apt update && sudo apt install build-essential`
- **macOS:** `xcode-select --install`
- **Windows:** pasang `gcc` melalui [MSYS2](https://www.msys2.org/):
  ```bash
  pacman -S mingw-w64-ucrt-x86_64-gcc
  ```
  Lalu tambahkan `C:\msys64\ucrt64\bin` ke `Path` sistem.

### Node.js (versi LTS)

Dibutuhkan untuk Tailwind CSS v4 via Vite.

- **Linux (via nvm):**
  ```bash
  curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.42.0/install.sh | bash
  source ~/.bashrc
  nvm install --lts
  ```
- **Windows:** unduh installer `.msi` dari [Node.js](https://nodejs.org/en/download).

### Laravel CLI untuk Rust

Instalasi melalui Cargo:

```bash
cargo install laravel-cli
```

Pastikan `%USERPROFILE%\.cargo\bin` (Windows) atau `~/.cargo/bin` (Linux/macOS) sudah ada di `Path`. Jika CLI `laravel` belum terpasang, perintah aplikasi tetap dapat dijalankan melalui `cargo run -- <command>`.

> **Catatan:** `curl ... https://laravel.com/install.sh` adalah installer Laravel **PHP**, bukan Rust. Jangan dipakai di proyek ini.

### Database

- **SQLite** — cukup untuk memulai, tidak perlu server database terpisah. **Ini yang dipakai di bab ini.**
- **PostgreSQL** — jika ingin mendekati produksi. Bagian cara pakainya disertakan di akhir bab.

Kalau salah satu prasyarat belum ada, pasang dulu sebelum lanjut. Error `linker not found` atau `cannot find npm` biasanya berasal dari prasyarat yang terlewat, bukan dari kode.

---

## 🆕 Membuat Proyek

Dari direktori kerja, jalankan:

```bash
laravel new toko-grosir --rust
cd toko-grosir
```

> Jika flag `--rust` tidak dikenali oleh versi CLI yang terpasang, periksa `laravel --help`. Beberapa versi CLI memakai perintah terpisah `laravel-rust new toko-grosir`.

Perintah ini membuat struktur proyek dasar Laravel for Rust: `Cargo.toml`, `src/`, `resources/`, `.env.example`, dan beberapa file konfigurasi lain.

Setelah proyek dibuat, **jangan langsung menambahkan dependensi**. Kita mulai dari yang paling minimal dulu.

---

## 🎨 Setup Tailwind CSS v4 dengan Vite untuk MiniJinja

1. Pastikan file `resources/css/app.css` menggunakan Tailwind CSS v4:

   ```css
   @import "tailwindcss";
   ```

   Konfigurasi tema kustom cukup ditulis di `resources/css/app.css` memakai `@theme` — tidak perlu membuat `tailwind.config.js`.

2. Daftarkan `resources/css/app.css` di `input` pada `vite.config.ts` agar helper `{{ vite("resources/css/app.css") }}` dapat dimuat langsung oleh layout MiniJinja:

   ```ts
   // vite.config.ts
   input: ['resources/css/app.css', 'resources/js/app.tsx'],
   ```

> **Catatan Fitur Cargo:** Rendering template MiniJinja (`laravel::view::View` & fungsi `view(...)`) sudah tersedia pada `laravel-rust` v0.4. Untuk driver database/queue/storage opsional (`database-postgres`, `database-sqlite`, `database-mysql`, `redis`, `sqs`, `s3`, `ses`, `reverb`, `search`, `opentelemetry`), selalu cek `Cargo.toml`.

---

## 📦 `Cargo.toml` Minimal

Untuk base, dependensi yang benar-benar dipakai hanya ini:

```toml
[dependencies]
laravel-rust = { version = "0.4", features = ["database-sqlite"] }
```

Ganti dengan `database-postgres` jika menggunakan PostgreSQL:

```toml
[dependencies]
laravel-rust = { version = "0.4", features = ["database-postgres"] }
```

Yang **belum** dimasukkan di sini — dan memang belum perlu:

- `redis` dan `sqs` — fitur queue. Baru relevan saat Bab 6 kalau memang ada proses async.
- `thiserror` — baru dipakai kalau ada error domain kustom. Di base, error cukup ditangani dengan `laravel::abort!`.
- Crate upload gambar — baru relevan di Bab 8.

Menambahkan dependensi yang belum dipakai hanya memperlambat kompilasi dan menambah error `unused dependency` yang tidak perlu. Prinsipnya: **tambahkan saat fiturnya benar-benar dipakai**, bukan sebelum.

---

## ⚙️ Konfigurasi `.env`

Salin `.env.example` menjadi `.env`:

- **Git Bash / Linux / macOS:**
  ```bash
  cp .env.example .env
  ```
- **PowerShell (Windows):**
  ```powershell
  Copy-Item .env.example .env
  ```

Isi minimal yang wajib ada di `.env`:

```env
APP_NAME="Toko Grosir"
APP_URL=http://localhost:8000
APP_KEY=
DB_CONNECTION=sqlite
DATABASE_URL=sqlite://storage/app/database.sqlite?mode=rwc
```

### `APP_NAME` dan `APP_URL`

`APP_NAME` dipakai di layout `resources/views/layouts/app.html` sebagai `{{ app_name }}`. Kalau kosong, template akan menampilkan string kosong atau gagal render. `APP_URL` dipakai saat membuat URL absolut.

### `APP_KEY`

`APP_KEY` dipakai untuk session dan CSRF. **Tidak boleh kosong.** Kalau proyek dibuat lewat `laravel new`, biasanya sudah terisi otomatis. Kalau belum, generate dengan:

```bash
laravel key:generate
```

Kalau `APP_KEY` kosong, gejalanya bukan error kompilasi, melainkan error saat runtime ketika session mulai dipakai (biasanya di Bab 5 saat login). Jadi lebih baik bereskan sekarang.

### `DATABASE_URL`

Untuk SQLite, arahkan ke file **`storage/app/database.sqlite`** — ini konvensi Laravel dan sudah dipakai oleh `laravel new`. Pastikan folder dan file-nya ada:

- **Git Bash / Linux / macOS:**
  ```bash
  mkdir -p storage/app
  touch storage/app/database.sqlite
  ```
- **PowerShell (Windows):**
  ```powershell
  New-Item -ItemType Directory -Force storage/app
  New-Item -ItemType File storage/app/database.sqlite
  ```

> **Penting:** path database harus konsisten di `.env`, perintah `mkdir`/`touch`, dan struktur direktori. Jangan campur `database/database.sqlite` dengan `storage/app/database.sqlite` — itu akan memicu error `unable to open database file` saat runtime.

### Jika memakai PostgreSQL

Ganti dua baris database di `.env` menjadi:

```env
DB_CONNECTION=postgres
DATABASE_URL=postgres://user:password@localhost:5432/toko_grosir
```

Hanya **satu** `DATABASE_URL`. Jangan menyalin baris default `laravel new` dan menambahkannya lagi di bawah — env parser akan mengambil salah satunya secara tak terduga.

---

## 🧩 `src/config/mod.rs` dan `src/config/database.rs`

Agar `DB_CONNECTION` dan `DATABASE_URL` dibaca oleh framework, buat modul config:

### `src/config/mod.rs`

```rust
pub mod database;
```

### `src/config/database.rs`

```rust
use laravel::config::database::{ConnectionConfig, Database};
use laravel::config::{self, Env};

#[config::section]
fn database(env: &Env) -> Database {
    let mut database = Database::from_env(env);

    database
        .add_connection(
            env.require::<String>("DB_CONNECTION"),
            ConnectionConfig::new(env.require::<String>("DATABASE_URL")),
        )
        .apply_env(env);

    database
}
```

Modul `config` harus dideklarasikan di `src/lib.rs` (lihat bagian berikut) supaya file ini benar-benar dikompilasi. Tanpa deklarasi itu, `#[config::section]` tidak akan pernah dijalankan meskipun filenya ada di disk.

---

## 📁 Struktur Direktori Base

Struktur yang benar-benar dipakai di base hanya ini:

```
toko-grosir/
├── src/
│   ├── config/
│   │   ├── mod.rs
│   │   └── database.rs
│   ├── models/
│   │   └── mod.rs
│   ├── http/
│   │   ├── handlers/
│   │   │   └── mod.rs
│   │   └── middleware/
│   │       └── mod.rs
│   ├── routes/
│   │   ├── mod.rs
│   │   └── web.rs
│   ├── lib.rs
│   └── main.rs
├── resources/
│   ├── css/
│   │   └── app.css
│   └── views/
│       └── layouts/
│           └── app.html
├── storage/
│   └── app/
│       └── database.sqlite
├── .env
├── Cargo.toml
└── vite.config.ts
```

> `resources/views/layouts/app.html` dan `resources/views/products/index.html` akan dibuat di Bab 2. Di akhir Bab 1, folder `resources/views/` masih kosong.

Perhatikan yang **tidak ada** di daftar ini:

- `actions/` — belum ada, karena logika masih ditulis langsung di handler.
- `events/` dan `listeners/` — belum ada, karena belum ada event yang di-dispatch.
- `jobs/` dan `workflows/` — belum ada, karena belum ada proses async.
- `console/` — belum ada, karena belum ada command kustom.

Folder-folder itu **akan** muncul di bab lanjutan, tetapi bukan sekarang. Kalau kamu membuatnya sekarang dalam keadaan kosong, hanya akan ada folder tanpa isi yang membingungkan ketika membaca ulang proyek.

---

## 📚 `src/lib.rs` Versi Base

Ini adalah daftar modul final yang dipakai di base:

```rust
pub mod config;
pub mod models;
pub mod http;
pub mod routes;

// Modul yang sengaja BELUM ada di base:
// pub mod actions;
// pub mod events;
// pub mod listeners;
// pub mod jobs;
// pub mod workflows;
// pub mod console;
```

Komentar tentang modul yang belum ada itu penting. Tanpa itu, ketika suatu saat kamu mencari `crate::events::ProductPublished` dan tidak menemukannya, kamu akan bertanya-tanya apakah modulnya lupa didaftarkan atau memang belum dibuat. Dengan komentar itu, jawabannya langsung terbaca: **memang belum dibuat**.

`src/lib.rs` adalah tempat modul tingkat atas dideklarasikan. Kalau sebuah modul tidak disebut di sini, modul itu tidak akan dikompilasi — meskipun file-nya ada di disk. Ini penyebab paling umum dari error `no X in Y`.

---

## 🚀 `src/main.rs` — Entry Point

File ini adalah titik masuk aplikasi. Tanpa ini, proyek tidak punya `main` dan tidak bisa dijalankan.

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

Perhatikan bahwa `routes` di sini adalah **fungsi** `routes` dari `src/routes/web.rs` — bukan string nama route. Fungsi itu akan dipanggil oleh framework saat boot untuk mendaftarkan semua route.

---

## 🧩 `src/http/mod.rs`

Karena `http` punya submodul, file `src/http/mod.rs` perlu mendeklarasikannya:

```rust
pub mod handlers;
pub mod middleware;

// pub mod requests;
```

Modul `handlers` dan `middleware` sengaja dipisah karena tanggung jawabnya berbeda: handler menangani request dan mengembalikan view/response, sedangkan middleware menyisipkan pemeriksaan sebelum handler dijalankan.

---

## 🧩 `src/http/handlers/mod.rs`

Untuk base, isinya **kosong**:

```rust
// Handler pertama (products) ditambahkan di Bab 2 bersamaan dengan route-nya.
```

Tidak ada `pub mod products;` di sini, karena `src/http/handlers/products.rs` belum ada. Mendeklarasikan modul tanpa file akan langsung gagal kompilasi. Handler dan route ditambahkan **bersamaan** di Bab 2 supaya tidak pernah ada stub yang gagal saat runtime.

---

## 🧩 `src/http/middleware/mod.rs`

Untuk base, isinya juga **kosong**:

```rust
// Middleware pertama (require_role) ditambahkan di Bab 6.
```

Sama seperti handler, middleware didaftarkan bersamaan dengan babnya.

---

## 🧩 `src/models/mod.rs`

Untuk base, isinya **kosong**:

```rust
// Model pertama (Product) ditambahkan di Bab 3.
```

Model `Product` baru muncul di Bab 3, bersama migration dan seeder-nya.

---

## 🧩 `src/routes/mod.rs` dan `src/routes/web.rs`

### `src/routes/mod.rs`

```rust
pub mod web;
```

### `src/routes/web.rs`

Untuk base, isinya **kosong**:

```rust
use laravel::prelude::*;

pub fn routes(_route: &mut Router) {
    // Route pertama ditambahkan di Bab 2 bersama handler-nya.
}
```

Fungsi `routes` ini dipanggil oleh `src/main.rs` lewat `.routes(crate::routes::web::routes)`. Badannya kosong di Bab 1 — tidak ada route yang didaftarkan sama sekali. Ini disengaja: route `/katalog` ke `products::index` baru didaftarkan di Bab 2 **bersamaan** dengan pembuatan handler `products::index`. Dengan begitu tidak pernah ada momen di mana route menunjuk ke handler yang belum ada.

> **Aturan yang akan berlaku sejak Bab 2:** setiap handler hanya dipasang ke satu URI. Kalau ingin dua URI menampilkan halaman yang sama, gunakan `route.redirect`. Aturan ini dijelaskan lengkap di Bab 2.

---

## 🚀 Menjalankan Server Pertama Kali

Setelah semua file di atas ada, jalankan:

```bash
cargo check
```

Kalau lolos, lanjut:

```bash
cargo run
```

Kalau kompilasi berhasil, server akan hidup di `http://localhost:8000`. Buka di browser — halaman akan mengembalikan **404** karena belum ada route yang terdaftar. Itu wajar dan memang yang diharapkan: Bab 1 hanya menyiapkan fondasi, route dan handler pertama ditulis di Bab 2.

Yang penting di tahap ini adalah:

- `cargo check` **lolos tanpa error**.
- `cargo run` **menghidupkan server** di port 8000.
- Tidak ada error `modul tidak ditemukan`, `file tidak ada`, atau `unable to open database file`.

Kalau tiga hal itu sudah tercapai, Bab 1 selesai.

---

## 🗓️ Perintah Harian

Perintah yang benar-benar dipakai di base:

```bash
cargo run              # jalankan server
cargo check            # cek kompilasi tanpa menjalankan
laravel route:list     # lihat daftar route yang terdaftar (masih kosong di Bab 1)
```

Perintah yang **belum perlu** di base:

- `laravel queue:work` — belum ada queue.
- `laravel schedule:run` — belum ada scheduler.
- `laravel migrate` — belum ada migration (baru ada di Bab 3).

Kalau suatu saat kamu melihat perintah itu di dokumentasi resmi dan bertanya-tanya apakah perlu dijalankan sekarang, jawabannya: **belum**.

---

## ✅ Ringkasan Bab 1

Di akhir bab ini, proyek sudah:

- Bisa dikompilasi (`cargo check` lolos).
- Bisa dijalankan (`cargo run` menghidupkan server di port 8000).
- Punya struktur direktori base yang benar: `config/`, `models/`, `http/handlers/`, `http/middleware/`, `routes/`, `lib.rs`, `main.rs`.
- Punya `.env` dengan `APP_NAME`, `APP_URL`, `APP_KEY`, `DB_CONNECTION`, `DATABASE_URL` yang terisi.
- Punya `src/lib.rs` yang hanya mendeklarasikan modul yang benar-benar ada.
- Punya `src/main.rs` yang memanggil `routes::web::routes`.
- Punya `src/routes/web.rs` dengan fungsi `routes` kosong — belum ada route yang didaftarkan.
- Punya `src/config/database.rs` yang membaca `DB_CONNECTION` dan `DATABASE_URL`.
- Semua modul leaf (`models`, `handlers`, `middleware`) masih kosong, dengan komentar yang menjelaskan di bab mana isinya akan muncul.

Yang **belum** ada di bab ini — dan memang bukan urusannya:

- Model dan migration (Bab 3).
- Route dan handler pertama (Bab 2).
- Auth, login, role (Bab 5–6).
- Fitur toko: kasir, gudang, kurir (Bab 9–10).

Bab berikutnya, [`02-routing-handler-view.md`](./02-routing-handler-view.md), mulai mengisi route dan handler pertama sekaligus, sehingga halaman katalog benar-benar bisa dibuka.

---
###### [← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & View →](./02-routing-handler-view.md)