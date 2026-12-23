# Bab 09 — Kasir POS
###### [← Sebelumnya: 08 — Kelola Produk](./08-kelola-produk.md) | [Daftar Isi](./README.md) | [Lanjut ke 10: Stok Gudang & Etalase →](./10-stok-gudang-etalase.md)

---

## 🎯 Konteks

Di Bab 8, admin dan editor sudah bisa mengelola produk. Tapi toko grosir belum bisa **menjual**. Pelanggan yang datang langsung ke toko masih harus dicatat manual — entah di buku, di Excel, atau di kertas struk. Tidak ada riwayat penjualan, tidak ada pengurangan stok otomatis, tidak ada laporan.

Bab ini membangun **kasir POS** (Point of Sale): antarmuka di mana kasir memilih produk, memasukkan jumlah, menghitung total, dan menyimpan transaksi. Setelah bab ini selesai:

- Model `Order` dan `OrderItem` ada, dengan tabel `orders` dan `order_items`.
- Role `kasir` ditambahkan ke sistem role yang sudah ada.
- Halaman `/kasir` menampilkan daftar produk dengan tombol tambah ke keranjang.
- Keranjang disimpan di **session** — bukan di database (belum perlu).
- Halaman `/kasir/checkout` menampilkan ringkasan dan tombol "Simpan Penjualan".
- Setelah disimpan: `Order` + `OrderItem` dibuat, stok produk dikurangi, kasir diarahkan ke halaman struk.
- Halaman `/kasir/struk/{order}` menampilkan detail transaksi.

Yang **belum** dilakukan di bab ini:

- **Pembayaran** — tidak ada integrasi payment gateway; transaksi diasumsikan tunai.
- **Diskon dan promo** — harga yang dipakai adalah harga normal (bukan harga member), karena kasir melayani pembeli langsung yang belum tentu member.
- **Retur dan pembatalan** — transaksi yang sudah tersimpan tidak bisa diubah di bab ini.
- **Pesanan online dan kurir** — pelanggan yang memesan dari rumah dan dikirim kurir masuk bab terpisah setelah Bab 10.

Fokus di sini adalah **transaksi penjualan langsung** — siklus `pilih barang → jumlahkan → simpan → kurangi stok → cetak struk`.

---

## 🧱 Migration — Tabel `orders`

Buat file `database/migrations/2024_01_01_000004_create_orders_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct CreateOrdersTable;

impl Migration for CreateOrdersTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .create("orders", |table| {
                table.id();
                table.string("order_number").unique();
                table.integer("user_id").nullable();
                table.string("type").default("pos");
                table.string("status").default("completed");
                table.integer("total");
                table.timestamp("created_at");
                table.timestamp("updated_at");
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema.drop("orders").await
    }
}
```

### 1. `order_number` — identitas yang bisa dibaca manusia

Setiap order punya `order_number` yang unik, misalnya `POS-20240115-0001`. Ini berbeda dari `id` — `id` adalah identitas internal database, `order_number` adalah nomor yang muncul di struk, yang bisa dibaca dan diingat pelanggan.

`unique()` di `order_number` mencegah nomor yang sama terbit dua kali.

### 2. `user_id: Option<i64>` — nullable

`user_id` adalah referensi ke kasir yang membuat transaksi. Nullable untuk dua alasan:

- Transaksi mungkin dilakukan oleh sistem (auto-import dari sumber lain) tanpa kasir fisik.
- Kalau kasir dihapus, `order` tetap ada — riwayat penjualan tidak hilang.

**Tidak ada foreign key constraint** di migration ini. Framework `laravel-rust` mendukung FK, tapi untuk base, kita belum memakainya. Kalau nanti ingin FK, tambahkan:

```rust
table.foreign("user_id").references("id").on("users");
```

Tanpa FK, kamu harus memastikan integritas di kode — kalau kasir dihapus, `order.user_id` akan tetap menunjuk ke id yang tidak ada. Untuk base, ini diterima.

### 3. `type: "pos"` — tipe order

Order bisa berasal dari:

- `pos` — transaksi langsung di kasir (bab ini).
- `online` — pesanan dari pelanggan melalui web (bab setelah Bab 10).

Default-nya `"pos"` karena bab ini fokus pada kasir. Nanti kalau pesanan online ditambahkan, `type` diisi `"online"`.

### 4. `status: "completed"` — status order

Untuk POS, transaksi langsung `completed` — uang sudah dibayar, barang diserahkan. Nanti untuk pesanan online, status akan berubah: `pending` → `paid` → `shipped` → `delivered`.

### 5. `total: i64` — total harga

Total keseluruhan transaksi dalam Rupiah. Ini dihitung dari jumlah `subtotal` di `order_items`. Disimpan di `orders` supaya tidak perlu menghitung ulang saat menampilkan daftar order — sekali hitung saat simpan, dipakai berulang.

---

## 🧱 Migration — Tabel `order_items`

Buat file `database/migrations/2024_01_01_000005_create_order_items_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct CreateOrderItemsTable;

impl Migration for CreateOrderItemsTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .create("order_items", |table| {
                table.id();
                table.integer("order_id");
                table.integer("product_id");
                table.string("product_name");
                table.integer("price");
                table.integer("quantity");
                table.integer("subtotal");
                table.timestamp("created_at");
                table.timestamp("updated_at");
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema.drop("order_items").await
    }
}
```

### 1. `product_name`, `price` — snapshot

Perhatikan bahwa `order_items` tidak hanya menyimpan `product_id`, tetapi juga **`product_name` dan `price`** pada saat transaksi. Ini disengaja:

- Kalau harga produk naik besok, struk transaksi kemarin tetap menampilkan harga yang dibayar saat itu.
- Kalau produk dihapus, riwayat order tetap punya nama barangnya.

Ini pola **historical snapshot** — menyimpan salinan data yang relevan saat transaksi terjadi, supaya riwayat tidak berubah saat data master berubah. Penting untuk sistem penjualan.

