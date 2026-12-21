###### [← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & Inertia →](./02-routing-handler-inertia.md)
---

# Panduan Setup & Instalasi Laravel for Rust

Dokumentasi untuk menyiapkan lingkungan pengembangan **Laravel for Rust** (`laravel-rust` v0.4) dari instalasi awal hingga menjalankan server lokal, database, frontend Inertia + React + TypeScript, serta build production.

## Daftar Isi Halaman Ini
- [1. Prasyarat Sistem (Prerequisites)](#1-prasyarat-sistem-prerequisites)
- [2. Membuat Proyek Baru](#2-membuat-proyek-baru)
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
   - Verifikasi & perbarui:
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
   Dibutuhkan untuk kompilasi aset frontend (**Inertia v3 + React + TypeScript + Tailwind CSS v4** melalui Vite Plus).
   - **Linux (via nvm):**
     ```bash
     curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.42.0/install.sh | bash
     source ~/.bashrc
     nvm install --lts
     ```
   - **Windows:** Unduh installer `.msi` dari [Node.js](https://nodejs.org/en/download).

6. **Database**:
   - **PostgreSQL** (bawaan starter), atau
   - **SQLite** (tanpa server database terpisah), atau
   - **MySQL / MariaDB**.

---

## 2. Membuat Proyek Baru

Buat proyek baru dengan flag `--rust`:

```bash
laravel new nama-proyek --rust
cd nama-proyek
```

Proses ini akan otomatis:
1. Mengunduh kerangka (*skeleton*) aplikasi Laravel for Rust.
2. Membuat file `.env` dan menghasilkan `APP_KEY`.
3. Menginstal dependensi frontend (`npm install`).
4. Melakukan kompilasi awal aplikasi Rust.

---

## 3. Konfigurasi Database

Driver database di Laravel for Rust diatur melalui **Cargo features** pada crate `laravel-rust` di `Cargo.toml` agar ukuran binary tetap ramping.

### Opsi A: Menggunakan PostgreSQL (Default)
Buka file `.env` dan sesuaikan `DB_CONNECTION` serta `DATABASE_URL`:

```env
DB_CONNECTION=postgres
DATABASE_URL=postgres://username:password@127.0.0.1:5432/nama_database
```

Pastikan fitur `database-postgres` aktif di `Cargo.toml`:

```toml
[dependencies]
laravel-rust = { version = "0.4", features = ["database-postgres", "redis", "sqs"] }
```

### Opsi B: Menggunakan SQLite (Tanpa Server Database)
1. Ubah konfigurasi di `.env`:
   ```env
   DB_CONNECTION=sqlite
   DATABASE_URL=sqlite://storage/app/database.sqlite?mode=rwc
   ```
   *(Parameter `?mode=rwc` otomatis membuat file SQLite jika belum ada).*

2. Ubah fitur driver di `Cargo.toml` menjadi `database-sqlite`:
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

> **Catatan Fitur Opsional:** Kemampuan framework seperti `database-postgres`, `database-sqlite`, `database-mysql`, `redis`, `sqs`, `s3`, `ses`, `reverb`, `search`, dan `opentelemetry` adalah Cargo features pada `laravel-rust`. Selalu cek `Cargo.toml` sebelum memakai driver tertentu.

---

## 4. Struktur Direktori Penting

Struktur proyek Laravel for Rust mengikuti konvensi berikut:

```text
nama-proyek/
├── Cargo.toml                  # Dependensi Rust, Cargo features, dan [lib] name = "app"
├── .env                        # Konfigurasi environment & koneksi database
├── database/
│   ├── migrations/             # File migrasi forward-only (dikompilasi ke binary)
│   └── seeders/                # Seeder database (#[seeder])
├── resources/
│   ├── css/app.css             # Entry point Tailwind CSS v4 (@import "tailwindcss";)
│   ├── js/
│   │   ├── app.tsx             # Entry point klien Inertia v3
│   │   ├── components/         # Komponen React reusable
│   │   ├── layouts/            # Layout halaman React
│   │   ├── pages/              # Komponen halaman Inertia (mis. Posts/Index.tsx, Error.tsx)
│   │   └── types/              # Tipe TypeScript bersama
│   └── views/app.html          # Root HTML template untuk Inertia
├── src/
│   ├── main.rs                 # Entry point binary
│   ├── lib.rs                  # Deklarasi modul utama (modul wajib didaftarkan di sini)
│   ├── app.rs                  # Konfigurasi inti: migrations, auth, routing, middleware
│   ├── testing.rs              # Konfigurasi test (refresh_database(), seed_once)
│   ├── actions/                # Fungsi async domain reusable (mis. src/actions/posts.rs)
│   ├── config/                 # Konfigurasi database, cors, services, dll.
│   ├── console/                # Console commands & schedule (#[schedule::tasks])
│   ├── events/ & listeners/    # Application events & listeners
│   ├── http/
│   │   ├── handlers/           # Resource-oriented async handlers (padanan Controller)
│   │   └── middleware/         # Custom middleware & HandleInertiaRequests
│   ├── jobs/ & workflows/      # Queued jobs (#[job]) & durable workflows (#[workflow])
│   ├── models/                 # Model (#[model]), Policy (#[policy]), & Factory (#[factory])
│   └── routes/                 # Definisi route (web.rs, api.rs, channels.rs)
└── tests/                      # Feature tests & direct tests (#[laravel::test])
```

---

## 5. Perintah Pengembangan Harian

- **Migrasi & Seeding Database:**
  ```bash
  laravel migrate
  laravel migrate:fresh --seed
  laravel db:seed --seeder=users
  ```
- **Menjalankan Development Server:**
  ```bash
  laravel dev
  ```
  Menjalankan backend server (dengan *auto-rebuild*), *queue worker*, dan Vite dev server secara bersamaan di `http://127.0.0.1:8000`.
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
  npm run types:check            # Typecheck TypeScript (tsc --noEmit)
  npm run check                  # Lint & format check frontend (Vite Plus)
  ```

---

## 6. Build untuk Production

1. **Build aset frontend:**
   ```bash
   npm run build
   # Atau jika menggunakan SSR:
   npm run build:ssr
   ```
2. **Compile binary Rust mode release:**
   ```bash
   cargo build --release
   ```
3. **Jalankan binary hasil kompilasi:**
   ```bash
   ./target/release/nama-proyek
   ```
   > **Penting:** Pastikan folder `public/`, `resources/views/`, `storage/`, dan file `.env` ikut disertakan bersama binary di server production.

---
[← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & Inertia →](./02-routing-handler-inertia.md)
