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

Agregasi laporan sebaiknya dikerjakan di database, bukan dengan mengambil seluruh order dan menjumlahkannya di memori aplikasi. Contoh SQL berikut menjelaskan hasil yang dibutuhkan; implementasikan melalui query builder atau raw-query API yang benar-benar tersedia pada versi dependency proyek.

Total transaksi POS yang selesai pada rentang waktu:

```sql
SELECT COALESCE(SUM(total), 0) AS revenue,
       COUNT(*) AS order_count
FROM orders
WHERE order_type = 'pos'
  AND status = 'completed'
  AND created_at >= :start_at
  AND created_at < :end_at;
```

Pendapatan online yang sudah diterima:

```sql
SELECT COALESCE(SUM(total), 0) AS revenue,
       COUNT(*) AS order_count
FROM orders
WHERE order_type = 'online'
  AND status = 'delivered'
  AND created_at >= :start_at
  AND created_at < :end_at;
```

Produk terlaris:

```sql
SELECT oi.product_id,
       oi.product_name,
       SUM(oi.quantity) AS quantity_sold,
       SUM(oi.subtotal) AS gross_sales
FROM order_items AS oi
JOIN orders AS o ON o.id = oi.order_id
WHERE o.status IN ('completed', 'delivered')
  AND o.created_at >= :start_at
  AND o.created_at < :end_at
GROUP BY oi.product_id, oi.product_name
ORDER BY quantity_sold DESC
LIMIT :limit;
```

Pastikan definisi pendapatan konsisten dengan proses bisnis. Jika status `delivered` belum berarti pembayaran diterima, tambahkan status pembayaran terpisah daripada menganggap pengiriman sama dengan pembayaran.

## 🕒 Rentang Waktu dan Timestamp

Jangan membandingkan kolom `Timestamp` dengan string tanggal seperti `"2026-12-24"` lalu mengasumsikan hasilnya mencakup seluruh hari. Rentang yang benar menggunakan batas awal inklusif dan batas akhir eksklusif:

- `start_at`: awal tanggal/periode.
- `end_at`: awal hari setelah tanggal/periode berakhir.
- Filter: `created_at >= start_at AND created_at < end_at`.

Konversikan input tanggal yang telah divalidasi menjadi tipe `Timestamp` yang digunakan model. Gunakan zona waktu bisnis yang ditetapkan aplikasi, lalu konversikan secara konsisten ke penyimpanan database. Jangan menambahkan dependency `chrono` atau memanggil `Timestamp::format/year/month` sebelum memeriksa API dan dependency yang benar-benar dipakai oleh skeleton.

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

> **Catatan implementasi:** SQL di bab ini adalah spesifikasi hasil query, bukan klaim tentang nama API raw-query Laravel Rust. Hubungkan SQL tersebut ke query API resmi yang tersedia pada dependency proyek, lalu verifikasi dengan `cargo check` dan data uji.
