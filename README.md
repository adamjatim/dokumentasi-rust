# Dokumentasi Laravel for Rust

Catatan teknis dan panduan pengembangan aplikasi web full-stack menggunakan **Laravel for Rust** (`laravel-rust` v0.4) dengan frontend **Inertia v3 + React + TypeScript + Tailwind CSS v4**, diselaraskan dengan standar dan *skills* pada `.agents/`.

> **Dokumentasi Resmi Framework (Sesuai Versi Terpasang):**
> Jangan menebak API dari Laravel PHP atau framework Rust lain. Lokasi dokumentasi Markdown bawaan `laravel-rust` dapat dicek dengan:
> ```bash
> node .agents/skills/writing-laravel-rust-apps/scripts/docs-path.mjs
> ```

## Daftar Materi (Roadmap)

1. **[Setup & Instalasi Awal](./01-setup-instalasi.md)**
   - Prasyarat sistem (Git, Rust >= 1.99, C Compiler/MSYS2, Laravel CLI, Node.js LTS)
   - Pembuatan proyek baru & konfigurasi database (PostgreSQL / SQLite)
   - Struktur direktori proyek, perintah harian, dan build production
2. **[Routing, Handler, Action, & Inertia Frontend](./02-routing-handler-inertia.md)**
   - Alur modul & konfigurasi `src/app.rs`
   - Routing (`src/routes/web.rs`), route model binding, `route!`, & `redirect!`
   - Resource-oriented lean handlers, sub-resource handlers, & action functions (`src/actions/`)
   - Frontend Inertia v3 + React + TypeScript + Tailwind CSS v4 (`inertia::render`, `props!`, `<Link>`, `<Form>`)
3. **[Database, Model (`#[model]`), Factory, & Query](./03-database-model-query.md)**
   - Migration *forward-only* (`&mut Transaction<'_>`) & makro tabel bawaan
   - Definisi `#[model]`, `#[policy]`, dan `#[factory]` dalam satu file model
   - Relasi & eager loading (`.with(...)`, `with_count`), seeder (`#[seeder]`), serta query builder bertipe (`create!`, `update!`)
4. **[Validasi, Input Body (`Valid<T>`), & Query String (`Query<T>`)](./04-validasi-input-query.md)**
   - Pemisahan `Valid<T>` (`#[laravel::input(fills = ...)]`) vs `Query<T>` (`#[laravel::query]`)
   - Otorisasi input (`anyone`, `authenticated`, `authorize(...)`)
   - Partial update (`Sometimes<T>`), `Decimal`, dan custom validation rules
5. **[Autentikasi, Session, CSRF, Policy, & Middleware](./05-auth-session-policy-middleware.md)**
   - `Authenticatable`, `#[serde(skip)]` pada `PasswordHash` & `RememberToken`, serta `#[laravel::auth::page(...)]`
   - Login dengan throttling (`Limit::per_minute(5)`), logout, `Authenticated<User>`, & `Auth<User>`
   - Pengaturan `SESSION_LIFETIME`, proteksi CSRF otomatis, otorisasi `#[policy]`, dan custom `#[middleware]`
6. **[Queues, Workflows, Events, & Scheduling](./06-queues-workflows-events-scheduling.md)**
   - Memilih `#[job]`, `#[workflow]`, `#[listener]`, `#[schedule::tasks]`, atau `laravel::task`
   - Registrasi modul agar auto-discovery berjalan dan pola *thin schedule*
7. **[Testing & Upgrade Framework](./07-testing-dan-upgrade.md)**
   - HTTP feature tests (`#[laravel::test]`, `refresh_database()`, factories, subsystem fakes)
   - Menguji job langsung (`app.job(...)`) dan time travel (`app.travel(...)`)
   - Prosedur upgrade `laravel-rust` menggunakan `<docs>/upgrade.md`
