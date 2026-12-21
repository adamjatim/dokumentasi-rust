[← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & MiniJinja →](./02-routing-handler-minijinja.md)
---
# Panduan Setup & Instalasi Laravel Rust
Dokumentasi pribadi untuk menyiapkan lingkungan pengembangan Laravel Rust dari awal instalasi hingga menjalankan server lokal dan database.

## Daftar Isi Halaman Ini
- [1. Prasyarat Sistem (Prerequisites)](#1-prasyarat-sistem-prerequisites)
- [2. Membuat Proyek Baru](#2-membuat-proyek-baru)
- [3. Konfigurasi Database](#3-konfigurasi-database)
- [4. Struktur Direktori Penting](#4-struktur-direktori-penting)
- [5. Menjalankan Migrasi & Server Lokal](#5-menjalankan-migrasi--server-lokal)
- [6. Build untuk Production](#6-build-untuk-production)


## 1. Prasyarat Sistem (Prerequisites)
Pastikan perangkat sudah terpasang komponen berikut sebelum memulai:
**1. Git**: 
Digunakan untuk manajemen repositori dan mengunduh template starter.
	- Linux:
		```bash
		sudo apt update && sudo apt install git
		```
		Jangan lupa, setelah itu di setup:
		```bash
		git config --global user.name "Your Name"
		git config --global user.email "you@example.com"
		```
	- Windows:
		Unduh dan pasang melalui [Git for Windows](https://git-scm.com/install/windows)
		> **Catatan:** Di Windows, gunakan terminal **Git Bash** (bukan Command Prompt/PowerShell biasa) untuk menjalankan seluruh perintah instalasi di bawah ini.

**2. Rust**:
Minimal versi 1.99 atau lebih baru.
	```bash
	curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
	```
	linux: Aktifkan environment Cargo di sesi terminal saat ini:
	```bash
	source "$HOME/.cargo/env"
	```
	Pada Windows: Tambahkan path berikut ke **System Environment Variables (`Path`)**:
	```bash
	%USERPROFILE%\.cargo\bin
	```
	Verifikasi instalasi Rust compiler:
	```bash
	# cek versi cargo
	cargo --version

	# cek versi rustc
	rustc --version
	```
	Jika sudah pernah terpasang sebelumnya, perbarui ke versi terbaru:
	```bash
	rustup update
	```
	
**3. C Compiler / Linker**:
Dibutuhkan Rust untuk melakukan linking saat kompilasi binary.
    - Linux:
		```bash
		sudo apt update && sudo apt install build-essential
		```
	- Windows: Pasang `gcc` melalui [Msys2:](https://www.msys2.org/)
		```bash
		pacman -S mingw-w64-ucrt-x86_64-gcc
		```
		Setelah selesai, tambahkan path berikut ke **System Environment Variables (`Path`)**:
		```
		C:\msys64\ucrt64\bin
		```

**4. Laravel CLI**: 
Binary CLI terpadu untuk membuat dan mengelola proyek Laravel PHP maupun Rust.
	```bash
	curl -fsSL https://laravel.com/install.sh | sh
	```
	Setelah instal, pasang laravel CLI pada **System Environment Variables (`Path`)**
	```bash
	%USERPROFILE%\.laravel\bin
	```

**5. Node.js (Versi LTS)**:
Dibutuhkan untuk kompilasi aset frontend (Vite / Tailwind CSS).
	- **Linux (via nvm):**
		```bash
		curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.42.0/install.sh | bash
		```
		biasanya setelah menjankan perintah nvm, perlu menjalankan perintah ini:
		```bash
		source ~/.bashrc
		```
		atau menutup/membuka ulang terminal. 
		Setelah itu, install node menggunakan nvm dengan perintah:
		```bash
		nvm install --lts
		```
	- Windows: Unduh installer `.msi` dari situs resmi [Node.js.](https://nodejs.org/en/download)

**6. Database**
- PostgreSQL (konfigurasi bawaan), atau
- SQLite (tanpa perlu server database terpisah).

## 2. Membuat Proyek Baru
Buat proyek baru dengan menambahkan flag `--rust` agar tidak perlu memilih bahasa secara interaktif:
```bash
laravel new nama-proyek --rust
cd nama-proyek
```

Proses ini akan otomatis:
1. Mengunduh kerangka (_skeleton_) aplikasi Laravel Rust.
2. Membuat file `.env` dan menghasilkan `APP_KEY`.
3. Menginstal dependensi frontend (`npm install`).
4. Melakukan kompilasi awal aplikasi Rust.

## 3. Konfigurasi Database
Secara default, proyek baru dikonfigurasi untuk **PostgreSQL**.

### Opsi A: Menggunakan PostgreSQL (Default)
Buka file `.env` dan sesuaikan `DATABASE_URL`:
```bash
DB_CONNECTION=postgres
DATABASE_URL=postgres://username:password@127.0.0.1:5432/nama_database
```

### Opsi B: Menggunakan SQLite (Tanpa Server Database)
Driver database di Laravel Rust diatur melalui _Cargo features_ agar ukuran binary tetap ramping.
**1. Ubah konfigurasi di file `.env`:**
```bash
DB_CONNECTION=sqlite
DATABASE_URL=sqlite://storage/app/database.sqlite?mode=rwc
```
_(Parameter `?mode=rwc` otomatis membuat file SQLite jika belum ada)._
**2. Ubah fitur driver di `Cargo.toml`:**
Ganti `database-postgres` menjadi `database-sqlite` (dan tambahkan `"views"` jika menggunakan templating MiniJinja):
```toml
[dependencies]
laravel-rust = { version = "0.4", features = ["database-postgres", "redis", "sqs"] }
```
jadi:
```toml
[dependencies]
laravel-rust = { version = "0.4", features = ["database-sqlite", "redis", "sqs"] }
```
**3. Sesuaikan `src\config\database.rs`** agar membaca koneksi secara dinamis dari .env:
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

## 4. Struktur Direktori Penting
```
nama-proyek/
├── Cargo.toml               # Manajemen dependensi crate Rust & Cargo features
├── .env                     # Konfigurasi environment & koneksi database
├── database/
│   ├── migrations/          # File migrasi database (dikompilasi ke dalam binary)
│   └── seeders/             # File seeder untuk data awal / dummy
├── resources/
│   ├── views/               # Template server-side (MiniJinja) atau root template
│   └── js/                  # Komponen frontend (React/Vue + TypeScript + Tailwind)
└── src/
    ├── main.rs              # Entry point aplikasi
    ├── lib.rs               # Deklarasi modul utama (modul wajib didaftarkan di sini)
    ├── app.rs               # Konfigurasi inti (providers, middleware, routes, exceptions)
    ├── config/              # Konfigurasi database, session, auth, dll.
    ├── http/
    │   ├── handlers/        # Padanan Controller di Laravel PHP (fungsi async)
    │   └── middleware/      # Custom middleware aplikasi
    └── models/              # Definisi struct model database (#[model])
```

## 5. Menjalankan Migrasi & Server Lokal
- **Migrasi & Seeding Database**
```bash
# Menjalankan migrasi
laravel migrate

# Reset seluruh tabel dan jalankan ulang migrasi + seeder
laravel migrate:fresh --seed

# Menjalankan seeder spesifik
laravel db:seed --seeder=users
```
- **Menjalankan Development Server**
Perintah `laravel dev` menjalankan server backend (dengan _auto-rebuild_ saat kode Rust berubah), _queue worker_, dan Vite dev server secara bersamaan:
```bash
laravel dev
```
Aplikasi dapat diakses melalui [http://127.0.0.1:8000](http://127.0.0.1:8000).

## 6. Build untuk Production
Untuk mengompilasi binary production yang teroptimasi dan aset frontend:
1. Build aset frontend
```bash
npm run build
```
2. Compile binary Rust mode release
```bash
cargo build --release
```
3. Jalankan binary hasil kompilasi
```bash
./target/release/nama-proyek
```
> **Penting:** Pastikan `folder public/`, `resources/views/`, `storage/`, dan file `.env` ikut disertakan di server bersama binary hasil build.
---
[← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & MiniJinja →](./02-routing-handler-minijinja.md)
