# Bab 12 — Laporan & Dashboard Manajer

###### [← Sebelumnya: 11 — Pesanan Online & Kurir](./11-pesanan-online-kurir.md) | [Daftar Isi](./README.md) | [Lanjut ke 13: Pembatalan, Retur, & Transaksi Database →](./13-pembatalan-retur-transaksi.md)

---

## 🎯 Konteks

Bab sebelumnya sudah mencatat transaksi POS, pesanan online, dan pergerakan stok. Bab ini mengubah data tersebut menjadi informasi untuk pengambilan keputusan: pendapatan, jumlah order, produk terlaris, nilai persediaan, dan stok yang perlu diisi ulang.

Dashboard hanya membaca data. Route laporan harus dilindungi oleh autentikasi dan role yang sesuai.

## 👥 Role Manajer

Tambahkan role `manajer` pada seeder pengembangan dengan pola pembuatan model yang digunakan pada Bab 6. Jangan menghapus seluruh tabel user untuk menambahkan akun baru. Seeder yang aman harus dapat dijalankan ulang atau setidaknya mendeteksi akun yang sudah ada.

Gunakan role string yang konsisten:

- `admin` — administrasi sistem.
- `manajer` — membaca laporan bisnis.
- `kasir`, `gudang`, `penata_barang`, `kurir`, dan `member` — sesuai tanggung jawab masing-masing.

Lindungi semua route laporan dengan `Authenticate` dan `require_role(&["manajer", "admin"])`. Jangan menggunakan role `basic`; role default aplikasi adalah `member`.

## 📊 KPI Dashboard

Dashboard dapat menampilkan metrik berikut:

| Metrik | Definisi |
|---|---|
| Pendapatan hari ini | Jumlah total order yang memenuhi definisi transaksi selesai pada tanggal lokal hari ini |
| Pendapatan 7 hari | Total transaksi selesai dalam rentang tujuh hari terakhir |
| Pendapatan bulan berjalan | Total transaksi selesai sejak awal bulan |
| Jumlah order | Banyaknya order sesuai filter periode dan status |
| Pendapatan POS | Total transaksi dengan `order_type = 'pos'` |
| Pendapatan online | Total transaksi online sesuai aturan status pembayaran |
| Nilai stok gudang | `SUM(stock_gudang × harga biaya)` jika harga biaya tersedia |
| Nilai stok etalase | `SUM(stock_etalase × harga biaya)` jika harga biaya tersedia |
| Stok kritis | Produk yang jumlah stoknya di bawah ambang batas operasional |

**Penting:** field `price` pada model produk adalah harga jual, bukan otomatis harga pokok. Jangan menyebut perkalian stok dengan harga jual sebagai nilai persediaan akuntansi. Jika aplikasi membutuhkan nilai persediaan yang benar, tambahkan field biaya perolehan seperti `cost_price` dan definisikan kebijakan valuasi.

## 🧮 Query Agregasi

Agregasi dilakukan di database menggunakan query builder Laravel Rust. Contoh berikut dapat ditempatkan pada handler atau service laporan. Parameter `start_at` dan `end_at` harus sudah divalidasi dan berupa `laravel::time::Timestamp`.

### Pendapatan dan jumlah order

```rust
use laravel::db::{self, col};
use laravel::time::Timestamp;

pub async fn sales_totals(
    start_at: Timestamp,
    end_at: Timestamp,
) -> laravel::Result<(Option<i64>, u64, Option<i64>, u64)> {
    let pos = db::table("orders")
        .filter(
            col("order_type").eq("pos")
                & col("status").eq("completed")
                & col("created_at").ge(start_at.clone())
                & col("created_at").lt(end_at.clone()),
        );

    let pos_revenue: Option<i64> = pos.sum("total").await?;
    let pos_count: u64 = pos.count().await?;

    let online = db::table("orders")
        .filter(
            col("order_type").eq("online")
                & col("status").eq("delivered")
                & col("created_at").ge(start_at)
                & col("created_at").lt(end_at),
        );

    let online_revenue: Option<i64> = online.sum("total").await?;
    let online_count: u64 = online.count().await?;

    Ok((pos_revenue, pos_count, online_revenue, online_count))
}
```

Query builder dapat menjalankan agregat `sum` dan `count` tanpa mengambil seluruh baris ke memori. `sum` mengembalikan `Option<i64>`; gunakan `unwrap_or(0)` hanya ketika menampilkan angka nol untuk periode tanpa transaksi.

Contoh ini menetapkan pendapatan POS pada status `completed` dan pendapatan online pada status `delivered`, dengan asumsi COD dibayarkan ketika barang diterima. Jika metode pembayaran lain ditambahkan, gunakan kolom/status pembayaran tersendiri dan ubah definisi laporan.