### 2. `quantity`, `subtotal`

- `quantity`: jumlah item yang dibeli.
- `subtotal`: `price * quantity`. Disimpan di database supaya saat menampilkan struk, tidak perlu menghitung ulang.

### 3. `order_id` — relasi ke `orders`

Setiap item milik satu order. Ini relasi `has_many` di sisi `Order`, `belongs_to` di sisi `OrderItem`. Relasinya didefinisikan di model (bagian berikut).

---

## 🧱 Model — `Order` dan `OrderItem`

Buat file `src/models/order.rs`:

```rust
use laravel::model::Model;
use laravel::time::Timestamp;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[model(table = "orders")]
pub struct Order {
    pub id: i64,
    pub order_number: String,
    pub user_id: Option<i64>,
    pub r#type: String,
    pub status: String,
    pub total: i64,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

### 1. `r#type` — raw identifier

`type` adalah keyword di Rust, jadi tidak bisa dipakai sebagai nama field. Gunakan **raw identifier** `r#type`:

- Di kode Rust: `order.r#type`
- Di database: kolomnya tetap `type` (nama kolom tidak terpengaruh)
- Di template: `{{ order.type }}` — MiniJinja tidak masalah dengan `type` sebagai nama field

Ini trik yang berguna ketika nama kolom database kebetulan sama dengan keyword Rust.

Buat file `src/models/order_item.rs`:

```rust
use laravel::model::Model;
use laravel::time::Timestamp;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[model(table = "order_items")]
pub struct OrderItem {
    pub id: i64,
    pub order_id: i64,
    pub product_id: i64,
    pub product_name: String,
    pub price: i64,
    pub quantity: i64,
    pub subtotal: i64,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

### 2. `#[model]` — relation

Framework punya sistem relasi (`has_many`, `belongs_to`), tapi untuk base, kita **tidak** memakainya. Alasannya:

- Relasi perlu didaftarkan di struct dengan atribut khusus.
- Untuk siklus POS, kita tidak perlu lazy-loading relasi — kita query `OrderItem` langsung dengan `filter(OrderItem::order_id.eq(order.id))`.

Kalau nanti ingin memakai relasi, tambahkan di `Order`:

```rust
#[has_many(OrderItem, foreign_key = "order_id")]
pub items: Vec<OrderItem>,
```

Tapi ini mengubah struktur struct (menambah field `items`), yang membuat struct tidak bisa langsung di-deserialize dari tabel. Untuk base, cukup query langsung.

### 3. Daftarkan di `src/models/mod.rs`

```rust
pub mod product;
pub mod user;
pub mod order;
pub mod order_item;

pub use product::Product;
pub use user::User;
pub use order::Order;
pub use order_item::OrderItem;
```

Setelah ini, `use crate::models::{Order, OrderItem};` bisa dipakai.

---

## 🌱 Seeder — Akun Kasir

Role `kasir` belum ada di `UserSeeder` (Bab 6). Tambahkan akun kasir supaya bisa login dan mengakses `/kasir`.

Ubah `database/seeders/user_seeder.rs`:

```rust
use laravel::hash;
use laravel::seeder::Seeder;

use crate::models::User;

pub struct UserSeeder;

impl Seeder for UserSeeder {
    async fn run(&self) -> laravel::Result<()> {
        let now = laravel::now();

        // Admin
        let admin = User {
            id: 0,
            name: "Admin Toko".into(),
            email: "admin@tokogrosir.test".into(),
            password: hash::make("password")?,
            role: "admin".into(),
            created_at: now,
            updated_at: now,
        };
        admin.save().await?;

        // Editor
        let editor = User {
            id: 0,
            name: "Editor Produk".into(),
            email: "editor@tokogrosir.test".into(),
            password: hash::make("password")?,
            role: "editor".into(),
            created_at: now,
            updated_at: now,
        };
        editor.save().await?;

        // Kasir
        let kasir = User {
            id: 0,
            name: "Kasir Toko".into(),
            email: "kasir@tokogrosir.test".into(),
            password: hash::make("password")?,
            role: "kasir".into(),
            created_at: now,
            updated_at: now,
        };
        kasir.save().await?;

        // Basic (member)
        let basic = User {
            id: 0,
            name: "Member Contoh".into(),
            email: "member@tokogrosir.test".into(),
            password: hash::make("password")?,
            role: "basic".into(),
            created_at: now,
            updated_at: now,
        };
        basic.save().await?;

        Ok(())
    }
}
```

Jalankan:

```bash
laravel db:seed --class=UserSeeder
```

Atau kalau ingin mulai bersih, hapus semua user dulu lalu seed ulang:

```bash
sqlite3 storage/app/database.sqlite "DELETE FROM users;"
laravel db:seed --class=UserSeeder
```

---

## 🛒 Session Keranjang — Desain

Keranjang adalah struktur sementara yang hanya hidup selama sesi kasir. Karena itu, ia disimpan di **session**, bukan di database:

- Tidak perlu tabel `cart` yang akan kosong sebagian besar waktu.
- Menutup browser atau logout akan menghilangkan keranjang — sesuai harapan.
- Tidak ada beban query database saat kasir menambah item.

Format keranjang di session:

```rust
struct CartItem {
    product_id: i64,
    product_name: String,
    price: i64,
    quantity: i64,
}

// Key di session: "pos_cart" → Vec<CartItem>
```

Setiap penambahan ke keranjang:

- Kalau `product_id` sudah ada di keranjang → tambah `quantity`-nya.
- Kalau belum → tambah item baru ke akhir vec.

Session API di `laravel-rust` kira-kira `session::get(key)` / `session::put(key, value)`. Nama persisnya bisa berbeda — cek dokumentasi.

> **Catatan API session:** perhatikan bahwa nilai yang disimpan di session harus **`Serialize` + `Deserialize`** (karena session di-serialize ke storage). `CartItem` perlu derive keduanya.

---

