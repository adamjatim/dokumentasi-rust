# Panduan Setup & Instalasi Laravel Rust

Dokumentasi pribadi untuk menyiapkan lingkungan pengembangan Laravel Rust dari awal instalasi hingga menjalankan server lokal dan database.

## Prasyarat Sistem (Prerequisites)

Pastikan perangkat sudah terpasang komponen berikut sebelum memulai:
- Rust: versi 1.99 atau lebih baru.
	```bash
	curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
	```
	Pada linux:
	```bash
	source "$HOME/.cargo/env"
	```
	Pada Windows:
	Tambahkan kedalam environment system
	```bash
	C:\Users\ling\.cargo\bin
	```
	Setelah itu cek versi, untuk memastikan rust compiler sudah terinstal
	```bash
	# cek versi cargo
	cargo --version

	# cek versi rustc
	rustc --version
	```
	Update jika sudah terpasang:
	```bash
	rustup update
	```

	
- C Compiler / Linker:
    - Linux: build-essential
		```bash
		sudo apt update && sudo apt install build-essential
		```
	- Windows: gcc (via [Msys2](https://www.msys2.org/) )
		```bash
		pacman -S mingw-w64-ucrt-x86_64-gcc
		```
		Setelah instal, pasang gcc pada environment system
		```
		C:\msys64\ucrt64\bin
		```
- Laravel CLI: Laravel binary CLI terpadu untuk membuat dan mengelola proyek Laravel PHP maupun Rust.
	```bash
	curl -fsSL https://laravel.com/install.sh | sh
	```
	Setelah instal, pasang gcc pada environment system
	```bash
	C:\Users\ling\.laravel\bin
	```

- Node.js: Versi LTS untuk kebutuhan build frontend (Vite)
	- Linux:
		```bash
		curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.42.0/install.sh | bash
		```
	- Windows: via .msi [node.js](https://nodejs.org/en/download)
- Git: Untuk manajemen repositori dan template starter.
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
		download via [link download](https://git-scm.com/install/windows) 
- Database Server (Opsional jika menggunakan SQLite): PostgreSQL (default) atau MySQL/MariaDB.

## Membuat Proyek Baru

Buat proyek baru dengan menambahkan flag --rust agar tidak perlu memilih bahasa secara interaktif:
```bash
laravel new nama-proyek --rust
cd nama-proyek
```

Proses ini akan otomatis:
1. Mengunduh skeleton aplikasi Laravel Rust.
2. Membuat file .env dan menghasilkan APP_KEY.
3. Menginstal dependensi frontend (npm install).
4. Melakukan kompilasi awal aplikasi.
5. Konfigurasi Database

Secara default, proyek baru dikonfigurasi untuk PostgreSQL.

> Opsi 1: Menggunakan PostgreSQL (Default)

Buka file .env dan sesuaikan DATABASE_URL:
```bash
DB_CONNECTION=postgres
DATABASE_URL=postgres://username:password@127.0.0.1:5432/nama_database
```

> Opsi 2: Menggunakan SQLite (Tanpa Server Database)

Driver database di Laravel Rust diatur melalui Cargo features agar ukuran binary tetap ramping.
1. Ubah konfigurasi di file .env:env
```bash
DB_CONNECTION=sqlite
DATABASE_URL=sqlite://storage/app/database.sqlite?mode=rwc
```

2. Buka Cargo.toml, ubah feature database-postgres pada dependency laravel-rust menjadi database-sqlite:toml
```toml
[dependencies]
laravel = { package = "laravel-rust", version = "0.1", default-features = false, features = ["database-sqlite"] }
```

3. Ganti juga ```src\config\database.rs```, agar bisa membaca variabel dari .env menjadi:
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

4. (Catatan: Jika menggunakan templating MiniJinja tanpa Inertia/React, tambahkan juga feature "views").

5. Struktur Direktori Penting:
- Cargo.toml — Manajemen dependensi crate Rust dan Cargo features.
- src/main.rs — Entry point aplikasi.
- src/lib.rs — Deklarasi modul utama (modul yang tidak dideklarasikan di sini tidak akan dikompilasi oleh Rust).
- src/app.rs — Konfigurasi inti aplikasi (providers, middleware, routes, dan exception handling).
- src/http/handlers/ — Padanan Controller di Laravel PHP (berisi fungsi async).
- src/http/middleware/ — Custom middleware aplikasi.
- src/models/ — Definisi struct model database (#[model]).
- database/migrations/ — File migrasi database (dikompilasi ke dalam binary).
- database/seeders/ — File seeder untuk data awal/dummy.
- resources/views/ — Template server-side (MiniJinja) atau root template.
- resources/js/ — Komponen frontend (React/Vue + TypeScript + Tailwind).

6. Menjalankan Migrasi & Server Lokal


Migrasi & Seeding Database

```bash
# Menjalankan migrasi
laravel migrate

# Reset seluruh tabel dan jalankan ulang migrasi + seeder
laravel migrate:fresh --seed

# Menjalankan seeder spesifik
laravel db:seed --seeder=users
```

Menjalankan Development Server

Perintah laravel dev akan menjalankan server backend (dengan auto-rebuild saat kode Rust berubah), queue worker, dan Vite dev server secara bersamaan:
```bash
laravel dev
```
Aplikasi dapat diakses melalui [http://127.0.0.1:8000](http://127.0.0.1:8000)

7. Perintah CLI Sehari-hari (Cheat Sheet)

Fungsi	Perintah Laravel Rust	Padanan di Laravel PHP
Jalankan server lokal
	laravel dev	php artisan serve + npm run dev
Cek daftar route
	laravel route:list	php artisan route:list
Jalankan migrasi
	laravel migrate	php artisan migrate
Reset & seed database
	laravel migrate:fresh --seed	php artisan migrate:fresh --seed
Lihat semua perintah
	laravel list	php artisan list


8. Build untuk Production

Untuk mengompilasi binary production yang teroptimasi dan aset frontend:
bash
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
Pastikan folder public/, resources/views/, storage/, dan file .env ikut disertakan di server bersama binary hasil build.