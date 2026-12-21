[← Kembali ke 02: Routing, Handler, & MiniJinja](./02-routing-handler-minijinja.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Validasi & Input Bertipe →](./04-validasi-input-query.md)
---

# Database, Model (`#[model]`), Seeder, & Query

Dokumentasi untuk menulis *migration* forward-only, mendefinisikan model spesifik `Product` beserta *policy* dan *factory* dalam satu file, membuat **seeder dengan default password untuk testing**, serta contoh memanggil data model pada halaman MiniJinja + Tailwind CSS.

## Daftar Isi Halaman Ini
- [1. Alur Kerja Database & Model](#1-alur-kerja-database--model)
- [2. Membuat & Menjalankan Migration (`users` & `products`)](#2-membuat--menjalankan-migration-users--products)
- [3. Mendefinisikan Model, Policy, & Factory (`src/models/product.rs`)](#3-mendefinisikan-model-policy--factory-srcmodelsproductrs)
- [4. Seeder dengan Akun Testing & Default Password](#4-seeder-dengan-akun-testing--default-password)
- [5. Memanggil Model pada Halaman Tertentu (Handler + MiniJinja)](#5-memanggil-model-pada-halaman-tertentu-handler--minijinja)
- [6. Relasi & Operasi Query Bertipe](#6-relasi--operasi-query-bertipe)

---

## 1. Alur Kerja Database & Model

```text
database/
├── migrations/
│   ├── 0001_01_01_000000_create_users_table.rs
│   └── 2026_10_27_143000_create_products_table.rs
└── seeders/
    └── mod.rs                  # Seeder default (#[seeder(default, without_events)])
src/
└── models/
    ├── mod.rs                  # Re-export semua model, policy, dan factory
    ├── user.rs                 # User (#[model], Authenticatable) + UserFactory
    └── product.rs              # Product (#[model]) + ProductPolicy (#[policy]) + ProductFactory
```

---

## 2. Membuat & Menjalankan Migration (`users` & `products`)

Migrasi di Laravel for Rust bersifat **forward-only** (tidak ada fungsi `down`) dan dikompilasi ke binary lewat `laravel::db::migrations!` di `src/app.rs`.

### Tabel `users` dengan Kolom `role`
```rust
// database/migrations/0001_01_01_000000_create_users_table.rs
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("users", |table| {
            table.id();
            table.string("name");
            table.string("email").unique();
            table.string("role").default("basic"); // "admin", "editor", atau "basic"
            table.timestamp("email_verified_at").nullable();
            table.string("password");
            table.remember_token();
            table.timestamps();
        })
        .await
}
```

### Tabel Spesifik `products`
Generate file migrasi baru:
```bash
laravel make:migration create_products_table
```

```rust
// database/migrations/2026_10_27_143000_create_products_table.rs
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("products", |table| {
            table.id();
            table.foreign_id("user_id").constrained().cascade_on_delete();
            table.string("sku").unique();
            table.string("name");
            table.string("slug").unique();
            table.string("category");
            table.text("description");
            table.decimal("price", 12, 2);
            table.integer("stock").default(0);
            table.boolean("is_featured").default(false);
            table.timestamp("published_at").nullable();
            table.timestamps();

            table.index(["category", "published_at"]);
        })
        .await
}
```

> **Catatan:** Untuk tabel bawaan framework, gunakan makro resmi: `laravel::cache::tables!()`, `laravel::feature::table!()`, `laravel::queue::tables!()`, `laravel::session::table!()`, dan `laravel::workflow::tables!()`.

Jalankan migrasi:
```bash
laravel migrate
```

---

## 3. Mendefinisikan Model, Policy, & Factory (`src/models/product.rs`)

Simpan **Model**, **Policy**, dan **Factory** dalam satu file `src/models/product.rs` berurutan dari atas ke bawah: Model → Policy → Factory.

- Makro `#[model]` otomatis menurunkan `Clone`, `Debug`, dan `Serialize` (jangan ditulis ulang).
- Gunakan `#[default]` untuk kolom yang memiliki nilai default di database agar boleh dilewati pada `create!`.
- Gunakan `laravel::numeric::Decimal` untuk nilai uang/harga.

```rust
// src/models/product.rs
use laravel::auth::{Access, policy};
use laravel::model::{BelongsTo, Faker, IntoCreate, create, factory, model};
use laravel::numeric::Decimal;
use laravel::time::Timestamp;

use crate::models::User;

#[model]
pub struct Product {
    pub id: u64,
    pub user_id: u64,
    pub sku: String,
    pub name: String,
    pub slug: String,
    pub category: String,
    pub description: String,
    pub price: Decimal,
    #[default]
    pub stock: i32,
    #[default]
    pub is_featured: bool,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,

    #[belongs_to]
    pub user: BelongsTo<User>,
}

pub struct ProductPolicy;

#[policy]
impl ProductPolicy {
    pub fn manage(user: &User) -> Access {
        if user.role == "admin" || user.role == "editor" {
            Access::allow()
        } else {
            Access::deny("Hanya Admin atau Editor yang dapat mengelola produk.")
        }
    }

    pub fn update(user: &User, product: &Product) -> bool {
        user.role == "admin" || (user.role == "editor" && user.id == product.user_id)
    }

    pub fn delete(user: &User, _product: &Product) -> bool {
        user.role == "admin"
    }
}

#[factory(Product)]
pub struct ProductFactory;

impl ProductFactory {
    fn definition(fake: &mut Faker) -> impl IntoCreate<Product> {
        let name = fake.words(3);
        let slug = format!("{}-{}", name.to_lowercase().replace(' ', "-"), fake.number_between(100, 999));

        create!(Product {
            user: User::factory(),
            sku: format!("SKU-{}", fake.unique().number_between(1000, 9999)),
            name,
            slug,
            category: "Elektronik",
            description: fake.paragraph(2),
            price: Decimal::from(250_000),
            stock: 15,
            is_featured: false,
            published_at: Some(laravel::now()),
        })
    }

    pub fn draft(self) -> Self {
        self.state(|product, _| product.published_at(None::<Timestamp>))
    }

    pub fn featured(self) -> Self {
        self.state(|product, _| product.is_featured(true))
    }
}
```

Ekspor ulang di `src/models/mod.rs`:
```rust
pub mod product;
pub mod user;

pub use product::{Product, ProductFactory, ProductPolicy};
pub use user::{User, UserFactory};
```

---

## 4. Seeder dengan Akun Testing & Default Password

Seeder berikut membuat **3 akun berbeda role** dengan **default password `"password"`** serta **data `Product` awal** sehingga seluruh alur login, role dashboard, dan halaman katalog dapat langsung diuji setelah `laravel migrate:fresh --seed`.

| Role | Email | Password Default | Akses Dashboard |
| :--- | :--- | :--- | :--- |
| `admin` | `admin@example.com` | `password` | Admin Dashboard (`/dashboard` & `/admin/products`) |
| `editor` | `editor@example.com` | `password` | Editor Dashboard (`/dashboard` & `/admin/products`) |
| `basic` | `basic@example.com` | `password` | Basic Member Dashboard (`/dashboard` & `/member/katalog`) |

```rust
// database/seeders/mod.rs
use laravel::db::seeder;
use laravel::model::create;
use laravel::numeric::Decimal;

use crate::models::{Product, User};

#[seeder(default, without_events)]
pub async fn database() -> laravel::Result<()> {
    let admin = create!(User::factory() {
        name: "Admin Utama",
        email: "admin@example.com",
        role: "admin",
        password: "password",
    })
    .await?;

    let editor = create!(User::factory() {
        name: "Editor Katalog",
        email: "editor@example.com",
        role: "editor",
        password: "password",
    })
    .await?;

    let _basic = create!(User::factory() {
        name: "Member Basic",
        email: "basic@example.com",
        role: "basic",
        password: "password",
    })
    .await?;

    // Produk awal yang sudah terbit
    create!(Product {
        user: &admin,
        sku: "KEY-001",
        name: "Keyboard Mechanical TKL",
        slug: "keyboard-mechanical-tkl",
        category: "Periferal",
        description: "Keyboard mechanical switch tactile dengan layout TKL ringkas.",
        price: Decimal::from(750_000),
        stock: 20,
        is_featured: true,
        published_at: Some(laravel::now()),
    })
    .await?;

    create!(Product {
        user: &editor,
        sku: "MOU-002",
        name: "Mouse Wireless Ergonomis",
        slug: "mouse-wireless-ergonomis",
        category: "Periferal",
        description: "Mouse wireless low-latency dengan baterai tahan lama.",
        price: Decimal::from(350_000),
        stock: 35,
        is_featured: false,
        published_at: Some(laravel::now()),
    })
    .await?;

    // Produk draft (belum tampil di katalog publik)
    create!(Product::factory().draft() {
        user: &editor,
        sku: "MON-003",
        name: "Monitor 27 Inch 4K",
        slug: "monitor-27-inch-4k",
        category: "Display",
        price: Decimal::from(4_500_000),
    })
    .await?;

    Ok(())
}
```

Jalankan seeder:
```bash
laravel migrate:fresh --seed
```

---

## 5. Memanggil Model pada Halaman Tertentu (Handler + MiniJinja)

### A. Halaman Katalog Publik (`GET /katalog`)
Menampilkan produk yang sudah terbit beserta filter kategori/pencarian dari `Query<ProductFilters>` dan relasi `user` yang di-*eager-load* dengan `.with(Product::user)`.

```rust
// src/http/handlers/products.rs
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Product;

#[laravel::query]
pub struct ProductFilters {
    pub search: Option<String>,
    pub category: Option<String>,
}

pub async fn index(Query(filters): Query<ProductFilters>) -> laravel::Result<View> {
    let mut query = Product::query()
        .with(Product::user)
        .filter(Product::published_at.is_not_null())
        .order_by(Product::is_featured.desc())
        .order_by(Product::id.desc());

    if let Some(category) = filters.category.as_deref().filter(|c| !c.is_empty()) {
        query = query.filter(Product::category.eq(category));
    }

    if let Some(search) = filters.search.as_deref().filter(|s| !s.is_empty()) {
        query = query.filter(Product::name.contains(search));
    }

    let products = query.get().await?;

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
        filters,
    }))
}
```

Template `resources/views/products/index.html`:
```html
{% extends "layouts.app" %}

{% block title %}{{ title }} - {{ app_name }}{% endblock %}

{% block content %}
<div class="mb-6 flex flex-wrap items-center justify-between gap-4">
    <h1 class="text-2xl font-bold text-slate-900">{{ title }}</h1>

    <form method="GET" action="{{ route('products::index') }}" class="flex gap-2">
        <input
            type="text"
            name="search"
            value="{{ filters.search|default('') }}"
            placeholder="Cari produk..."
            class="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
        <button type="submit" class="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white">
            Cari
        </button>
    </form>
</div>

<div class="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
    {% for product in products %}
        <article class="flex flex-col justify-between rounded-xl border bg-white p-5 shadow-sm">
            <div>
                <div class="mb-2 flex items-center justify-between text-xs text-slate-500">
                    <span>{{ product.category }}</span>
                    <span>SKU: {{ product.sku }}</span>
                </div>
                <h2 class="text-lg font-semibold text-slate-900">
                    <a href="{{ route('products::show', product) }}" class="hover:text-indigo-600">
                        {{ product.name }}
                    </a>
                </h2>
                <p class="mt-2 text-sm text-slate-600">{{ product.description }}</p>
            </div>

            <div class="mt-4 flex items-center justify-between border-t pt-4">
                <span class="font-bold text-indigo-600">Rp {{ product.price }}</span>
                <span class="text-xs text-slate-500">Stok: {{ product.stock }}</span>
            </div>
        </article>
    {% else %}
        <p class="text-slate-500">Belum ada produk yang tersedia.</p>
    {% endfor %}
</div>
{% endblock %}
```

### B. Halaman Manajemen Admin/Editor (`GET /admin/products`)
Menampilkan seluruh produk (termasuk draft) pada handler `src/http/handlers/admin_products.rs` (`admin_products::index`) hanya untuk role `admin` dan `editor`:

```rust
// Di dalam src/http/handlers/admin_products.rs
pub async fn index(Authenticated(user): Authenticated<User>) -> laravel::Result<View> {
    user.authorize(ProductPolicy::manage, ()).await?;

    let products = Product::query()
        .with(Product::user)
        .order_by(Product::id.desc())
        .get()
        .await?;

    Ok(view("admin.products.index", data! {
        title => "Kelola Produk",
        products,
    }))
}
```
*(Template lengkap `resources/views/admin/products/index.html` beserta form `create.html` & `edit.html` tersedia di [02-routing-handler-minijinja.md](./02-routing-handler-minijinja.md)).*

---

## 6. Relasi & Operasi Query Bertipe

Relasi (`#[belongs_to]`, `#[has_many]`, `#[has_one]`, `#[belongs_to_many]`) **tidak pernah di-lazy-load** di Laravel for Rust:
- Gunakan `.with(Product::user)` atau `.with((Post::user, Post::comments))` untuk *eager loading*.
- Gunakan `with_count` bila hanya membutuhkan jumlah relasi.
- Gunakan `create!` dan `update!` agar field dengan `#[default]` dan timestamp terkelola otomatis.

---
[← Kembali ke 02: Routing, Handler, & MiniJinja](./02-routing-handler-minijinja.md) | [Daftar Isi](./README.md) | [Lanjut ke 04: Validasi & Input Bertipe →](./04-validasi-input-query.md)