## 🧩 Handler — `kasir`

Buat file `src/http/handlers/kasir.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;
use laravel::session;
use serde::{Deserialize, Serialize};

use crate::models::{Order, OrderItem, Product};

#[derive(Serialize, Deserialize, Clone)]
pub struct CartItem {
    pub product_id: i64,
    pub product_name: String,
    pub price: i64,
    pub quantity: i64,
}

#[derive(Deserialize)]
pub struct AddToCartRequest {
    pub product_id: i64,
}

#[derive(Deserialize)]
pub struct UpdateQuantityRequest {
    pub product_id: i64,
    pub quantity: i64,
}

fn get_cart() -> Vec<CartItem> {
    session::get::<Vec<CartItem>>("pos_cart").unwrap_or_default()
}

fn save_cart(cart: &Vec<CartItem>) {
    session::put("pos_cart", cart);
}

fn cart_total(cart: &[CartItem]) -> i64 {
    cart.iter().map(|item| item.price * item.quantity).sum()
}

pub async fn index() -> laravel::Result<View> {
    let products = Product::query()
        .filter(Product::published_at.is_not_null())
        .order_by(Product::name.asc())
        .get()
        .await?;

    let cart = get_cart();
    let total = cart_total(&cart);

    Ok(view("kasir.index", data! {
        title => "Kasir — Pilih Produk",
        products,
        cart,
        total,
    }))
}

pub async fn add_to_cart(Valid(input): Valid<AddToCartRequest>) -> laravel::Result<Redirect> {
    let Some(product) = Product::query()
        .filter(Product::id.eq(input.product_id))
        .filter(Product::published_at.is_not_null())
        .first()
        .await?
    else {
        return Ok(Redirect::back().with_error("product", "Produk tidak ditemukan."));
    };

    let mut cart = get_cart();

    if let Some(existing) = cart.iter_mut().find(|item| item.product_id == product.id) {
        existing.quantity += 1;
    } else {
        cart.push(CartItem {
            product_id: product.id,
            product_name: product.name,
            price: product.price,
            quantity: 1,
        });
    }

    save_cart(&cart);

    Ok(Redirect::to("/kasir"))
}

pub async fn update_quantity(
    Valid(input): Valid<UpdateQuantityRequest>,
) -> laravel::Result<Redirect> {
    let mut cart = get_cart();

    if input.quantity <= 0 {
        cart.retain(|item| item.product_id != input.product_id);
    } else if let Some(item) = cart.iter_mut().find(|i| i.product_id == input.product_id) {
        item.quantity = input.quantity;
    }

    save_cart(&cart);

    Ok(Redirect::to("/kasir"))
}

pub async fn remove_from_cart(product_id: i64) -> laravel::Result<Redirect> {
    let mut cart = get_cart();
    cart.retain(|item| item.product_id != product_id);
    save_cart(&cart);

    Ok(Redirect::to("/kasir"))
}

pub async fn checkout() -> laravel::Result<View> {
    let cart = get_cart();

    if cart.is_empty() {
        return Ok(Redirect::to("/kasir").with_error("cart", "Keranjang kosong.").into());
    }

    let total = cart_total(&cart);

    Ok(view("kasir.checkout", data! {
        title => "Konfirmasi Penjualan",
        cart,
        total,
    }))
}

pub async fn store_order(auth: laravel::auth::Auth<crate::models::User>) -> laravel::Result<Redirect> {
    let cart = get_cart();

    if cart.is_empty() {
        return Ok(Redirect::to("/kasir").with_error("cart", "Keranjang kosong."));
    }

    let total = cart_total(&cart);
    let now = laravel::now();
    let kasir_id = auth.user().await?.map(|u| u.id);

    // Generate nomor order: POS-YYYYMMDD-XXXX
    let today = now.format("%Y%m%d");
    let count_today = Order::query()
        .filter(Order::order_number.contains(&format!("POS-{}", today)))
        .get()
        .await?
        .len();
    let order_number = format!("POS-{}-{:04}", today, count_today + 1);

    // Simpan Order
    let order = Order {
        id: 0,
        order_number,
        user_id: kasir_id,
        r#type: "pos".into(),
        status: "completed".into(),
        total,
        created_at: now,
        updated_at: now,
    };
    order.save().await?;

    // Ambil order id setelah save — bergantung pada API framework
    // (biasanya save() mengisi id ke order, tapi untuk aman, query ulang)
    let saved_order = Order::query()
        .filter(Order::order_number.eq(&order.order_number))
        .first()
        .await?
        .ok_or_else(|| laravel::Error::message("Gagal menyimpan order"))?;

    // Simpan OrderItem dan kurangi stok
    for item in &cart {
        let subtotal = item.price * item.quantity;

        let order_item = OrderItem {
            id: 0,
            order_id: saved_order.id,
            product_id: item.product_id,
            product_name: item.product_name.clone(),
            price: item.price,
            quantity: item.quantity,
            subtotal,
            created_at: now,
            updated_at: now,
        };
        order_item.save().await?;

        // Kurangi stok
        if let Some(mut product) = Product::query()
            .filter(Product::id.eq(item.product_id))
            .first()
            .await?
        {
            product.stock = (product.stock - item.quantity).max(0);
            product.updated_at = now;
            product.save().await?;
        }
    }

    // Kosongkan keranjang
    save_cart(&vec![]);

    Ok(Redirect::to(&format!("/kasir/struk/{}", saved_order.id))
        .with_message("Penjualan berhasil disimpan."))
}

pub async fn show_receipt(order: Order) -> laravel::Result<View> {
    let items = OrderItem::query()
        .filter(OrderItem::order_id.eq(order.id))
        .get()
        .await?;

    Ok(view("kasir.receipt", data! {
        title => format!("Struk {}", order.order_number),
        order,
        items,
    }))
}
```

Ini panjang — mari kita bahas bagian-bagian pentingnya.

### 1. `CartItem` — struct session

