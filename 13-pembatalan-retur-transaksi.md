# Bab 13 — Pembatalan, Retur, & Transaksi Database
###### [← Sebelumnya: 12 — Laporan & Dashboard Manajer](./12-laporan-dashboard.md) | [Daftar Isi](./README.md) | [Lanjut ke 14: Testing →](./14-testing.md)

---

## 🎯 Konteks

Di Bab 11, member bisa membuat pesanan online. Tapi begitu pesanan dibuat, **tidak ada jalan kembali** — tidak ada cara untuk membatalkan. Padahal di dunia nyata, member bisa berubah pikiran sebelum kurir mengirim, atau admin perlu membatalkan pesanan yang salah input.

Di Bab 11 juga, ada catatan jujur di dalam kode: **`store_order` tidak atomik**. Kalau gagal di tengah — misalnya order sudah tersimpan, item tersimpan, tapi stok produk gagal diupdate — data menjadi tidak konsisten. Order terlihat ada tapi stok tidak berkurang. Untuk toko grosir yang mengandalkan angka stok, ini adalah masalah serius.

Bab ini membahas **tiga hal yang selama ini ditunda**:

- **Pembatalan order online** — member bisa membatalkan order `pending`, admin bisa membatalkan semua order `pending`. Stok dikembalikan ke etalase.
- **Retur barang** — setelah order `delivered` atau POS `completed`, admin/kasir bisa memproses retur. Barang kembali ke gudang untuk diperiksa.
- **Transaksi database** — membungkus operasi multi-tabel supaya atomik: kalau satu gagal, semuanya di-rollback.

Bab ini tidak menambah fitur besar. Yang dilakukannya adalah **membuat sistem yang sudah ada menjadi lebih benar**: data tetap konsisten meskipun ada kegagalan, dan pesanan bisa dibatalkan tanpa meninggalkan sisa.

Setelah bab ini selesai:

- Kolom `cancelled_at` dan `cancel_reason` ada di `orders`.
- Tabel `returns` mencatat setiap retur barang.
- Member bisa cancel order `pending` miliknya sendiri.
- Admin bisa cancel order `pending` apa pun.
- Admin/kasir bisa proses retur untuk order `completed`/`delivered`.
- Stok dikembalikan saat cancel (ke etalase) dan retur (ke gudang).
- Semua operasi multi-tabel dibungkus **transaksi database**.
- `store_order` di kasir dan keranjang di-refactor agar atomik.

---

## 🗄️ Migration — Kolom Pembatalan di `orders`

Buat file `database/migrations/2024_01_01_000011_add_cancel_fields_to_orders_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct AddCancelFieldsToOrdersTable;

impl Migration for AddCancelFieldsToOrdersTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("orders", |table| {
                table.timestamp("cancelled_at").nullable();
                table.string("cancel_reason").nullable();
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .table("orders", |table| {
                table.drop_column("cancelled_at");
                table.drop_column("cancel_reason");
            })
            .await
    }
}
```

### 1. Kenapa tidak cukup status `cancelled` saja?

Status `cancelled` memberi tahu **apakah** order dibatalkan. Tapi tidak memberi tahu **kapan** dan **kenapa**. Informasi ini penting untuk:

- **Audit** — siapa membatalkan, kapan, dengan alasan apa.
- **Laporan** — berapa order dibatalkan bulan ini, alasan terbanyak apa.
- **Debug** — kalau ada yang bilang "saya tidak pernah cancel", data ini menjawab.

Kolom `cancelled_at` dan `cancel_reason` adalah pelengkap status — bukan pengganti.

### 2. `cancel_reason` — nullable

Cancel oleh member biasanya tidak butuh alasan — mereka hanya klik tombol. Cancel oleh admin mungkin butuh alasan — "salah input", "stok tidak tersedia", dll. Nullable karena tidak wajib.

### 3. Order POS tidak bisa dibatalkan di bab ini

Order POS dari Bab 9 punya status `completed` — sudah selesai di kasir, uang sudah ditukar. Cancel hanya berlaku untuk `pending` — yang belum dikirim. Retur (bagian berikutnya) yang akan menangani `completed` order.

Jalankan:

```bash
laravel migrate
```

---

## 🗄️ Migration — Tabel `returns`

Buat file `database/migrations/2024_01_01_000012_create_returns_table.rs`:

```rust
use laravel::migration::Migration;
use laravel::migration::schema::Schema;

pub struct CreateReturnsTable;

impl Migration for CreateReturnsTable {
    async fn up(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema
            .create("returns", |table| {
                table.id();
                table.integer("order_id");
                table.integer("product_id");
                table.integer("quantity");
                table.string("reason");
                table.integer("user_id").nullable();
                table.timestamp("created_at");
            })
            .await
    }

    async fn down(&self, schema: &mut Schema) -> laravel::Result<()> {
        schema.drop("returns").await
    }
}
```

### 1. Satu baris = satu produk di-retur

Setiap baris `returns` mewakili "produk X dikembalikan dengan quantity Y dari order Z". Kalau satu order punya dua produk yang di-retur, ada dua baris.

Ini lebih sederhana daripada membuat `returns` (satu baris per order) + `return_items` (detail per produk). Untuk base, per-produk langsung sudah cukup — kita tidak butuh agregasi "total retur per order" yang sering.

### 2. Tidak ada `updated_at`

Sama seperti `stock_movements` — retur adalah catatan permanen. Sekali dicatat, tidak diubah.

### 3. Tidak ada kolom `subtotal` atau `refund_amount`

Karena pembayaran bersifat COD (tunai saat terima), tidak ada sistem refund otomatis. Retur hanya mengembalikan barang ke stok. Kalau nanti ada payment gateway, refund_amount bisa ditambahkan.

### 4. `user_id` — siapa yang memproses retur

Admin atau kasir yang memproses retur. Nullable — kalau user dihapus, catatan tetap ada.

Jalankan:

```bash
laravel migrate
```

---

## 🧱 Update Model `Order`

