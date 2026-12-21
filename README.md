# Dokumentasi Laravel for Rust (MiniJinja + Tailwind CSS)

Catatan teknis dan panduan pengembangan aplikasi web menggunakan **Laravel for Rust** (`laravel-rust` v0.4) dengan **MiniJinja** dan **Tailwind CSS v4** sebagai *default view*, diselaraskan dengan konvensi pada `.agents/`.

> **Dokumentasi Resmi Framework (Sesuai Versi Terpasang):**
> Jangan menebak API dari Laravel PHP atau framework Rust lain. Lokasi dokumentasi Markdown bawaan `laravel-rust` dapat dicek dengan:
> ```bash
> node .agents/skills/writing-laravel-rust-apps/scripts/docs-path.mjs
> ```

## Daftar Materi (Roadmap)

1. **[Setup & Instalasi Awal](./01-setup-instalasi.md)**
   - Prasyarat sistem (Git, Rust >= 1.99, C Compiler/MSYS2, Laravel CLI, Node.js LTS)
   - Pembuatan proyek baru, aktivasi feature `views`, & konfigurasi database (PostgreSQL / SQLite)
   - Struktur direktori proyek, setup Tailwind CSS v4 dengan Vite, dan build production
2. **[Routing, Handler, & View MiniJinja + Tailwind CSS](./02-routing-handler-minijinja.md)**
   - Alur modul & konfigurasi `src/app.rs` (`with_views`)
   - Routing (`src/routes/web.rs`), route model binding, `route!`, & `redirect!`
   - Resource-oriented lean handlers, sub-resource handlers, & action functions (`src/actions/`)
   - Template MiniJinja (`view(...)`, `data!`, layout, `{{ vite(...) }}`, `{{ csrf_field() }}`, `{{ error(...) }}`, `{{ old(...) }}`)
<<<<<<< HEAD
   - Custom error pages (`errors/404.html`, `errors/403.html`, `errors/5xx.html`) & `laravel::abort!` di handler
=======
>>>>>>> 9b7cb562f2993f4089accf0ee8507a5b3e93d085
3. **[Database, Model (`#[model]`), Seeder, & Query](./03-database-model-query.md)**
   - Migration *forward-only* (`&mut Transaction<'_>`) untuk tabel `users` (dengan `role`) dan `products`
   - Definisi `#[model]`, `#[policy]`, dan `#[factory]` dalam satu file model (`src/models/product.rs`)
   - Seeder (`#[seeder]`) dengan akun testing & **default password (`"password"`)** + data produk awal
   - Contoh memanggil `Product` pada halaman publik (`/katalog`), detail produk, dan dashboard admin
4. **[Validasi, Input Body (`Valid<T>`), & Query String (`Query<T>`)](./04-validasi-input-query.md)**
   - Pemisahan `Valid<T>` (`#[laravel::input(fills = ...)]`) vs `Query<T>` (`#[laravel::query]`)
   - Otorisasi input (`anyone`, `authenticated`, `authorize(...)`)
<<<<<<< HEAD
   - Partial update (`Sometimes<T>`), `Decimal`, custom error messages (`.message(...)`, `label`, `invalid`), `ValidationRule`, `invalid!`, & tampilan error di form MiniJinja
=======
   - Partial update (`Sometimes<T>`), `Decimal`, dan custom validation rules
>>>>>>> 9b7cb562f2993f4089accf0ee8507a5b3e93d085
5. **[Autentikasi, Registrasi, Role Dashboard, Policy, & Middleware](./05-auth-session-policy-middleware.md)**
   - `Authenticatable` dengan kolom `role`, `#[serde(skip)]`, & `#[laravel::auth::page(...)]`
   - Halaman **Registrasi** yang otomatis membuat akun ber-role `basic` + halaman **Login** dengan throttling
   - Penanganan **role berbeda** (`admin`, `editor`, `basic`), dashboard berbeda per role, & halaman khusus user login
   - Pengaturan `SESSION_LIFETIME`, proteksi CSRF, `#[policy]`, dan custom `#[middleware]` + `share_user`
6. **[Queues, Workflows, Events, & Scheduling](./06-queues-workflows-events-scheduling.md)**
   - Memilih `#[job]`, `#[workflow]`, `#[listener]`, `#[schedule::tasks]`, atau `laravel::task`
   - Registrasi modul agar auto-discovery berjalan dan pola *thin schedule*
7. **[Testing & Upgrade Framework](./07-testing-dan-upgrade.md)**
   - HTTP feature tests (`#[laravel::test]`, `refresh_database()`, testing registrasi & akses role)
   - Menguji job langsung (`app.job(...)`) dan time travel (`app.travel(...)`)
   - Prosedur upgrade `laravel-rust` menggunakan `<docs>/upgrade.md`
