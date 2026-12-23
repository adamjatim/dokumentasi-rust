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

Migration Laravel Rust bersifat forward-only. Tambahkan kolom tanpa membuat trait `Migration`, method `up()`, atau `down()`:

```rust
use laravel::db::Transaction;

pub async fn migrate(tx: &mut Transaction<'_>) -> laravel::Result<()> {
    tx.schema()
        .alter("orders", |table| {
            table.timestamp("cancelled_at").nullable();
            table.string("cancel_reason").nullable();
        })
        .await
}
```

Tambahkan field yang sama ke model `Order`:

```rust
pub cancelled_at: Option<Timestamp>,
pub cancel_reason: Option<String>,
```

Pastikan model juga mempertahankan field yang sudah ditambahkan pada Bab 9 dan Bab 11.

## 🗄️ Migration — Tabel Retur

Satu record retur mewakili satu produk yang dikembalikan dari satu order:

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

Buat model `src/models/return.rs` dengan field `id: i64`, `order_id: i64`, `product_id: i64`, `quantity: i64`, `reason: String`, `user_id: Option<u64>`, dan `created_at: Timestamp`. Re-export model tersebut dari `src/models/mod.rs`. Model `Return` harus mengikuti nama tabel dan kolom yang dipilih. Jika nama model atau tabel berbeda, konsistenkan migration, model, handler, seeder, dan test. Jangan menggunakan nama `OrderReturn` pada satu file dan `Return` pada file lain tanpa pemetaan yang jelas.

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

Contoh pola update model (letakkan di dalam closure transaksi setelah order dibaca ulang):

```rust
update!(order {
    status: "cancelled",
    cancelled_at: Some(laravel::now()),
    cancel_reason: Some(reason),
})
.await?;
```

Jangan hanya mengubah status di luar transaksi lalu mengembalikan stok sesudahnya. Kedua operasi tersebut harus berhasil atau gagal bersama-sama.

### Idempotensi

Permintaan cancel dapat terkirim dua kali karena double-click, retry jaringan, atau refresh. Pastikan hanya transisi dari `pending` ke `cancelled` yang mengembalikan stok. Jika status sudah `cancelled`, request berikutnya harus ditolak atau mengembalikan hasil idempoten tanpa menambah stok lagi.

Validasi status sebelum transaksi saja belum cukup untuk menghadapi dua request bersamaan. Periksa kembali status di dalam transaksi dan gunakan mekanisme locking/conditional update yang didukung database bila aplikasi menangani checkout/cancel secara konkuren.

## 📦 Aturan Retur

Retur berbeda dari pembatalan:

- Pembatalan mengembalikan stok etalase karena barang belum dikirim.
- Retur terjadi setelah barang diterima atau transaksi POS selesai.
- Barang retur masuk ke gudang untuk diperiksa; jangan langsung menambah stok etalase.

Sebelum mencatat retur:

1. Pastikan user memiliki role `admin` atau `kasir` sesuai kebijakan toko.
2. Pastikan order berstatus `completed` (POS) atau `delivered` (online).
3. Pastikan produk memang tercatat pada order tersebut.
4. Pastikan quantity retur lebih besar dari nol.
5. Pastikan jumlah retur kumulatif tidak melebihi jumlah yang dibeli.

Di dalam satu transaksi:

1. Buat record pada tabel `returns`.
2. Tambahkan quantity ke `stock_gudang`.
3. Buat `StockMovement` dengan tipe `return` dan tujuan `gudang`.

Jangan hanya membandingkan quantity retur baru dengan quantity pembelian. Hitung juga retur sebelumnya untuk produk dan order yang sama agar beberapa retur parsial tidak melampaui jumlah yang dibeli.

## 🔒 Transaksi Database

Gunakan API transaksi resmi Laravel Rust:

```rust
laravel::db::transaction(async |tx| {
    // Letakkan semua operasi database yang membentuk satu aksi bisnis
    // di dalam closure ini.
    //
    // Gunakan create!(...) untuk insert dan update!(...) untuk update.
    // Propagasikan error dengan ? agar transaksi dibatalkan.
    // Query model dan macro create!/update! di dalam closure ini
    // bergabung dengan transaksi aktif pada koneksi default.
    Ok(())
})
.await?;
```

Transaksi menerima closure async dengan parameter transaksi. Query model seperti `Order::find`, `OrderItem::query`, dan macro `create!`/`update!` pada koneksi default otomatis bergabung dengan transaksi aktif; parameter `_tx` tetap tersedia untuk query SQL yang secara eksplisit memakai transaksi. Jangan membuat helper dengan API spekulatif seperti `DB::transaction`.

Transaksi harus membungkus operasi database saja. Operasi session, redirect, pengiriman email, atau pemanggilan API eksternal dilakukan setelah commit atau melalui pola outbox/queue yang dirancang khusus.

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
- Retur berhasil menambah `stock_gudang`, bukan `stock_etalase`.
- Jika insert ledger gagal, perubahan status dan stok ikut rollback.
- Jika item kedua checkout gagal, order dan perubahan item pertama ikut rollback.

Rincian pola testing ada di [Bab 14](./14-testing.md).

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

 > **Batas implementasi:** bab ini belum menyediakan handler pembatalan dan retur end-to-end yang dapat langsung dikompilasi. Contoh update di atas hanya potongan operasi model; sebelum fitur dipakai, implementasikan handler lengkap, validasi kepemilikan, akumulasi retur, dan proteksi konkurensi sesuai database driver, lalu jalankan test integrasi Bab 14. Jangan menganggap daftar langkah bisnis sebagai source code siap produksi.