`CartItem` punya `Serialize` **dan** `Deserialize`:

- `Serialize` — untuk menyimpan ke session.
- `Deserialize` — untuk membaca kembali dari session.

Kalau hanya salah satu, session tidak akan bekerja. Ini penting untuk diingat: **nilai session harus round-trip serializeable**.

### 2. `get_cart()`, `save_cart()`, `cart_total()` — helper

Tiga fungsi kecil yang menyederhanakan handler:

- `get_cart()` — baca session, default ke `Vec::new()`.
- `save_cart()` — tulis ke session.
- `cart_total()` — hitung total dari item.

Dengan helper ini, handler tidak perlu mengulang logic session di setiap method. Prinsip: **logika bersama diekstrak ke fungsi**, meskipun semua masih di satu file handler.

### 3. `add_to_cart` — `Valid<AddToCartRequest>`

Handler menerima `Valid<AddToCartRequest>` — hanya `product_id`. Setelah validasi, handler memuat `Product` dari database untuk mendapatkan `name` dan `price` **saat ini** (bukan dari request — kalau dari request, kasir bisa memanipulasi harga!).

Kalau `product_id` sudah ada di keranjang → `quantity += 1`.
Kalau belum → item baru dengan `quantity: 1`.

Perhatikan `iter_mut().find(...)` — mencari item dengan `product_id` tertentu, dan mengembalikan **referensi mutable** untuk mengubah quantity.

### 4. `update_quantity` — dua kasus

- `quantity <= 0` → hapus item dari keranjang (`retain`).
- `quantity > 0` → ubah quantity item.

`retain` adalah method `Vec` yang menyimpan item yang memenuhi kondisi — dalam hal ini, semua item yang `product_id`-nya **tidak** sama dengan yang dihapus. Efeknya: hapus item yang dimaksud.

### 5. `store_order` — alur penyimpanan

Langkah-langkah di `store_order`:

1. **Ambil keranjang** dari session. Kalau kosong → redirect dengan error.
2. **Hitung total** — jumlah `price * quantity` semua item.
3. **Ambil id kasir** dari `auth.user()`. Kalau kasir login, `Some(id)`; kalau tidak, `None`.
4. **Generate `order_number`** — `POS-YYYYMMDD-XXXX` di mana `XXXX` adalah urutan transaksi hari itu.
5. **Simpan `Order`** — dengan `user_id`, `type: "pos"`, `status: "completed"`, `total`.
6. **Query ulang `Order`** untuk mendapat `id` yang di-generate database.
7. **Untuk setiap item** di keranjang:
   - Simpan `OrderItem` dengan `order_id` dari `saved_order.id`.
   - **Kurangi stok** produk — `product.stock - item.quantity`, minimal 0 (`.max(0)`).
8. **Kosongkan keranjang** — `save_cart(&vec![])`.
9. **Redirect ke struk** — `/kasir/struk/{order_id}`.

### 6. Kenapa query ulang `Order` setelah save?

Ini tergantung apakah `save()` pada framework mengisi `id` ke struct setelah INSERT. Beberapa ORM melakukannya (misalnya SQLx dengan `RETURNING id`), beberapa tidak.

Query ulang — memfilter berdasarkan `order_number` yang kita generate sendiri (yang `unique`) — adalah cara yang **pasti bekerja** tanpa bergantung pada perilaku `save()`.

Alternatif yang lebih efisien: kalau `save()` memang mengisi `order.id`, pakai itu langsung. Cek perilaku framework. Untuk base, query ulang lebih aman.

> **Catatan penting:** kalau `save()` **tidak** mengisi `id`, maka `order.id` masih `0` setelah `save()`. Akses `order.id` di baris berikutnya akan mengakses `0` — bukan id yang benar. Karena itu query ulang diperlukan.

### 7. `today.format("%Y%m%d")`

`Timestamp` di `laravel-rust` punya method `format` — biasanya mengembalikan `String` dalam format strftime. `%Y%m%d` → `20240115`. Cek dokumentasi untuk format yang didukung.

Kalau `format` tidak tersedia, alternatifnya:

```rust
let today = format!("{:04}{:02}{:02}", now.year(), now.month(), now.day());
```

Sesuaikan dengan API `Timestamp`.

### 8. Generate `order_number`

Pendekatan yang dipakai:

- Hitung jumlah order hari ini dengan prefix `POS-{today}-`.
- Nomor berikutnya adalah `count + 1`.

Ini **tidak sempurna** untuk aplikasi produksi:

- Kalau dua kasir checkout bersamaan, keduanya bisa mendapat nomor yang sama — database akan menolak karena `unique`, tapi salah satu kasir akan melihat error.
- Kalau ada order yang dihapus, nomor bisa terpakai lagi.

Untuk base dan uji coba, ini cukup. Untuk produksi, gunakan:

- **Database sequence** yang terpisah per hari.
- **UUID** sebagai `order_number`.
- **Lock table** untuk memastikan urutan.

Tapi untuk saat ini, pendekatan sederhana sudah berfungsi.

### 9. Kurangi stok — `.max(0)`

```rust
product.stock = (product.stock - item.quantity).max(0);
```

Kalau stok 5 dan quantity 10, `5 - 10 = -5`. `.max(0)` membuatnya jadi `0` — bukan negatif. Dalam produksi, ini **tidak sempurna** — kalau stok tidak cukup, transaksi seharusnya ditolak, bukan stok dipaksa 0.

Untuk base, `.max(0)` adalah pengaman sementara. Penanganan stok tidak cukup akan dibahas di Bab 10 saat kita mulai memikirkan stok gudang dan etalase.

### 10. `show_receipt(order: Order)` — binding

Sama seperti `products::show` di Bab 7: `order: Order` dibinding dari `{order}` di URL. Framework otomatis memuat `Order` dengan `id` yang cocok, atau mengembalikan 404 kalau tidak ada.

### 11. `Redirect::to(...).into()` pada `checkout`

