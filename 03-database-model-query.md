###### [← Kembali ke 02: Routing, Handler, & Inertia](./02-routing-handler-inertia.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Validasi & Input Bertipe →](./04-validasi-input-query.md)
---

# Database, Model (`#[model]`), Factory, & Query

Dokumentasi untuk menulis *migration* forward-only, mendefinisikan model dengan `#[model]`, menyatukan *policy* dan *factory* dalam satu file model, membuat *seeder*, serta melakukan operasi query bertipe (*type-safe*).

## Daftar Isi Halaman Ini
- [1. Alur Kerja Database & Model](#1-alur-kerja-database--model)
- [2. Membuat & Menjalankan Migration](#2-membuat--menjalankan-migration)
- [3. Mendefinisikan Model, Policy, & Factory](#3-mendefinisikan-model-policy--factory)
- [4. Relasi & Menghindari N+1 Query](#4-relasi--menghindari-n1-query)
- [5. Membuat Seeder](#5-membuat-seeder)
- [6. Operasi Query & CRUD Bertipe](#6-operasi-query--crud-bertipe)

---

## 1. Alur Kerja Database & Model

```text
database/
├── migrations/                 # Migrasi forward-only; dikompilasi oleh laravel::db::migrations! di src/app.rs
│   └── 2026_10_27_143000_create_posts_table.rs
└── seeders/
    └── mod.rs                  # Seeder default (#[seeder(default, without_events)])
src/
└── models/
    ├── mod.rs                  # Re-export semua model, policy, dan factory
    └── post.rs                 # Post (#[model]), PostPolicy (#[policy]), & PostFactory (#[factory])
```

---

## 2. Membuat & Menjalankan Migration

Migrasi di Laravel for Rust bersifat **forward-only** (tidak ada fungsi `down` atau perintah rollback) dan dikompilasi ke dalam binary melalui `laravel::db::migrations!` di `src/app.rs`.

### Langkah 1: Generate File Migration
```bash
laravel make:migration create_posts_table
```

### Langkah 2: Tulis Skema Tabel
Secara default, gunakan `&mut Transaction<'_>` agar migrasi berjalan di dalam transaksi. Gunakan `&Connection` hanya jika pernyataan SQL tidak bisa berjalan di dalam transaksi (misalnya pembuatan index concurrent di PostgreSQL).

```rust
// database/migrations/2026_10_27_143000_create_posts_table.rs
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("posts", |table| {
            table.id();
            table.foreign_id("user_id").constrained().cascade_on_delete();
            table.string("title");
            table.text("body");
            table.integer("votes").default(0);
            table.timestamp("published_at").nullable();
            table.timestamps();

            table.index(["user_id", "published_at"]);
        })
        .await
}
```

> **Aturan Penting:**
> - Jangan mengubah atau mengganti nama file migrasi yang sudah dijalankan di environment bersama/production—buat file migrasi maju yang baru. Saat pengembangan lokal sebelum rilis, Anda bisa mengedit migrasi baru lalu menjalankan `laravel migrate:fresh`.
> - Untuk tabel bawaan framework, gunakan makro resmi: `laravel::cache::tables!()`, `laravel::feature::table!()`, `laravel::queue::tables!()`, `laravel::session::table!()`, dan `laravel::workflow::tables!()`.

### Langkah 3: Jalankan Migrasi
```bash
laravel migrate
```

---

## 3. Mendefinisikan Model, Policy, & Factory

Simpan **Model**, **Enum khusus model**, **Policy**, dan **Factory** dalam satu file `src/models/<model>.rs` dengan urutan dari atas ke bawah: Model → Policy → Factory, lalu ekspor ulang di `src/models/mod.rs`.

### Aturan `#[model]`
- Makro `#[model]` otomatis menurunkan `Clone`, `Debug`, dan `Serialize`—**jangan** menulis `#[derive(Clone, Debug, Serialize)]` lagi.
- Tandai kolom yang memiliki nilai default di database dengan `#[default]` agar bisa dilewati saat memanggil `create!` dan tetap menerima nilai hasil generate database.
- Bungkus kolom nullable dengan `Option<T>`.
- Sembunyikan field sensitif (`PasswordHash`, `RememberToken`, token API) dengan `#[serde(skip)]`.

```rust
// src/models/post.rs
use laravel::auth::policy;
use laravel::model::{BelongsTo, Faker, HasMany, IntoCreate, create, factory, model};
use laravel::time::Timestamp;

use crate::models::{Comment, User};

#[model]
pub struct Post {
    pub id: u64,
    pub user_id: u64,
    pub title: String,
    pub body: String,
    #[default]
    pub votes: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub user: BelongsTo<User>,
    #[has_many]
    pub comments: HasMany<Comment>,
}

pub struct PostPolicy;

#[policy]
impl PostPolicy {
    pub fn update(user: &User, post: &Post) -> bool {
        user.id == post.user_id
    }

    pub fn delete(user: &User, post: &Post) -> bool {
        user.id == post.user_id
    }
}

#[factory(Post)]
pub struct PostFactory;

impl PostFactory {
    fn definition(fake: &mut Faker) -> impl IntoCreate<Post> {
        create!(Post {
            user: User::factory(),
            title: fake.sentence(4),
            body: fake.paragraph(3),
        })
    }

    pub fn published(self) -> Self {
        self.state(|post, _| post.published_at(laravel::now()))
    }
}
```

Jangan lupa ekspor di `src/models/mod.rs`:
```rust
pub mod post;
pub mod user;

pub use post::{Post, PostFactory, PostPolicy};
pub use user::{User, UserFactory};
```

---

## 4. Relasi & Menghindari N+1 Query

Relasi (`#[belongs_to]`, `#[has_many]`, `#[has_one]`, `#[belongs_to_many]`) **tidak pernah di-lazy-load** di Laravel for Rust.

- **Eager loading** saat mengambil daftar data:
  ```rust
  let posts = Post::query()
      .with((Post::user, Post::comments))
      .get()
      .await?;
  ```
- **Hitung jumlah relasi** tanpa memuat seluruh baris dengan `with_count`:
  ```rust
  let posts = Post::query()
      .with_count(Post::comments)
      .get()
      .await?;
  ```
- **Query relasi secara eksplisit** dari instance model:
  ```rust
  let comments = post.comments().get().await?;
  ```

---

## 5. Membuat Seeder

Seeder ditulis menggunakan atribut `#[seeder]` di `database/seeders/`:

```rust
// database/seeders/mod.rs
use laravel::db::seeder;
use laravel::model::create;

use crate::models::User;

#[seeder(default, without_events)]
pub async fn database() -> laravel::Result<()> {
    create!(User::factory() {
        name: "Test User",
        email: "test@example.com",
    })
    .await?;

    Ok(())
}
```

Jalankan seeder lewat CLI:
```bash
laravel db:seed --seeder=users
laravel migrate:fresh --seed
```

---

## 6. Operasi Query & CRUD Bertipe

Gunakan kolom model bertipe (`Post::title`, `Post::votes`, `Post::published_at`) agar nama kolom dan tipe nilainya diperiksa saat kompilasi.

```rust
use laravel::model::{create, update};

// 1. Query dengan filter & urutan bertipe
let top_posts = Post::query()
    .filter(Post::votes.gt(100) & Post::published_at.is_not_null())
    .order_by(Post::published_at.desc())
    .order_by(Post::id.desc()) // Tie-breaker deterministik
    .get()
    .await?;

// 2. Cari satu record (otomatis 404 jika tidak ditemukan)
let post = Post::find_or_fail(id).await?;

// 3. Create menggunakan macro create!
let mut post = create!(Post {
    user: &user,
    title: &input.title,
    body: &input.body,
})
.await?;

// 4. Update menggunakan macro update!
update!(post {
    title: &input.title,
    published_at: laravel::now(),
})
.await?;

// 5. Delete
Post::query()
    .filter(Post::id.eq(post.id))
    .delete()
    .await?;
```

> **Keamanan Query:**
> - Jangan pernah menginterpolasi input user ke raw SQL—selalu gunakan parameter binding dan *allow-list* kolom pengurutan yang dipilih user.
> - Gunakan *chunking* untuk dataset besar dan selalu pasangkan *pagination* dengan `order_by` yang deterministik (tambahkan tie-breaker unik seperti `Post::id.desc()`).

---
[← Kembali ke 02: Routing, Handler, & Inertia](./02-routing-handler-inertia.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Validasi & Input Bertipe →](./04-validasi-input-query.md)