Tambahkan dua field ke `src/models/order.rs`:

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
    pub cancelled_at: Option<Timestamp>,
    pub cancel_reason: Option<String>,
    pub created_at: Timestamp,
    pub updated_at: Timestamp,
}
```

Nilai status yang mungkin sekarang:

| Status | Arti | Dari |
|---|---|---|
| `pending` | Menunggu diambil kurir | Order online (Bab 11) |
| `shipping` | Sedang dikirim | Order online (Bab 11) |
| `delivered` | Barang diterima | Order online (Bab 11) |
| `completed` | Transaksi selesai di kasir | Order POS (Bab 9) |
| `cancelled` | Dibatalkan sebelum dikirim | Bab ini |

---

## 🧱 Model `Return`

Buat file `src/models/return.rs`:

```rust
use laravel::model::Model;
use laravel::time::Timestamp;
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
#[model(table = "returns")]
pub struct Return {
    pub id: i64,
    pub order_id: i64,
    pub product_id: i64,
    pub quantity: i64,
    pub reason: String,
    pub user_id: Option<i64>,
    pub created_at: Timestamp,
}
```

Perhatikan: struct bernama `Return` — nama yang di Rust adalah keyword untuk return value. Tidak seperti `type`, `return` **bisa** dipakai sebagai nama struct di Rust? Sebenarnya tidak — `return` adalah keyword yang tidak bisa jadi nama item.

**Solusinya:** gunakan nama yang berbeda:

```rust
#[model(table = "returns")]
pub struct ProductReturn { ... }
```

Atau:

```rust
#[model(table = "returns")]
pub struct OrderReturn { ... }
```

`OrderReturn` lebih jelas — "ini adalah retur yang terkait dengan order". Di database, tabelnya tetap `returns` (diatur lewat `#[model(table = "returns")]`).

Sesuaikan nama di handler nanti — kita pakai `OrderReturn`.

### Daftarkan di `src/models/mod.rs`

```rust
pub mod product;
pub mod user;
pub mod order;
pub mod order_item;
pub mod stock_movement;
pub mod order_return;

pub use product::Product;
pub use user::User;
pub use order::Order;
pub use order_item::OrderItem;
pub use stock_movement::StockMovement;
pub use order_return::OrderReturn;
```

---

## 🧩 Transaction Helper — Fungsi Pembungkus

Sebelum masuk ke handler, kita perlu cara membungkus operasi multi-tabel supaya atomik. Framework `laravel-rust` biasanya menyediakan `transaction(...)`.

Buat file `src/database/mod.rs` (kalau belum ada):

```rust
// Placeholder untuk helper database
```

Dan `src/database/transaction.rs`:

```rust
use std::future::Future;

/// Menjalankan operasi database dalam satu transaksi.
/// Kalau fungsi mengembalikan `Err`, semua perubahan di-rollback.
/// Kalau `Ok`, semua di-commit.
///
/// API transaction mungkin berbeda di tiap versi framework.
/// Cek dokumentasi untuk nama yang benar (`laravel::database::transaction`,
/// `laravel::db::transaction`, dsb.).
pub async fn run<F, Fut, T>(f: F) -> laravel::Result<T>
where
    F: FnOnce() -> Fut,
    Fut: Future<Output = laravel::Result<T>>,
{
    laravel::database::transaction(f()).await
}
```

### 1. Kenapa perlu helper, bukan langsung panggil?

`laravel::database::transaction(...)` **mungkin** ada di framework, tapi nama persisnya bisa berbeda antar versi. Helper ini:

- **Sentralisasi** — satu tempat untuk memperbaiki kalau nama API-nya salah.
- **Dokumentasi** — kalau nanti kamu buka file ini setahun kemudian, jelas ini adalah pembungkus untuk transaction.

Kalau di versi `laravel-rust` kamu, `transaction` punya signature yang berbeda — misalnya menerima closure atau connection — cukup ubah di satu tempat ini.

### 2. Kalau framework tidak punya `transaction`

Ada dua alternatif:

- **Manual dengan SQL**: `BEGIN`, operasi, `COMMIT` atau `ROLLBACK`. Ribet tapi bisa.
- **Tidak pakai transaksi**: relakan data inconsistent. Ini **yang selama ini terjadi** — dan yang ingin kita hindari.

Untuk base, kalau `transaction` tidak tersedia, sebaiknya **catat sebagai known issue** dan tambahkan ke daftar "yang perlu diperbaiki saat framework mendukung". Jangan mencoba mengakali dengan cara yang lebih rumit.

### 3. Cara pemakaian

```rust
use crate::database::transaction;

transaction(|| async {
    // semua operasi DB
    // kalau salah satu `?` error, semuanya rollback
    Ok(())
}).await?;
```

Closure membungkus semua operasi. Kalau ada `?` yang mengembalikan error di dalamnya, transaction akan rollback. Kalau semua sukses, commit.

---

## 🧩 Handler — `pesanan::cancel`

Tambahkan ke `src/http/handlers/pesanan.rs`:

