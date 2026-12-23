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

## 🧾 Checkout — Aturan Konsistensi

Checkout adalah operasi paling kritis pada bab ini. Seluruh perubahan database harus berada dalam satu transaksi:

```rust
let order_id = laravel::db::transaction(async |tx| {
    // 1. Baca ulang setiap Product berdasarkan product_id.
    // 2. Pastikan produk masih published.
    // 3. Pastikan stock_etalase >= quantity untuk SEMUA item.
    // 4. Hitung harga dan total dari data database.
    // 5. Buat Order menggunakan create!(...).
    // 6. Buat setiap OrderItem menggunakan create!(...).
    // 7. Kurangi stock_etalase menggunakan update!(...).
    // 8. Catat StockMovement menggunakan create!(...).
    //
    // Jika salah satu langkah gagal, kembalikan Err agar transaksi rollback.
    // Kembalikan ID order setelah seluruh langkah berhasil.
    todo!("Lengkapi dengan field dan model final aplikasi")
})
.await?;
```

Blok di atas adalah **kerangka alur**, bukan fungsi siap kompilasi: field model dan bentuk error harus mengikuti definisi final proyek. Bagian pentingnya adalah urutan validasi dan batas transaksi.

Jangan membuat order sebelum memeriksa stok seluruh item di luar transaksi. Jika stok gagal setelah order atau order item tersimpan, data parsial dapat tertinggal. Jangan pula mengurangi stok setelah transaksi selesai.

Session bukan bagian dari transaksi database. Kosongkan keranjang **setelah** transaksi berhasil. Jika transaksi gagal, pertahankan keranjang agar member dapat memperbaiki pesanannya.

## 🚚 Status Pengiriman

Gunakan status yang konsisten:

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

Route keranjang dan checkout harus dilindungi `Authenticate`. Route operasional kurir harus dilindungi `Authenticate` dan middleware role. Member hanya boleh membaca order miliknya; pemeriksaan kepemilikan wajib dilakukan di handler/policy, bukan hanya dengan menyaring daftar pada halaman.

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

> **Catatan implementasi:** kerangka checkout di atas sengaja tidak mengarang field, konstruktor error, atau API query transaksi yang belum diverifikasi terhadap source aplikasi. Lengkapi berdasarkan model final dan jalankan `cargo check` sebelum menganggap fitur siap.