```rust
return Ok(Redirect::to("/kasir").with_error("cart", "Keranjang kosong.").into());
```

Return type `checkout` adalah `laravel::Result<View>`. Kalau keranjang kosong, kita ingin **redirect**, bukan view. Konversi `.into()` mengubah `Redirect` menjadi `View`? Tidak — ini tidak mungkin.

Sebenarnya ada masalah di sini. Handler `checkout` yang mengembalikan `View` tidak bisa mengembalikan `Redirect` secara langsung. Solusinya:

- Ubah return type `checkout` menjadi `laravel::Result<Response>` — bisa mengembalikan `View` atau `Redirect`.
- Atau, selalu tampilkan view `kasir.checkout` dengan keranjang kosong (dan tombol "Simpan" dinonaktifkan kalau kosong).

Pilihan kedua lebih sederhana untuk base. Ubah `checkout`:

```rust
pub async fn checkout() -> laravel::Result<View> {
    let cart = get_cart();
    let total = cart_total(&cart);

    Ok(view("kasir.checkout", data! {
        title => "Konfirmasi Penjualan",
        cart,
        total,
    }))
}
```

Lalu di view `kasir/checkout.html`, tampilkan pesan kalau keranjang kosong dan sembunyikan tombol "Simpan":

```html
{% if cart | length == 0 %}
    <p class="text-slate-500">Keranjang kosong. <a href="/kasir" class="underline">Kembali ke kasir</a></p>
{% else %}
    <!-- tabel item dan tombol simpan -->
{% endif %}
```

Ini lebih konsisten — handler mengembalikan `View` selalu, view yang mengurus kondisi kosong.

---

## 🧩 Update Middleware — Role `kasir`

Middleware `require_role` di Bab 6 sudah fleksibel — bisa menerima slice role apa saja. Tidak ada perubahan di middleware. Yang berubah adalah **route** — tambahkan grup untuk `/kasir` dengan `require_role(&["kasir", "admin"])`.

Admin juga bisa mengakses kasir — supaya bisa membantu saat toko ramai. Kasir fokus di halaman kasir. Kalau kamu ingin kasir **hanya** bisa akses kasir, ubah menjadi `require_role(&["kasir"])`. Di base, `kasir` + `admin` adalah pengaturan yang praktis.

---

## 🎨 View — `resources/views/kasir/index.html`

Buat file `resources/views/kasir/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="grid grid-cols-1 gap-6 lg:grid-cols-3">
    <div class="lg:col-span-2">
        <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Produk</h2>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {% for product in products %}
            <form method="POST" action="{{ route('kasir::add_to_cart') }}"
                  class="rounded-lg border bg-white p-4">
                <input type="hidden" name="product_id" value="{{ product.id }}">
                <h3 class="font-semibold">{{ product.name }}</h3>
                <p class="mt-1 text-sm text-slate-500">Rp {{ product.price }}</p>
                <p class="mt-1 text-xs text-slate-400">Stok: {{ product.stock }}</p>
                <button type="submit"
                        class="mt-3 w-full rounded bg-slate-900 px-3 py-1.5 text-xs text-white hover:bg-slate-700">
                    Tambah ke Keranjang
                </button>
            </form>
            {% endfor %}
        </div>
    </div>

    <div>
        <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Keranjang</h2>
        <div class="rounded-lg border bg-white p-4">
            {% if cart | length == 0 %}
                <p class="text-sm text-slate-500">Keranjang kosong.</p>
            {% else %}
                <ul class="space-y-3">
                    {% for item in cart %}
                    <li class="border-b pb-3 last:border-b-0 last:pb-0">
                        <div class="flex justify-between">
                            <span class="text-sm font-medium">{{ item.product_name }}</span>
                            <span class="text-sm">Rp {{ item.price * item.quantity }}</span>
                        </div>
                        <form method="POST" action="{{ route('kasir::update_quantity') }}"
                              class="mt-2 flex items-center gap-2">
                            <input type="hidden" name="product_id" value="{{ item.product_id }}">
                            <input type="number" name="quantity" value="{{ item.quantity }}" min="0"
                                   class="w-16 rounded border px-2 py-1 text-xs">
                            <button type="submit" class="text-xs text-slate-600 hover:text-slate-900">
                                Update
                            </button>
                        </form>
                        <form method="POST" action="/kasir/remove/{{ item.product_id }}" class="mt-1">
                            <button type="submit" class="text-xs text-red-600 hover:text-red-800">
                                Hapus
                            </button>
                        </form>
                    </li>
                    {% endfor %}
                </ul>

                <div class="mt-4 border-t pt-3">
                    <div class="flex justify-between text-base font-bold">
                        <span>Total</span>
                        <span>Rp {{ total }}</span>
                    </div>
                    <a href="/kasir/checkout"
                       class="mt-3 block w-full rounded bg-slate-900 px-3 py-2 text-center text-sm text-white hover:bg-slate-700">
                        Lanjut ke Pembayaran
                    </a>
                </div>
            {% endif %}
        </div>
    </div>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Layout dua kolom

Kiri: daftar produk (2/3 lebar). Kanan: keranjang (1/3 lebar). Di mobile, tumpuk — `grid-cols-1 lg:grid-cols-3` mengatur ini.

### 2. Form "Tambah ke Keranjang"

Setiap produk punya form POST sendiri yang mengirim `product_id`. Ini sederhana dan **tanpa JavaScript**. Klik tombol → POST ke `/kasir/add` → redirect kembali ke `/kasir` dengan keranjang ter-update.

Alternatifnya menggunakan AJAX/fetch — keranjang berubah tanpa reload. Tapi itu butuh JavaScript dan endpoint JSON. Untuk base, form POST biasa sudah cukup.

### 3. `item.price * item.quantity` di template

MiniJinja mendukung perkalian angka. `{{ item.price * item.quantity }}` menghasilkan subtotal tanpa harus menghitung di handler.

### 4. Update quantity form

Input `number` dengan `min="0"`. Kalau user mengisi 0 lalu submit, `update_quantity` akan menghapus item (karena `quantity <= 0`).

### 5. Hapus item

Form POST ke `/kasir/remove/{product_id}` — handler `remove_from_cart(product_id: i64)`. Route-nya `POST /kasir/remove/{product_id}`.

Ini bukan resource conventional (karena hanya "remove", bukan CRUD) — jadi method POST biasa, tanpa `_method` spoofing.

### 6. Total di keranjang

`{{ total }}` dikirim dari handler (hasil `cart_total(&cart)`). Bukan dihitung di template, supaya template tidak perlu `set variable` yang berulang di loop.

---

## 🎨 View — `resources/views/kasir/checkout.html`

Buat file `resources/views/kasir/checkout.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/kasir" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke kasir
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if cart | length == 0 %}
<div class="rounded-lg border bg-white p-6 text-center">
    <p class="text-slate-500">Keranjang kosong.</p>
    <a href="/kasir" class="mt-3 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Kembali ke Kasir
    </a>
