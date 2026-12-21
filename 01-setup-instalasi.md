[← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & MiniJinja →](./02-routing-handler-minijinja.md)
---

# Panduan Setup & Instalasi Laravel for Rust

Dokumentasi untuk menyiapkan lingkungan pengembangan **Laravel for Rust** (`laravel-rust` v0.4) dengan **MiniJinja** dan **Tailwind CSS v4** sebagai *default view*.

## Daftar Isi Halaman Ini
- [1. Prasyarat Sistem (Prerequisites)](#1-prasyarat-sistem-prerequisites)
- [2. Membuat Proyek Baru & Setup Tailwind CSS](#2-membuat-proyek-baru--setup-tailwind-css)
- [3. Konfigurasi Database](#3-konfigurasi-database)
- [4. Struktur Direktori Penting](#4-struktur-direktori-penting)
- [5. Perintah Pengembangan Harian](#5-perintah-pengembangan-harian)
- [6. Build untuk Production](#6-build-untuk-production)

---

## 1. Prasyarat Sistem (Prerequisites)

Pastikan perangkat sudah terpasang komponen berikut sebelum memulai:

1. **Git**:
   - **Linux:**
     ```bash
     sudo apt update && sudo apt install git
     git config --global user.name "Your Name"
     git config --global user.email "you@example.com"
     ```
   - **Windows:** Unduh dan pasang melalui [Git for Windows](https://git-scm.com/install/windows).

2. **Rust** (minimal versi `1.99` sesuai `Cargo.toml`):
   ```bash
   curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
   ```
   - **Linux:** `source "$HOME/.cargo/env"`
   - **Windows:** Pastikan `%USERPROFILE%\.cargo\bin` ada di `Path` sistem.
   - Verifikasi:
     ```bash
     cargo --version
     rustc --version
     rustup update
     ```

3. **C Compiler / Linker**:
   - **Linux:** `sudo apt update && sudo apt install build-essential`
   - **Windows:** Pasang `gcc` melalui [MSYS2](https://www.msys2.org/):
     ```bash
     pacman -S mingw-w64-ucrt-x86_64-gcc
     ```
     Lalu tambahkan `C:\msys64\ucrt64\bin` ke `Path` sistem.

4. **Laravel CLI**:
   ```bash
   curl -fsSL https://laravel.com/install.sh | sh
   ```
   Pastikan `%USERPROFILE%\.laravel\bin` (Windows) atau `~/.laravel/bin` (Linux/macOS) masuk ke `Path`. Jika CLI `laravel` belum terpasang, perintah aplikasi tetap dapat dijalankan melalui `cargo run -- <command>`.

5. **Node.js (Versi LTS)**:
   Dibutuhkan untuk kompilasi aset **Tailwind CSS v4** melalui Vite.
   - **Linux (via nvm):**
     ```bash
     curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.42.0/install.sh | bash
     source ~/.bashrc
     nvm install --lts
     ```
   - **Windows:** Unduh installer `.msi` dari [Node.js](https://nodejs.org/en/download).

6. **Database**:
   - **PostgreSQL** (bawaan starter), atau **SQLite** (tanpa server database terpisah), atau **MySQL / MariaDB**.

---

## 2. Membuat Proyek Baru & Setup Tailwind CSS

Buat proyek baru dengan flag `--rust`:

```bash
laravel new nama-proyek --rust
cd nama-proyek
```

### Mengaktifkan MiniJinja (`views`) & Tailwind CSS v4
1. Pastikan file `resources/css/app.css` menggunakan Tailwind CSS v4:
   ```css
   @import "tailwindcss";
   ```
   *(Konfigurasi tema kustom cukup ditulis di `resources/css/app.css` memakai `@theme`—tidak perlu membuat `tailwind.config.js`).*

2. Daftarkan `resources/css/app.css` di `input` pada `vite.config.ts` agar helper `{{ vite("resources/css/app.css") }}` dapat dimuat langsung oleh layout MiniJinja:
   ```ts
   // vite.config.ts
   input: ['resources/css/app.css', 'resources/js/app.tsx'],
   ```

---

## 3. Konfigurasi Database

Driver database di Laravel for Rust diatur melalui **Cargo features** pada crate `laravel-rust` di `Cargo.toml`.

### Opsi A: Menggunakan PostgreSQL (Default)
Buka `.env`:
```env
DB_CONNECTION=postgres
DATABASE_URL=postgres://username:password@127.0.0.1:5432/nama_database
```

### Opsi B: Menggunakan SQLite (Tanpa Server Database)
1. Ubah `.env`:
   ```env
   DB_CONNECTION=sqlite
   DATABASE_URL=sqlite://storage/app/database.sqlite?mode=rwc
   ```
2. Sesuaikan fitur driver di `Cargo.toml`:
   ```toml
   [package]
   name = "nama-proyek"
   version = "0.1.0"
   edition = "2024"
   rust-version = "1.99"
   publish = false

   # Pertahankan `app` sebagai nama library agar test bisa mengimpor `app::*`
   [lib]
   name = "app"

   [dependencies]
   laravel-rust = { version = "0.4", features = ["database-sqlite", "redis", "sqs"] }
   ```
3. Pastikan `src/config/database.rs` membaca `DB_CONNECTION` dan `DATABASE_URL` dari `Env`:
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

---

## 4. Struktur Direktori Penting

```text
nama-proyek/
├── Cargo.toml                  # Dependensi Rust, Cargo features, dan [lib] name = "app"
├── .env                        # Konfigurasi environment, session, & database
├── vite.config.ts              # Entry point Vite (sertakan resources/css/app.css)
├── database/
│   ├── migrations/             # File migrasi forward-only (dikompilasi ke binary)
│   └── seeders/                # Seeder database (#[seeder])
├── resources/
│   ├── css/app.css             # Entry point Tailwind CSS v4 (@import "tailwindcss";)
│   └── views/                  # Template MiniJinja (.html)
│       ├── layouts/app.html    # Master layout dengan {{ vite("resources/css/app.css") }}
│       ├── auth/               # login.html, register.html
│       ├── dashboard/          # admin.html, editor.html, basic.html
│       ├── products/           # index.html, show.html (katalog publik)
│       ├── member/products/    # index.html (katalog khusus user login)
│       ├── admin/products/     # index.html, create.html, edit.html (kelola produk)
│       └── errors/             # 404.html, 403.html, 5xx.html (custom error pages)
└── src/
    ├── main.rs                 # Entry point binary
    ├── lib.rs                  # Deklarasi modul utama (wajib mendaftarkan semua modul)
    ├── app.rs                  # Konfigurasi inti: migrations, auth, routing, middleware, views, errors
    ├── testing.rs              # Konfigurasi test (refresh_database())
    ├── actions/                # Fungsi async domain reusable (mod.rs, products.rs)
    ├── config/                 # Konfigurasi database, cors, services, dll.
    ├── console/                # Console commands & schedule (#[schedule::tasks])
    ├── events/ & listeners/    # Application events & listeners
    ├── http/
    │   ├── handlers/           # Resource-oriented handlers (products, member_products, admin_products, published_products, auth, register, dashboard)
    │   └── middleware/         # Custom middleware (#[middleware], share_user, require_role)
    ├── jobs/ & workflows/      # Queued jobs (#[job]) & durable workflows (#[workflow])
    ├── models/                 # Model (#[model]), Policy (#[policy]), & Factory (#[factory])
    └── routes/                 # Definisi route (web.rs, api.rs, channels.rs)
```

### Registrasi Modul di `src/lib.rs`
Setiap folder utama di dalam `src/` harus dideklarasikan di `src/lib.rs` agar ikut dikompilasi oleh Rust:

```rust
// src/lib.rs
pub mod actions;
pub mod app;
pub mod config;
pub mod console;
pub mod events;
pub mod http;
pub mod jobs;
pub mod listeners;
pub mod models;
pub mod routes;
pub mod testing;
pub mod workflows;
```

---

## 5. Perintah Pengembangan Harian

- **Migrasi & Seeding Database:**
  ```bash
  laravel migrate
  laravel migrate:fresh --seed
  laravel db:seed
  ```
- **Menjalankan Development Server:**
  ```bash
  laravel dev
  ```
  Menjalankan backend server (*auto-rebuild*), *queue worker*, dan Vite dev server (hot-reload Tailwind CSS) secara bersamaan di `http://127.0.0.1:8000`.
- **Melihat Daftar Route & Perintah:**
  ```bash
  laravel route:list
  laravel list
  ```
- **Kualitas Kode & Verifikasi:**
  ```bash
  cargo fmt                      # Format kode Rust
  cargo clippy --all-targets     # Lint Rust
  cargo test                     # Jalankan seluruh test suite
  ```

---

## 6. Build untuk Production

1. **Build aset frontend (Tailwind CSS):**
   ```bash
   npm run build
   ```
2. **Compile binary Rust mode release:**
   ```bash
   cargo build --release
   ```
3. **Jalankan binary hasil kompilasi:**
   ```bash
   ./target/release/nama-proyek
   ```
   > **Penting:** Sertakan folder `public/`, `resources/views/`, `storage/`, dan file `.env` bersama binary di server production.

---
[← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & MiniJinja →](./02-routing-handler-minijinja.md)
