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

Lindungi semua route laporan dengan `Authenticate` dan `require_role::require_role(&["manajer", "admin"])`. Jangan menggunakan role `basic`; role default aplikasi adalah `member`.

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
| Nilai stok gudang | `SUM(stock × harga biaya)` jika harga biaya tersedia |
| Nilai stok etalase | `SUM(stock_etalase × harga biaya)` jika harga biaya tersedia |
| Stok kritis | Produk yang jumlah stoknya di bawah ambang batas operasional |

**Penting:** field `price` pada model produk adalah harga jual, bukan otomatis harga pokok. Jangan menyebut perkalian stok dengan harga jual sebagai nilai persediaan akuntansi. Jika aplikasi membutuhkan nilai persediaan yang benar, tambahkan field biaya perolehan seperti `cost_price` dan definisikan kebijakan valuasi.

## 🧮 Query Agregasi

Agregasi dilakukan di database menggunakan query builder Laravel Rust. Buat file **src/http/handlers/manager_reports.rs** untuk helper query laporan ini. Letakkan import berikut satu kali di bagian paling atas file, lalu letakkan fungsi `sales_totals` dan `top_products` di bawahnya. Parameter `start_at` dan `end_at` harus sudah divalidasi dan berupa `laravel::time::Timestamp`.

~~~rust
use laravel::db::{self, col};
use laravel::time::Timestamp;
use serde::Serialize;
~~~

### Pendapatan dan jumlah order