```rust
use laravel::prelude::*;
use crate::models::{Order, OrderItem, Product, StockMovement};
use crate::database::transaction;
use serde::Deserialize;

#[derive(Deserialize)]
pub struct CancelRequest {
    pub reason: Option<String>,
}

pub async fn cancel(
    auth: Auth<User>,
    order: Order,
    Valid(input): Valid<CancelRequest>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(403, "Anda tidak berhak membatalkan pesanan ini.");
    };

    // Cek kepemilikan — member hanya boleh cancel miliknya, admin boleh semua
    if order.user_id != Some(user.id) && user.role != "admin" {
        laravel::abort!(403, "Anda tidak berhak membatalkan pesanan ini.");
    }

    // Hanya order pending yang bisa dibatalkan
    if order.status != "pending" {
        return Ok(Redirect::back().with_error(
            "status",
            "Hanya pesanan dengan status pending yang bisa dibatalkan.",
        ));
    }

    // Ambil semua item order untuk mengembalikan stok
    let items = OrderItem::query()
        .filter(OrderItem::order_id.eq(order.id))
        .get()
        .await?;

    let now = laravel::now();
    let order_id = order.id;
    let order_number = order.order_number.clone();
    let reason = input.reason.unwrap_or_else(|| "Dibatalkan".into());
    let user_id = Some(user.id);

    // Transaksi: semua operasi atau tidak sama sekali
    transaction(|| async {
        // 1. Update order status
        let mut updated_order = Order::query()
            .filter(Order::id.eq(order_id))
            .first()
            .await?
            .ok_or_else(|| laravel::Error::message("Order tidak ditemukan"))?;

        updated_order.status = "cancelled".into();
        updated_order.cancelled_at = Some(now);
        updated_order.cancel_reason = Some(reason.clone());
        updated_order.updated_at = now;
        updated_order.save().await?;

        // 2. Untuk setiap item: kembalikan stok etalase + catat movement
        for item in &items {
            if let Some(mut product) = Product::query()
                .filter(Product::id.eq(item.product_id))
                .first()
                .await?
            {
                product.stock_etalase += item.quantity;
                product.updated_at = now;
                product.save().await?;

                let movement = StockMovement {
                    id: 0,
                    product_id: product.id,
                    r#type: "cancel".into(),
                    quantity: item.quantity,
                    from_location: None,
                    to_location: Some("etalase".into()),
                    note: Some(format!("Pembatalan order {}", order_number)),
                    user_id,
                    created_at: now,
                };
                movement.save().await?;
            }
        }

        Ok(())
    })
    .await?;

    Ok(Redirect::to("/pesanan").with_message("Pesanan berhasil dibatalkan."))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Urutan pengecekan

1. **Auth** — harus login.
2. **Kepemilikan** — member hanya bisa cancel order sendiri, admin bisa cancel semua.
3. **Status** — harus `pending`.

Pengecekan dilakukan **sebelum** masuk ke transaction. Kenapa? Karena kalau ditolak, tidak perlu memulai transaksi — lebih efisien.

### 2. Kenapa harus ambil ulang `Order` di dalam transaction?

Parameter `order: Order` di handler sudah memuat data order. Tapi:

- Kalau dua request cancel datang bersamaan, `order` di parameter bisa jadi sudah **basi** — statusnya sudah berubah di database tapi struct masih menampilkan status lama.
- Query ulang di dalam transaction memastikan data yang diubah adalah **data terkini** — dan dengan transaction isolation, tidak ada race condition.

Ini penting: **selalu query ulang di dalam transaction**, jangan mengandalkan struct yang sudah dipegang.

### 3. `reason` — dari input atau default

`input.reason.unwrap_or_else(|| "Dibatalkan".into())` — kalau user tidak memberi alasan, isi dengan "Dibatalkan". Karena `cancel_reason` nullable di database, tapi lebih baik ada nilai default untuk audit.

### 4. Movement type `"cancel"`

Stok dikembalikan dengan `type: "cancel"`, `from_location: None`, `to_location: "etalase"`. Ini berarti "stok masuk ke etalase karena pembatalan". Berbeda dari `"adjustment"` — yang merupakan koreksi manual.

Ini membuat laporan stok nanti bisa membedakan: "berapa yang kembali karena cancel" vs "berapa yang kembali karena koreksi manual".

### 5. Clone sebelum closure

Perhatikan `order_number.clone()` dan `reason.clone()` sebelum masuk ke closure. Kenapa?

Closure `transaction(|| async { ... })` menangkap variabel dari luar dengan **borrow** atau **move**. Untuk beberapa kasus, Rust akan complain kalau closure mengambil ownership sementara kita masih membutuhkannya di luar. Dengan `.clone()`, kita memberi salinan yang bisa dipindahkan ke closure — variabel asli tetap bisa dipakai sesudahnya.

Kamu bisa juga memakai `move` pada closure: `transaction(move || async { ... })` — tapi ini memindahkan semua yang di-capture. Kadang itu yang diinginkan, kadang tidak. Untuk kasus ini, `.clone()` sebelum masuk lebih fleksibel.

### 6. `laravel::Error::message`

Ini adalah konstruktor error generik dengan pesan. Kalau tidak ada di versi framework-mu, ganti dengan `laravel::Error::new(...)` atau cara lain untuk membuat error dari string. Cek dokumentasi.

---

## 🧩 Handler — `admin_orders::process_return`

Tambahkan ke `src/http/handlers/admin_orders.rs`:

```rust
use laravel::auth::Auth;
use laravel::prelude::*;
use serde::Deserialize;

use crate::database::transaction;
use crate::models::{Order, OrderItem, OrderReturn, Product, StockMovement, User};

#[derive(Deserialize)]
pub struct ProcessReturnRequest {
    pub product_id: i64,
    #[validate(min(1))]
    pub quantity: i64,
    #[validate(required, max_length(200))]
    pub reason: String,
}

pub async fn process_return(
    auth: Auth<User>,
    order: Order,
    Valid(input): Valid<ProcessReturnRequest>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(403, "Anda tidak berhak memproses retur.");
    };

    // Hanya admin atau kasir yang bisa memproses retur
    if user.role != "admin" && user.role != "kasir" {
        laravel::abort!(403, "Anda tidak berhak memproses retur.");
    }

    // Order harus sudah selesai (completed atau delivered)
    if order.status != "completed" && order.status != "delivered" {
        return Ok(Redirect::back().with_error(
            "status",
            "Retur hanya bisa diproses untuk order yang sudah selesai.",
        ));
    }

    // Cek bahwa product_id memang ada di order ini
    let items = OrderItem::query()
        .filter(OrderItem::order_id.eq(order.id))
        .get()
        .await?;

    let Some(order_item) = items.iter().find(|i| i.product_id == input.product_id) else {
        return Ok(Redirect::back().with_error(
            "product",
            "Produk tersebut tidak ada di order ini.",
        ));
    };

    // Cek quantity retur <= quantity yang dibeli
    if input.quantity > order_item.quantity {
        return Ok(Redirect::back().with_error(
            "quantity",
            format!(
                "Quantity retur ({}) melebihi quantity yang dibeli ({}).",
                input.quantity, order_item.quantity
            ),
        ));
    }

    let now = laravel::now();
    let order_id = order.id;
    let order_number = order.order_number.clone();
    let product_id = input.product_id;
    let quantity = input.quantity;
    let reason = input.reason;
    let user_id = Some(user.id);

    transaction(|| async {
        // 1. Catat retur
        let return_record = OrderReturn {
            id: 0,
            order_id,
            product_id,
            quantity,
            reason: reason.clone(),
            user_id,
            created_at: now,
        };
        return_record.save().await?;

        // 2. Tambahkan stok gudang (barang masuk untuk diperiksa)
        if let Some(mut product) = Product::query()
            .filter(Product::id.eq(product_id))
            .first()
            .await?
        {
            product.stock_gudang += quantity;
            product.updated_at = now;
            product.save().await?;

            // 3. Catat movement
            let movement = StockMovement {
                id: 0,
                product_id: product.id,
                r#type: "return".into(),
                quantity,
                from_location: None,
                to_location: Some("gudang".into()),
                note: Some(format!("Retur order {}: {}", order_number, reason)),
                user_id,
                created_at: now,
            };
            movement.save().await?;
        }

        Ok(())
    })
    .await?;

    Ok(Redirect::back().with_message(format!(
        "Retur {} item dicatat. Barang masuk ke gudang untuk diperiksa.",
        quantity
    )))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. Retur masuk ke gudang, bukan etalase

