# Bab 13 — Pembatalan, Retur, & Transaksi Database

###### [← Sebelumnya: 12 — Laporan & Dashboard Manajer](./12-laporan-dashboard.md) | [Daftar Isi](./README.md) | [Lanjut ke 14: Testing →](./14-testing.md)

---

## 🎯 Konteks

Bab ini memperkuat konsistensi data pada tiga proses yang mengubah beberapa record sekaligus:

- Pembatalan order online yang masih `pending`.
- Retur barang dari order yang sudah selesai.
- Checkout POS/online yang harus atomik.

Aturan terpenting: satu aksi bisnis tidak boleh meninggalkan setengah perubahan. Jika order gagal dibuat, stok tidak boleh berkurang. Jika pembatalan gagal mencatat ledger, status order dan stok tidak boleh berubah sebagian.

## 🗄️ Migration — Kolom Pembatalan

Jangan membuat migration alter baru untuk tabel `orders`. Buka kembali file migration `create_orders_table` yang dibuat pada Bab 9 dan sudah diperbarui pada Bab 11. Di dalam closure `create("orders", ...)`, tambahkan dua kolom berikut setelah kolom pengiriman dan sebelum `timestamps()`:

~~~rust
table.timestamp("cancelled_at").nullable();
table.string("cancel_reason").nullable();
~~~

Jadi satu migration `create_orders_table` menjadi definisi lengkap tabel `orders` untuk seluruh fitur POS, pesanan online, kurir, dan pembatalan.

Tambahkan field yang sama ke model `Order`:

~~~rust
pub cancelled_at: Option<Timestamp>,
pub cancel_reason: Option<String>,
~~~

Pastikan model juga mempertahankan field yang sudah ditambahkan pada Bab 9 dan Bab 11.

## 🗄️ Migration — Tabel Retur

Tabel `returns` adalah tabel baru, sehingga buat satu migration baru khusus untuk tabel ini:

~~~bash
laravel make:migration create_returns_table
~~~

Isi migration tersebut dengan fungsi `migrate` berikut. Satu record retur mewakili satu produk yang dikembalikan dari satu order:

```rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .create("returns", |table| {
            table.id();
            table.foreign_id("order_id").constrained();
            table.foreign_id("product_id").constrained();
            table.integer("quantity");
            table.string("reason");
            table.foreign_id("user_id").nullable().references("users").null_on_delete();
            table.timestamp("created_at");
        })
        .await
}
```

Tabel ini tidak membutuhkan `updated_at` jika record retur diperlakukan sebagai catatan audit yang tidak diedit. Foreign key default membatasi penghapusan record yang masih dirujuk; pertahankan kebijakan ini agar data historis transaksi tidak hilang.

Buat model `src/models/returns.rs`:

```rust
use laravel::model::model;
use laravel::time::Timestamp;

#[model]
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

Setelah membuat `src/models/returns.rs`, daftarkan modelnya pada `src/models/mod.rs` sebelum handler retur menggunakan `Return`:

```rust
pub mod returns;
pub use returns::Return;
```

Field `created_at` diisi saat insert karena tabel retur tidak memiliki `updated_at` atau default timestamp.

Nama model `Return` mengikuti tabel `returns`. Pastikan migration, model, handler, dan test menggunakan nama serta tipe kolom yang sama.

## 🔁 Aturan Pembatalan

Hanya order online berstatus `pending` yang dapat dibatalkan pada alur ini.

Sebelum transaksi:

1. Pastikan user sudah login.
2. Pastikan order bertipe online.
3. Pastikan member adalah pemilik order, kecuali user memiliki role admin.
4. Pastikan status order masih `pending`.

Di dalam transaksi:

1. Baca ulang order berdasarkan ID dan validasi statusnya lagi.
2. Ubah status menjadi `cancelled`, isi `cancelled_at` dan `cancel_reason`.
3. Ambil order items.
4. Tambahkan kembali quantity setiap item ke `stock_etalase`.
5. Catat stock movement dengan tipe pembatalan.

Gunakan `update!` untuk memperbarui model dan `create!` untuk membuat ledger. Jangan gunakan method `.save()`.

### Handler pembatalan

Buat file `src/http/handlers/order_actions.rs`, lalu letakkan input dan handler berikut di dalamnya. Route nantinya berada di grup yang memerlukan autentikasi. Route model binding memasok `Order`; kepemilikan diperiksa di server, bukan dari ID user yang dikirim browser.

```rust
use laravel::auth::Auth;
use laravel::model::{create, update};
use laravel::prelude::*;