### Produk terlaris

```rust
use laravel::db::{self, col};

#[derive(db::FromRow)]
struct ProductSales {
    product_id: i64,
    product_name: String,
    quantity_sold: i64,
    gross_sales: i64,
}

pub async fn top_products(
    start_at: laravel::time::Timestamp,
    end_at: laravel::time::Timestamp,
) -> laravel::Result<Vec<ProductSales>> {
    db::table("order_items as oi")
        .join("orders as o", col("o.id").eq(col("oi.order_id")))
        .select((
            "oi.product_id",
            "oi.product_name",
            col("oi.quantity").sum().alias("quantity_sold"),
            col("oi.subtotal").sum().alias("gross_sales"),
        ))
        .filter(
            (col("o.status").eq("completed") | col("o.status").eq("delivered"))
                & col("o.created_at").ge(start_at)
                & col("o.created_at").lt(end_at),
        )
        .group_by(["oi.product_id", "oi.product_name"])
        .order_by(col("quantity_sold").desc())
        .limit(10)
        .get()
        .await
}
```

Field `order_type` pada tabel `orders` dibuat di Bab 9. Query produk terlaris menggabungkan `order_items` dengan `orders`, lalu mengelompokkan berdasarkan produk dan mengurutkan jumlah terjual.

## 🕒 Rentang Waktu dan Timestamp

Jangan membandingkan kolom `Timestamp` dengan string tanggal seperti `"2026-12-24"` lalu mengasumsikan hasilnya mencakup seluruh hari. Rentang yang benar menggunakan batas awal inklusif dan batas akhir eksklusif:

- `start_at`: awal tanggal/periode.
- `end_at`: awal hari setelah tanggal/periode berakhir.
- Filter: `created_at >= start_at AND created_at < end_at`.

Konversikan input tanggal yang telah divalidasi menjadi tipe `Timestamp` yang digunakan model. Gunakan zona waktu bisnis yang ditetapkan aplikasi, lalu konversikan secara konsisten ke penyimpanan database. Jangan menambahkan dependency `chrono` atau memanggil method tanggal yang belum diverifikasi pada versi dependency yang dipakai skeleton.

## 📦 Laporan Stok

Laporan stok menampilkan setidaknya:

- SKU dan nama produk.
- `stock_gudang`.
- `stock_etalase`.
- Ambang stok minimum.
- Status normal/kritis.

Jangan mencampur stok gudang dan stok etalase. Kasir hanya menjual dari etalase; petugas gudang mengisi etalase melalui perpindahan stok yang tercatat di `stock_movements`.

Ambang stok kritis sebaiknya berasal dari konfigurasi atau field produk, bukan angka yang ditanam permanen di handler. Validasi bahwa ambang tidak negatif.

## 🧭 Route dan View

Pisahkan handler dashboard dan laporan jika file mulai terlalu besar. Rute yang disarankan:

- `GET /manajer` — ringkasan.
- `GET /manajer/laporan/penjualan` — laporan pendapatan.
- `GET /manajer/laporan/produk-terlaris` — ranking produk.
- `GET /manajer/laporan/stok` — persediaan.

Kirim hanya data yang diperlukan template. Terapkan pagination atau batas hasil pada tabel laporan; jangan mengambil seluruh riwayat transaksi tanpa batas. Filter tanggal dan limit harus divalidasi sebelum digunakan pada query.

## 🧯 Catatan Jebakan

- **Semua angka nol** — pastikan data transaksi tersedia dan status transaksi masuk ke definisi laporan.
- **Pendapatan online tidak cocok** — tetapkan apakah pendapatan dihitung saat order dibuat, saat dikirim, atau saat pembayaran diterima.
- **Tanggal akhir tidak ikut dihitung** — gunakan batas akhir eksklusif, bukan string tanggal yang ambigu.
- **Dashboard lambat** — agregasikan di database, batasi hasil, dan pertimbangkan index untuk `created_at`, `type`, `status`, serta foreign key yang sering dipakai.
- **Nilai stok salah disebut nilai persediaan** — gunakan harga pokok, bukan harga jual.
- **Manajer bisa mengubah data** — pastikan route laporan hanya menyediakan operasi baca.

## ✅ Ringkasan Bab 12

Dashboard manajer menyajikan pendapatan, jumlah order, produk terlaris, dan kondisi stok. Agregasi dilakukan sedekat mungkin dengan database, rentang waktu menggunakan tipe timestamp yang benar, dan definisi pendapatan harus konsisten dengan status pembayaran/transaksi.