```rust
use laravel::db::{self, col};
use laravel::time::Timestamp;
use serde::Serialize;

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

Tempatkan helper laporan \`sales_totals\` dan \`top_products\` pada **src/http/handlers/manager_reports.rs**. File ini berisi query/report helper; handler dashboard yang merender MiniJinja dapat memanggil fungsi-fungsi tersebut dan mengirim hasilnya melalui \`data!\`. Ekspor modul \`manager_reports\` satu kali pada \`src/http/handlers/mod.rs\`.

DTO hasil query harus mendukung dua hal: \`db::FromRow\` untuk pemetaan baris hasil database dan \`Serialize\` agar dapat dikirim ke view MiniJinja. Gunakan bentuk berikut:

~~~rust
#[derive(Debug, db::FromRow, Serialize)]
pub struct ProductSales {
    pub product_id: i64,
    pub product_name: String,
    pub quantity_sold: i64,
    pub gross_sales: i64,
}

pub async fn top_products(
    start_at: Timestamp,
    end_at: Timestamp,
) -> laravel::Result<Vec<ProductSales>> {
    db::table("order_items as oi")
        .join("orders as o", col("o.id").eq(col("oi.order_id")))
        .join("products as p", col("p.id").eq(col("oi.product_id")))
        .filter(
            (col("o.order_type").eq("pos") & col("o.status").eq("completed"))
                | (col("o.order_type").eq("online") & col("o.status").eq("delivered")),
        )
        .filter(
            col("o.created_at").ge(start_at)
                & col("o.created_at").lt(end_at),
        )
        .select((
            "oi.product_id",
            "p.name as product_name",
            col("oi.quantity").sum().alias("quantity_sold"),
            col("oi.subtotal").sum().alias("gross_sales"),
        ))
        .group_by(["oi.product_id", "p.name"])
        .order_by(col("quantity_sold").desc())
        .order_by(col("oi.product_id").asc())
        .limit(10)
        .get()
        .await
}
~~~

Beberapa hal yang perlu diperhatikan:

- Query hanya menghitung transaksi yang dianggap selesai oleh aturan aplikasi: POS dengan status \`completed\`, serta pesanan online dengan status \`delivered\`. Order online yang masih \`pending\` atau \`shipping\` tidak masuk ranking.
- Agregasi dikelompokkan berdasarkan \`oi.product_id\` dan nama produk saat ini dari tabel \`products\`. Dengan demikian, perubahan nama produk tidak memecah satu produk menjadi beberapa baris ranking hanya karena \`order_items.product_name\` menyimpan snapshot nama lama.
- \`quantity_sold\` adalah jumlah unit yang dibeli sebelum retur, sedangkan \`gross_sales\` adalah penjumlahan subtotal order item sebelum pengembalian dana. Bab 12 belum mengurangi retur karena tabel \`returns\` baru diperkenalkan pada Bab 13 dan mekanisme refund uang berada di luar cakupan tutorial.
- \`order_by(col("quantity_sold").desc())\` mengurutkan hasil dari unit terbanyak. Kolom ID menjadi pengurutan kedua agar urutan hasil konsisten ketika jumlah terjual sama.
- \`ProductSales\` dan seluruh field-nya dibuat publik karena tipe tersebut dikembalikan oleh helper publik dan digunakan oleh handler dashboard.


## 🕒 Rentang Waktu dan Timestamp

Jangan membandingkan kolom `Timestamp` dengan string tanggal seperti `"2026-12-24"` lalu mengasumsikan hasilnya mencakup seluruh hari. Rentang yang benar menggunakan batas awal inklusif dan batas akhir eksklusif:

- `start_at`: awal tanggal/periode.
- `end_at`: awal hari setelah tanggal/periode berakhir.
- Filter: `created_at >= start_at AND created_at < end_at`.

Konversikan input tanggal yang telah divalidasi menjadi tipe `Timestamp` yang digunakan model. Gunakan zona waktu bisnis yang ditetapkan aplikasi, lalu konversikan secara konsisten ke penyimpanan database. Jangan menambahkan dependency `chrono` atau memanggil method tanggal yang belum diverifikasi pada versi dependency yang dipakai skeleton.

## 📦 Laporan Stok

Laporan stok menampilkan setidaknya:

- SKU dan nama produk.
- `stock` — saldo gudang (tampilkan dengan label "Stok Gudang").
- `stock_etalase` — saldo etalase yang siap dijual.
- Ambang stok minimum.
- Status normal/kritis.

Jangan mencampur stok gudang dan stok etalase. Pada model `Product`, gunakan `stock` untuk gudang dan `stock_etalase` untuk etalase. Kasir hanya menjual dari etalase; petugas gudang mengisi etalase melalui perpindahan stok yang tercatat di `stock_movements`.

Ambang stok kritis sebaiknya berasal dari konfigurasi atau field produk, bukan angka yang ditanam permanen di handler. Validasi bahwa ambang tidak negatif.

## 🧭 Route dan View

Pisahkan handler dashboard dan laporan jika file mulai terlalu besar. Rute yang disarankan:

- `GET /manajer` — ringkasan.
- `GET /manajer/laporan/penjualan` — laporan pendapatan.
- `GET /manajer/laporan/produk-terlaris` — ranking produk.
- `GET /manajer/laporan/stok` — persediaan.

Kirim hanya data yang diperlukan template. Terapkan pagination atau batas hasil pada tabel laporan; jangan mengambil seluruh riwayat transaksi tanpa batas. Filter tanggal dan limit harus divalidasi sebelum digunakan pada query.

**Urutan implementasi handler:** daftar URL di atas adalah rancangan endpoint, bukan potongan route yang siap didaftarkan. `sales_totals` dan `top_products` pada bagian sebelumnya baru merupakan helper/query laporan, belum menjadi HTTP handler untuk merender dashboard. Buat file handler dashboard/laporan, definisikan fungsi-fungsi HTTP yang menyiapkan data view, lalu ekspor modulnya pada `src/http/handlers/mod.rs`. Baru setelah seluruh handler dan modul tersedia, buat route domain pada `src/routes/web/manager.rs`, lalu tambahkan deklarasi `mod manager;` dan pemanggilan `manager::routes(route);` pada aggregator `src/routes/web.rs`. Jangan menulis referensi seperti `manager_dashboard::show` sebelum fungsi tersebut benar-benar dibuat. Pastikan modul baru tersebut dipanggil di dalam group `share_context` yang sudah ada, dan fallback tetap berada di bagian paling akhir aggregator.

### Contoh view dashboard manajer

Buat `resources/views/manager/index.html`. Contoh berikut mengasumsikan handler mengirim variabel agregat yang disebutkan di Bab ini. Sesuaikan nama field dengan struct hasil query yang benar-benar digunakan:

~~~html
{% extends "layouts.app" %}

{% block content %}
<div class="mb-8 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
    <div>
        <p class="text-sm font-semibold uppercase tracking-wider text-primary">Business overview</p>
        <h1 class="mt-1 text-3xl font-bold">{{ title }}</h1>
        <p class="mt-2 text-sm text-base-content/60">Pantau performa penjualan dan kondisi persediaan.</p>
    </div>
    <span class="badge badge-outline">Periode berjalan</span>
</div>

<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
    <div class="stat rounded-box border border-base-300 bg-base-100 shadow-sm">
        <div class="stat-title">Pendapatan hari ini</div>
        <div class="stat-value text-primary">{{ today_revenue|idr }}</div>
        <div class="stat-desc">Transaksi sesuai definisi pendapatan</div>
    </div>
    <div class="stat rounded-box border border-base-300 bg-base-100 shadow-sm">
        <div class="stat-title">Order hari ini</div>
        <div class="stat-value">{{ today_order_count }}</div>
        <div class="stat-desc">Jumlah order yang dihitung</div>
    </div>
    <div class="stat rounded-box border border-base-300 bg-base-100 shadow-sm">
        <div class="stat-title">Pendapatan POS</div>
        <div class="stat-value">{{ pos_revenue|idr }}</div>
        <div class="stat-desc">Penjualan langsung</div>
    </div>
    <div class="stat rounded-box border border-base-300 bg-base-100 shadow-sm">
        <div class="stat-title">Pendapatan online</div>
        <div class="stat-value">{{ online_revenue|idr }}</div>
        <div class="stat-desc">Pesanan yang memenuhi status</div>
    </div>
</div>

<section class="mt-8 grid gap-6 xl:grid-cols-2">
    <div class="card card-border bg-base-100 shadow-sm">
        <div class="card-body">
            <h2 class="card-title">Produk terlaris</h2>
            <div class="overflow-x-auto">
                <table class="table table-zebra">
                    <thead><tr><th>Produk</th><th>Unit dibeli</th><th>Penjualan bruto</th></tr></thead>
                    <tbody>
                        {% for product in top_products %}
                        <tr>
                            <td class="font-medium">{{ product.product_name }}</td>
                            <td>{{ product.quantity_sold }}</td>
                            <td>{{ product.gross_sales|idr }}</td>
                        </tr>
                        {% else %}
                        <tr><td colspan="3" class="py-8 text-center text-base-content/60">Belum ada data penjualan.</td></tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <div class="card card-border bg-base-100 shadow-sm">
        <div class="card-body">
            <h2 class="card-title">Kondisi stok</h2>
            <div class="flex items-center justify-between rounded-box bg-base-200 p-4">
                <span class="text-sm text-base-content/70">Produk dengan stok kritis</span>
                <span class="badge badge-warning badge-lg">{{ critical_stock_count }}</span>
            </div>
            <a class="btn btn-outline btn-sm mt-2" href="/manajer/laporan/stok">Lihat laporan stok</a>
        </div>
    </div>
</section>
{% endblock %}
~~~

Variabel `today_revenue`, `today_order_count`, `pos_revenue`, `online_revenue`, `top_products`, dan `critical_stock_count` adalah kontrak data contoh yang harus disediakan handler. Setiap item pada `top_products` menggunakan DTO `ProductSales` dari bagian Query Agregasi; jumlah unit dan penjualan yang ditampilkan adalah nilai bruto sebelum retur/refund. Jangan mengirim angka dummy ke dashboard produksi. Pastikan route pada tautan riwayat stok memang telah didaftarkan dan hanya dapat diakses role yang sesuai. Komponen `stat`, `table`, `badge`, dan `card` hanya mempresentasikan data; ia tidak melakukan agregasi.

## 🧯 Catatan Jebakan

- **Semua angka nol** — pastikan data transaksi tersedia dan status transaksi masuk ke definisi laporan.
- **Pendapatan online tidak cocok** — tetapkan apakah pendapatan dihitung saat order dibuat, saat dikirim, atau saat pembayaran diterima.
- **Tanggal akhir tidak ikut dihitung** — gunakan batas akhir eksklusif, bukan string tanggal yang ambigu.
- **Dashboard lambat** — agregasikan di database, batasi hasil, dan pertimbangkan index untuk `created_at`, `type`, `status`, serta foreign key yang sering dipakai.
- **Nilai stok salah disebut nilai persediaan** — gunakan harga pokok, bukan harga jual.
- **Manajer bisa mengubah data** — pastikan route laporan hanya menyediakan operasi baca.

## ✅ Ringkasan Bab 12

Dashboard manajer menyajikan pendapatan, jumlah order, produk terlaris, dan kondisi stok. Agregasi dilakukan sedekat mungkin dengan database, rentang waktu menggunakan tipe timestamp yang benar, dan definisi pendapatan harus konsisten dengan status pembayaran/transaksi.