</div>
{% else %}
<div class="rounded-lg border bg-white p-6">
    <h2 class="mb-4 font-semibold">Ringkasan Penjualan</h2>

    <table class="w-full text-sm">
        <thead class="border-b text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="pb-2">Produk</th>
                <th class="pb-2 text-right">Harga</th>
                <th class="pb-2 text-right">Qty</th>
                <th class="pb-2 text-right">Subtotal</th>
            </tr>
        </thead>
        <tbody>
            {% for item in cart %}
            <tr class="border-b last:border-b-0">
                <td class="py-2">{{ item.product_name }}</td>
                <td class="py-2 text-right">Rp {{ item.price }}</td>
                <td class="py-2 text-right">{{ item.quantity }}</td>
                <td class="py-2 text-right">Rp {{ item.price * item.quantity }}</td>
            </tr>
            {% endfor %}
        </tbody>
        <tfoot>
            <tr class="border-t-2">
                <td colspan="3" class="pt-3 text-right font-bold">Total</td>
                <td class="pt-3 text-right font-bold">Rp {{ total }}</td>
            </tr>
        </tfoot>
    </table>

    <form method="POST" action="{{ route('kasir::store_order') }}" class="mt-6">
        <button type="submit"
                class="w-full rounded bg-slate-900 px-4 py-3 text-white hover:bg-slate-700">
            Simpan Penjualan
        </button>
    </form>
</div>
{% endif %}
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Kalau keranjang kosong, tampilkan pesan + tombol kembali

Karena handler `checkout` sekarang selalu mengembalikan `View` (tidak redirect), view perlu mengurus kondisi kosong. Ini lebih konsisten — tidak ada redirect yang tidak perlu.

### 2. Tabel ringkasan

Menampilkan produk, harga, quantity, subtotal. Sama seperti apa yang akan muncul di struk.

### 3. Form "Simpan Penjualan"

`POST` ke `kasir::store_order`. Ini adalah **transaksi yang sesungguhnya** — setelah ini, stok berkurang dan struk bisa dicetak.

---

## 🎨 View — `resources/views/kasir/receipt.html`

Buat file `resources/views/kasir/receipt.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4 flex gap-3">
    <a href="/kasir" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kasir Baru
    </a>
    <a href="/admin/products" class="text-sm text-slate-600 hover:text-slate-900">
        Lihat Produk
    </a>
</div>

<div class="mx-auto max-w-md rounded-lg border bg-white p-6">
    <div class="mb-4 text-center">
        <h1 class="text-xl font-bold">{{ app_name }}</h1>
        <p class="text-xs text-slate-500">Struk Penjualan</p>
    </div>

    <div class="border-b pb-3 text-xs">
        <div class="flex justify-between">
            <span>No. Order</span>
            <span class="font-mono font-semibold">{{ order.order_number }}</span>
        </div>
        <div class="flex justify-between mt-1">
            <span>Tanggal</span>
            <span>{{ order.created_at }}</span>
        </div>
        <div class="flex justify-between mt-1">
            <span>Status</span>
            <span>{{ order.status }}</span>
        </div>
    </div>

    <table class="my-3 w-full text-xs">
        <thead class="border-b">
            <tr>
                <th class="pb-1 text-left">Produk</th>
                <th class="pb-1 text-right">Qty</th>
                <th class="pb-1 text-right">Subtotal</th>
            </tr>
        </thead>
        <tbody>
            {% for item in items %}
            <tr>
                <td class="py-1">{{ item.product_name }}</td>
                <td class="py-1 text-right">{{ item.quantity }}</td>
                <td class="py-1 text-right">Rp {{ item.subtotal }}</td>
            </tr>
            {% endfor %}
        </tbody>
    </table>

    <div class="border-t pt-3">
        <div class="flex justify-between text-base font-bold">
            <span>Total</span>
            <span>Rp {{ order.total }}</span>
        </div>
    </div>

    <p class="mt-6 text-center text-xs text-slate-500">
        Terima kasih telah berbelanja.
    </p>
</div>

<div class="mx-auto mt-4 max-w-md text-center">
    <button onclick="window.print()"
            class="rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Cetak Struk
    </button>
</div>
{% endblock %}
```

### 1. `window.print()` — cetak

Tombol "Cetak Struk" memanggil `window.print()` via JavaScript. Browser akan menampilkan dialog print. Layout struk sudah dioptimalkan untuk kertas kecil (max-w-md).

Untuk struk yang lebih profesional, nanti bisa menambahkan CSS `@media print` untuk menyembunyikan navigasi. Untuk base, `window.print()` cukup.

### 2. `order.created_at` — timestamp di template

`Timestamp` di-serialize ke JSON. Bagaimana bentuknya di template tergantung serialisasi framework — mungkin ISO 8601, mungkin unix timestamp, mungkin string formatted. Kalau tampil sebagai angka yang tidak enak dibaca, tambahkan method formatting di handler atau di `Order`:

```rust
// Di handler show_receipt
let created_at_str = order.created_at.format("%Y-%m-%d %H:%M");
```

lalu kirim `created_at_str` sebagai field tambahan di `data!`.

### 3. `{{ app_name }}` — dari `share_context`

Layout `app.html` di Bab 2 memakai `app_name` (sekarang dari `share_context`), tapi struk juga perlu menampilkannya. Karena struk mewarisi layout, `app_name` tersedia.

---

## 🧩 Update Route — `src/routes/web.rs`

Tambahkan grup `/kasir`:

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{
    admin, admin_products, auth, dashboard, kasir, products, published_products, register,
};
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

                // CRUD produk
                route.get("/products", admin_products::index);
                route.get("/products/create", admin_products::create);
                route.post("/products", admin_products::store);
                route.get("/products/{product}/edit", admin_products::edit);
                route.patch("/products/{product}", admin_products::update);
                route.delete("/products/{product}", admin_products::destroy);

                // Sub-resource: publish & unpublish
                route.post("/products/{product}/publish", published_products::store);
                route.delete("/products/{product}/publish", published_products::destroy);
            });

        // Halaman kasir
        route
            .prefix("/kasir")
            .middleware(require_role(&["kasir", "admin"]))
            .group(|route| {
                route.get("/", kasir::index);
                route.post("/add", kasir::add_to_cart);
                route.post("/update-quantity", kasir::update_quantity);
                route.post("/remove/{product_id}", kasir::remove_from_cart);
                route.get("/checkout", kasir::checkout);
                route.post("/checkout", kasir::store_order);
                route.get("/struk/{order}", kasir::show_receipt);
            });
    });
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Grup `/kasir` dengan `require_role(&["kasir", "admin"])`

Hanya kasir dan admin yang bisa mengakses. Editor tidak bisa — ini sesuai pembagian peran di toko grosir: editor fokus di produk, kasir fokus di transaksi.

### 2. Urutan route di dalam `/kasir`

Perhatikan urutan:

- `/` — index (statis)
- `/add` — tambah ke keranjang (statis)
- `/update-quantity` — update (statis)
- `/remove/{product_id}` — hapus (dinamis)
- `/checkout` — GET dan POST (statis)
- `/struk/{order}` — struk (dinamis)

Semua route statis ada di atas route dinamis. Ini penting — kalau `/struk/{order}` didaftarkan sebelum `/checkout`, maka request ke `/kasir/checkout` akan dianggap sebagai `/kasir/struk/{order}` dengan `order = "checkout"` — dan framework akan mencari order dengan id "checkout" → 404.

### 3. `POST /kasir/checkout` dan `GET /kasir/checkout`

URI sama, method berbeda:

- `GET` — tampilkan halaman konfirmasi.
- `POST` — simpan order.

Ini konvensi REST yang benar: GET untuk view, POST untuk aksi.

### 4. `POST /kasir/remove/{product_id}`

Perhatikan bahwa path-nya dinamis di akhir. Nama route akan jadi `kasir::remove_from_cart`. Tapi di view, kita memakai URL langsung:

```html
<form method="POST" action="/kasir/remove/{{ item.product_id }}">
```

Karena parameter `{product_id}` di URL, kita bisa memakai URL langsung. Kalau ingin memakai helper route:

```html
<form method="POST" action="{{ route('kasir::remove_from_cart', item.product_id) }}">
```

Tapi seperti yang dibahas di Bab 7, signature `route(...)` dengan parameter bisa berbeda di tiap versi `laravel-rust`. Di base, URL langsung lebih aman.

### 5. Handler `remove_from_cart(product_id: i64)`

Parameter di handler adalah `product_id: i64` (bukan `Product`). Framework akan mencocokkan `{product_id}` di path dengan parameter ini — mengonversi string "3" menjadi `i64` 3.

Untuk `kasir::show_receipt(order: Order)`, parameter `{order}` di-bind ke `Product`-like — sehingga framework akan memuat `Order` dari database. Kalau order tidak ditemukan → 404 otomatis.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

Setelah migrate dan seed, login sebagai kasir (`kasir@tokogrosir.test` / `password`).

### Skenario pengujian

| Langkah | Yang seharusnya terjadi |
|---|---|
| Login sebagai kasir | Redirect ke `/dashboard` |
| Buka `/kasir` | Halaman POS muncul — daftar produk di kiri, keranjang kosong di kanan |
| Klik "Tambah ke Keranjang" pada beras | Beras masuk keranjang dengan qty 1 |
| Klik "Tambah ke Keranjang" pada beras lagi | Qty beras bertambah jadi 2 |
| Klik "Tambah ke Keranjang" pada minyak | Minyak masuk keranjang qty 1, bersama beras |
| Ubah qty minyak jadi 3, klik Update | Minyak qty 3 di keranjang |
| Klik "Hapus" pada beras | Beras hilang dari keranjang |
| Klik "Lanjut ke Pembayaran" | Halaman checkout — ringkasan item dan total |
| Klik "Simpan Penjualan" | Redirect ke `/kasir/struk/{order_id}` |
| Struk tampil | No. order `POS-YYYYMMDD-0001`, tanggal, item, total |
| Buka `/katalog` | Stok minyak berkurang 3 dari sebelumnya |
| Buka `/kasir` lagi | Keranjang kosong (session dibersihkan) |
| Klik "Cetak Struk" | Browser print dialog |
| Login sebagai basic, buka `/kasir` | **403** (dari `require_role`) |
| Login sebagai editor, buka `/kasir` | **403** |

### Kalau ada error

