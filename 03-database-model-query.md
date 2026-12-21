###### [← Kembali ke 02: Routing, Handler, & MiniJinja](./02-routing-handler-minijinja.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Auth, CSRF, Session, & Middleware →](./04-auth-session-csrf-middleware.md)
---
# Database, Model (`#[model]`), & Query Data

Dokumentasi pribadi untuk membuat tabel melalui *migration*, mengisi data awal dengan *seeder*, mendefinisikan *struct* model dengan `#[model]`, menyembunyikan data sensitif, serta melakukan operasi query dan CRUD di dalam *handler*.

## Daftar Isi Halaman Ini
- [1. Alur Kerja Database & Model di Laravel Rust](#1-alur-kerja-database--model-di-laravel-rust)
- [2. Membuat & Menjalankan Migration](#2-membuat--menjalankan-migration)
- [3. Mendefinisikan Model](#3-mendefinisikan-model)
- [4. Membuat Seeder](#4-membuat-seeder)
- [5. Operasi Query & CRUD di Dalam Handler](#5-operasi-query--crud-di-dalam-handler)
- [6. Cheat Sheet Query Builder](#6-cheat-sheet-query-builder)

---

## 1. Alur Kerja Database & Model di Laravel Rust

```text
database/
├── migrations/
│   ├── mod.rs                  # 1. Daftarkan migrasi lewat makro laravel::db::migrations!
│   └── 2026_01_01_create_posts.rs  # 2. Definisi skema tabel (forward-only async)
└── seeders/
    ├── mod.rs                  # 3. Daftarkan seeder utama (DatabaseSeeder)
    └── post_seeder.rs          # 4. Script pengisi data awal / dummy
src/
└── models/
    ├── mod.rs                  # 5. Export modul model (pub mod post;)
    └── post.rs                 # 6. Definisi struct #[model] (padanan Eloquent Model)
```

---

## 2. Membuat & Menjalankan Migration

Berbeda dengan Laravel PHP yang memiliki fungsi `up()` dan `down()`, migrasi di Laravel Rust bersifat **forward-only** (hanya maju ke depan) dan dikompilasi langsung ke dalam binary aplikasi.

### Langkah 1: Generate file migration baru
```bash
laravel make:migration create_posts_table
```

### Langkah 2: Isi skema tabel (`database/migrations/..._create_posts_table.rs`)
```rust
use laravel::db::schema::{Blueprint, Schema};
use laravel::db::Connection;
use laravel::Result;

pub async fn migrate(db: &Connection) -> Result<()> {
    Schema::create(db, "posts", |table: &mut Blueprint| {
        table.id();
        table.foreign_id("user_id").constrained("users").on_delete_cascade();
        table.string("title");
        table.text("content");
        table.boolean("is_published").default(false);
        table.timestamps();
    })
    .await
}
```

### Langkah 3: Daftarkan migration
Pastikan file migrasi baru sudah terdaftar di `database/migrations/mod.rs` (atau di dalam `src/app.rs` sesuai struktur proyek) melalui makro `laravel::db::migrations!`.

### Langkah 4: Jalankan migrasi
```bash
laravel migrate
```

---

## 3. Mendefinisikan Model

Gunakan makro atribut `#[model]` untuk mengubah *struct* Rust menjadi model database yang mendukung query bergaya Eloquent dan serialisasi JSON otomatis.

### Contoh Model Umum (`src/models/post.rs`)
```rust
use chrono::{DateTime, Utc};
use laravel::db::model;

#[model]
pub struct Post {
    pub id: i64,
    pub user_id: i64,
    pub title: String,
    pub content: String,
    pub is_published: bool,
    pub created_at: Option<DateTime<Utc>>,
    pub updated_at: Option<DateTime<Utc>>,
}
```

> **Catatan Nama Tabel:** Secara otomatis, makro `#[model]` akan memetakan nama struct bentuk tunggal (*singular*) seperti `Post` ke nama tabel bentuk jamak (*plural*) `posts`. Jika nama tabel berbeda, gunakan atribut `#[model(table = "nama_tabel_khusus")]`.

### Menyembunyikan Field Sensitif (`#[serde(skip_serializing)]`)
Jika model memiliki kolom rahasia (seperti `password`, `remember_token`, atau `api_token`), pasang `#[serde(skip_serializing)]` agar data tersebut tidak pernah bocor saat dikirim ke JSON response maupun template MiniJinja:

```rust
use laravel::auth::PasswordHash;
use laravel::db::model;

#[model]
pub struct User {
    pub id: i64,
    pub name: String,
    pub email: String,

    #[serde(skip_serializing)]
    pub password: PasswordHash,

    #[serde(skip_serializing)]
    pub remember_token: Option<String>,
}
```

### Daftarkan Model di `src/models/mod.rs`
```rust
pub mod post;
pub mod user;
```

---

## 4. Membuat Seeder

Seeder berguna untuk mengisi data awal saat pengembangan atau setelah menjalankan `laravel migrate:fresh --seed`.

### Contoh `database/seeders/post_seeder.rs`
```rust
use crate::models::post::Post;
use laravel::db::Connection;
use laravel::Result;

pub async fn run(db: &Connection) -> Result<()> {
    Post::query(db)
        .insert(Post {
            id: 0, // Diabaikan/auto-increment oleh database
            user_id: 1,
            title: "Belajar Laravel Rust".to_string(),
            content: "Catatan pertama menggunakan #[model] dan query builder.".to_string(),
            is_published: true,
            created_at: None,
            updated_at: None,
        })
        .await?;

    Ok(())
}
```

Jalankan seeder melalui CLI:
```bash
# Jalankan seeder spesifik
laravel db:seed --seeder=post

# Atau reset seluruh database dan jalankan semua seeder
laravel migrate:fresh --seed
```

---

## 5. Operasi Query & CRUD di Dalam Handler

Di Laravel Rust, seluruh operasi database bersifat asynchronous sehingga wajib menggunakan `.await` dan diakhiri operator `?` (atau ditangani dengan `match`) untuk meneruskan error.

### Contoh Lengkap (`src/http/handlers/post_handler.rs`)
```rust
use crate::models::post::Post;
use laravel::db::Database;
use laravel::http::{Redirect, Request, Response, View};
use serde::Deserialize;

// Struct untuk menangkap input form POST
#[derive(Deserialize)]
pub struct StorePostInput {
    pub title: String,
    pub content: String,
}

// 1. READ ALL (Mengambil semua data & kirim ke MiniJinja)
pub async fn index(req: Request) -> laravel::Result<Response> {
    let db = req.db();

    let posts = Post::query(db)
        .where_eq("is_published", true)
        .order_by_desc("created_at")
        .get()
        .await?;

    Ok(View::render("posts/index", serde_json::json!({
        "posts": posts
    })))
}

// 2. READ ONE (Mencari satu data berdasarkan ID dari URL)
pub async fn show(req: Request) -> laravel::Result<Response> {
    let db = req.db();
    let id: i64 = req.param("id")?;

    // find_or_fail otomatis mengembalikan halaman 404 jika data tidak ditemukan
    let post = Post::find_or_fail(db, id).await?;

    Ok(View::render("posts/show", serde_json::json!({
        "post": post
    })))
}

// 3. CREATE (Menyimpan data baru dari form)
pub async fn store(req: Request) -> laravel::Result<Response> {
    let db = req.db();
    let input: StorePostInput = req.form().await?;

    Post::query(db)
        .insert(Post {
            id: 0,
            user_id: 1, // Nantinya diambil dari user yang sedang login (auth)
            title: input.title,
            content: input.content,
            is_published: true,
            created_at: None,
            updated_at: None,
        })
        .await?;

    Ok(Redirect::to("/posts"))
}

// 4. UPDATE (Mengubah data berdasarkan ID)
pub async fn update(req: Request) -> laravel::Result<Response> {
    let db = req.db();
    let id: i64 = req.param("id")?;
    let input: StorePostInput = req.form().await?;

    Post::query(db)
        .where_eq("id", id)
        .update(serde_json::json!({
            "title": input.title,
            "content": input.content,
        }))
        .await?;

    Ok(Redirect::to(&format!("/posts/{}", id)))
}

// 5. DELETE (Menghapus data berdasarkan ID)
pub async fn destroy(req: Request) -> laravel::Result<Response> {
    let db = req.db();
    let id: i64 = req.param("id")?;

    Post::query(db)
        .where_eq("id", id)
        .delete()
        .await?;

    Ok(Redirect::to("/posts"))
}
```

---

## 6. Cheat Sheet Query Builder

| Operasi | Laravel PHP (Eloquent) | Laravel Rust (`#[model]`) |
| :--- | :--- | :--- |
| Ambil semua data | `Post::all()` | `Post::query(db).get().await?` |
| Cari berdasarkan ID | `Post::find($id)` | `Post::find(db, id).await?` |
| Cari ID (404 jika kosong) | `Post::findOrFail($id)` | `Post::find_or_fail(db, id).await?` |
| Filter kondisi `=` | `Post::where('status', 1)->get()` | `Post::query(db).where_eq("status", 1).get().await?` |
| Urutkan terbaru | `Post::latest()->get()` | `Post::query(db).order_by_desc("created_at").get().await?` |
| Ambil 1 baris pertama | `Post::where(...)->first()` | `Post::query(db).where_eq(...).first().await?` |
| Hapus data | `Post::where('id', $id)->delete()` | `Post::query(db).where_eq("id", id).delete().await?` |

---
[← Kembali ke 02: Routing, Handler, & MiniJinja](./02-routing-handler-minijinja.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Auth, CSRF, Session, & Middleware →](./04-auth-session-csrf-middleware.md)
