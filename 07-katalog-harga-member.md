# Bab 07 — Katalog Harga Member
###### [← Sebelumnya: 06 — Role, Middleware, & Dashboard](./06-role-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 08: Kelola Produk →](./08-kelola-produk.md)

---

## 🎯 Konteks

Di Bab 6, sistem sudah tahu **siapa** yang sedang login dan **apa** rolenya. Tapi ada satu hal yang belum terjadi: **harga masih sama untuk semua orang**. Guest melihat harga yang sama dengan member, padahal di toko grosir, pelanggan terdaftar seharusnya mendapat harga lebih murah.

Bab ini adalah bab pertama yang memanfaatkan `user` dari `share_context` untuk hal bisnis nyata — bukan sekadar authorization (yang sudah dibahas di Bab 6), tapi **pembedaan tampilan berdasarkan identitas**.

Setelah bab ini selesai:

- Kolom `member_price` ada di `products` dan `Product`.
- Guest melihat harga normal; member (semua yang login) melihat harga member dengan coret harga normal.
- Halaman **detail produk** ada di `/katalog/{product}` — menampilkan informasi lengkap satu produk.
- Halaman katalog menampilkan badge "Harga Member" bagi pengguna login.

Yang **belum** dilakukan di bab ini: **pesanan online** dan **keranjang**. Member baru bisa *melihat* harga lebih murah — belum bisa *membeli*. Keranjang dan order masuk Bab 9 (kasir POS) dan bab pesanan online setelahnya.

---

## 🗄️ Migration — Tambah Kolom `member_price`

Buat file `database/migrations/2024_01_01_000003_add_member_price_to_products_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct AddMemberPriceToProductsTable;

impl Migration for AddMemberPriceToProductsTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("products", |table| {
                table.integer("member_price").nullable();
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("products", |table| {
                table.drop_column("member_price");
            })
            .await
    }
}
```

### 1. `nullable()` — kenapa?

`member_price` dibuat nullable, bukan non-nullable dengan default. Alasannya:

- Ada kemungkinan suatu produk **tidak punya harga member** — misalnya produk baru yang belum di-set harganya. Tipe `Option<i64>` di Rust mencerminkan itu.
- Kalau non-nullable dengan default `0`, produk yang belum di-set akan menampilkan "Rp 0" ke member — yang jelas salah dan membingungkan.

Dengan nullable, view bisa memeriksa: kalau `member_price` kosong, tampilkan harga normal untuk semua orang — termasuk member.

### 2. Data yang sudah ada akan menjadi `NULL`

Setelah migration berjalan, keempat produk yang sudah di-seed di Bab 3 akan punya `member_price = NULL`. Ini bukan masalah untuk view (karena view akan fallback ke `price`), tetapi kalau ingin melihat fitur harga member benar-benar bekerja, kita perlu mengisi `member_price` untuk produk-produk itu.

Cara paling cepat:

```bash
sqlite3 storage/app/database.sqlite "DELETE FROM products;"
laravel db:seed
```

Hapus semua produk dan re-seed dengan data yang sudah memuat `member_price` (lihat bagian Seeder di bawah).

Untuk produksi, alternatifnya adalah **data migration** — migration terpisah yang mengisi `member_price` untuk produk yang sudah ada berdasarkan `price`. Tetapi untuk lingkungan pengembangan, re-seed jauh lebih cepat.

### 3. Jalankan

```bash
laravel migrate
```

---

## 🧱 Update Model `Product`

Ubah `src/models/product.rs` untuk menambah field `member_price`:

```rust
use laravel::model::Model;
use laravel::time::Timestamp;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[model(table = "products")]
pub struct Product {
    pub id: i64,
    pub sku: String,
    pub name: String,
    pub category: Option<String>,
    pub price: i64,
    pub member_price: Option<i64>,
    pub stock: i64,
    pub published_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

### 1. `Option<i64>` — mencerminkan nullable di database

Sama seperti `category` dan `published_at` di Bab 3: kolom nullable di database harus `Option<T>` di Rust. Tidak ada yang berubah dari prinsip itu.

### 2. Posisi field

`member_price` ditempatkan **di samping `price`** — bukan di akhir struct. Ini konvensi praktis: field yang berkaitan berdekatan, supaya saat membaca ulang struct, kedua harga langsung terlihat berdampingan.

### 3. Method tambahan — `effective_price`

Opsional tapi berguna: tambahkan method untuk menghitung harga efektif berdasarkan apakah pengguna adalah member.

```rust
impl Product {
    /// Harga yang dilihat pengguna.
    /// Member (sudah login) melihat member_price jika ada, fallback ke price.
    /// Guest melihat price.
    pub fn effective_price(&self, is_member: bool) -> i64 {
        if is_member {
            self.member_price.unwrap_or(self.price)
        } else {
            self.price
        }
    }
}
```

Method ini berguna kalau nanti ada perhitungan harga di handler — misalnya di kasir (Bab 9) atau di keranjang. Untuk view, kita akan memakai percabangan di template langsung, karena lebih eksplisit dibaca.

---

## 🌱 Update Seeder — Tambah `member_price`

Ubah `database/seeders/product_seeder.rs` agar setiap produk punya `member_price`. Harga member dibuat ~10% lebih murah dari harga normal.

```rust
use laravel::seeder::Seeder;

use crate::models::Product;

pub struct ProductSeeder;

