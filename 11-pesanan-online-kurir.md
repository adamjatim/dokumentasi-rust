# Bab 11 — Pesanan Online & Kurir

###### [← Sebelumnya: 10 — Stok Gudang & Etalase](./10-stok-gudang-etalase.md) | [Daftar Isi](./README.md) | [Lanjut ke 12: Laporan & Dashboard Manajer →](./12-laporan-dashboard.md)

---

## 🎯 Konteks

Bab 9 membangun penjualan langsung melalui kasir. Bab ini menambahkan jalur penjualan online: member memilih produk, mengisi alamat pengiriman, lalu kurir mengantarkan pesanan.

Alur bisnis yang dibangun:

1. Member menambahkan produk ke keranjang online.
2. Keranjang menyimpan ID produk dan jumlah, bukan harga tepercaya dari browser.
3. Saat checkout, server membaca ulang harga dan stok dari database.
4. Order, order items, pengurangan stok etalase, dan stock movement disimpan secara atomik.
5. Kurir mengubah status order dari `pending` menjadi `shipping`, lalu `delivered`.

Pembayaran online, ongkos kirim, dan pelacakan GPS belum termasuk. Contoh ini mengasumsikan pembayaran COD.

## 🗄️ Migration — Kolom Pengiriman

Order POS dari Bab 9 dan order online menggunakan tabel `orders` yang sama. Tambahkan field khusus pengiriman dengan migration forward-only:

```rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .alter("orders", |table| {
            table.string("order_number").nullable();
            table.string("address").nullable();
            table.string("phone").nullable();
            table.timestamp("shipping_at").nullable();
            table.timestamp("delivered_at").nullable();
        })
        .await
}
```

Field alamat dan waktu pengiriman nullable karena transaksi POS tidak membutuhkan data tersebut. Jika `order_number` akan dipakai sebagai identifier publik, tambahkan unique index melalui schema builder yang tersedia pada versi dependency proyek. Jangan mengandalkan hitungan order harian sebagai nomor unik karena dua checkout yang bersamaan dapat menghasilkan nomor sama.

Jalankan migration:

```bash
laravel migrate
```

## 🧱 Update Model Order

Sesuaikan `src/models/order.rs` dengan kolom tambahan. Pertahankan field dari Bab 9; bagian berikut menunjukkan field tambahan yang perlu dimasukkan:

```rust
pub order_type: String,
pub order_number: Option<String>,
pub address: Option<String>,
pub phone: Option<String>,
pub shipping_at: Option<Timestamp>,
pub delivered_at: Option<Timestamp>,
```

Gunakan tipe yang sama dengan model dan schema yang sudah dipakai proyek. Jika `order_number` dibuat wajib setelah data lama dimigrasikan, ubah menjadi `String` setelah migration backfill selesai. Jangan langsung mengubah kolom nullable menjadi wajib ketika masih ada record lama tanpa nilai.

## 🛒 Keranjang Online dengan Session

Keranjang online harus terpisah dari keranjang kasir. Gunakan key session berbeda, misalnya `online_cart` dan `pos_cart`.

Contoh struktur data keranjang:

```rust
use serde::{Deserialize, Serialize};

#[derive(Clone, Serialize, Deserialize)]
pub struct CartItem {
    pub product_id: i64,
    pub quantity: i64,
}
```

Handler menerima `Session` sebagai extractor dan memakai method `get` serta `put`:

```rust
fn read_cart(session: &Session) -> Vec<CartItem> {
    session.get("online_cart").unwrap_or_default()
}

fn write_cart(session: &Session, cart: Vec<CartItem>) {
    session.put("online_cart", cart);
}
```

Simpan hanya ID produk dan quantity. Harga, nama, status publikasi, dan ketersediaan stok harus dibaca ulang dari database ketika halaman keranjang ditampilkan dan ketika checkout diproses. Jangan menyimpan harga dari request browser sebagai sumber kebenaran.

## 🧾 Checkout — Implementasi Transaksi

Buat input checkout untuk alamat dan nomor telepon. Jangan menerima harga atau total dari browser:

```rust
#[laravel::input]
#[validate(authenticated)]
pub struct OnlineCheckout {
    #[validate(required, max_length(500))]
    pub address: String,
    #[validate(required, max_length(30))]
    pub phone: String,
}
```

Implementasi berikut menggunakan model dan ledger dari Bab 9–10. Pastikan migration Bab 9 sudah menambahkan `order_type` dengan default `pos`, dan model `Order` sudah memuat `order_type`, `order_number`, `address`, `phone`, `shipping_at`, serta `delivered_at`.