Barang yang diretur **tidak langsung ke etalase** — masuk ke gudang dulu untuk **diperiksa**. Mungkin rusak (harus dibuang), mungkin masih layak (bisa dikirim ke etalase lagi lewat `gudang::send_to_etalase`). Ini keputusan bisnis yang benar:

- Barang yang diretur belum tentu layak jual.
- Kalau langsung ke etalase, bisa saja barang rusak terpajang dan terjual lagi.

Petugas gudang yang akan memeriksa dan memutuskan — apakah dikirim ke etalase atau dihapus (via `etalase::adjust`).

### 2. Quantity retur <= quantity yang dibeli

```rust
if input.quantity > order_item.quantity {
    return Ok(Redirect::back().with_error("quantity", ...));
}
```

Tanpa ini, admin bisa retur 100 item padahal yang dibeli hanya 5 — dan stok bertambah 100. Validasi ini mencegah manipulasi stok lewat retur.

Untuk retur parsial (misal beli 10, retur 3), ini diizinkan — `quantity <= order_item.quantity`. Retur bertahap juga diizinkan — asalkan setiap kali quantity tidak melebihi yang dibeli, dan total kumulatifnya tidak melebihi. (Untuk base, pengecekan kumulatif tidak dilakukan — anggap admin/kasir jujur.)

### 3. Kenapa harus ada `product_id` di input?

Retur bisa parsial — dari seluruh item di order, hanya satu produk yang diretur. Karena itu `ProcessReturnRequest` harus menyebut **produk mana** yang diretur.

Alternatifnya: satu form retur untuk seluruh order dengan input array — tapi itu lebih kompleks. Untuk base, retur per produk sudah cukup.

### 4. Role check di handler, bukan di route

Perhatikan:

```rust
if user.role != "admin" && user.role != "kasir" {
    laravel::abort!(403, ...);
}
```

Pengecekan role dilakukan di **handler**, bukan di route middleware. Kenapa? Karena route `/admin/orders/*` di Bab 11 dilindungi `["admin"]` saja — kasir tidak bisa mengakses. Kalau kita ingin kasir bisa retur, middleware harus diubah ke `["admin", "kasir"]` — tapi itu juga memberi kasir akses ke daftar semua order, yang belum tentu diinginkan.

Solusi di sini: route `process_return` didaftarkan dengan middleware `["admin", "kasir"]` (lihat Update Route di bawah), tapi handler tetap cek role untuk safety. Ini **defense in depth** — dua lapis pertahanan.

---

## 🧩 Refactor `kasir::store_order` — dengan Transaction

Sekarang waktunya memperbaiki `store_order` di Bab 9 — yang selama ini tidak atomik.

Buka `src/http/handlers/kasir.rs`. Ubah `store_order` agar seluruh operasi database dibungkus transaction:

```rust
use crate::database::transaction;

pub async fn store_order(
    auth: laravel::auth::Auth<crate::models::User>,
) -> laravel::Result<Redirect> {
    let cart = get_cart();

    if cart.is_empty() {
        return Ok(Redirect::to("/kasir").with_error("cart", "Keranjang kosong."));
    }

    let total = cart_total(&cart);
    let now = laravel::now();
    let kasir_id = auth.user().await?.map(|u| u.id);

    // Generate order_number
    let today = now.format("%Y%m%d");
    let count_today = Order::query()
        .filter(Order::order_number.contains(&format!("POS-{}", today)))
        .get()
        .await?
        .len();
    let order_number = format!("POS-{}-{:04}", today, count_today + 1);

    let order_number_clone = order_number.clone();
    let cart_clone = cart.clone();

    // Semua operasi DB dalam satu transaksi
    let order_id: i64 = transaction(|| async {
        // 1. Simpan Order
        let order = Order {
            id: 0,
            order_number: order_number_clone.clone(),
            user_id: kasir_id,
            r#type: "pos".into(),
            status: "completed".into(),
            total,
            address: None,
            phone: None,
            shipping_at: None,
            delivered_at: None,
            cancelled_at: None,
            cancel_reason: None,
            created_at: now,
            updated_at: now,
        };
        order.save().await?;

        // 2. Query ulang untuk mendapat id
        let saved_order = Order::query()
            .filter(Order::order_number.eq(&order_number_clone))
            .first()
            .await?
            .ok_or_else(|| laravel::Error::message("Gagal menyimpan order"))?;

        let order_id = saved_order.id;

        // 3. Simpan OrderItem + kurangi stok + catat movement
        for item in &cart_clone {
            let subtotal = item.price * item.quantity;

            let order_item = OrderItem {
                id: 0,
                order_id,
                product_id: item.product_id,
                product_name: item.product_name.clone(),
                price: item.price,
                quantity: item.quantity,
                subtotal,
                created_at: now,
                updated_at: now,
            };
            order_item.save().await?;

            if let Some(mut product) = Product::query()
                .filter(Product::id.eq(item.product_id))
                .first()
                .await?
            {
                if product.stock_etalase < item.quantity {
                    return Err(laravel::Error::message(format!(
                        "Stok etalase {} tidak cukup.",
                        product.name
                    )));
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
                    note: Some(format!("Order {}", order_number_clone)),
                    user_id: kasir_id,
                    created_at: now,
                };
                movement.save().await?;
            }
        }

        Ok(order_id)
    })
    .await?;

    // Operasi non-DB — setelah transaksi sukses
    save_cart(&vec![]);

    Ok(Redirect::to(&format!("/kasir/struk/{}", order_id))
        .with_message("Penjualan berhasil disimpan."))
}
```

