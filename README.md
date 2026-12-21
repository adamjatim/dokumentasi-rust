# Dokumentasi Pribadi Laravel Rust

Catatan teknis dan panduan pengembangan aplikasi web menggunakan **Laravel Rust**.

## Daftar Materi (Roadmap)

1. **[Setup & Instalasi Awal](./01-setup-instalasi.md)**
   - Prasyarat sistem (Git, Rust, GCC/MSYS2, Laravel CLI, Node.js)
   - Pembuatan proyek baru & konfigurasi database (PostgreSQL / SQLite)
   - Struktur direktori, migrasi awal, dan build production
2. **[Routing, Handler, & MiniJinja Views](./02-routing-handler-minijinja.md)** *(Segera hadir)*
   - Definisi route (`GET`, `POST`, parameter URL)
   - Pembuatan fungsi handler `async` dan registrasi modul
   - Rendering template HTML dengan MiniJinja & pengiriman data ke view
3. **[Database, Model (`#[model]`), & Query](./03-database-model-query.md)** *(Segera hadir)*
   - Membuat migration & seeder
   - Definisi struct model dan operasi CRUD / query di dalam handler
4. **[Autentikasi, CSRF, Session, & Middleware Hak Akses](./04-auth-session-csrf-middleware.md)** *(Segera hadir)*
   - Halaman login & proteksi form dengan token CSRF
   - Pengaturan durasi session (auto-logout saat tidak aktif)
   - Custom middleware untuk membatasi akses halaman tertentu (misal: halaman Admin)