```rust
use laravel::auth::Auth;
use laravel::model::{create, update};
use laravel::prelude::*;

use crate::models::{Order, OrderItem, Product, StockMovement, User};

pub async fn store_order(
    auth: Auth<User>,
    session: Session,
    Valid(input): Valid<OnlineCheckout>,
) -> laravel::Result<Redirect> {
    let Some(user) = auth.user().await? else {
        laravel::abort!(401);
    };

    let mut cart = read_cart(&session);
    if cart.is_empty() {
        return Ok(Redirect::to("/keranjang"));
    }

    // Gunakan urutan lock produk yang konsisten untuk mengurangi deadlock.
    cart.sort_by_key(|item| item.product_id);

    let order_id = laravel::db::transaction_with_attempts(3, async |_tx| {
        let mut lines = Vec::new();
        let mut total = 0_i64;

        // Semua produk dan stok dibaca ulang dari database di dalam transaksi.
        for item in &cart {
            if item.quantity <= 0 {
                laravel::abort!(422, "Jumlah produk tidak valid.");
            }

            let Some(product) = Product::query()
                .filter(Product::id.eq(item.product_id))
                .lock_for_update()
                .first()
                .await?
            else {
                laravel::abort!(404, "Produk tidak ditemukan.");
            };

            if product.published_at.is_none() || product.stock_etalase < item.quantity {
                laravel::abort!(422, "Produk tidak tersedia atau stok tidak cukup.");
            }

            let subtotal = product.price * item.quantity;
            total += subtotal;
            lines.push((item.clone(), product, subtotal));
        }

        let order = create!(Order {
            user_id: user.id,
            order_type: "online",
            status: "pending",
            total,
            order_number: None::<String>,
            address: Some(input.address.clone()),
            phone: Some(input.phone.clone()),
            shipping_at: None::<laravel::time::Timestamp>,
            delivered_at: None::<laravel::time::Timestamp>,
        })
        .await?;

        for (item, mut product, subtotal) in lines {
            create!(OrderItem {
                order_id: order.id,
                product_id: product.id,
                product_name: &product.name,
                price: product.price,
                quantity: item.quantity,
                subtotal,
            })
            .await?;

            update!(product {
                stock_etalase -= item.quantity,
            })
            .await?;

            create!(StockMovement {
                product_id: product.id,
                r#type: "sale",
                quantity: item.quantity,
                from_location: Some("etalase".into()),
                to_location: None::<String>,
                note: Some(format!("Online order {}", order.id)),
                user_id: Some(user.id),
                created_at: laravel::now(),
            })
            .await?;
        }

        Ok(order.id)
    })
    .await?;

    // Session bukan bagian dari transaksi database. Hapus cart hanya setelah commit.
    write_cart(&session, Vec::<CartItem>::new());

    Ok(Redirect::to(format!("/pesanan/{order_id}")))
}
```

Jika satu produk tidak tersedia atau satu insert/update gagal, error keluar dari closure dan seluruh perubahan database di-rollback. Keranjang tetap ada karena baru dikosongkan setelah transaksi sukses. Query model dan macro model di dalam closure bergabung dengan transaksi aktif pada koneksi default.

**Catatan:** nilai total di atas menggunakan integer rupiah. Untuk sistem dengan batas nilai transaksi besar, tambahkan validasi batas kuantitas dan total sebelum operasi perkalian/penjumlahan agar tidak terjadi overflow integer.

## 🚚 Status Pengiriman

Gunakan status yang konsisten. Kolom `order_type` membedakan `pos` dan `online`; kolom `status` menyimpan status prosesnya:

| Status | Arti | Perubahan yang diizinkan |
|---|---|---|
| `pending` | Pesanan dibuat, menunggu kurir | → `shipping`, atau → `cancelled` pada Bab 13 |
| `shipping` | Pesanan sedang diantar | → `delivered` |
| `delivered` | Pesanan diterima | Status akhir |
| `completed` | Transaksi POS selesai | Status akhir POS |

Handler kurir harus memeriksa status saat ini sebelum mengubahnya. Gunakan `update!` untuk perubahan model, bukan method `.save()`:

```rust
update!(order {
    status: "shipping",
    shipping_at: Some(laravel::now()),
})
.await?;
```

Contoh ini menunjukkan pola update model. Bungkus perubahan status dan pencatatan audit tambahan dalam transaksi jika satu aksi mengubah lebih dari satu record.

Untuk mencegah kurir mengubah status order sembarang, lindungi route dengan autentikasi dan role `kurir` atau `admin`. Jika satu order harus ditugaskan ke satu kurir, tambahkan `courier_id` melalui migration tersendiri dan periksa kepemilikan assignment pada setiap aksi. Jangan mengandalkan tombol yang disembunyikan di view.

## 🧭 Route dan Role

Gunakan role konsisten yang diperkenalkan pada Bab 6:

- `member` untuk pembeli yang login.
- `kurir` untuk petugas pengiriman.
- `admin` untuk pengawasan dan tindakan administratif.

Route keranjang dan checkout harus dilindungi `Authenticate` dan role `member`. Route operasional kurir harus dilindungi `Authenticate` dan middleware role. Member hanya boleh membaca order miliknya; pemeriksaan kepemilikan wajib dilakukan di handler/policy, bukan hanya dengan menyaring daftar pada halaman. Gunakan route model binding untuk mengambil `Order`, lalu bandingkan `order.user_id` dengan ID user aktif sebelum mengirim data order ke view.

## 🧯 Catatan Jebakan

- **Harga berubah setelah produk masuk keranjang** — hitung ulang dari database saat checkout.
- **Stok tidak cukup** — validasi seluruh item dalam transaksi sebelum menulis order.
- **Order tercipta sebagian** — seluruh insert dan update stok harus atomik.
- **Keranjang kasir dan online bercampur** — gunakan key session berbeda.
- **Member dapat membuka order orang lain** — periksa `order.user_id` terhadap user aktif.
- **Dua nomor order sama** — gunakan ID/sequence database atau unique constraint; jangan mengandalkan `count + 1`.
- **API lama `.save()`** — gunakan macro model `create!` dan `update!` sesuai operasi.

## ✅ Ringkasan Bab 11

Bab ini menambahkan keranjang online, checkout, dan alur kurir. Prinsip utamanya: harga dan stok diverifikasi di server, perubahan multi-tabel dilakukan dalam transaksi, dan setiap akses order diperiksa berdasarkan kepemilikan serta role.