### 1. Transaction mengembalikan nilai

Perhatikan `let order_id: i64 = transaction(...).await?;` — transaction bisa mengembalikan nilai! Closure-nya mengembalikan `Ok(order_id)` — nilai yang dihasilkan dari dalam transaksi bisa dipakai di luar.

Ini berguna karena kita butuh `order_id` untuk redirect setelah transaksi. Kalau transaction hanya mengembalikan `()`, kita harus query ulang order untuk mendapat id — lebih boros.

### 2. Kalau stok tidak cukup, seluruh transaksi di-rollback

Perhatikan:

```rust
if product.stock_etalase < item.quantity {
    return Err(laravel::Error::message(format!(...)));
}
```

Kalau `return Err(...)` di dalam transaction, framework akan **rollback** semua operasi sebelumnya dalam transaksi itu — `Order` yang sudah tersimpan, `OrderItem` yang sudah tersimpan. Semuanya dihapus.

Hasilnya: kalau satu item tidak cukup stok, **tidak ada** order yang tersimpan. Bersih.

### 3. `cart.clone()` dan `order_number.clone()`

Closure transaction perlu mengakses `cart` dan `order_number`. Karena closure-nya `FnOnce` (bukan `move`), variabel di luar tetap bisa dipakai setelahnya — tapi untuk menghindari borrow issue, kita clone dulu. Ini pola yang lebih aman meskipun sedikit lebih boros (cloning kecil, tidak signifikan).

### 4. Operasi non-DB di luar transaction

`save_cart(&vec![])` — menghapus session — dilakukan **setelah** transaksi sukses. Kalau transaksi gagal, keranjang tetap ada — kasir bisa mencoba lagi tanpa harus mengisi ulang.

Ini penting: **transaksi database hanya membungkus operasi database**. Operasi non-DB (session, file, cache) tidak ikut di-rollback. Jadi urutannya harus benar: DB dulu, baru non-DB.

---

## 🧩 Refactor `keranjang::store_order` — dengan Transaction

Sama seperti kasir, `store_order` di `src/http/handlers/keranjang.rs` (Bab 11) juga perlu dibungkus transaction.

Ubah handler-nya:

```rust
use crate::database::transaction;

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
    let user_id = Some(user.id);

    let today = now.format("%Y%m%d");
    let count_today = Order::query()
        .filter(Order::order_number.contains(&format!("WEB-{}", today)))
        .get()
        .await?
        .len();
    let order_number = format!("WEB-{}-{:04}", today, count_today + 1);

    let order_number_clone = order_number.clone();
    let cart_clone = cart.clone();
    let address = input.address;
    let phone = input.phone;

    let order_id: i64 = transaction(|| async {
        // 1. Simpan Order
        let order = Order {
            id: 0,
            order_number: order_number_clone.clone(),
            user_id,
            r#type: "online".into(),
            status: "pending".into(),
            total,
            address: Some(address.clone()),
            phone: Some(phone.clone()),
            shipping_at: None,
            delivered_at: None,
            cancelled_at: None,
            cancel_reason: None,
            created_at: now,
            updated_at: now,
        };
        order.save().await?;

        let saved_order = Order::query()
            .filter(Order::order_number.eq(&order_number_clone))
            .first()
            .await?
            .ok_or_else(|| laravel::Error::message("Gagal menyimpan order"))?;

        let order_id = saved_order.id;

        // 2. Simpan item + kurangi stok + catat movement
        for item in &cart_clone {
            let subtotal = item.price * item.quantity;

            let order_item = OrderItem {
                id: 0,
                order_id,
                product_id: item.product_id,
                product_name: item.product_name.clone(),
                price: item.price,
                quantity: item.quantity,
                subtotal,
                created_at: now,
                updated_at: now,
            };
            order_item.save().await?;

            if let Some(mut product) = Product::query()
                .filter(Product::id.eq(item.product_id))
                .first()
                .await?
            {
                if product.stock_etalase < item.quantity {
                    return Err(laravel::Error::message(format!(
                        "Stok {} tidak cukup saat checkout.",
                        product.name
                    )));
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
                    note: Some(format!("Order {}", order_number_clone)),
                    user_id,
                    created_at: now,
                };
                movement.save().await?;
            }
        }

        Ok(order_id)
    })
    .await?;

    // Non-DB
    save_cart(&vec![]);

    Ok(Redirect::to(&format!("/pesanan/{}", order_id))
        .with_message("Pesanan berhasil dibuat. Kurir akan segera mengantar."))
}
```

### 1. Perbedaan dengan versi lama

- Versi lama: kalau stok tidak cukup saat checkout, order sudah tersimpan, tapi handler `return Ok(Redirect::to("/keranjang").with_error(...))` — meninggalkan order yang tidak lengkap.
- Versi baru: kalau stok tidak cukup, transaksi di-rollback — tidak ada order yang tersimpan. Pengguna kembali ke keranjang dengan pesan error.

Ini perbaikan yang signifikan.

### 2. Pesan error sekarang `Err`, bukan `Ok(Redirect)`

Berbeda dari versi lama yang `return Ok(Redirect::back().with_error(...))` — di dalam transaksi, kita `return Err(...)`. Karena closure transaction mengembalikan `Result`, dan `Err` akan memicu rollback.

Kalau kamu tetap ingin `return Ok(Redirect)` di dalam transaksi, itu **tidak menyebabkan rollback** — dan seluruh operasi akan di-commit. Ini **salah** untuk kasus stok tidak cukup.

Aturan penting: **di dalam transaksi, kegagalan bisnis harus `Err`, bukan `Ok` dengan redirect**. Redirect hanya di luar transaksi.