- **`no kasir in handlers`** → `pub mod kasir;` belum ditambahkan di `src/http/handlers/mod.rs`.
- **`no Order in models`** → `pub mod order;` belum ditambahkan di `src/models/mod.rs`.
- **`the trait bound CartItem: Serialize is not satisfied`** → lupa `#[derive(Serialize)]`. Session butuh serializeable.
- **`the trait bound CartItem: Deserialize is not satisfied`** → sama, tambahkan `#[derive(Deserialize)]`.
- **`session::get` atau `session::put` tidak ada** → API session mungkin berbeda. Cek dokumentasi. Alternatifnya bisa memakai `Session` trait atau `session::get::<T>(key)` dengan tipe yang benar.
- **`Timestamp::format` tidak ada** → format dengan manual: `format!("{}-{:02}-{:02}", now.year(), now.month(), now.day())`, atau pakai `chrono` kalau framework memungkinkan.
- **`order.id` masih 0 setelah save** → memang perilaku framework — perlu query ulang. Sudah ditangani di handler dengan query ulang berdasarkan `order_number`.
- **`Order::order_number.contains(...)` error di query** → sintaks operator mungkin berbeda. Cek dokumentasi untuk LIKE-prefix. Alternatifnya `.eq()` dengan query terpisah, atau hitung count tanpa filter tanggal.

### Skenario menarik: dua transaksi hari yang sama

Coba lakukan transaksi kedua di hari yang sama. Nomor order seharusnya jadi `POS-YYYYMMDD-0002` (increment dari count).

Karena `order_number` unique, kalau ada bug dan nomor sama terbit dua kali, database akan menolak — kamu akan melihat error. Ini **perilaku yang benar** — lebih baik gagal daripada nomor duplikat.

---

## 🗓️ Perintah Harian (Bab 9)

```bash
cargo check
cargo run
laravel migrate
laravel db:seed --class=UserSeeder
laravel route:list
```

Untuk menginspeksi order dan item di database:

```bash
sqlite3 storage/app/database.sqlite "SELECT id, order_number, total, status FROM orders;"
sqlite3 storage/app/database.sqlite "SELECT order_id, product_name, quantity, subtotal FROM order_items;"
```

Untuk melihat stok terkini:

```bash
sqlite3 storage/app/database.sqlite "SELECT sku, name, stock FROM products;"
```

---

## ✅ Ringkasan Bab 9

Di akhir bab ini:

- Tabel `orders` dan `order_items` ada, dengan snapshot harga dan nama produk.
- Model `Order` (dengan `r#type`) dan `OrderItem` didefinisikan dan didaftarkan di `src/models/mod.rs`.
- Seeder `UserSeeder` menambahkan akun kasir (`kasir@tokogrosir.test` / `password`).
- Handler `kasir` di `src/http/handlers/kasir.rs`: `index`, `add_to_cart`, `update_quantity`, `remove_from_cart`, `checkout`, `store_order`, `show_receipt`.
- Keranjang disimpan di session dengan `CartItem` yang `Serialize` + `Deserialize`.
- `store_order` menyimpan `Order`, `OrderItem` per item, mengurangi stok, mengosongkan keranjang, dan redirect ke struk.
- View `kasir/index.html` — grid produk + panel keranjang.
- View `kasir/checkout.html` — ringkasan dan tombol simpan.
- View `kasir/receipt.html` — struk dengan tombol print.
- Route `/kasir/*` dilindungi `require_role(&["kasir", "admin"])`.

Aturan yang sudah berlaku dan akan terus dipakai:

- **Keranjang di session, bukan database.** Session butuh tipe `Serialize + Deserialize`. Hapus keranjang dengan `save_cart(&vec![])`.
- **Snapshot data penting di `order_items`.** Simpan `product_name` dan `price` saat transaksi — bukan hanya `product_id`.
- **Harga diambil dari database, bukan dari request.** Jangan pernah percaya `price` dari form — selalu query `Product` untuk mendapat harga terkini.
- **Update quantity `<= 0` = hapus item.** Tidak ada qty negatif di keranjang.
- **Stok dikurangi setelah transaksi disimpan.** Urutan ini penting: kalau gagal simpan, stok tidak berkurang. (Catatan: tanpa transaction wrapper, kegagalan di tengah bisa membuat data tidak konsisten — ini akan dibahas lebih lanjut di bab lanjutan.)
- **`.max(0)` pada stok adalah pengaman sementara.** Bukan penanganan yang benar untuk stok tidak cukup.
- **Query ulang `Order` setelah save** — jangan mengandalkan `save()` mengisi `id` secara otomatis.
- **`r#type` untuk kolom bernama `type`.** Raw identifier Rust.
- **`window.print()` untuk cetak struk.** Tidak perlu library tambahan untuk print.

Yang **belum** ada dan akan muncul di bab berikutnya:

- **Pemisahan stok gudang dan etalase** (Bab 10) — saat ini stok dianggap satu tempat.
- **Pemindahan stok dari gudang ke etalase** — dicatat sebagai `StockMovement`.
- **Pesanan online + kurir** — member bisa memesan dari rumah (bab setelah Bab 10).
- **Laporan penjualan** — daftar order, total per hari/bulan, produk terlaris.
- **Pembatalan dan retur** — transaksi yang sudah disimpan belum bisa diubah.
- **Transaksi atomik** — kalau gagal di tengah, harusnya semua rollback. Framework mungkin menyediakan `transaction(...)` — akan dibahas di bab lanjutan.
- **Throttling/race condition pada `order_number`** — nomor bisa konflik kalau dua kasir checkout bersamaan.

Bab berikutnya, [`10-stok-gudang-etalase.md`](./10-stok-gudang-etalase.md), memisahkan **stok gudang** dari **stok etalase**. Petugas gudang mencatat barang masuk dan memindahkan barang ke etalase; petugas etalase (penata barang) memajang barang; kasir menjual dari etalase. Setiap pergerakan stok dicatat — bukan hanya angka akhirnya. Ini bab terakhir dari fondasi toko grosir sebelum masuk ke pesanan online.

---
###### [← Sebelumnya: 08 — Kelola Produk](./08-kelola-produk.md) | [Daftar Isi](./README.md) | [Lanjut ke 10: Stok Gudang & Etalase →](./10-stok-gudang-etalase.md)