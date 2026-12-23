# Bab 11 — Pesanan Online & Kurir
###### [← Sebelumnya: 10 — Stok Gudang & Etalase](./10-stok-gudang-etalase.md) | [Daftar Isi](./README.md) | [Lanjut ke 12: Laporan & Dashboard Manajer →](./12-laporan-dashboard.md)

---

## 🎯 Konteks

Di Bab 9, kasir sudah bisa melayani penjualan langsung — pelanggan datang ke toko, memilih barang, membayar, dan pulang dengan struk. Tapi toko grosir modern tidak hanya melayani pembeli di tempat. Member yang sudah login di web ingin bisa **memesan dari rumah**, lalu **kurir mengantar barang ke alamat mereka**.

Bab ini membuka jalur penjualan kedua: **online order**. Setelah bab ini selesai:

- Member bisa menambah produk ke keranjang online, memilih alamat pengiriman, dan membuat pesanan.
- Order dengan `type: "online"` dan `status: "pending"` tersimpan di database.
- Stok etalase berkurang saat order dibuat — barang yang sudah dipesan tidak bisa dijual dua kali.
- Member bisa melihat daftar pesanan mereka sendiri dan detail masing-masing.
- Role `kurir` ditambahkan ke sistem.
- Halaman `/kurir` menampilkan pesanan yang harus diambil dan sedang dikirim.
- Kurir bisa mengubah status: `pending` → `shipping` → `delivered`.
- Admin bisa melihat semua pesanan online untuk pengawasan.

Yang **belum** dilakukan di bab ini:

- **Pembayaran online** — tidak ada payment gateway; transaksi diasumsikan dibayar tunai saat barang diterima (COD).
- **Pembatalan pesanan** — order yang sudah dibuat tidak bisa dibatalkan lewat aplikasi; admin harus mengubah status manual lewat database.
- **Ongkos kirim** — total order hanya harga barang; ongkos kirim ditanggung terpisah.
- **Tracking real-time** — kurir tidak menampilkan lokasi; hanya status.

Fokus di sini adalah **siklus pesanan online** — dari member memilih barang sampai kurir menandai terkirim.

---

## 🗄️ Migration — Tambah Kolom Online ke `orders`

Order online butuh informasi pengiriman: alamat, telepon, waktu pengiriman, waktu diterima. Kolom-kolom ini nullable — tidak relevan untuk order POS yang dibuat di Bab 9.

Buat file `database/migrations/2024_01_01_000010_add_online_fields_to_orders_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct AddOnlineFieldsToOrdersTable;

impl Migration for AddOnlineFieldsToOrdersTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("orders", |table| {
                table.string("address").nullable();
                table.string("phone").nullable();
                table.timestamp("shipping_at").nullable();
                table.timestamp("delivered_at").nullable();
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("orders", |table| {
                table.drop_column("address");
                table.drop_column("phone");
                table.drop_column("shipping_at");
                table.drop_column("delivered_at");
            })
            .await
    }
}
```

### 1. Semua field nullable

- **`address` dan `phone`** — order POS (dari kasir) tidak punya alamat dan telepon. Order online punya. Nullable karena tidak semua order membutuhkan.
- **`shipping_at`** — waktu kurir mulai mengantar. Diisi saat status berubah dari `pending` ke `shipping`. Nullable untuk order POS yang tidak pernah dalam status `shipping`.
- **`delivered_at`** — waktu barang diterima. Diisi saat status berubah dari `shipping` ke `delivered`.

### 2. Tidak ada `courier_id`

Kita **tidak** menyimpan siapa kurir yang mengantar. Untuk toko grosir kecil dengan 1–2 kurir, informasi ini tidak krusial. Kalau nanti perlu, tinggal tambah `courier_id` di migration terpisah — sama seperti kolom lain.

Kalau memang ingin ada tracking kurir, tambahkan:

```rust
table.integer("courier_id").nullable();
```

lalu di `kurir::pickup`, set `order.courier_id = Some(user_id)`. Untuk base, ini opsional.

### 3. Order POS tetap valid

Order yang dibuat kasir di Bab 9 punya `address = NULL`, `phone = NULL`, `shipping_at = NULL`, `delivered_at = NULL` setelah migration. Struct `Order` yang sudah ada akan mendapat field baru bertipe `Option<T>` — tidak ada error untuk data lama.

Jalankan:

```bash
laravel migrate
```

---

## 🧱 Update Model `Order`

Tambahkan field baru ke `src/models/order.rs`:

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
    pub address: Option<String>,
    pub phone: Option<String>,
    pub shipping_at: Option<Timestamp>,
    pub delivered_at: Option<Timestamp>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

### 1. Semua field baru `Option<T>`

Sesuai migration — nullable. Order POS dari Bab 9 yang sudah tersimpan akan tetap dibaca sebagai `None` untuk field-field ini.

### 2. Status order — nilai yang mungkin

| Status | Arti | Untuk |
|---|---|---|
| `completed` | Transaksi selesai (uang diterima, barang diserahkan) | POS |
| `pending` | Pesanan baru, menunggu diambil kurir | Online |
| `shipping` | Sedang diantar kurir | Online |
| `delivered` | Barang sudah diterima pelanggan | Online |

Order POS memakai `completed` sejak dibuat — tidak ada status lain. Order online melewati `pending` → `shipping` → `delivered`.

Kalau nanti ada pembatalan, tambahkan status `cancelled`.

---

## 🌱 Update Seeder — Akun Kurir

Tambahkan akun kurir ke `database/seeders/user_seeder.rs`:

```rust
// ... setelah penata

// Kurir
let kurir = User {
    id: 0,
    name: "Kurir Toko".into(),
    email: "kurir@tokogrosir.test".into(),
    password: hash::make("password")?,
    role: "kurir".into(),
    created_at: now,
    updated_at: now,
};
kurir.save().await?;
```

Jalankan:

```bash
sqlite3 storage/app/database.sqlite "DELETE FROM users;"
laravel db:seed --class=UserSeeder
```

Semua akun memakai password `"password"`. Di akhir bab ini, sistem punya **tujuh role**: `admin`, `editor`, `kasir`, `gudang`, `penata_barang`, `kurir`, dan `basic`.

---

## 🛒 Session Cart Online — Terpisah dari Kasir

Keranjang online **terpisah** dari keranjang kasir (Bab 9). Alasannya:

- **Kontekstual** — kasir mengisi keranjang untuk pelanggan yang ada di depan meja; member mengisi keranjang untuk dirinya sendiri. Tidak boleh tercampur.
- **Session key berbeda** — kasir: `pos_cart`; member: `online_cart`. Kalau satu user login di dua perangkat dan membuka dua halaman sekaligus (misalnya kasir juga member), keduanya tidak saling mengganggu.