use crate::models::{Order, OrderItem, Product, StockMovement, User};

#[laravel::input]
#[validate(authenticated)]
pub struct CancelOrderInput {
    #[validate(required, max_length(500))]
    pub reason: String,
}

pub async fn cancel_order(
    auth: Auth<User>,
    order: Order,
    Valid(input): Valid<CancelOrderInput>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    if user.role != "admin"
        && !(user.role == "member" && order.user_id == user.id as i64)
    {
        laravel::abort!(403);
    }

    laravel::db::transaction_with_attempts(3, async |_tx| {
        // Lock order agar dua request cancel/return untuk order yang sama
        // tidak memproses status yang sama secara bersamaan.
        let Some(mut current) = Order::query()
            .filter(Order::id.eq(order.id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        if current.order_type != "online" || current.status != "pending" {
            laravel::abort!(422, "Order tidak dapat dibatalkan.");
        }

        let items = OrderItem::query()
            .filter(OrderItem::order_id.eq(current.id))
            .order_by(OrderItem::product_id.asc())
            .get()
            .await?;

        update!(current {
            status: "cancelled",
            cancelled_at: Some(laravel::now()),
            cancel_reason: Some(input.reason.clone()),
        })
        .await?;

        for item in items {
            let Some(mut product) = Product::query()
                .filter(Product::id.eq(item.product_id))
                .lock_for_update()
                .first()
                .await?
            else {
                laravel::abort!(404, "Produk order tidak ditemukan.");
            };

            update!(product { stock_etalase += item.quantity }).await?;

            create!(StockMovement {
                product_id: product.id,
                r#type: "cancel",
                quantity: item.quantity,
                from_location: Some("order"),
                to_location: Some("etalase"),
                note: Some(format!("Pembatalan order {}", current.id)),
                user_id: Some(user.id as i64),
                created_at: laravel::now(),
            })
            .await?;
        }

        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}
```

Order dikunci dengan `lock_for_update` di dalam transaksi. Dengan demikian, permintaan kedua menunggu transaksi pertama selesai, lalu membaca status terbaru dan tidak mengembalikan stok dua kali. Pada SQLite, row-level lock tidak tersedia; SQLite hanya mengizinkan satu writer pada satu waktu. Gunakan retry transaksi untuk menangani lock contention jika diperlukan.

### Idempotensi

Permintaan cancel dapat terkirim dua kali karena double-click, retry jaringan, atau refresh. Pastikan hanya transisi dari `pending` ke `cancelled` yang mengembalikan stok. Jika status sudah `cancelled`, request berikutnya harus ditolak atau mengembalikan hasil idempoten tanpa menambah stok lagi.

Handler menggunakan row lock pada order dan produk. Pada SQLite, row-level lock tidak tersedia; untuk aplikasi dengan transaksi tulis bersamaan, gunakan `db::transaction_with_attempts` agar transaksi yang mengalami lock timeout dapat dicoba ulang.

## 📦 Aturan Retur

Retur berbeda dari pembatalan:
- Pembatalan mengembalikan stok etalase karena barang belum dikirim.
- Retur terjadi setelah barang diterima atau transaksi POS selesai.
- Barang retur masuk ke gudang untuk diperiksa; jangan langsung menambah stok etalase.

**Batas cakupan:** handler di bab ini mencatat penerimaan barang retur dan pergerakan stok. Proses pengembalian uang (refund), pembalikan pembayaran, biaya pengiriman, dan integrasi payment gateway belum diimplementasikan. Jangan menganggap stok yang sudah diterima gudang berarti refund uang telah berhasil.

### Rule dan validasi retur

Aturan berikut wajib diterapkan di **src/http/handlers/returns.rs**, bukan hanya disembunyikan melalui template:

1. **Autentikasi:** request harus berasal dari pengguna yang sudah login.
2. **Role:** hanya `admin` dan `kasir` yang boleh mencatat retur. Pemeriksaan dilakukan di awal handler.
3. **Status dan jenis transaksi:** retur POS hanya untuk order `pos` berstatus `completed`; retur online hanya untuk order `online` berstatus `delivered`. Order `pending`, `shipping`, atau `cancelled` ditolak.
4. **Validasi input:** `order_id`, `product_id`, dan `quantity` harus bernilai minimal 1. Alasan wajib diisi dan maksimal 500 karakter.
5. **Kesesuaian item:** produk harus benar-benar tercatat di `order_items` milik order tersebut. Jangan percaya kombinasi `order_id` dan `product_id` dari browser tanpa memeriksa database.
6. **Batas jumlah:** jumlah retur baru ditambah seluruh retur produk yang sama sebelumnya tidak boleh melebihi quantity yang dibeli.
7. **Stok dan ledger:** barang yang diterima menambah `products.stock` (Stok Gudang), bukan `stock_etalase`, dan wajib menghasilkan satu `StockMovement` bertipe `return`.
8. **Atomisitas:** penguncian order, pengecekan retur kumulatif, pembuatan record retur, update stok, dan insert ledger harus berada dalam satu transaksi. Jika salah satu gagal, semua perubahan harus rollback.



Input retur hanya berisi ID order, ID produk, jumlah, dan alasan. Harga tidak diubah oleh proses retur ini:

```rust
#[laravel::input]
#[validate(authenticated)]
pub struct StoreReturnInput {
    #[validate(required, min_value(1))]
    pub order_id: i64,
    #[validate(required, min_value(1))]
    pub product_id: i64,
    #[validate(required, min_value(1))]
    pub quantity: i64,
    #[validate(required, max_length(500))]
    pub reason: String,
}
```

Buat atau lengkapi file `src/http/handlers/returns.rs`. Handler berikut mengunci order agar dua retur paralel untuk order yang sama tidak dapat melampaui quantity pembelian:

```rust
use laravel::auth::Auth;
use laravel::model::{create, update};
use laravel::prelude::*;

use crate::models::{Order, OrderItem, Product, Return, StockMovement, User};

pub async fn store_return(
    auth: Auth<User>,
    Valid(input): Valid<StoreReturnInput>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    if user.role != "admin" && user.role != "kasir" {
        laravel::abort!(403);
    }

    laravel::db::transaction_with_attempts(3, async |_tx| {
        let Some(order) = Order::query()
            .filter(Order::id.eq(input.order_id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404);
        };

        let return_eligible = match (order.order_type.as_str(), order.status.as_str()) {
            ("pos", "completed") => true,
            ("online", "delivered") => true,
            _ => false,
        };

        if !return_eligible {
            laravel::abort!(422, "Hanya order POS completed atau online delivered yang dapat diretur.");
        }

        let Some(order_item) = OrderItem::query()
            .filter(OrderItem::order_id.eq(order.id))
            .filter(OrderItem::product_id.eq(input.product_id))
            .first()
            .await?
        else {
            laravel::abort!(422, "Produk tidak tercatat pada order.");
        };

        let already_returned: Option<i64> = Return::query()
            .filter(Return::order_id.eq(order.id))
            .filter(Return::product_id.eq(input.product_id))
            .sum(Return::quantity)
            .await?;

        if already_returned.unwrap_or(0) + input.quantity > order_item.quantity {
            laravel::abort!(422, "Jumlah retur melebihi jumlah pembelian.");
        }

        let Some(mut product) = Product::query()
            .filter(Product::id.eq(input.product_id))
            .lock_for_update()
            .first()
            .await?
        else {
            laravel::abort!(404, "Produk tidak ditemukan.");
        };

        create!(Return {
            order_id: order.id,
            product_id: product.id,
            quantity: input.quantity,
            reason: &input.reason,
            user_id: Some(user.id as i64),
            created_at: laravel::now(),
        })
        .await?;

        update!(product { stock += input.quantity }).await?;

        create!(StockMovement {
            product_id: product.id,
            r#type: "return",
            quantity: input.quantity,
            from_location: Some("customer"),
            to_location: Some("gudang"),
            note: Some(format!("Retur order {}", order.id)),
            user_id: Some(user.id as i64),
            created_at: laravel::now(),
        })
        .await?;

        Ok(())
    })
    .await?;

    Ok(Redirect::back())
}
```

## 🔒 Transaksi Database

Kedua handler di atas menggunakan `laravel::db::transaction_with_attempts(3, async |_tx| { ... }).await?`. Laravel melakukan commit ketika closure mengembalikan `Ok` dan rollback ketika error dipropagasikan dengan `?` atau dikembalikan oleh macro validasi. Query model yang memakai koneksi default ikut bergabung dengan transaksi aktif. `lock_for_update` mengunci baris order dan produk yang dibaca selama transaksi berlangsung.

## 🧭 Route dan Modul

Daftarkan handler dan route setelah membuat file modul:

- **src/http/handlers/order_actions.rs** — **cancel_order**.
- **src/http/handlers/returns.rs** — **store_return**.
- **src/models/returns.rs** — model **Return**.

Setelah file handler dan model dibuat, daftarkan modul pada **src/http/handlers/mod.rs**:

~~~rust
pub mod order_actions;
pub mod returns;
~~~

Model **Return** sudah didaftarkan pada **src/models/mod.rs** sebelum handler retur dibuat. Jangan menambahkan **pub mod returns;** atau **pub use returns::Return;** untuk kedua kalinya. Pertahankan deklarasi modul lain yang sudah ada.

Buat route domain **src/routes/web/transactions.rs**:

~~~rust
use laravel::auth::Authenticate;
use laravel::prelude::*;

use crate::http::handlers::{order_actions, returns};
use crate::http::middleware::require_role;

pub fn routes(route: &mut Router) {
    route.middleware(Authenticate).group(|route| {
        route.post("/pesanan/{order}/cancel", order_actions::cancel_order);

        route
            .prefix("/admin")
            .middleware(require_role::require_role(&["admin", "kasir"]))
            .group(|route| {
                route.post("/returns", returns::store_return);
            });
    });
}
~~~

Setelah itu, buka **src/routes/web.rs**:

1. Tambahkan deklarasi **mod transactions;** bersama modul route domain lain.
2. Di dalam group **share_context** yang sudah ada, panggil **transactions::routes(route);**.
3. Pastikan fallback web tetap satu kali dan diletakkan setelah seluruh modul route.

**src/app.rs** tidak perlu diubah karena tetap mendaftarkan aggregator **routes::web::routes**. Form pembatalan dan retur wajib menyertakan CSRF token. Handler tetap memeriksa status, kepemilikan, role, dan jumlah retur; middleware route bukan satu-satunya lapisan otorisasi.

### Contoh komponen aksi pembatalan dan retur

Komponen ini **bukan view baru**. Bab 11 sudah membuat file **resources/views/orders/show.html** untuk detail order bersama.

Buka file tersebut dan cari bagian paling bawah dari `{% block content %}`. Tepat sebelum blok tombol kembali berikut, sisipkan komponen aksi di bawah ini:

~~~html
<div class="mt-6">
    <a href="{{ route("products::index") }}" class="btn btn-ghost">Kembali ke katalog</a>
</div>
~~~

Jangan mengganti seluruh `show.html` dengan potongan ini. Sisipkan sebagai satu blok tambahan di dalam `{% block content %}`, setelah grid detail pesanan ditutup dan sebelum tombol kembali. Flag `can_cancel` dan `can_receive_return` sudah dikirim oleh handler `orders::show` dari Bab 11.

~~~html
{% if can_cancel %}
    <div class="alert alert-warning mb-4">
        <span>Pesanan ini masih menunggu proses. Pembatalan akan mengembalikan stok sesuai aturan transaksi.</span>
    </div>

    <form method="POST" action="{{ route("order_actions::cancel_order", order) }}" class="card card-border bg-base-100">
        {{ csrf_field() }}
        <div class="card-body">
            <h2 class="card-title text-base">Batalkan pesanan</h2>
            <p class="text-sm text-base-content/60">Aksi ini hanya tersedia untuk pesanan yang masih berstatus pending.</p>
            <fieldset class="fieldset">
                <legend class="fieldset-legend">Alasan pembatalan</legend>
                <textarea class="textarea w-full" name="reason" maxlength="500" required></textarea>
            </fieldset>
            <button type="submit" class="btn btn-error btn-outline">Batalkan pesanan</button>
        </div>
    </form>
{% endif %}

{% if can_receive_return %}
    <form method="POST" action="{{ route("returns::store_return") }}" class="card card-border mt-6 bg-base-100">
        {{ csrf_field() }}
        <div class="card-body">
            <h2 class="card-title text-base">Catat penerimaan barang retur</h2>
            <input type="hidden" name="order_id" value="{{ order.id }}">

            <fieldset class="fieldset w-full">
                <legend class="fieldset-legend">Produk</legend>
                <select name="product_id" class="select w-full" required>
                    {% for item in items %}
                    <option value="{{ item.product_id }}">{{ item.product_name }}</option>
                    {% endfor %}
                </select>
            </fieldset>

            <fieldset class="fieldset w-full">
                <legend class="fieldset-legend">Jumlah retur</legend>
                <input class="input w-full" type="number" name="quantity" min="1" required>
            </fieldset>

            <fieldset class="fieldset w-full">
                <legend class="fieldset-legend">Alasan</legend>
                <textarea class="textarea w-full" name="reason" maxlength="500" required></textarea>
            </fieldset>

            <div role="alert" class="alert alert-info">
                <span>Barang retur dicatat masuk gudang untuk inspeksi. Proses ini tidak otomatis mengembalikan uang.</span>
            </div>
            <button type="submit" class="btn btn-primary">Simpan retur</button>
        </div>
    </form>
{% endif %}
~~~

Flag `can_cancel` hanya bernilai true untuk admin atau pemilik order online yang masih pending. Flag `can_receive_return` hanya bernilai true untuk admin/kasir pada order POS completed atau online delivered. Handler tetap mengulang semua validasi di server; perubahan atau manipulasi template tidak pernah menjadi lapisan otorisasi.

## 🛒 Refactor Checkout POS dan Online

Setelah aturan transaksi dipahami, terapkan prinsip yang sama pada checkout di Bab 9 dan Bab 11.

Urutan yang disarankan:

1. Validasi input dan autentikasi.
2. Baca ulang produk dari database.
3. Validasi status publikasi dan seluruh stok.
4. Hitung harga dan total dari database.
5. Mulai transaksi.
6. Buat order.
7. Buat seluruh order items.
8. Kurangi stok etalase.
9. Buat stock movement.
10. Commit transaksi.
11. Kosongkan session cart setelah transaksi sukses.

Jika stok tidak cukup untuk salah satu item, kembalikan error dari closure transaksi. Jangan mengembalikan redirect sukses dari tengah proses setelah sebagian data ditulis. Jangan mengosongkan keranjang sebelum transaksi berhasil.

## 🧪 Skenario yang wajib diuji

- Member dapat membatalkan order miliknya yang masih pending.
- Member tidak dapat membatalkan order milik orang lain.
- Order `shipping` atau `delivered` tidak dapat dibatalkan.
- Cancel kedua kali tidak mengembalikan stok dua kali.
- Retur produk yang tidak ada di order ditolak.
- Retur quantity nol/negatif ditolak.
- Retur kumulatif yang melebihi quantity pembelian ditolak.
- Retur berhasil menambah `stock` (Stok Gudang), bukan `stock_etalase`.
- Jika insert ledger gagal, perubahan status dan stok ikut rollback.
- Jika item kedua checkout gagal, order dan perubahan item pertama ikut rollback.

Rincian pola testing ada di [Bab 14](./14-testing.md).

## 🚀 Verifikasi

Setelah seluruh perubahan migration, model, handler, dan view pada Bab 13 selesai, jalankan:

~~~bash
cargo check
laravel migrate:fresh --seed
~~~

Perintah ini menghapus seluruh data pada database development yang dipilih, membangun ulang semua tabel dari migration, lalu menjalankan seeder. Gunakan hanya pada database tutorial/development; jangan pernah pada database produksi atau database yang datanya ingin dipertahankan.

## 🧯 Catatan Jebakan

- **Masih ada `.save()`** — ganti dengan macro `create!` atau `update!` sesuai operasi.
- **Migration memakai `impl Migration`** — gunakan fungsi `migrate(tx: &mut Transaction<'_>)`.
- **Transaksi tidak membungkus semua perubahan** — order, items, stok, dan ledger harus satu unit atomik.
- **Stok bertambah dua kali** — pastikan cancel idempoten dan memvalidasi status terkini.
- **Retur melebihi pembelian** — hitung quantity retur kumulatif, bukan hanya quantity request saat ini.
- **Retur masuk etalase langsung** — barang retur masuk gudang untuk inspeksi.
- **Nama model tidak konsisten** — selaraskan nama tabel, struct model, modul, dan import.

## ✅ Ringkasan Bab 13

Pembatalan, retur, dan checkout multi-item adalah operasi yang membutuhkan transaksi. Gunakan migration forward-only, macro `create!`/`update!`, validasi kepemilikan dan status, serta test untuk rollback dan idempotensi.

 