---

## 🎨 View — Tombol Cancel di `pesanan/show.html`

Buka `resources/views/pesanan/show.html` dan tambahkan tombol cancel di bawah detail order — hanya muncul kalau `status == "pending"` dan milik member sendiri (atau admin):

```html
{% if order.status == "pending" %}
<div class="mt-6 border-t pt-4">
    <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Batalkan Pesanan</h2>
    <form method="POST" action="/pesanan/{{ order.id }}/cancel"
          onsubmit="return confirm('Batalkan pesanan ini? Stok akan dikembalikan ke etalase.')">
        <div class="mb-3">
            <label class="block text-sm font-medium">Alasan (opsional)</label>
            <input type="text" name="reason"
                   placeholder="Contoh: berubah pikiran, salah pilih barang"
                   class="mt-1 w-full rounded border px-3 py-2 text-sm">
        </div>
        <button type="submit"
                class="rounded bg-red-600 px-4 py-2 text-white hover:bg-red-800">
            Batalkan Pesanan
        </button>
    </form>
</div>
{% endif %}
```

### 1. Tampil hanya untuk `pending`

Order `shipping` atau `delivered` tidak bisa dibatalkan — tombol tidak muncul. Order `cancelled` — juga tidak muncul.

### 2. Form dengan input alasan

Alasan opsional — pengguna bisa mengosongkan. Kalau kosong, handler akan mengisi default `"Dibatalkan"`.

### 3. Konfirmasi

`onsubmit="return confirm(...)"` — dialog browser sebelum form dikirim. Ini mencegah cancel tidak sengaja.

---

## 🎨 View — Tombol Retur di `pesanan/show.html`

Tambahkan juga tombol retur — hanya muncul kalau order sudah `completed` atau `delivered` **dan** user adalah admin/kasir:

```html
{% if (order.status == "completed" or order.status == "delivered") and user is defined and user is not none and (user.role == "admin" or user.role == "kasir") %}
<div class="mt-6 border-t pt-4">
    <h2 class="mb-3 text-sm font-semibold uppercase text-slate-500">Proses Retur</h2>
    <form method="POST" action="/admin/orders/{{ order.id }}/return" class="space-y-3 max-w-lg">
        <div>
            <label class="block text-sm font-medium">Produk</label>
            <select name="product_id" required class="mt-1 w-full rounded border px-3 py-2 text-sm">
                {% for item in items %}
                <option value="{{ item.product_id }}">{{ item.product_name }} (beli: {{ item.quantity }})</option>
                {% endfor %}
            </select>
        </div>
        <div>
            <label class="block text-sm font-medium">Quantity Retur</label>
            <input type="number" name="quantity" required min="1"
                   class="mt-1 w-full rounded border px-3 py-2 text-sm">
        </div>
        <div>
            <label class="block text-sm font-medium">Alasan Retur</label>
            <input type="text" name="reason" required
                   placeholder="Contoh: rusak, kadaluarsa, salah kirim"
                   class="mt-1 w-full rounded border px-3 py-2 text-sm">
        </div>
        <button type="submit"
                class="rounded bg-slate-900 px-4 py-2 text-white hover:bg-slate-700">
            Proses Retur
        </button>
    </form>
</div>
{% endif %}
```

### 1. Hanya admin/kasir yang lihat tombol

```html
and (user.role == "admin" or user.role == "kasir")
```

Pengecekan role di template — hanya sebagai UX, bukan keamanan. Keamanan sebenarnya di handler dan route (handler `process_return` cek role, route dilindungi middleware).

### 2. Dropdown produk — dari item order

`items` sudah tersedia di handler `pesanan::show` (Bab 11). Setiap item order ditampilkan sebagai pilihan — admin/kasir tinggal pilih produk mana yang diretur.

### 3. Tombol cancel dan retur — mutually exclusive

Order `pending` → tombol cancel muncul.
Order `delivered` → tombol retur muncul.
Order `shipping` → tidak ada tombol.
Order `cancelled` → tidak ada tombol.

Kondisi `{% if order.status == "pending" %}` dan `{% if order.status == "completed" or order.status == "delivered" %}` tidak akan bertumpuk — karena status tidak bisa keduanya.

---

## 🧩 Update Route — `src/routes/web.rs`

Tambahkan route cancel dan retur:

```rust
use crate::http::handlers::{
    admin, admin_orders, admin_products, auth, dashboard, etalase, gudang, kasir,
    keranjang, kurir, manajer, pesanan, products, published_products, register, stock_history,
};
```

Di dalam grup `/pesanan` (Bab 11), tambahkan cancel:

```rust
route
    .prefix("/pesanan")
    .middleware(require_role(&["basic", "admin"]))
    .group(|route| {
        route.get("/", pesanan::index);
        route.get("/{order}", pesanan::show);
        route.post("/{order}/cancel", pesanan::cancel);
    });
```

Untuk retur — route terpisah di `/admin/orders`:

```rust
route
    .prefix("/admin/orders")
    .middleware(require_role(&["admin"]))
    .group(|route| {
        route.get("/", admin_orders::index);
    });

// Retur: admin atau kasir
route
    .prefix("/admin/orders")
    .middleware(require_role(&["admin", "kasir"]))
    .group(|route| {
        route.post("/{order}/return", admin_orders::process_return);
    });
```

Beberapa hal yang perlu diperhatikan:

### 1. Dua grup dengan prefix sama, middleware berbeda

Ini **diizinkan**. Framework akan mencocokkan route berdasarkan **kombinasi method + path + middleware**. `POST /admin/orders/{id}/return` dilindungi `["admin", "kasir"]`, sedangkan `GET /admin/orders/` dilindungi `["admin"]` — tidak saling mengganggu.

### 2. Kenapa tidak digabung?

Kalau digabung — `["admin", "kasir"]` untuk seluruh `/admin/orders` — kasir akan bisa melihat daftar semua order. Itu tidak diinginkan — kasir hanya perlu retur, bukan melihat semua order.

Memisahkan grup memberi **granularitas** — role mana boleh akses apa.

### 3. Cancel di grup `/pesanan` — member bisa akses