Struktur `CartItem` untuk online **sama** dengan kasir — `product_id`, `product_name`, `price`, `quantity`. Tapi kita definisikan ulang di handler `keranjang` supaya independen.

### Catatan tentang harga member

Untuk order online, harga yang dipakai adalah **harga member** — karena yang memesan adalah member (sudah login). Kalau `member_price` ada, pakai itu; kalau tidak, fallback ke `price`.

Ini berbeda dari kasir POS (Bab 9), yang memakai harga normal — karena kasir melayani pembeli langsung yang belum tentu member.

---

## 🧩 Handler `keranjang` — Keranjang Belanja Member

Buat file `src/http/handlers/keranjang.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;
use laravel::session;
use serde::{Deserialize, Serialize};

use crate::models::{Product, User};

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

#[derive(Deserialize)]
pub struct CheckoutRequest {
    pub address: String,
    pub phone: String,
}

fn get_cart() -> Vec<CartItem> {
    session::get::<Vec<CartItem>>("online_cart").unwrap_or_default()
}

fn save_cart(cart: &Vec<CartItem>) {
    session::put("online_cart", cart);
}

fn cart_total(cart: &[CartItem]) -> i64 {
    cart.iter().map(|item| item.price * item.quantity).sum()
}

pub async fn index() -> laravel::Result<View> {
    let cart = get_cart();
    let total = cart_total(&cart);

    Ok(view("keranjang.index", data! {
        title => "Keranjang Belanja",
        cart,
        total,
    }))
}

pub async fn add(Valid(input): Valid<AddToCartRequest>) -> laravel::Result<Redirect> {
    let Some(product) = Product::query()
        .filter(Product::id.eq(input.product_id))
        .filter(Product::published_at.is_not_null())
        .first()
        .await?
    else {
        return Ok(Redirect::back().with_error("product", "Produk tidak ditemukan."));
    };

    // Cek stok etalase
    if product.stock_etalase < 1 {
        return Ok(Redirect::back().with_error("stock", "Stok produk habis."));
    }

    // Harga yang dipakai: harga member jika ada, fallback ke harga normal
    let price = product.member_price.unwrap_or(product.price);

    let mut cart = get_cart();

    if let Some(existing) = cart.iter_mut().find(|item| item.product_id == product.id) {
        // Cek apakah quantity baru masih dalam stok
        if existing.quantity + 1 > product.stock_etalase {
            return Ok(Redirect::back().with_error(
                "stock",
                format!("Stok etalase tidak cukup. Tersedia: {}.", product.stock_etalase),
            ));
        }
        existing.quantity += 1;
    } else {
        cart.push(CartItem {
            product_id: product.id,
            product_name: product.name,
            price,
            quantity: 1,
        });
    }

    save_cart(&cart);

    Ok(Redirect::to("/keranjang"))
}

pub async fn update_quantity(
    Valid(input): Valid<UpdateQuantityRequest>,
) -> laravel::Result<Redirect> {
    let mut cart = get_cart();

    if input.quantity <= 0 {
        cart.retain(|item| item.product_id != input.product_id);
    } else {
        // Cek stok sebelum update
        if let Some(product) = Product::query()
            .filter(Product::id.eq(input.product_id))
            .first()
            .await?
        {
            if input.quantity > product.stock_etalase {
                return Ok(Redirect::back().with_error(
                    "stock",
                    format!("Stok etalase tidak cukup. Tersedia: {}.", product.stock_etalase),
                ));
            }
        }

        if let Some(item) = cart.iter_mut().find(|i| i.product_id == input.product_id) {
            item.quantity = input.quantity;
        }
    }

    save_cart(&cart);

    Ok(Redirect::to("/keranjang"))
}

pub async fn remove_from_cart(product_id: i64) -> laravel::Result<Redirect> {
    let mut cart = get_cart();
    cart.retain(|item| item.product_id != product_id);
    save_cart(&cart);

    Ok(Redirect::to("/keranjang"))
}

pub async fn checkout() -> laravel::Result<View> {
    let cart = get_cart();
    let total = cart_total(&cart);

    Ok(view("keranjang.checkout", data! {
        title => "Konfirmasi Pesanan",
        cart,
        total,
    }))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `price` — harga member diutamakan

```rust
let price = product.member_price.unwrap_or(product.price);
```

Member melihat dan membayar harga member. Kalau produk tidak punya `member_price`, fallback ke `price`.

### 2. Cek stok di dua tempat

- **`add`** — saat menambah item, cek apakah `quantity + 1 <= stock_etalase`.
- **`update_quantity`** — saat mengubah quantity, cek apakah `quantity <= stock_etalase`.

Keduanya mencegah member memasukkan quantity melebihi stok. Pengecekan di `update_quantity` penting — tanpa itu, member bisa memasukkan `quantity: 1000` saat checkout dan stok jadi negatif.

### 3. `Redirect::to("/keranjang")` — setelah add

Berbeda dari kasir (Bab 9) yang redirect ke `/kasir` setelah menambah item — karena keranjang kasir ada di sidebar halaman kasir. Untuk member, keranjang adalah **halaman terpisah** di `/keranjang` — jadi di sana member bisa memeriksa isi keranjang.

Ini keputusan UX: member butuh halaman terpisah karena ia sedang memesan dari rumah, butuh melihat total, alamat, dan tombol checkout. Kasir butuh sidebar karena ia sedang melayani pelanggan — semua info harus di satu layar.

### 4. `checkout` — GET saja

Untuk base, `checkout` hanya menampilkan view. Form alamat dan tombol "Pesan" ada di view — pengiriman form memakai handler lain (`keranjang::store_order`, lihat bagian berikutnya).

---

## 🧩 Handler `keranjang::store_order` — Membuat Order Online

Tambahkan handler berikut ke `src/http/handlers/keranjang.rs`:

```rust
use laravel::auth::Auth;
use laravel::model::update;
use crate::models::{Order, OrderItem, StockMovement};