impl Seeder for ProductSeeder {
    async fn run(&self) -> laravel::Result<()> {
        let now = laravel::now();

        let products = vec![
            Product {
                id: 0,
                sku: "BRS-5KG".into(),
                name: "Beras 5kg".into(),
                category: Some("Sembako".into()),
                price: 65_000,
                member_price: Some(60_000),
                stock: 50,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
            Product {
                id: 0,
                sku: "MYK-2L".into(),
                name: "Minyak Goreng 2L".into(),
                category: Some("Sembako".into()),
                price: 32_000,
                member_price: Some(30_000),
                stock: 30,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
            Product {
                id: 0,
                sku: "GLA-1KG".into(),
                name: "Gula Pasir 1kg".into(),
                category: Some("Sembako".into()),
                price: 18_000,
                member_price: Some(16_500),
                stock: 40,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
            Product {
                id: 0,
                sku: "TPG-1KG".into(),
                name: "Tepung Terigu 1kg".into(),
                category: Some("Sembako".into()),
                price: 12_000,
                member_price: Some(11_000),
                stock: 25,
                published_at: Some(now),
                created_at: now,
                updated_at: now,
            },
        ];

        for product in products {
            product.save().await?;
        }

        Ok(())
    }
}
```

Setelah update, jalankan re-seed seperti yang dijelaskan di bagian migration di atas.

> **Catatan bisnis:** angka member price di sini adalah **contoh**. Di toko grosir nyata, harga member bisa berjenjang — misalnya 5% untuk pembelian di bawah 10 item, 10% untuk 10–50, dan seterusnya. Untuk base, satu tingkat sudah cukup. Skema bertingkat dibahas di bab lanjutan kalau diperlukan.

---

## 🧩 Handler `products::index` — Tidak Berubah

Perhatikan bahwa handler `products::index` **tidak perlu diubah** sama sekali di bab ini. Semua perubahan harga terjadi di **view**. Handler hanya mengembalikan `Vec<Product>` — view yang memutuskan harga mana yang ditampilkan berdasarkan `user`.

Ini prinsip penting: **logika tampilan tetap di view**, bukan di handler. Handler fokus pada **data**, view fokus pada **penyajian**.

Kalau nanti logika harga menjadi kompleks — misalnya member dengan tier berbeda melihat harga berbeda — maka keputusan tampilan bergeser dari view ke handler atau ke method `Product::effective_price`. Tapi untuk sekarang, view sudah cukup.

---

## 🎨 Update View — Katalog dengan Harga Member

Ubah `resources/views/products/index.html` agar kartu produk menampilkan harga berbeda berdasarkan status login. Fokusnya di **bagian harga** — bagian filter, search, dan pagination dari Bab 4 tidak berubah.

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<form method="GET" action="{{ route('products::index') }}" class="mb-6 flex flex-wrap gap-3">
    <!-- ... sama seperti Bab 4 ... -->
</form>

<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3">
    {% for product in products %}
    <a href="/katalog/{{ product.id }}"
       class="block rounded-lg border bg-white p-4 hover:border-slate-400 transition-colors">
        <h2 class="font-semibold">{{ product.name }}</h2>
        <p class="mt-1 text-sm text-slate-500">{{ product.category or "Tanpa Kategori" }}</p>

        {% if user is defined and user is not none and product.member_price %}
            <p class="mt-2 text-lg font-semibold text-slate-900">Rp {{ product.member_price }}</p>
            <p class="text-xs text-slate-400 line-through">Rp {{ product.price }}</p>
            <span class="mt-1 inline-block rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">
                Harga Member
            </span>
        {% else %}
            <p class="mt-2 text-slate-600">Rp {{ product.price }}</p>
        {% endif %}
    </a>
    {% else %}
    <p class="col-span-3 text-center text-slate-500">Tidak ada produk yang cocok.</p>
    {% endfor %}
</div>

<!-- ... pagination sama seperti Bab 4 ... -->
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Kondisi `{% if user is defined and user is not none and product.member_price %}`

Tiga syarat sekaligus:

- `user is defined` — `user` ada di context. Ini perlu karena sebelum `share_context` dijalankan, `user` tidak ada di template. Untuk berjaga-jaga kalau suatu saat template dirender tanpa middleware itu.
- `user is not none` — pengguna benar-benar login. `None` untuk guest.
- `product.member_price` — produk punya harga member. Kalau tidak, fallback ke harga normal untuk semua orang.

Kalau **salah satu** dari tiga kondisi ini tidak terpenuhi, harga normal ditampilkan.

### 2. `line-through` untuk harga coret

Harga normal ditampilkan dengan coretan (`line-through`) — praktik umum e-commerce untuk menunjukkan harga sebelum diskon. `text-xs text-slate-400` membuatnya terlihat kecil dan pudar.

### 3. Badge "Harga Member"

`bg-green-100 text-green-700` — hijau muda dengan teks hijau. Ini memberitahu pengguna bahwa yang mereka lihat adalah harga khusus member.

### 4. Seluruh kartu adalah `<a>`

Berbeda dari Bab 4 (yang hanya menampilkan kartu tanpa tautan), sekarang seluruh kartu dibungkus `<a>` ke detail produk. Pengguna bisa mengklik kartu untuk melihat informasi lengkap.

`hover:border-slate-400 transition-colors` memberi umpan balik visual saat mouse berada di atas kartu.

### 5. URL detail produk — `/katalog/{{ product.id }}`

Menggunakan URL langsung, bukan helper `route('products::show', ...)`. Alasannya: signature `route(...)` dengan parameter di `laravel-rust` versi tertentu bisa berbeda, dan untuk base, URL statis lebih aman.

Kalau nanti kamu ingin memanfaatkan helper, coba:

```html
<a href="{{ route('products::show', product.id) }}">
```

Kalau error, kembali ke URL langsung.

### 6. `user is defined` — perlindungan tambahan

Secara teori `share_context` sudah dijalankan untuk semua route, jadi `user` pasti terdefinisi. Tapi menulis `user is defined` lebih defensif — kalau suatu saat middleware urutannya berubah, template tidak akan error.

---

## 🧩 Handler `products::show` — Detail Produk

Tambahkan handler untuk menampilkan detail satu produk. Buka `src/http/handlers/products.rs` dan tambahkan:

```rust
pub async fn show(product: Product) -> laravel::Result<View> {
    if product.published_at.is_none() {
        laravel::abort!(404, "Produk tidak ditemukan atau belum dipublikasikan.");
    }

    let title = product.name.clone();

    Ok(view("products.show", data! {
        title,
        product,
    }))
}
```

Beberapa hal yang perlu dijelaskan:

### 1. `product: Product` — route model binding

Framework otomatis mencari `Product` berdasarkan `{product}` di URL. Karena route-nya `/katalog/{product}`, request ke `/katalog/3` akan memuat `Product` dengan `id = 3`.

Kalau produk dengan id itu **tidak ada** di database, framework mengembalikan **404** secara otomatis — handler tidak pernah dipanggil. Ini disebut **route model binding implisit**.

### 2. `if product.published_at.is_none()` — cek status publikasi

Produk dengan `published_at = None` adalah **draft** — belum dipublikasikan. Produk seperti ini tidak boleh diakses publik melalui detail page.

`laravel::abort!(404, ...)` mengembalikan response 404 — sama seperti kalau produknya memang tidak ada. Mengapa 404, bukan 403?

- **403** artinya "kamu tidak boleh akses" — memberi tahu bahwa produk **ada**, tapi tidak boleh dilihat.
- **404** artinya "tidak ada" — tidak membocorkan keberadaan produk draft.

Untuk produk yang belum dipublikasikan, **404 lebih aman** — penyerang tidak bisa membedakan "produk tidak ada" vs "produk ada tapi draft".

### 3. `let title = product.name.clone();`

Handler ini menerima `product` sebagai parameter — bukan referensi, tapi ownership. Kalau kita langsung memakai `product.name` di `data!` lalu mengirim `product` juga, kita akan kena move error — `product` sudah dipindahkan ke ekspresi lain.

Solusinya: **klon nama sebelum memindahkan produk**. `title` jadi `String` yang dimiliki sendiri, `product` tetap bisa dipindahkan ke `data!`.

### 4. `product` dikirim utuh

Seluruh struct `Product` dikirim ke view. Karena `Product` sudah `Serialize` (dari Bab 3), ini bekerja. View bisa mengakses semua field: `product.name`, `product.price`, `product.member_price`, `product.stock`, `product.sku`, dan seterusnya.

---

## 🎨 View — `resources/views/products/show.html`

Buat file `resources/views/products/show.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/katalog" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke katalog
    </a>
</div>

<div class="rounded-lg border bg-white p-6">
    <h1 class="text-2xl font-bold">{{ product.name }}</h1>
    <p class="mt-1 text-sm text-slate-500">
        {{ product.sku }} · {{ product.category or "Tanpa Kategori" }}
    </p>

    <div class="mt-6">
        {% if user is defined and user is not none and product.member_price %}
            <p class="text-3xl font-bold text-slate-900">Rp {{ product.member_price }}</p>
            <p class="mt-1 text-sm text-slate-400 line-through">Rp {{ product.price }}</p>
            <span class="mt-2 inline-block rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">
                Harga Member
            </span>
        {% else %}
            <p class="text-3xl font-bold text-slate-900">Rp {{ product.price }}</p>
            {% if user is not defined or user is none %}
                <p class="mt-2 text-sm text-slate-500">
                    <a href="{{ route('auth::show_login') }}" class="text-slate-900 underline">Masuk</a>
                    untuk melihat harga member.
                </p>
            {% endif %}
        {% endif %}
    </div>

    <div class="mt-6 border-t pt-4">
        <p class="text-sm text-slate-600">
            Stok tersedia: <strong>{{ product.stock }}</strong>
        </p>
    </div>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Tautan "Kembali ke katalog"

Di bagian atas — navigasi klasik dari detail ke list. Ini pola yang konsisten di seluruh aplikasi.

### 2. Informasi produk — SKU, nama, kategori

Ketiganya ditampilkan sekaligus. SKU penting untuk toko grosir (kode produk), kategori memberi konteks.

### 3. Harga — sama logikanya dengan katalog

Bagian harga memakai percabangan yang sama persis dengan katalog: kalau member dengan `member_price`, tampilkan diskon; kalau tidak, tampilkan harga normal.

### 4. Ajakan untuk guest login

Untuk guest, ada baris tambahan:

```html
{% if user is not defined or user is none %}
    <a href="{{ route('auth::show_login') }}">Masuk</a> untuk melihat harga member.
```

Ini **conversion nudge** — memberi tahu guest bahwa mereka bisa mendapatkan harga lebih murah dengan login. Ini pola umum e-commerce.

### 5. Stok tersedia

Informasi stok memberi tahu apakah produk bisa dibeli. Stok 0 berarti produk tidak tersedia — meskipun teks di sini masih statis (belum ada logika "habis" yang menonjol). Logika stok habis dan peringatan akan lebih relevan saat kasir (Bab 9) dan gudang (Bab 10).

---

## 🧩 Update Route — `src/routes/web.rs`

Tambahkan route detail produk. Buka `src/routes/web.rs` dan ubah grup global menjadi:

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{admin, auth, dashboard, products, register};
use crate::http::middleware::{require_role, share_context};

pub fn routes(route: &mut Router) {
    route.middleware(share_context).group(|route| {
        // Halaman publik
        route.redirect("/", "/katalog");
        route.get("/katalog", products::index);
        route.get("/katalog/{product}", products::show);

        // Halaman khusus guest
        route.middleware(RedirectIfAuthenticated).group(|route| {
            route.get("/login", auth::show_login);
            route.post("/login", auth::login);
            route.get("/register", register::create);
            route.post("/register", register::store);
        });

        // Halaman wajib login
        route.middleware(Authenticate).group(|route| {
            route.post("/logout", auth::logout);
            route.get("/dashboard", dashboard::show);
        });

        // Halaman khusus admin/editor
        route
            .prefix("/admin")
            .middleware(require_role(&["admin", "editor"]))
            .group(|route| {
                route.get("/", admin::index);
            });
    });
}
```

Hanya **satu baris** yang ditambahkan:

```rust
route.get("/katalog/{product}", products::show);
```

### 1. Urutan route penting

Perhatikan bahwa `/katalog` (index) didaftarkan **sebelum** `/katalog/{product}` (show). Router Rust umumnya mendahulukan route statis (tanpa parameter) sebelum route dinamis (dengan parameter). Kalau `/katalog/{product}` didaftarkan lebih dulu, setiap akses ke `/katalog` bisa salah dianggap sebagai `product` dengan id "katalog".

Aturan praktis: **route statis dulu, route dinamis kemudian**.

### 2. `{product}` — parameter route

Nama parameter `product` harus sama dengan nama parameter di handler:

```rust
pub async fn show(product: Product) -> laravel::Result<View>
```

Framework mencocokkan `{product}` di path dengan parameter `product: Product` di handler. Nama tidak harus persis — tapi kalau berbeda, framework mungkin tidak bisa melakukan binding otomatis. Di base, gunakan nama yang sama.

### 3. Route ada di dalam grup `share_context`

Karena berada dalam grup global `share_context`, view detail produk juga mendapat `user` dan `app_name`. Ini penting: tanpa `share_context`, harga member di detail produk tidak akan tampil (karena `user` tidak tersedia di template).

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

### Skenario pengujian

| Skenario | Yang seharusnya terjadi |
|---|---|
| Buka `/katalog` sebagai guest | Harga normal terlihat, tidak ada badge "Harga Member" |
| Buka `/katalog` sebagai member (login) | Harga member terlihat, harga normal dicoret, badge "Harga Member" muncul |
| Klik kartu produk di `/katalog` | Masuk ke detail produk (`/katalog/{id}`) |
| Di detail produk sebagai member | Harga member, harga coret, badge — sama seperti katalog |
| Di detail produk sebagai guest | Harga normal, tidak ada badge, ada ajakan "Masuk untuk melihat harga member" |
| Buka `/katalog/1` — id valid | Detail produk tampil |
| Buka `/katalog/99999` — id tidak ada | **404** (route model binding otomatis) |
| Buka detail produk draft (kalau ada produk dengan `published_at = null`) | **404** (dari `abort!`) |

### Kalau harga member tidak tampil

Beberapa penyebab umum:

- **Produk lama belum di-seed ulang** — lihat bagian migration di atas. Hapus semua produk dan jalankan `laravel db:seed`.
- **Tidak login** — harga member hanya untuk pengguna login. Login dengan akun dari `UserSeeder` (Bab 6).
- **`share_context` tidak dijalankan** — cek apakah grup global `route.middleware(share_context).group(...)` masih membungkus `/katalog` dan `/katalog/{product}`.
- **`member_price` null di database** — cek dengan:
  ```bash
  sqlite3 storage/app/database.sqlite "SELECT sku, price, member_price FROM products;"
  ```

### Kalau detail produk 404 padahal id ada

- **Route tidak terdaftar** — jalankan `laravel route:list` dan pastikan `/katalog/{product}` muncul.
- **Binding gagal** — nama parameter `{product}` di route harus sama dengan tipe di handler. Cek apakah `products::show` punya parameter `product: Product`.
- **Framework tidak support binding otomatis** — kalau route model binding tidak jalan, ubah handler untuk menerima `id` dan query manual:
  ```rust
  pub async fn show(id: i64) -> laravel::Result<View> {
      let Some(product) = Product::query().filter(Product::id.eq(id)).first().await? else {
          laravel::abort!(404, "Produk tidak ditemukan");
      };
      // ... dst.
  }
  ```

---

## 🗓️ Perintah Harian (Bab 7)

```bash
cargo check
cargo run
laravel migrate
laravel route:list
```

Untuk menginspeksi harga member di database:

```bash
sqlite3 storage/app/database.sqlite "SELECT sku, name, price, member_price FROM products;"
```

Untuk uji cepat: ubah `member_price` suatu produk lalu reload:

```bash
sqlite3 storage/app/database.sqlite "UPDATE products SET member_price = 5000 WHERE sku = 'BRS-5KG';"
```

---

## ✅ Ringkasan Bab 7

Di akhir bab ini:

- Kolom `member_price` ada di `products` — nullable, dengan harga contoh di seeder.
- `Product` model punya `member_price: Option<i64>`, dan method `effective_price` (opsional).
- Katalog `products::index` menampilkan harga member untuk pengguna login yang melihat produk dengan `member_price` — dengan harga normal dicoret dan badge "Harga Member".
- Halaman detail produk `/katalog/{product}` menampilkan informasi lengkap satu produk.
- Guest yang melihat detail mendapat ajakan "Masuk untuk melihat harga member".
- Produk dengan `published_at = None` ditolak dengan 404 — baik karena tidak ada maupun karena draft.
- Route model binding otomatis: `product: Product` di handler dipetakan dari `{product}` di URL.

Aturan yang sudah berlaku dan akan terus dipakai:

- **Kolom nullable di database → `Option<T>` di Rust.** `member_price`, `category`, `published_at` semua seperti ini.
- **Logika tampilan tetap di view.** Handler mengembalikan data, view memutuskan apa yang ditampilkan.
- **Kalau butuh harga efektif di kode, gunakan method `Product::effective_price(is_member)`** — bukan logika `if` berulang.
- **Route statis sebelum route dinamis** di daftar route. `/katalog` sebelum `/katalog/{product}`.
- **Produk draft diakses publik → 404, bukan 403.** Tidak membocorkan keberadaan produk.

Yang **belum** ada dan akan muncul di bab berikutnya:

- CRUD produk di `/admin/products` — create, edit, hapus, publish/unpublish (Bab 8).
- Kasir POS — transaksi penjualan (Bab 9).
- Stok gudang-etalase (Bab 10).
- **Keranjang dan pemesanan online** — member bisa melihat harga member, tapi belum bisa memesan. Fitur ini akan masuk di bab terpisah setelah Bab 9–10.

Bab berikutnya, [`08-kelola-produk.md`](./08-kelola-produk.md), masuk ke area admin: manajer dan editor bisa **menambah, mengubah, dan menghapus** produk melalui form. Ini bab pertama yang melibatkan `Valid<T>` dari input POST, pesan error validasi, dan operasi CRUD lengkap.

---
###### [← Sebelumnya: 06 — Role, Middleware, & Dashboard](./06-role-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 08: Kelola Produk →](./08-kelola-produk.md)