Member (basic) bisa mengakses `/pesanan/{id}/cancel` — karena grup-nya `["basic", "admin"]`. Pengecekan lebih lanjut (apakah member pemilik order ini?) dilakukan di handler.

Ini konsisten dengan Bab 11 — handler `pesanan::show` juga melakukan pengecekan kepemilikan.

### 4. Urutan route di dalam grup

- `/pesanan/` — index (statis)
- `/pesanan/{order}` — show (dinamis)
- `/pesanan/{order}/cancel` — cancel (dinamis)

Perhatikan: `/pesanan/{order}` didaftarkan sebelum `/pesanan/{order}/cancel`. Apakah ini masalah?

**Tidak** — karena framework akan mencocokkan **path lengkap**. `/pesanan/5` cocok dengan `/pesanan/{order}` (dengan order = 5). `/pesanan/5/cancel` **tidak** cocok dengan `/pesanan/{order}` — karena path-nya lebih panjang. Jadi router akan lanjut ke route berikutnya dan cocok dengan `/pesanan/{order}/cancel`.

Yang **harus** diperhatikan adalah route statis vs dinamis di segmen yang sama — misal `/pesanan/statistik` vs `/pesanan/{order}`. Kalau `/pesanan/{order}` di atas, request ke `/pesanan/statistik` akan dianggap `{order} = "statistik"`. Tapi dalam grup ini tidak ada route statis seperti itu — jadi aman.

---

## 🧩 Update Seeder — Data Uji untuk Cancel dan Retur

Untuk menguji cancel dan retur, database perlu data order:

- **Cancel** — perlu order `pending`. Buat order online sebagai member (Bab 11).
- **Retur** — perlu order `delivered` atau `completed`. Buat order online lalu kurir antar sampai `delivered`, atau buat order POS lewat kasir.

Tidak perlu seeder khusus — cukup lakukan alurnya secara manual lewat aplikasi. Ini juga menjadi uji end-to-end.

Kalau ingin mempercepat, kamu bisa langsung ubah status order di database:

```bash
# Ambil salah satu order pending, ubah jadi delivered
sqlite3 storage/app/database.sqlite "UPDATE orders SET status = 'delivered', delivered_at = datetime('now') WHERE id = 1;"
```

Tapi untuk verifikasi yang benar, lakukan lewat UI — supaya alur status juga teruji.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

### Skenario cancel — member

Login sebagai **member** (`member@tokogrosir.test` / `password`):

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buat pesanan online (Bab 11) sampai order dibuat | Order status `pending` |
| Buka `/pesanan/{id}` | Tombol "Batalkan Pesanan" muncul |
| Klik "Batalkan Pesanan", isi alasan "Berubah pikiran" | Redirect ke `/pesanan` dengan pesan sukses |
| Buka `/pesanan` | Order sekarang status `Cancelled` (kalau view menampilkan) |
| Buka `/katalog`, cek stok produk | Stok etalase kembali seperti sebelum order |
| Cek `stock_movements` di database | Ada baris `type: "cancel"`, `to_location: "etalase"` |
| Coba cancel order yang sudah `cancelled` | Error "Hanya pesanan pending yang bisa dibatalkan" |
| Coba cancel order milik member lain (ubah id di URL) | **403** |
| Order `shipping` atau `delivered` | Tombol cancel tidak muncul |

### Skenario cancel — admin

Login sebagai **admin**:

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/pesanan/{id}` milik member lain | Bisa masuk (admin bisa melihat) |
| Order `pending` | Tombol cancel muncul |
| Klik cancel | Berhasil — admin bisa cancel milik siapa pun |

### Skenario retur — admin atau kasir

Login sebagai **admin** atau **kasir**:

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/pesanan/{id}` untuk order `delivered` | Tombol "Proses Retur" muncul |
| Pilih produk, isi qty 1, alasan "Rusak", submit | Retur tercatat, redirect back dengan pesan sukses |
| Cek stok gudang produk | Bertambah 1 |
| Cek tabel `returns` | Ada baris baru |
| Cek `stock_movements` | Ada baris `type: "return"`, `to_location: "gudang"` |
| Coba retur qty melebihi yang dibeli | Error "Quantity retur melebihi..." |
| Coba retur produk yang tidak ada di order | Error "Produk tersebut tidak ada di order ini" |
| Order `pending` atau `shipping` | Tombol retur tidak muncul |
| Login sebagai basic, buka `/pesanan/{id}` milik sendiri (delivered) | Tombol retur tidak muncul — hanya admin/kasir yang bisa |

### Skenario transaksi — verifikasi atomik

Untuk menguji atomik, kamu perlu **mensimulasikan kegagalan di tengah transaksi**. Cara mudah:

**Uji 1: Stok etalase tidak cukup di tengah checkout**

Persiapan:
1. Buat produk A dengan stok etalase 1.
2. Buat produk B dengan stok etalase 1.
3. Sebagai member, tambah A dan B ke keranjang.

Sekarang, di database, ubah stok etalase B menjadi 0 (simulasi kondisi race):

```bash
sqlite3 storage/app/database.sqlite "UPDATE products SET stock_etalase = 0 WHERE id = <id_B>;"
```

Lalu checkout:

| Yang seharusnya terjadi |
|---|
| Checkout gagal — error "Stok B tidak cukup saat checkout" |
| Order **tidak** tersimpan (transaksi di-rollback) |
| OrderItem untuk A **tidak** tersimpan juga |
| Stok A **tidak** berkurang (rollback) |

Tanpa transaction: order akan tersimpan dengan item A saja, stok A berkurang, dan stok B tidak pernah diupdate (error terjadi setelah A). Data inkonsisten.

Dengan transaction: semuanya di-rollback. Data bersih.

**Uji 2: Kasir checkout dengan stok tidak cukup**

Sama seperti uji 1, tapi lewat kasir. Stok etalase tidak cukup saat checkout → transaksi di-rollback, tidak ada order yang tersimpan.

### Kalau ada error

