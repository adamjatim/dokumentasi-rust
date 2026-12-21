###### [← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, & Query →](./03-database-model-query.md)
---

# Routing, Handler, Action, & Inertia Frontend

Dokumentasi untuk mendefinisikan *route*, menulis *handler* yang ramping dan berorientasi resource (*resource-oriented*), mengekstrak *sub-resource* dan *action functions*, serta merender halaman **Inertia v3 + React + TypeScript + Tailwind CSS v4**.

## Daftar Isi Halaman Ini
- [1. Alur Kerja Modul & Konfigurasi di `src/app.rs`](#1-alur-kerja-modul--konfigurasi-di-srcapprs)
- [2. Mendefinisikan Route (`src/routes/web.rs`)](#2-mendefinisikan-route-srcrouteswebrs)
- [3. Resource-Oriented & Lean Handlers](#3-resource-oriented--lean-handlers)
- [4. Sub-Resource Handlers & Action Functions](#4-sub-resource-handlers--action-functions)
- [5. Inertia v3, React, TypeScript, & Tailwind v4](#5-inertia-v3-react-typescript--tailwind-v4)

---

## 1. Alur Kerja Modul & Konfigurasi di `src/app.rs`

Di Rust, setiap file baru wajib didaftarkan ke pohon modul (`mod`) agar ikut dikompilasi—jika lupa menambahkan `mod`, Rust akan melewati file tersebut tanpa peringatan.

```text
src/
├── lib.rs                      # Deklarasi modul tingkat crate (http, models, routes, actions, ...)
├── app.rs                      # Registrasi routes, middleware, auth, dan migrations
├── routes/
│   ├── mod.rs
│   └── web.rs                  # Definisi route web (session, cookie, CSRF, Inertia)
└── http/
    ├── mod.rs
    ├── middleware/
    │   └── handle_inertia_requests.rs
    └── handlers/
        ├── mod.rs
        └── posts.rs            # Handler resource Post
```

Pada `src/app.rs`, route web, API, channels, dan middleware Inertia didaftarkan dalam `Application::configure()`:

```rust
use laravel::foundation::ApplicationBuilder;
use laravel::{Application, inertia, model};

use crate::http::middleware::HandleInertiaRequests;
use crate::models::User;
use crate::routes;

laravel::db::migrations!(fn migrations = "database/migrations");

pub fn configure() -> ApplicationBuilder {
    Application::configure()
        .with_migrations(migrations())
        .with_schema(laravel::db::schema!("database/schema"))
        .with_auth(|auth, _| {
            auth.session::<model::Users<User>>();
        })
        .with_routing(|routing, _| {
            routing
                .web(routes::web::routes)
                .api(routes::api::routes)
                .channels(routes::channels::routes)
                .health("/up");
        })
        .with_middleware(|middleware, _| {
            middleware.web(|web| {
                web.append(inertia::middleware(HandleInertiaRequests));
            });
        })
}

pub fn create() -> Application {
    configure().create()
}
```

---

## 2. Mendefinisikan Route (`src/routes/web.rs`)

Route didefinisikan menggunakan `&mut Router` (biasanya parameter bernama `route`) dengan `use laravel::prelude::*;`.

```rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::{posts, published_posts, welcome};

pub fn routes(route: &mut Router) {
    // Route dasar
    route.get("/", welcome::show);

    // Route dengan parameter & route model binding ({post} otomatis memuat Post atau 404)
    route.get("/posts", posts::index);
    route.get("/posts/{post}", posts::show);

    // Route terproteksi dengan middleware & prefix
    route.middleware(Authenticate).group(|route| {
        route.get("/posts/create", posts::create);
        route.post("/posts", posts::store);
        route.get("/posts/{post}/edit", posts::edit);
        route.patch("/posts/{post}", posts::update);
        route.delete("/posts/{post}", posts::destroy);

        // Sub-resource route untuk aksi non-CRUD
        route.post("/posts/{post}/publish", published_posts::store);
    });

    // Grouping dengan prefix
    route.prefix("/admin").middleware(Authenticate).group(|route| {
        route.get("/dashboard", posts::index);
    });

    route.fallback(async || laravel::abort(404));
}
```

### Menghubungkan Route Berdasarkan Handler (`route!` & `redirect!`)
Di Laravel for Rust, link dan redirect merujuk langsung ke fungsi *handler* sehingga perubahan URI tidak mematahkan kode pemanggil:

```rust
let url = route!(posts::show, &post)?;
return Ok(redirect!(posts::show, &post));
```

Periksa seluruh route aktif lewat CLI:
```bash
laravel route:list
```

---

## 3. Resource-Oriented & Lean Handlers

Organisasikan `src/http/handlers/` per resource dengan maksimal 7 aksi CRUD standar:
- `index` — daftar resource
- `create` — tampilkan form pembuatan
- `store` — validasi dan simpan resource baru
- `show` — tampilkan satu resource
- `edit` — tampilkan form edit
- `update` — validasi dan perbarui resource
- `destroy` — hapus resource

Jaga handler tetap ramping: terima input bertipe (`post: Post`, `Valid(input): Valid<NewPost>`, `Query(filters): Query<PostFilters>`, `Authenticated(user): Authenticated<User>`), lakukan otorisasi, jalankan operasi model/action, lalu kembalikan `inertia::render(...)`, `redirect!(...)`, atau `Json(...)`.

```rust
// src/http/handlers/posts.rs
use laravel::inertia::{self, Page, props};
use laravel::model::create;
use laravel::prelude::*;

use crate::models::{Post, User};

#[laravel::input(fills = Post)]
#[validate(authenticated)]
pub struct NewPost {
    #[validate(required, max_length(255))]
    pub title: String,
    #[validate(required)]
    pub body: String,
}

pub async fn index() -> laravel::Result<Page> {
    let posts = Post::query().latest(Post::created_at).get().await?;

    Ok(inertia::render("Posts/Index", props! { posts }))
}

pub async fn show(post: Post) -> Page {
    inertia::render("Posts/Show", props! { post })
}

pub async fn store(
    Authenticated(user): Authenticated<User>,
    Valid(input): Valid<NewPost>,
) -> laravel::Result<Redirect> {
    let post = create!(Post { user: &user, ..input }).await?;

    Ok(redirect!(show, &post))
}
```

> **Catatan:** Jangan menaruh logika bisnis panjang atau panggilan API eksternal di handler. Gunakan *action functions* di `src/actions/` atau *queued jobs* di `src/jobs/`.

---

## 4. Sub-Resource Handlers & Action Functions

### Ekstrak Sub-Resource untuk Aksi Non-CRUD
Alih-alih menambah fungsi verb kustom (`publish`, `archive`, `resend`) ke handler yang sudah ada, buat modul sub-resource baru:
- Menerbitkan post → `src/http/handlers/published_posts.rs` (`store`, `destroy`)
- Mengarsipkan proyek → `src/http/handlers/project_archives.rs` (`store`, `destroy`)
- Mengirim ulang undangan → `src/http/handlers/invitation_resends.rs` (`store`)

### Action Functions (`src/actions/`)
Ketika operasi multi-langkah dipakai ulang di handler, job, atau command, ekstrak sebagai fungsi `async` biasa di `src/actions/` (tanpa membungkusnya dalam struct kosong):

```rust
// src/actions/posts.rs
use laravel::model::update;

use crate::events::PostPublished;
use crate::models::Post;

pub async fn publish(mut post: Post) -> laravel::Result<Post> {
    update!(post { published_at: laravel::now() }).await?;

    PostPublished { post_id: post.id }.dispatch().await?;

    Ok(post)
}
```

Lalu panggil dari sub-resource handler:

```rust
// src/http/handlers/published_posts.rs
use laravel::prelude::*;

use crate::actions;
use crate::http::handlers::posts;
use crate::models::Post;

pub async fn store(post: Post) -> laravel::Result<Redirect> {
    let post = actions::posts::publish(post).await?;

    Ok(redirect!(posts::show, &post))
}
```

---

## 5. Inertia v3, React, TypeScript, & Tailwind v4

Aplikasi ini menggunakan **Inertia v3** dengan **React + TypeScript + Tailwind CSS v4** (melalui Vite Plus).

### Pemetaan Halaman & Shared Props
- `inertia::render("Posts/Index", props! { posts })` merender komponen `resources/js/pages/Posts/Index.tsx`.
- Shared props global (seperti `name`, `status`, dan `auth.user`) dikonfigurasi di `src/http/middleware/handle_inertia_requests.rs` lewat `HandleInertiaRequests::share`.
- Hanya kirim props yang benar-benar dibutuhkan halaman; jangan membocorkan kolom sensitif (`password`, `remember_token`).
- Untuk pesan sekali tampil setelah redirect, panggil `inertia::flash(...)` sebelum mengembalikan `Redirect`, lalu baca di React via `usePage().flash` (cek tipe sebelum render, mis. `typeof toast === 'string'`).

### Konvensi React & Inertia v3
- Definisikan tipe props TypeScript secara eksplisit sesuai payload `props! { ... }`. Tandai relasi sebagai opsional (`comments?: Comment[]`) bila bisa dikirim belum ter-*load*.
- Selalu gunakan `<Link>` dari `@inertiajs/react` untuk navigasi internal (bukan tag `<a>`).
- Utamakan komponen `<Form>` dari `@inertiajs/react` untuk pengiriman form karena otomatis menangani CSRF, error validasi, state `processing`, dan reset. Gunakan `useForm` hanya jika butuh kontrol programatik.
- Untuk *deferred props*, tangani kondisi awal `undefined` dengan *loading* atau *skeleton state*.

Contoh halaman `resources/js/pages/Posts/Index.tsx`:

```tsx
import { Form, Link } from '@inertiajs/react';

interface Post {
    id: number;
    title: string;
    body: string;
}

interface Props {
    posts: Post[];
}

export default function Index({ posts }: Props) {
    return (
        <div className="mx-auto max-w-3xl space-y-6 p-6">
            <h1 className="text-2xl font-bold">Daftar Post</h1>

            <Form action="/posts" method="post" className="space-y-4">
                {({ errors, processing }) => (
                    <>
                        <div>
                            <input
                                type="text"
                                name="title"
                                placeholder="Judul post"
                                className="w-full rounded border px-3 py-2"
                            />
                            {errors.title && (
                                <p className="text-sm text-red-600">{errors.title}</p>
                            )}
                        </div>
                        <button
                            type="submit"
                            disabled={processing}
                            className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
                        >
                            Simpan
                        </button>
                    </>
                )}
            </Form>

            <ul className="space-y-3">
                {posts.map((post) => (
                    <li key={post.id} className="rounded border p-4">
                        <Link href={`/posts/${post.id}`} className="font-semibold hover:underline">
                            {post.title}
                        </Link>
                    </li>
                ))}
            </ul>
        </div>
    );
}
```

### Konvensi Tailwind CSS v4
- Konfigurasi tema Tailwind v4 diletakkan di `resources/css/app.css` menggunakan `@import "tailwindcss";` dan `@theme` (jangan membuat `tailwind.config.js`).
- Hindari utilitas v3 yang usang (`bg-opacity-*` → `bg-blue-500/50`, `flex-shrink-*` → `shrink-*`, `flex-grow-*` → `grow-*`) dan utamakan `gap-*` untuk jarak antar elemen sejajar.

### Verifikasi Frontend
```bash
npm run types:check   # TypeScript check
npm run check         # Vite Plus lint/format check
npm run build         # Build aset production
```

---
[← Kembali ke 01: Setup & Instalasi](./01-setup-instalasi.md) | [Daftar Isi](./README.md) | [Lanjut ke 03: Database, Model, & Query →](./03-database-model-query.md)