pub async fn store_order(
    auth: Auth<User>,
    Valid(input): Valid<CheckoutRequest>,
) -> laravel::Result<Redirect> {
    let cart = get_cart();

    if cart.is_empty() {
        return Ok(Redirect::to("/keranjang").with_error("cart", "Keranjang kosong."));
    }

    let Some(user) = auth.user().await? else {
        return Ok(Redirect::to("/login").with_error("auth", "Silakan login dulu."));
    };

    let total = cart_total(&cart);
    let now = laravel::now();

    // Generate nomor order: WEB-YYYYMMDD-XXXX
    let today = now.format("%Y%m%d");
    let count_today = Order::query()
        .filter(Order::order_number.contains(&format!("WEB-{}", today)))
        .get()
        .await?
        .len();
    let order_number = format!("WEB-{}-{:04}", today, count_today + 1);

    // Simpan Order
    let order = Order {
        id: 0,
        order_number,
        user_id: Some(user.id),
        r#type: "online".into(),
        status: "pending".into(),
        total,
        address: Some(input.address),
        phone: Some(input.phone),
        shipping_at: None,
        delivered_at: None,
        created_at: now,
        updated_at: now,
    };
    order.save().await?;

    // Query ulang untuk mendapat id
    let saved_order = Order::query()
        .filter(Order::order_number.eq(&order.order_number))
        .first()
        .await?
        .ok_or_else(|| laravel::Error::message("Gagal menyimpan order"))?;

    // Simpan OrderItem dan kurangi stok etalase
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

        // Kurangi stok etalase dan catat movement
        if let Some(mut product) = Product::query()
            .filter(Product::id.eq(item.product_id))
            .first()
            .await?
        {
            if product.stock_etalase < item.quantity {
                // Tidak cukup — tolak seluruh order
                // (dalam implementasi nyata: rollback order yang sudah tersimpan)
                return Ok(Redirect::to("/keranjang")
                    .with_error("stock", format!("Stok {} tidak cukup saat checkout.", product.name)));
            }

            product.stock_etalase -= item.quantity;
            product.updated_at = now;
            product.save().await?;

            let movement = StockMovement {
                id: 0,
                product_id: product.id,
                r#type: "sale".into(),
                quantity: item.quantity,
                from_location: Some("etalase".into()),
                to_location: None,
                note: Some(format!("Order {}", saved_order.order_number)),
                user_id: Some(user.id),
                created_at: now,
            };
            movement.save().await?;
        }
    }

    // Kosongkan keranjang
    save_cart(&vec![]);

    Ok(Redirect::to(&format!("/pesanan/{}", saved_order.id))
        .with_message("Pesanan berhasil dibuat. Kurir akan segera mengantar."))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `order_number` — prefix `WEB-`

Order POS memakai `POS-YYYYMMDD-XXXX` (Bab 9). Order online memakai `WEB-YYYYMMDD-XXXX`. Prefix berbeda memudahkan membedakan jenis order — hanya dengan melihat nomornya.

### 2. Stok dikurangi **saat order dibuat**

Berbeda dari kasir yang mengurangi stok saat transaksi selesai (dan barang langsung diserahkan), untuk order online stok dikurangi **saat order dibuat**. Alasannya:

- Barang yang sudah dipesan tidak boleh dijual ke pelanggan lain di kasir.
- Kalau stok hanya dikurangi saat pengiriman, ada jendela waktu di mana dua pelanggan bisa memesan barang yang sama.

Ini disebut **stock reservation** — meskipun barang masih fisik ada di etalase, ia sudah "dipesan" dan tidak bisa dijual. Pengurangan `stock_etalase` di sini adalah bentuk reservasi.

### 3. Catatan `sale` untuk movement

`StockMovement` dengan `type: "sale"` dibuat **saat order**. Ini berbeda dari kasir — di kasir, movement dibuat saat transaksi selesai. Untuk order online, keduanya terjadi bersamaan (order dan reservasi stok).

Nanti kalau pesanan dibatalkan, movement `sale` harus diimbangi dengan movement `adjustment` (menambah stok kembali). Tapi itu di luar scope bab ini.

### 4. `note` berisi nomor order

Setiap movement punya catatan nomor order — sehingga kalau ada pertanyaan "stok ini berkurang karena apa?", bisa dilacak ke order tertentu.

### 5. Pembatalan di tengah jalan

Perhatikan komentar di kode: kalau stok tiba-tiba tidak cukup saat checkout (misalnya dua member checkout bersamaan), order sudah tersimpan tapi item-nya tidak. Untuk produksi, ini harus dibungkus **transaction** agar semua rollback kalau satu gagal.

Untuk base, ada dua pengaman:

- Pengecekan stok di `add` dan `update_quantity` mengurangi kemungkinan.
- Kalau tetap gagal, order tersimpan tanpa item — admin bisa melihat anomali dan menghapus manual.

Ini **tidak sempurna** — dan memang bukan tujuan bab ini. Topik transaction database dibahas di lampiran.

---

## 🧩 Handler `pesanan` — Daftar Pesanan Member

Buat file `src/http/handlers/pesanan.rs`:

```rust
use laravel::auth::Auth;
use laravel::prelude::*;
use laravel::view::View;

use crate::models::{Order, OrderItem, User};

pub async fn index(auth: Auth<User>) -> laravel::Result<View> {
    let Some(user) = auth.user().await? else {
        return Ok(view("pesanan.index", data! {
            title => "Pesanan Saya",
            orders => Vec::<Order>::new(),
        }));
    };

    let orders = Order::query()
        .filter(Order::user_id.eq(user.id))
        .filter(Order::r#type.eq("online"))
        .order_by(Order::id.desc())
        .get()
        .await?;

    Ok(view("pesanan.index", data! {
        title => "Pesanan Saya",
        orders,
    }))
}

pub async fn show(auth: Auth<User>, order: Order) -> laravel::Result<View> {
    // Cek kepemilikan — hanya member pemilik yang bisa lihat
    let Some(user) = auth.user().await? else {
        laravel::abort!(403, "Anda tidak berhak melihat pesanan ini.");
    };

    if order.user_id != Some(user.id) {
        // Admin bisa lihat semua
        if user.role != "admin" {
            laravel::abort!(403, "Anda tidak berhak melihat pesanan ini.");
        }
    }

    let items = OrderItem::query()
        .filter(OrderItem::order_id.eq(order.id))
        .get()
        .await?;

    Ok(view("pesanan.show", data! {
        title => format!("Pesanan {}", order.order_number),
        order,
        items,
    }))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `index` — hanya order milik member

Query difilter dengan:

```rust
.filter(Order::user_id.eq(user.id))
.filter(Order::r#type.eq("online"))
```

Member hanya melihat pesanan mereka sendiri, dan hanya yang bertipe online. Order POS yang mungkin mereka buat saat menjadi kasir tidak muncul di sini.

### 2. `show` — cek kepemilikan

Handler `show` menerima `order: Order` dari route model binding — **tidak** memfilter berdasarkan `user_id`. Kalau hanya mengandalkan `order: Order`, member bisa mengakses `/pesanan/5` meskipun order 5 milik member lain.

Pengecekan eksplisit:

```rust
if order.user_id != Some(user.id) {
    if user.role != "admin" {
        laravel::abort!(403, ...);
    }
}
```

**Hanya pemilik atau admin** yang bisa melihat. Kalau bukan keduanya → **403**.

Ini **penting** — kalau lupa pengecekan ini, ada celah keamanan di mana member bisa melihat pesanan orang lain hanya dengan menebak id. Selalu cek kepemilikan di handler yang menerima parameter model.

### 3. Pesanan dari kasir — tidak muncul

Order yang dibuat kasir (`type: "pos"`) tidak muncul di `pesanan::index` karena filter `type.eq("online")`. Ini sesuai: member tidak perlu melihat transaksi POS orang lain (kalau kasir juga punya akun member yang sama).

---

## 🧩 Handler `kurir` — Pengiriman

Buat file `src/http/handlers/kurir.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Order;

pub async fn index() -> laravel::Result<View> {
    // Pesanan yang perlu diambil (pending)
    let pending = Order::query()
        .filter(Order::r#type.eq("online"))
        .filter(Order::status.eq("pending"))
        .order_by(Order::id.asc())
        .get()
        .await?;

    // Pesanan yang sedang dikirim
    let shipping = Order::query()
        .filter(Order::r#type.eq("online"))
        .filter(Order::status.eq("shipping"))
        .order_by(Order::id.asc())
        .get()
        .await?;

    Ok(view("kurir.index", data! {
        title => "Kurir — Pengiriman",
        pending,
        shipping,
    }))
}

pub async fn pickup(order: Order) -> laravel::Result<Redirect> {
    if order.status != "pending" {
        return Ok(Redirect::back().with_error("status", "Order sudah tidak pending."));
    }

    let now = laravel::now();
    let mut updated = order;
    updated.status = "shipping".into();
    updated.shipping_at = Some(now);
    updated.updated_at = now;
    updated.save().await?;

    Ok(Redirect::to("/kurir").with_message("Order diambil, mulai pengiriman."))
}

pub async fn delivered(order: Order) -> laravel::Result<Redirect> {
    if order.status != "shipping" {
        return Ok(Redirect::back().with_error("status", "Order belum dalam pengiriman."));
    }

    let now = laravel::now();
    let mut updated = order;
    updated.status = "delivered".into();
    updated.delivered_at = Some(now);
    updated.updated_at = now;
    updated.save().await?;

    Ok(Redirect::to("/kurir").with_message("Order terkirim."))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `index` — dua daftar

Halaman kurir menampilkan dua bagian:

- **Pending** — pesanan yang belum diambil. Kurir bisa klik "Ambil" untuk mulai mengantar.
- **Shipping** — pesanan yang sedang diantar. Kurir bisa klik "Terkirim" setelah barang sampai.

Keduanya dipisah supaya kurir tahu mana yang harus diambil dulu.

### 2. `pickup` — hanya dari `pending`

```rust
if order.status != "pending" {
    return Ok(Redirect::back().with_error(...));
}
```

Kalau ada yang mencoba `pickup` order yang sudah `shipping` atau `delivered`, ditolak. Ini mencegah **race condition** — dua kurir tidak bisa mengambil order yang sama.

### 3. `delivered` — hanya dari `shipping`

Sama — kalau order belum `shipping`, tidak bisa ditandai `delivered`. Urutan status harus diikuti.

### 4. `shipping_at` dan `delivered_at`

- `shipping_at` diisi saat `pickup` — waktu mulai antar.
- `delivered_at` diisi saat `delivered` — waktu selesai antar.

Keduanya berguna untuk laporan dan analisis kecepatan pengiriman (di Bab 12).

### 5. Tidak ada pengecekan siapa kurirnya

`pickup` tidak mencatat `courier_id` (tidak ada kolomnya). Siapa pun yang berhasil `pickup` menjadi kurir untuk order itu — implisit. Untuk toko kecil, ini cukup.

Kalau ingin strict, tambahkan kolom `courier_id` (lihat catatan migration) dan di `delivered`, cek:

```rust
if order.courier_id != Some(user_id) {
    abort!(403, "Hanya kurir yang mengambil yang bisa menandai terkirim.");
}
```

---

## 🧩 Handler `admin_orders` — Admin Melihat Semua Pesanan Online

Buat file `src/http/handlers/admin_orders.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;

use crate::models::Order;

pub async fn index() -> laravel::Result<View> {
    let orders = Order::query()
        .filter(Order::r#type.eq("online"))
        .order_by(Order::id.desc())
        .get()
        .await?;

    Ok(view("admin.orders.index", data! {
        title => "Pesanan Online",
        orders,
    }))
}
```

Ini sederhana — admin hanya melihat daftar semua order online. Tidak ada aksi di sini (tidak ada tombol untuk mengubah status). Kurir yang mengurus status.

Kalau nanti perlu, admin bisa menambahkan tombol `cancel` atau `delete` — tapi itu di luar scope bab ini.

---

## 🧩 Daftarkan Handler di `src/http/handlers/mod.rs`

Tambahkan empat modul:

```rust
pub mod admin;
pub mod admin_orders;
pub mod admin_products;
pub mod auth;
pub mod dashboard;
pub mod etalase;
pub mod gudang;
pub mod kasir;
pub mod keranjang;
pub mod kurir;
pub mod pesanan;
pub mod products;
pub mod published_products;
pub mod register;
pub mod stock_history;
```

Kalau ada modul yang belum dideklarasikan, hasilnya adalah error seperti di Bab 10 — `no keranjang in handlers`, dan seterusnya.

---

## 🎨 View — `resources/views/keranjang/index.html`

Buat file `resources/views/keranjang/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if error %}
<div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
{% endif %}

{% if cart | length == 0 %}
<div class="rounded-lg border bg-white p-8 text-center">
    <p class="text-slate-500">Keranjang masih kosong.</p>
    <a href="/katalog" class="mt-3 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Lihat Katalog
    </a>
</div>
{% else %}
<div class="grid grid-cols-1 gap-6 lg:grid-cols-3">
    <div class="lg:col-span-2">
        <div class="overflow-hidden rounded-lg border bg-white">
            <table class="w-full text-sm">
                <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
                    <tr>
                        <th class="px-4 py-3">Produk</th>
                        <th class="px-4 py-3 text-right">Harga</th>
                        <th class="px-4 py-3 text-center">Qty</th>
                        <th class="px-4 py-3 text-right">Subtotal</th>
                        <th class="px-4 py-3"></th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in cart %}
                    <tr class="border-b last:border-b-0">
                        <td class="px-4 py-3 font-medium">{{ item.product_name }}</td>
                        <td class="px-4 py-3 text-right">Rp {{ item.price }}</td>
                        <td class="px-4 py-3">
                            <form method="POST" action="{{ route('keranjang::update_quantity') }}"
                                  class="flex items-center justify-center gap-1">
                                <input type="hidden" name="product_id" value="{{ item.product_id }}">
                                <input type="number" name="quantity" value="{{ item.quantity }}" min="0"
                                       class="w-16 rounded border px-2 py-1 text-xs text-center">
                                <button type="submit" class="text-xs text-slate-600 hover:text-slate-900">
                                    Ubah
                                </button>
                            </form>
                        </td>
                        <td class="px-4 py-3 text-right">Rp {{ item.price * item.quantity }}</td>
                        <td class="px-4 py-3 text-right">
                            <form method="POST" action="/keranjang/remove/{{ item.product_id }}">
                                <button type="submit" class="text-xs text-red-600 hover:text-red-800">
                                    Hapus
                                </button>
                            </form>
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>

    <div>
        <div class="rounded-lg border bg-white p-4">
            <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Ringkasan</h2>
            <div class="flex justify-between text-base font-bold">
                <span>Total</span>
                <span>Rp {{ total }}</span>
            </div>
            <a href="/keranjang/checkout"
               class="mt-4 block w-full rounded bg-slate-900 px-3 py-2 text-center text-sm text-white hover:bg-slate-700">
                Lanjut ke Konfirmasi
            </a>
        </div>
    </div>
</div>
{% endif %}
{% endblock %}
```

---

## 🎨 View — `resources/views/keranjang/checkout.html`

Buat file `resources/views/keranjang/checkout.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/keranjang" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke keranjang
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if cart | length == 0 %}
<div class="rounded-lg border bg-white p-8 text-center">
    <p class="text-slate-500">Keranjang kosong.</p>
    <a href="/katalog" class="mt-3 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Lihat Katalog
    </a>
</div>
{% else %}
<div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
    <div>
        <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Pesanan</h2>
        <div class="rounded-lg border bg-white p-4">
            <table class="w-full text-sm">
                <thead class="border-b text-left text-xs uppercase text-slate-500">
                    <tr>
                        <th class="pb-2">Produk</th>
                        <th class="pb-2 text-right">Qty</th>
                        <th class="pb-2 text-right">Subtotal</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in cart %}
                    <tr class="border-b last:border-b-0">
                        <td class="py-2">{{ item.product_name }}</td>
                        <td class="py-2 text-right">{{ item.quantity }}</td>
                        <td class="py-2 text-right">Rp {{ item.price * item.quantity }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
                <tfoot>
                    <tr class="border-t-2">
                        <td colspan="2" class="pt-3 text-right font-bold">Total</td>
                        <td class="pt-3 text-right font-bold">Rp {{ total }}</td>
                    </tr>
                </tfoot>
            </table>
        </div>
    </div>

    <div>
        <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Alamat Pengiriman</h2>
        <form method="POST" action="{{ route('keranjang::store_order') }}"
              class="rounded-lg border bg-white p-4 space-y-3">
            <div>
                <label class="block text-sm font-medium">Alamat Lengkap</label>
                <textarea name="address" required rows="3"
                          class="mt-1 w-full rounded border px-3 py-2 text-sm"></textarea>
            </div>
            <div>
                <label class="block text-sm font-medium">Nomor Telepon</label>
                <input type="text" name="phone" required
                       class="mt-1 w-full rounded border px-3 py-2 text-sm">
            </div>
            <button type="submit"
                    class="w-full rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
                Pesan Sekarang
            </button>
            <p class="text-xs text-slate-500">
                Pembayaran dilakukan tunai saat barang diterima (COD).
            </p>
        </form>
    </div>
</div>
{% endif %}
{% endblock %}
```

---

## 🎨 View — `resources/views/pesanan/index.html`

Buat file `resources/views/pesanan/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if orders | length == 0 %}
<div class="rounded-lg border bg-white p-8 text-center">
    <p class="text-slate-500">Belum ada pesanan.</p>
    <a href="/katalog" class="mt-3 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Mulai Belanja
    </a>
</div>
{% else %}
<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">No. Order</th>
                <th class="px-4 py-3">Tanggal</th>
                <th class="px-4 py-3 text-right">Total</th>
                <th class="px-4 py-3">Status</th>
                <th class="px-4 py-3"></th>
            </tr>
        </thead>
        <tbody>
            {% for order in orders %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 font-mono text-xs">{{ order.order_number }}</td>
                <td class="px-4 py-3 text-xs text-slate-600">{{ order.created_at }}</td>
                <td class="px-4 py-3 text-right">Rp {{ order.total }}</td>
                <td class="px-4 py-3">
                    {% if order.status == "pending" %}
                        <span class="rounded bg-yellow-100 px-2 py-0.5 text-xs text-yellow-700">Menunggu Kurir</span>
                    {% elif order.status == "shipping" %}
                        <span class="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-700">Dikirim</span>
                    {% elif order.status == "delivered" %}
                        <span class="rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">Terkirim</span>
                    {% else %}
                        <span class="text-xs text-slate-400">{{ order.status }}</span>
                    {% endif %}
                </td>
                <td class="px-4 py-3 text-right">
                    <a href="/pesanan/{{ order.id }}" class="text-xs text-slate-600 hover:text-slate-900">
                        Detail →
                    </a>
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endif %}
{% endblock %}
```

---

## 🎨 View — `resources/views/pesanan/show.html`

Buat file `resources/views/pesanan/show.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/pesanan" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke pesanan
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="rounded-lg border bg-white p-6">
    <div class="grid grid-cols-2 gap-4 text-sm">
        <div>
            <p class="text-xs uppercase text-slate-500">No. Order</p>
            <p class="mt-1 font-mono font-semibold">{{ order.order_number }}</p>
        </div>
        <div>
            <p class="text-xs uppercase text-slate-500">Status</p>
            <p class="mt-1">
                {% if order.status == "pending" %}
                    <span class="rounded bg-yellow-100 px-2 py-0.5 text-xs text-yellow-700">Menunggu Kurir</span>
                {% elif order.status == "shipping" %}
                    <span class="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-700">Dikirim</span>
                {% elif order.status == "delivered" %}
                    <span class="rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">Terkirim</span>
                {% endif %}
            </p>
        </div>
        <div class="col-span-2">
            <p class="text-xs uppercase text-slate-500">Alamat Pengiriman</p>
            <p class="mt-1">{{ order.address or "—" }}</p>
            <p class="mt-1 text-slate-600">{{ order.phone or "" }}</p>
        </div>
        {% if order.shipping_at %}
        <div>
            <p class="text-xs uppercase text-slate-500">Mulai Dikirim</p>
            <p class="mt-1">{{ order.shipping_at }}</p>
        </div>
        {% endif %}
        {% if order.delivered_at %}
        <div>
            <p class="text-xs uppercase text-slate-500">Diterima</p>
            <p class="mt-1">{{ order.delivered_at }}</p>
        </div>
        {% endif %}
    </div>

    <div class="mt-6 border-t pt-4">
        <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Item Pesanan</h2>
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
                {% for item in items %}
                <tr class="border-b last:border-b-0">
                    <td class="py-2">{{ item.product_name }}</td>
                    <td class="py-2 text-right">Rp {{ item.price }}</td>
                    <td class="py-2 text-right">{{ item.quantity }}</td>
                    <td class="py-2 text-right">Rp {{ item.subtotal }}</td>
                </tr>
                {% endfor %}
            </tbody>
            <tfoot>
                <tr class="border-t-2">
                    <td colspan="3" class="pt-3 text-right font-bold">Total</td>
                    <td class="pt-3 text-right font-bold">Rp {{ order.total }}</td>
                </tr>
            </tfoot>
        </table>
    </div>
</div>
{% endblock %}
```

---

## 🎨 View — `resources/views/kurir/index.html`

Buat file `resources/views/kurir/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if message %}
<div class="mb-4 rounded bg-green-50 p-3 text-sm text-green-700">{{ message }}</div>
{% endif %}
{% if error %}
<div class="mb-4 rounded bg-red-50 p-3 text-sm text-red-700">{{ error }}</div>
{% endif %}

<div class="space-y-6">
    <div>
        <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">
            Perlu Diambil ({{ pending | length }})
        </h2>
        {% if pending | length == 0 %}
        <div class="rounded-lg border bg-white p-6 text-center text-sm text-slate-500">
            Tidak ada pesanan yang perlu diambil.
        </div>
        {% else %}
        <div class="overflow-hidden rounded-lg border bg-white">
            <table class="w-full text-sm">
                <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
                    <tr>
                        <th class="px-4 py-3">No. Order</th>
                        <th class="px-4 py-3">Alamat</th>
                        <th class="px-4 py-3 text-right">Total</th>
                        <th class="px-4 py-3"></th>
                    </tr>
                </thead>
                <tbody>
                    {% for order in pending %}
                    <tr class="border-b last:border-b-0">
                        <td class="px-4 py-3 font-mono text-xs">{{ order.order_number }}</td>
                        <td class="px-4 py-3 text-xs">{{ order.address }}</td>
                        <td class="px-4 py-3 text-right">Rp {{ order.total }}</td>
                        <td class="px-4 py-3 text-right">
                            <form method="POST" action="/kurir/{{ order.id }}/pickup">
                                <button type="submit"
                                        class="rounded bg-slate-900 px-3 py-1 text-xs text-white hover:bg-slate-700">
                                    Ambil
                                </button>
                            </form>
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% endif %}
    </div>

    <div>
        <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">
            Sedang Dikirim ({{ shipping | length }})
        </h2>
        {% if shipping | length == 0 %}
        <div class="rounded-lg border bg-white p-6 text-center text-sm text-slate-500">
            Tidak ada pesanan yang sedang dikirim.
        </div>
        {% else %}
        <div class="overflow-hidden rounded-lg border bg-white">
            <table class="w-full text-sm">
                <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
                    <tr>
                        <th class="px-4 py-3">No. Order</th>
                        <th class="px-4 py-3">Alamat</th>
                        <th class="px-4 py-3">Telepon</th>
                        <th class="px-4 py-3 text-right">Total</th>
                        <th class="px-4 py-3"></th>
                    </tr>
                </thead>
                <tbody>
                    {% for order in shipping %}
                    <tr class="border-b last:border-b-0">
                        <td class="px-4 py-3 font-mono text-xs">{{ order.order_number }}</td>
                        <td class="px-4 py-3 text-xs">{{ order.address }}</td>
                        <td class="px-4 py-3 text-xs">{{ order.phone }}</td>
                        <td class="px-4 py-3 text-right">Rp {{ order.total }}</td>
                        <td class="px-4 py-3 text-right">
                            <form method="POST" action="/kurir/{{ order.id }}/delivered">
                                <button type="submit"
                                        class="rounded bg-green-600 px-3 py-1 text-xs text-white hover:bg-green-800">
                                    Terkirim
                                </button>
                            </form>
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% endif %}
    </div>
</div>
{% endblock %}
```

---

## 🎨 View — `resources/views/admin/orders/index.html`

Buat file `resources/views/admin/orders/index.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

{% if orders | length == 0 %}
<div class="rounded-lg border bg-white p-8 text-center text-slate-500">
    Belum ada pesanan online.
</div>
{% else %}
<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">No. Order</th>
                <th class="px-4 py-3">Tanggal</th>
                <th class="px-4 py-3">Alamat</th>
                <th class="px-4 py-3 text-right">Total</th>
                <th class="px-4 py-3">Status</th>
            </tr>
        </thead>
        <tbody>
            {% for order in orders %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 font-mono text-xs">{{ order.order_number }}</td>
                <td class="px-4 py-3 text-xs text-slate-600">{{ order.created_at }}</td>
                <td class="px-4 py-3 text-xs">{{ order.address or "—" }}</td>
                <td class="px-4 py-3 text-right">Rp {{ order.total }}</td>
                <td class="px-4 py-3">
                    {% if order.status == "pending" %}
                        <span class="rounded bg-yellow-100 px-2 py-0.5 text-xs text-yellow-700">Pending</span>
                    {% elif order.status == "shipping" %}
                        <span class="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-700">Shipping</span>
                    {% elif order.status == "delivered" %}
                        <span class="rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">Delivered</span>
                    {% else %}
                        <span class="text-xs text-slate-400">{{ order.status }}</span>
                    {% endif %}
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endif %}
{% endblock %}
```

---

## 🧩 Update Route — `src/routes/web.rs`

Tambahkan grup `/keranjang`, `/pesanan`, `/kurir`, dan `/admin/orders`:

```rust
use laravel::auth::{Authenticate, RedirectIfAuthenticated};
use laravel::prelude::*;

use crate::http::handlers::{
    admin, admin_orders, admin_products, auth, dashboard, etalase, gudang, kasir,
    keranjang, kurir, pesanan, products, published_products, register, stock_history,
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

        // Halaman admin/editor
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

        // Halaman admin khusus: pesanan online
        route
            .prefix("/admin/orders")
            .middleware(require_role(&["admin"]))
            .group(|route| {
                route.get("/", admin_orders::index);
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

        // Halaman gudang
        route
            .prefix("/gudang")
            .middleware(require_role(&["gudang", "admin"]))
            .group(|route| {
                route.get("/", gudang::index);
                route.post("/receive", gudang::receive);
                route.post("/send-to-etalase", gudang::send_to_etalase);
            });

        // Halaman etalase
        route
            .prefix("/etalase")
            .middleware(require_role(&["penata_barang", "admin"]))
            .group(|route| {
                route.get("/", etalase::index);
                route.post("/adjust", etalase::adjust);
            });

        // Riwayat stok
        route
            .prefix("/stok")
            .middleware(require_role(&["gudang", "penata_barang", "admin"]))
            .group(|route| {
                route.get("/riwayat", stock_history::index);
            });

        // Halaman member: keranjang belanja
        route
            .prefix("/keranjang")
            .middleware(require_role(&["basic", "admin"]))
            .group(|route| {
                route.get("/", keranjang::index);
                route.post("/add", keranjang::add);
                route.post("/update-quantity", keranjang::update_quantity);
                route.post("/remove/{product_id}", keranjang::remove_from_cart);
                route.get("/checkout", keranjang::checkout);
                route.post("/checkout", keranjang::store_order);
            });

        // Halaman member: daftar pesanan
        route
            .prefix("/pesanan")
            .middleware(require_role(&["basic", "admin"]))
            .group(|route| {
                route.get("/", pesanan::index);
                route.get("/{order}", pesanan::show);
            });

        // Halaman kurir
        route
            .prefix("/kurir")
            .middleware(require_role(&["kurir", "admin"]))
            .group(|route| {
                route.get("/", kurir::index);
                route.post("/{order}/pickup", kurir::pickup);
                route.post("/{order}/delivered", kurir::delivered);
            });
    });
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Grup `/admin/orders` terpisah dari `/admin`

Sengaja dipisah karena role-nya berbeda:

- `/admin` (produk) → `["admin", "editor"]`
- `/admin/orders` (pesanan) → `["admin"]` saja

Editor fokus di produk — tidak perlu melihat pesanan online. Admin melihat semuanya.

### 2. `/keranjang` dan `/pesanan` dilindungi `["basic", "admin"]`

Member (basic) bisa mengakses. Admin bisa mengakses untuk pengujian. Editor, kasir, kurir, gudang, penata_barang **tidak bisa** mengakses halaman ini.

Kalau ada kasir yang juga ingin belanja sebagai member, dia harus punya akun basic terpisah. Ini keputusan desain: **satu akun = satu peran**. Kalau nanti ada multi-role, bisa ditambah di bab lanjutan.

### 3. Urutan route di `/pesanan` dan `/keranjang`

- `/keranjang/` (statis) sebelum `/keranjang/add` (statis) — tidak masalah.
- `/pesanan/` (statis) sebelum `/pesanan/{order}` (dinamis) — penting. Kalau `/pesanan/{order}` di atas, request ke `/pesanan` akan dianggap sebagai `/pesanan/{order}` dengan `order = ""` — 404.

### 4. `/kurir/{order}/pickup` dan `/kurir/{order}/delivered`

Keduanya dinamis di tengah. Perhatikan bahwa parameter `{order}` di path akan di-bind ke `order: Order` di handler — sehingga framework akan mencari order dengan id tersebut. Kalau tidak ada → 404.

### 5. Tautan ke keranjang dari katalog

Belum ada di katalog. Untuk mencoba alur member, buka `/keranjang` langsung, atau tambahkan tautan di navigasi layout `app.html`:

```html
{% if user is defined and user is not none and user.role == "basic" %}
    <a href="/keranjang" class="text-sm text-slate-600 hover:text-slate-900">Keranjang</a>
    <a href="/pesanan" class="text-sm text-slate-600 hover:text-slate-900">Pesanan</a>
{% endif %}
```

Tambahkan blok ini di bagian navigasi `app.html`, di samping tautan "Katalog".

### 6. Tombol "Tambah ke Keranjang" di katalog

Belum ada. Untuk member yang ingin menambah produk, buka detail produk (`/katalog/{id}`), lalu tambahkan form:

```html
<form method="POST" action="{{ route('keranjang::add') }}" class="mt-4">
    <input type="hidden" name="product_id" value="{{ product.id }}">
    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
        Tambah ke Keranjang
    </button>
</form>
```

Tambahkan di `resources/views/products/show.html` setelah bagian harga — **hanya muncul untuk member**:

```html
{% if user is defined and user is not none and user.role == "basic" %}
    <form method="POST" action="{{ route('keranjang::add') }}" class="mt-4">
        <input type="hidden" name="product_id" value="{{ product.id }}">
        <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
            Tambah ke Keranjang
        </button>
    </form>
{% endif %}
```

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

### Skenario pengujian

Login sebagai **member** (`member@tokogrosir.test` / `password`):

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/katalog`, klik salah satu produk | Masuk ke detail produk |
| Klik "Tambah ke Keranjang" | Redirect ke `/keranjang`, item muncul |
| Kembali ke katalog, tambah produk lain | Item kedua muncul di keranjang |
| Di `/keranjang`, ubah qty jadi 3, klik Ubah | Qty berubah |
| Klik "Lanjut ke Konfirmasi" | Halaman checkout dengan form alamat |
| Isi alamat dan telepon, klik "Pesan Sekarang" | Redirect ke `/pesanan/{id}` — detail pesanan |
| Buka `/pesanan` | Pesanan muncul dengan status "Menunggu Kurir" |
| Buka `/katalog`, cek stok etalase produk yang dipesan | Stok berkurang |
| Buka `/pesanan/{id}` | Detail: alamat, telepon, item, total |
| Cek order di database: `SELECT type, status FROM orders;` | `online`, `pending` |
| Buka `/pesanan/99999` (order milik member lain) | **403** — cek kepemilikan |
| Coba akses `/pesanan` sebagai guest | Redirect ke `/login` |

Login sebagai **kurir** (`kurir@tokogrosir.test` / `password`):

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/kurir` | Bagian "Perlu Diambil" menampilkan pesanan member |
| Klik "Ambil" | Status berubah jadi "Sedang Dikirim", masuk ke bagian "Shipping" |
| Klik "Terkirim" | Status jadi "Delivered", hilang dari daftar kurir |
| Lihat `shipping_at` dan `delivered_at` di database | Terisi |
| Coba akses `/admin/products` | **403** — kurir bukan admin/editor |

Login sebagai **admin** (`admin@tokogrosir.test` / `password`):

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/admin/orders` | Daftar semua pesanan online |
| Lihat detail pesanan via database | Status sesuai aksi kurir |

Login sebagai **member** lagi, buka `/pesanan/{id}`:

| Yang seharusnya terjadi |
|---|
| Status berubah jadi "Terkirim" dengan tanggal diterima |

### Kalau ada error

- **`no keranjang in handlers`** → `pub mod keranjang;` belum ditambahkan di `src/http/handlers/mod.rs`.
- **`no kurir in handlers`** → sama, tambahkan `pub mod kurir;`.
- **`no field address on Order`** → model `Order` belum ditambah field baru, atau migration belum dijalankan.
- **`stok berkurang tapi order gagal dibuat`** → ini bug urutan. Pastikan `order.save()` dan `order_item.save()` dipanggil sebelum pengurangan stok. Periksa urutan di `store_order`.
- **`order.user_id != Some(user.id)` selalu false** → cek apakah `user.id` benar `i64`. Kalau tipe id adalah `u64` di versi framework-mu, sesuaikan `Some(user.id)` menjadi `Some(user.id as i64)` atau sejenis.
- **`type` field di template kosong** → `order.r#type` di Rust, tapi di template harus `order.type` (bukan `order.r#type`). Seperti dijelaskan di Bab 10 untuk `StockMovement`.
- **`Address` dan `phone` tidak tersimpan** → cek apakah `CheckoutRequest` sudah benar didefinisikan dengan field `address` dan `phone`, dan form di view mengirim nama yang sama.

### Skenario tepi

- **Dua member checkout produk terakhir bersamaan** — kalau dua member checkout produk dengan `stock_etalase = 1` pada saat bersamaan, keduanya bisa lolos pengecekan di `add` dan `update_quantity`, tapi salah satu akan melihat error di `store_order` ketika stok tidak cukup. Ini perilaku yang benar — tapi **tidak atomik**: order yang gagal akan tersimpan tanpa item. Untuk produksi, transaction database wajib.
- **Member mengubah quantity melebihi stok** — ditolak di `update_quantity` dengan pesan "Stok etalase tidak cukup."
- **Kurir mencoba `pickup` order yang sudah `shipping`** — ditolak dengan pesan "Order sudah tidak pending."

---

## 🗓️ Perintah Harian (Bab 11)

```bash
cargo check
cargo run
laravel migrate
laravel db:seed --class=UserSeeder
laravel route:list
```

Inspeksi order online dan pengiriman:

```bash
sqlite3 storage/app/database.sqlite "SELECT id, order_number, type, status, total FROM orders WHERE type = 'online';"
sqlite3 storage/app/database.sqlite "SELECT order_number, status, address, shipping_at, delivered_at FROM orders WHERE type = 'online';"
```

Cek movement stok yang dihasilkan oleh order online:

```bash
sqlite3 storage/app/database.sqlite "SELECT id, product_id, type, quantity, from_location, note FROM stock_movements WHERE type = 'sale';"
```

---

## ✅ Ringkasan Bab 11

Di akhir bab ini:

- Kolom `address`, `phone`, `shipping_at`, `delivered_at` ada di `orders`.
- Model `Order` punya field baru — semua `Option<T>`.
- Role `kurir` ditambahkan ke `UserSeeder`.
- Keranjang online di session dengan key `online_cart` — terpisah dari `pos_cart`.
- Handler `keranjang`: `index`, `add`, `update_quantity`, `remove_from_cart`, `checkout`, `store_order`.
- Handler `pesanan`: `index`, `show` — dengan pengecekan kepemilikan.
- Handler `kurir`: `index`, `pickup`, `delivered`.
- Handler `admin_orders`: `index` — untuk pengawasan.
- View `keranjang/index.html`, `keranjang/checkout.html`.
- View `pesanan/index.html`, `pesanan/show.html`.
- View `kurir/index.html`.
- View `admin/orders/index.html`.
- Route `/keranjang/*`, `/pesanan/*`, `/kurir/*`, `/admin/orders/*` terdaftar dan dilindungi role sesuai.

Aturan yang sudah berlaku dan akan terus dipakai:

- **Keranjang online terpisah dari kasir** — session key berbeda (`online_cart` vs `pos_cart`).
- **Harga member diutamakan untuk order online** — `member_price.unwrap_or(price)`.
- **Stok dikurangi saat order dibuat** — reservasi, bukan menunggu pengiriman.
- **Cek stok di tiga tempat** — `add`, `update_quantity`, dan `store_order`. Masing-masing lapisan pertahanan.
- **Cek kepemilikan di handler yang menerima parameter model** — `pesanan::show` harus mengecek `order.user_id == user.id`. Tanpa ini, ada celah keamanan.
- **`order_number` dengan prefix berbeda** — `POS-` untuk kasir, `WEB-` untuk online. Memudahkan identifikasi.
- **Status order mengikuti urutan** — `pending` → `shipping` → `delivered`. Tidak ada lompatan status.
- **Admin-only untuk manajemen order** — editor fokus di produk, tidak perlu melihat pesanan.

Yang **belum** ada dan akan muncul di bab berikutnya:

- **Laporan penjualan** — total penjualan per hari, produk terlaris, perbandingan POS vs online.
- **Dashboard manajer** — ringkasan angka penting.
- **Pembatalan pesanan** — order `pending` tidak bisa dibatalkan lewat aplikasi.
- **Retur penjualan** — barang dikembalikan setelah `delivered`, stok tidak kembali otomatis.
- **Ongkos kirim** — total order belum termasuk biaya pengiriman.
- **Tracking kurir** — tidak ada posisi atau nama kurir di struk.
- **Notifikasi** — member tidak mendapat notifikasi saat status berubah.
- **Transaction database** — `store_order` tidak atomik; kegagalan di tengah meninggalkan data parsial.

Bab berikutnya, [`12-laporan-dashboard.md`](./12-laporan-dashboard.md), menambahkan **laporan** dan **dashboard manajer** — angka-angka yang menjawab pertanyaan seperti "berapa penjualan hari ini?", "produk apa yang paling laku?", "pos vs online mana yang lebih besar?". Ini adalah bab yang menyatukan semua data yang sudah tercatat di Bab 1–11 menjadi **informasi** yang bisa dibaca manajer.

---
###### [← Sebelumnya: 10 — Stok Gudang & Etalase](./10-stok-gudang-etalase.md) | [Daftar Isi](./README.md) | [Lanjut ke 12: Laporan & Dashboard Manajer →](./12-laporan-dashboard.md)