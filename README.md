# Dokumentasi Laravel for Rust (MiniJinja + Tailwind CSS)

Catatan teknis dan panduan lengkap pengembangan aplikasi web menggunakan **Laravel for Rust** (`laravel-rust` v0.4) dengan **MiniJinja** dan **Tailwind CSS v4** sebagai *default view*, diselaraskan dengan konvensi pada `.agents/`.

> **Dokumentasi Resmi Framework (Sesuai Versi Terpasang):**
> Jangan menebak API dari Laravel PHP atau framework Rust lain. Lokasi dokumentasi Markdown bawaan `laravel-rust` dapat dicek dengan:
> ```bash
> node .agents/skills/writing-laravel-rust-apps/scripts/docs-path.mjs
> ```

## Daftar Materi (Roadmap)

1. **[Setup & Instalasi Awal](./01-setup-instalasi.md)**
   - Prasyarat sistem (Git, Rust >= 1.99, C Compiler/MSYS2, Laravel CLI, Node.js LTS)
   - Pembuatan proyek baru, setup Tailwind CSS v4 dengan Vite, & konfigurasi database (PostgreSQL / SQLite)
   - Struktur direktori lengkap, `src/lib.rs`, perintah harian, dan build production
2. **[Routing, Handler, Action, & View MiniJinja + Tailwind CSS](./02-routing-handler-minijinja.md)**
   - Alur proses program end-to-end & registrasi seluruh modul (`src/app.rs`, `src/http/mod.rs`, `src/routes/*`, `src/actions/mod.rs`)
   - Routing (`src/routes/web.rs`), route model binding, `route!`, & `redirect!`
   - Seluruh resource-oriented lean handlers (`products`, `member_products`, `admin_products`), sub-resource (`published_products`), & action functions (`src/actions/products.rs`)
   - Seluruh template MiniJinja (layout, katalog publik/detail, member, admin index/create/edit, & custom error pages `404`/`403`/`5xx` + custom error type `with_errors`)
3. **[Database, Model (`#[model]`), Seeder, & Query](./03-database-model-query.md)**
   - Migration *forward-only* untuk `users` (dengan `role`), tabel bawaan framework (`sessions`, `cache`, `jobs`), dan `products`
   - Definisi `#[model]`, `#[policy]`, dan `#[factory]` (dengan method `Faker` valid) dalam satu file model (`src/models/product.rs`)
   - Seeder (`#[seeder]`) dengan akun testing & **default password (`"password"`)** + data produk awal
   - Contoh memanggil `Product` pada halaman publik (`/katalog`) dan admin (`/admin/products`) + cheat sheet query bertipe
4. **[Validasi, Input Body (`Valid<T>`), & Query String (`Query<T>`)](./04-validasi-input-query.md)**
   - Pemisahan `Valid<T>` (`#[laravel::input(fills = Product)]`) vs `Query<T>` (`#[laravel::query]`)
   - `StoreProduct` & `UpdateProduct` lengkap, `Sometimes<T>`, `Decimal`, custom error messages, `src/rules.rs` (`SkuFormat`), `invalid!`
   - Template lengkap `resources/views/admin/products/create.html` dengan seluruh field dan tampilan error
5. **[Autentikasi, Registrasi, Role Dashboard, Policy, & Middleware](./05-auth-session-policy-middleware.md)**
   - `User` (`Authenticatable`, `role`, helper method, `#[has_many] products`, `#[serde(skip)]`) & `UserFactory`
   - Halaman **Registrasi** (otomatis role `basic`) & halaman **Login** dengan throttling + `#[laravel::auth::page(...)]`
   - **Matriks akses role** (`guest`, `basic`, `editor`, `admin`), 3 dashboard berbeda (`admin.html`, `editor.html`, `basic.html`)
   - Pengaturan `SESSION_LIFETIME`, CSRF, `#[policy]`, dan custom middleware (`share_user` & `require_role`)
6. **[Queues, Workflows, Events, & Scheduling](./06-queues-workflows-events-scheduling.md)**
   - Contoh kode lengkap: `#[job]` (`ProcessProduct`), `#[workflow]` (`ProductLaunch`), `#[derive(Event)]` (`ProductPublished`) + `#[listener]`, `#[schedule::tasks]`, dan `laravel::task::try_join!`
   - Registrasi modul di `src/lib.rs` agar auto-discovery berjalan
7. **[Testing & Upgrade Framework](./07-testing-dan-upgrade.md)**
   - Konfigurasi `src/testing.rs` (`refresh_database()`)
   - HTTP feature tests (`tests/auth_and_roles.rs`, `tests/admin_products.rs`) & job test langsung (`tests/process_product_job.rs`)
   - Faking subsystems, time travel (`app.travel`), & prosedur upgrade `laravel-rust`

---

## Peta Lengkap File Blueprint Aplikasi

| Area | File | Dijelaskan di |
| --- | --- | --- |
| Root & Config | `Cargo.toml`, `.env`, `vite.config.ts`, `resources/css/app.css`, `src/lib.rs`, `src/config/database.rs` | Bab 01 |
| App & Routes | `src/app.rs`, `src/routes/mod.rs`, `src/routes/web.rs`, `src/routes/api.rs`, `src/routes/channels.rs` | Bab 02 |
| Actions & Rules | `src/actions/mod.rs`, `src/actions/products.rs`, `src/rules.rs` | Bab 02, 04 |
| Middleware | `src/http/mod.rs`, `src/http/middleware/mod.rs` (`share_user`, `require_role`) | Bab 02, 05 |
| Handlers | `src/http/handlers/mod.rs`, `products.rs`, `member_products.rs`, `admin_products.rs`, `published_products.rs` | Bab 02 |
| Auth Handlers | `src/http/handlers/auth.rs`, `register.rs`, `dashboard.rs` | Bab 05 |
| Migrations & Seeder | `database/migrations/0001_*` (users, sessions, cache, jobs), `create_products_table.rs`, `database/seeders/mod.rs` | Bab 03 |
| Models | `src/models/mod.rs`, `src/models/product.rs`, `src/models/user.rs` | Bab 03, 05 |
| Views Publik & Error | `layouts/app.html`, `products/index.html`, `products/show.html`, `member/products/index.html`, `errors/{404,403,5xx}.html` | Bab 02, 03 |
| Views Admin | `admin/products/index.html`, `admin/products/create.html`, `admin/products/edit.html` | Bab 02, 04 |
| Views Auth & Dashboard | `auth/login.html`, `auth/register.html`, `dashboard/{admin,editor,basic}.html` | Bab 05 |
| Async & Console | `src/jobs/process_product.rs`, `src/workflows/product_launch.rs`, `src/events/mod.rs`, `src/listeners/mod.rs`, `src/console/mod.rs` | Bab 06 |
| Testing | `src/testing.rs`, `tests/auth_and_roles.rs`, `tests/admin_products.rs`, `tests/process_product_job.rs` | Bab 07 |