- **`no OrderReturn in models`** → `pub mod order_return;` belum ditambahkan di `src/models/mod.rs`.
- **`no database in crate`** → `pub mod database;` belum ditambahkan di `src/lib.rs`.
- **`laravel::database::transaction` tidak ada** → API transaction berbeda di versi framework-mu. Cek dokumentasi. Kemungkinan nama lain: `laravel::db::transaction`, `DB::transaction`. Sesuaikan di `src/database/transaction.rs`.
- **`transaction` menerima closure berbeda** → mungkin versi framework menerima closure tanpa argumen (`|| async { ... }`), mungkin dengan argumen connection (`|conn| async { ... }`). Sesuaikan.
- **`cannot find type OrderReturn in scope`** → lupa import `use crate::models::OrderReturn;`.
- **`the trait bound OrderReturn: Serialize is not satisfied`** → jika `OrderReturn` dikirim ke view, perlu `#[derive(Serialize)]`. Untuk base, ini belum dikirim ke view — jadi aman.
- **Data tidak konsisten setelah cancel** — cek apakah cancel dibungkus transaction. Kalau tidak, kegagalan di tengah bisa meninggalkan order `cancelled` tapi stok belum dikembalikan.
- **Retur tercatat tapi stok tidak bertambah** — cek apakah `product.stock_gudang += quantity` ada di dalam transaksi. Kalau di luar, kegagalan di step lain meninggalkan data parsial.

---

## 🗓️ Perintah Harian (Bab 13)

```bash
cargo check
cargo run
laravel migrate
laravel route:list
```

Inspeksi cancel dan retur:

```bash
# Order yang dibatalkan
sqlite3 storage/app/database.sqlite "SELECT order_number, status, cancelled_at, cancel_reason FROM orders WHERE status = 'cancelled';"

# Retur yang tercatat
sqlite3 storage/app/database.sqlite "SELECT r.id, o.order_number, r.product_id, r.quantity, r.reason, r.created_at FROM returns r JOIN orders o ON o.id = r.order_id ORDER BY r.id DESC;"

# Movement cancel dan return
sqlite3 storage/app/database.sqlite "SELECT id, product_id, type, quantity, to_location, note FROM stock_movements WHERE type IN ('cancel', 'return') ORDER BY id DESC;"
```

---

## ✅ Ringkasan Bab 13

Di akhir bab ini:

- Kolom `cancelled_at` dan `cancel_reason` ada di `orders`.
- Tabel `returns` mencatat setiap retur produk.
- Model `Order` punya dua field baru (`cancelled_at`, `cancel_reason`).
- Model `OrderReturn` (tabel `returns`) didefinisikan dan didaftarkan.
- Helper `database::transaction::run` (atau wrapper sejenis) dibuat.
- Handler `pesanan::cancel` — member cancel miliknya, admin cancel semua `pending`.
- Handler `admin_orders::process_return` — admin/kasir proses retur untuk order `completed`/`delivered`.
- Handler `kasir::store_order` dan `keranjang::store_order` **di-refactor** dengan transaction wrapper — atomik.
- View `pesanan/show.html` punya tombol cancel (jika `pending`) dan tombol retur (jika `completed`/`delivered` + role admin/kasir).
- Route `/pesanan/{order}/cancel` dilindungi `["basic", "admin"]` — handler cek kepemilikan.
- Route `/admin/orders/{order}/return` dilindungi `["admin", "kasir"]` — handler cek role.
- Movement type baru: `"cancel"` (etalase menerima stok kembali) dan `"return"` (gudang menerima barang untuk diperiksa).

Aturan yang sudah berlaku dan akan terus dipakai:

- **Operasi multi-tabel wajib dibungkus transaction.** Kalau gagal di tengah, semua di-rollback.
- **Di dalam transaction, kegagalan bisnis adalah `Err`, bukan `Ok` dengan redirect.** Redirect di luar transaction.
- **Query ulang model di dalam transaction** — jangan mengandalkan struct yang dipegang handler.
- **Operasi non-DB (session, file) di luar transaction** — setelah transaksi sukses.
- **Clone variabel yang dipakai di closure transaction** — menghindari borrow issue.
- **Cancel mengembalikan stok ke etalase.** Retur mengembalikan ke gudang (untuk diperiksa).
- **Hanya status `pending` yang bisa di-cancel.** Order `shipping` atau `delivered` tidak bisa.
- **Retur hanya untuk order `completed` atau `delivered`.** Order yang belum selesai belum punya barang untuk diretur.
- **Validasi quantity retur ≤ quantity yang dibeli.** Mencegah manipulasi stok.
- **Role check di handler sebagai defense in depth** — meskipun route juga sudah dilindungi middleware.
- **Kepemilikan order dicek di handler** — member hanya bisa cancel miliknya, admin bisa cancel semua.

Yang **belum** ada dan akan muncul di bab berikutnya:

- **Testing** (Bab 14) — unit test untuk handler, integration test untuk alur end-to-end, khususnya menguji atomisitas transaksi.
- **Cancellation reason di view** — order yang sudah dibatalkan belum menampilkan `cancel_reason` di view `pesanan::show`.
- **Retur yang lebih kompleks** — retur seluruh order dalam satu form, retur dengan refund, retur untuk produk yang sudah tidak ada di katalog.
- **Notifikasi** — member tidak mendapat notifikasi saat order dibatalkan oleh admin.
- **Riwayat retur per produk** — laporan "produk X paling sering diretur".
- **Pembatasan retur kumulatif** — kalau admin retur 3 kali masing-masing 2 item dari order 5 item, tidak ada pengecekan total — admin bisa retur 6 item dari order 5.

Bab berikutnya, [`14-testing.md`](./14-testing.md), menambahkan **test** untuk handler dan alur — khususnya untuk memverifikasi bahwa:
- Alur cancel dan retur bekerja seperti yang diharapkan.
- Transaksi atomik — kalau gagal di tengah, data tetap konsisten.
- Role-based access control benar-benar bekerja.
- Edge case (stok tidak cukup, quantity melebihi, dsb.) tertangani.

---
###### [← Sebelumnya: 12 — Laporan & Dashboard Manajer](./12-laporan-dashboard.md) | [Daftar Isi](./README.md) | [Lanjut ke 14: Testing →](./14-testing.md)