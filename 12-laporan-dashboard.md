# Bab 12 — Laporan & Dashboard Manajer
###### [← Sebelumnya: 11 — Pesanan Online & Kurir](./11-pesanan-online-kurir.md) | [Daftar Isi](./README.md) | [Lanjut ke 13: Pembatalan, Retur, & Transaksi Database →](./13-pembatalan-retur-transaksi.md)

---

## 🎯 Konteks

Di Bab 1–11, semua data sudah tercatat: produk, order POS, order online, pergerakan stok, pengiriman. Tapi data yang tercatat **belum menjadi informasi**. Manajer yang ingin tahu "berapa penjualan minggu ini?" harus membuka database dan menulis SQL sendiri. Itu tidak bisa dipakai.

Bab ini mengubah data menjadi **informasi** — angka-angka yang menjawab pertanyaan bisnis nyata:

- Berapa total penjualan hari ini? Minggu ini? Bulan ini?
- Produk apa yang paling laku?
- Berapa pendapatan dari kasir (POS) vs dari pesanan online?
- Berapa nilai stok yang ada di gudang dan etalase?
- Apakah ada produk yang stoknya kritis?

Setelah bab ini selesai:

- Dashboard manajer di `/manajer` menampilkan ringkasan angka penting dalam satu layar.
- Halaman `/manajer/laporan/penjualan` menampilkan laporan penjualan dengan filter periode.
- Halaman `/manajer/laporan/produk-terlaris` menampilkan ranking produk.
- Halaman `/manajer/laporan/stok` menampilkan kondisi stok terkini.
- Semua laporan dilindungi `require_role(&["manajer"])`.

Yang **belum** dilakukan di bab ini:

- **Grafik/chart** — laporan berupa tabel dan angka. Grafik butuh library JavaScript (Chart.js, dsb.) dan tidak relevan untuk base.
- **Export PDF/Excel** — laporan hanya ditampilkan di web. Export dibahas sebagai lampiran atau bab tersendiri.
- **Perbandingan periode** — laporan menampilkan periode tertentu, belum ada "bandingkan dengan bulan lalu".
- **Role `manajer` baru** — role ini perlu ditambahkan ke seeder.

Fokus di sini adalah **membaca data yang sudah ada** — belum mengubah apa pun.

---

## 🧩 Peran Baru — Role `manajer`

Di Bab 6, manajer disebut dalam pembagian peran, tapi belum benar-benar ada sebagai role. Admin punya akses penuh, termasuk melihat laporan. Tapi di struktur toko yang matang, ada perbedaan:

- **Admin** — mengelola sistem (produk, user, konfigurasi).
- **Manajer** — membaca angka bisnis (penjualan, stok, performa).

Manajer tidak perlu bisa mengedit produk atau menghapus user — ia hanya perlu **melihat** angka. Memisahkan role ini membuat **least privilege** bekerja: manajer punya akses yang cukup untuk pekerjaannya, tidak lebih.

Tambahkan akun manajer ke `database/seeders/user_seeder.rs`:

```rust
// ... setelah kurir

// Manajer
let manajer = User {
    id: 0,
    name: "Manajer Toko".into(),
    email: "manajer@tokogrosir.test".into(),
    password: hash::make("password")?,
    role: "manajer".into(),
    created_at: now,
    updated_at: now,
};
manajer.save().await?;
```

Jalankan:

```bash
sqlite3 storage/app/database.sqlite "DELETE FROM users;"
laravel db:seed --class=UserSeeder
```

Sistem sekarang punya **delapan role**: `admin`, `manajer`, `editor`, `kasir`, `gudang`, `penata_barang`, `kurir`, dan `basic`.

---

## 🧱 Helper — Query Statistik

Sebelum masuk ke handler, beberapa query statistik akan dipakai di lebih dari satu tempat — dashboard dan laporan. Alih-alih menulis ulang query yang sama di beberapa handler, kita buat **modul helper** khusus untuk statistik.

Buat file `src/http/handlers/manajer/stats.rs` — atau lebih tepatnya, karena ini bukan handler (tidak menerima request), taruh di tempat yang lebih netral. Untuk base, kita taruh di `src/stats/mod.rs`:

### `src/stats/mod.rs`

```rust
pub mod orders;
pub mod products;
pub mod stock;
```

### `src/stats/orders.rs`

```rust
use laravel::prelude::*;

use crate::models::Order;

/// Total pendapatan untuk order yang dibuat dalam rentang tanggal tertentu.
/// `from` dan `to` dalam format "YYYY-MM-DD".
pub async fn revenue_between(
    from: &str,
    to: &str,
) -> laravel::Result<i64> {
    let orders = Order::query()
        .filter(Order::created_at.gte(from))
        .filter(Order::created_at.lte(to))
        .get()
        .await?;

    Ok(orders.iter().map(|o| o.total).sum())
}

/// Jumlah order dalam rentang tanggal.
pub async fn count_between(
    from: &str,
    to: &str,
) -> laravel::Result<usize> {
    let orders = Order::query()
        .filter(Order::created_at.gte(from))
        .filter(Order::created_at.lte(to))
        .get()
        .await?;

    Ok(orders.len())
}

/// Total pendapatan dari POS dalam rentang tanggal.
pub async fn pos_revenue_between(from: &str, to: &str) -> laravel::Result<i64> {
    let orders = Order::query()
        .filter(Order::r#type.eq("pos"))
        .filter(Order::created_at.gte(from))
        .filter(Order::created_at.lte(to))
        .get()
        .await?;

    Ok(orders.iter().map(|o| o.total).sum())
}

/// Total pendapatan dari order online dalam rentang tanggal.
pub async fn online_revenue_between(from: &str, to: &str) -> laravel::Result<i64> {
    let orders = Order::query()
        .filter(Order::r#type.eq("online"))
        .filter(Order::created_at.gte(from))
        .filter(Order::created_at.lte(to))
        .get()
        .await?;

    Ok(orders.iter().map(|o| o.total).sum())
}
```

### `src/stats/products.rs`

```rust
use laravel::prelude::*;

use crate::models::{Order, OrderItem, Product};

/// Produk terlaris dalam rentang tanggal.
/// Mengembalikan list (product_id, product_name, total_quantity, total_revenue),
/// diurutkan dari total_quantity terbanyak.
pub async fn best_sellers_between(
    from: &str,
    to: &str,
    limit: usize,
) -> laravel::Result<Vec<(i64, String, i64, i64)>> {
    // Ambil semua order dalam periode
    let orders = Order::query()
        .filter(Order::created_at.gte(from))
        .filter(Order::created_at.lte(to))
        .get()
        .await?;

    let order_ids: Vec<i64> = orders.iter().map(|o| o.id).collect();

    if order_ids.is_empty() {
        return Ok(Vec::new());
    }

    // Ambil semua order item untuk order-order tersebut
    let items = OrderItem::query()
        .get()
        .await?
        .into_iter()
        .filter(|item| order_ids.contains(&item.order_id))
        .collect::<Vec<_>>();

    // Aggregate per produk
    let mut aggregated: std::collections::HashMap<i64, (String, i64, i64)> =
        std::collections::HashMap::new();

    for item in items {
        let entry = aggregated
            .entry(item.product_id)
            .or_insert((item.product_name.clone(), 0, 0));
        entry.1 += item.quantity;
        entry.2 += item.subtotal;
    }

    // Sort berdasarkan quantity, ambil N teratas
    let mut result: Vec<(i64, String, i64, i64)> = aggregated
        .into_iter()
        .map(|(id, (name, qty, rev))| (id, name, qty, rev))
        .collect();

    result.sort_by(|a, b| b.2.cmp(&a.2));
    result.truncate(limit);

    Ok(result)
}
```

### `src/stats/stock.rs`

```rust
use laravel::prelude::*;

use crate::models::Product;

/// Total nilai stok (harga × jumlah) untuk lokasi tertentu ("gudang" atau "etalase").
pub async fn inventory_value(location: &str) -> laravel::Result<i64> {
    let products = Product::query().get().await?;

    Ok(products
        .iter()
        .map(|p| match location {
            "gudang" => p.price * p.stock_gudang,
            "etalase" => p.price * p.stock_etalase,
            _ => 0,
        })
        .sum())
}

/// Produk dengan stok etalase di bawah ambang tertentu.
pub async fn low_stock_etalase(threshold: i64) -> laravel::Result<Vec<Product>> {
    let products = Product::query()
        .filter(Product::published_at.is_not_null())
        .get()
        .await?;

    Ok(products
        .into_iter()
        .filter(|p| p.stock_etalase < threshold)
        .collect())
}
```

### Daftarkan modul `stats` di `src/lib.rs`

```rust
pub mod config;
pub mod models;
pub mod http;
pub mod routes;
pub mod stats;  // ← tambahkan ini
```

Beberapa hal yang perlu diperhatikan:

### 1. Kenapa modul terpisah, bukan di handler?

Karena fungsi-fungsi ini **bukan handler** — tidak menerima request, tidak mengembalikan view. Ini fungsi domain murni: menerima parameter, mengembalikan data. Menaruhnya di handler akan mencampuradukkan tanggung jawab.

Ini juga menghindari duplikasi: `revenue_between` dipakai di dashboard **dan** di laporan penjualan — kalau ditulis di handler dashboard, handler laporan harus menulis ulang.

### 2. Query di memori vs SQL aggregate

Perhatikan bahwa `best_sellers_between` dan `revenue_between` memuat **semua** order/item lalu menjumlahkan di Rust — bukan memakai `SELECT SUM(...)` di database. Untuk data kecil (puluhan order), ini **cukup**. Untuk data besar (ribuan order), ini **lambat** — seharusnya memakai SQL aggregate.

Alasannya: `laravel-rust` pada versi ini belum tentu punya builder untuk `SUM`/`GROUP BY` yang nyaman. Menggunakan query mentah (`schema.statement(...)`) atau builder lanjutan akan menambah kompleksitas. Untuk base dan skala toko grosir kecil, agregasi di memori sudah cukup.

Kalau nanti data tumbuh, **inilah titik** yang perlu dioptimalkan — tapi hanya **kalau** memang sudah jadi masalah. Jangan optimasi sebelum perlu.

### 3. Tipe return `Vec<(i64, String, i64, i64)>`

Tuple besar seperti ini (empat elemen) sudah mulai sulit dibaca. Untuk base, ini cukup — tapi saat kita memakainya di handler, akan lebih baik memetakan ke struct:

```rust
#[derive(Serialize)]
pub struct BestSellerRow {
    pub product_id: i64,
    pub product_name: String,
    pub total_quantity: i64,
    pub total_revenue: i64,
}
```

Ini akan dilakukan di handler `manajer` saat mengirim ke view. `stats::products::best_sellers_between` mengembalikan tuple — handler yang mengonversinya ke struct khusus view.

### 4. Filter tanggal dengan `.gte()` dan `.lte()`

`.gte(from)` adalah shorthand untuk `>=`, `.lte(to)` untuk `<=`. Ini bekerja dengan `Timestamp` juga, selama format string cocok — biasanya `"YYYY-MM-DD"` untuk tanggal tanpa waktu.

Kalau `created_at` adalah `Timestamp` penuh (dengan jam), `lte("2024-01-15")` akan mencocokkan hingga `2024-01-15 00:00:00` — tidak termasuk sisa hari itu. Untuk laporan **per hari**, kita bisa:

- Pakai `"2024-01-15 23:59:59"` di `to`.
- Atau filter **< tanggal berikutnya**: `Order::created_at.lt("2024-01-16")`.

Yang kedua lebih bersih — tidak perlu memikirkan batas atas jam. Untuk base, kita pakai `"YYYY-MM-DD"` sebagai batas atas `to` dan `"YYYY-MM-DD 23:59:59"` sebagai nilai yang diberikan handler.

---

## 🧩 Handler `manajer` — Dashboard

Buat file `src/http/handlers/manajer.rs`:

```rust
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

use crate::stats;

#[derive(Serialize)]
struct DashboardSummary {
    revenue_today: i64,
    revenue_week: i64,
    revenue_month: i64,
    orders_today: usize,
    orders_week: usize,
    orders_month: usize,
    pos_revenue_month: i64,
    online_revenue_month: i64,
    inventory_gudang_value: i64,
    inventory_etalase_value: i64,
    low_stock_count: usize,
}

pub async fn dashboard() -> laravel::Result<View> {
    let today = laravel::now().format("%Y-%m-%d");
    let month_start = format!(
        "{:04}-{:02}-01",
        laravel::now().year(),
        laravel::now().month()
    );
    // Untuk "week", kita ambil 7 hari terakhir — pendekatan sederhana
    let week_ago = (laravel::now() - chrono::Duration::days(7)).format("%Y-%m-%d");
    let today_end = format!("{} 23:59:59", today);
    let month_end = format!("{} 23:59:59", laravel::now().format("%Y-%m-%d"));
    let week_ago_end = format!("{} 23:59:59", today);

    let revenue_today = stats::orders::revenue_between(&today, &today_end).await?;
    let revenue_week = stats::orders::revenue_between(&week_ago, &week_ago_end).await?;
    let revenue_month = stats::orders::revenue_between(&month_start, &month_end).await?;

    let orders_today = stats::orders::count_between(&today, &today_end).await?;
    let orders_week = stats::orders::count_between(&week_ago, &week_ago_end).await?;
    let orders_month = stats::orders::count_between(&month_start, &month_end).await?;

    let pos_revenue_month = stats::orders::pos_revenue_between(&month_start, &month_end).await?;
    let online_revenue_month = stats::orders::online_revenue_between(&month_start, &month_end).await?;

    let inventory_gudang_value = stats::stock::inventory_value("gudang").await?;
    let inventory_etalase_value = stats::stock::inventory_value("etalase").await?;

    let low_stock = stats::stock::low_stock_etalase(5).await?;

    let summary = DashboardSummary {
        revenue_today,
        revenue_week,
        revenue_month,
        orders_today,
        orders_week,
        orders_month,
        pos_revenue_month,
        online_revenue_month,
        inventory_gudang_value,
        inventory_etalase_value,
        low_stock_count: low_stock.len(),
    };

    Ok(view("manajer.dashboard", data! {
        title => "Dashboard Manajer",
        summary,
    }))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `DashboardSummary` — satu struct untuk semua angka

Dashboard menampilkan banyak angka sekaligus. Alih-alih mengirim masing-masing angka sebagai field terpisah di `data!`, kita kumpulkan semuanya dalam satu struct `DashboardSummary`. Keuntungannya:

- Template mengakses `{{ summary.revenue_today }}` — jelas dari mana angkanya datang.
- Menambah angka baru berarti menambah field di struct — tidak perlu menambah key di `data!`.
- Struct ini **hanya untuk dashboard** — tidak dipakai di handler lain.

### 2. Tanggal — `format("%Y-%m-%d")`

`Timestamp::format` mengembalikan string sesuai format strftime. Untuk `created_at` yang merupakan `Timestamp` penuh, perbandingan dengan string `"2024-01-15"` akan bekerja untuk **tengah malam**, tapi tidak untuk jam setelahnya. Karena itu `today_end = format!("{} 23:59:59", today)`.

Untuk `month_start`, kita pakai tanggal 1 bulan ini dengan format `"YYYY-MM-01"`. Untuk `week_ago`, kita kurangi 7 hari dari sekarang.

### 3. `chrono::Duration::days(7)`

`Timestamp` di `laravel-rust` biasanya berbasis `chrono::DateTime<Utc>` atau serupa. `now() - Duration::days(7)` akan memundurkan waktu 7 hari. Kalau `Timestamp` tidak mendukung operasi ini, alternatifnya:

```rust
let week_ago_date = /* manual: format tanggal 7 hari lalu */;
```

Atau langsung pakai tanggal hari ini minus 7 melalui library tanggal. Cek API `Timestamp`.

### 4. `low_stock_etalase(5)` — ambang batas 5

Produk dengan `stock_etalase < 5` dianggap "stok kritis". Angka 5 adalah contoh — sesuaikan dengan kebijakan bisnis. Kalau ingin lebih fleksibel, ini bisa dijadikan query string di laporan (lihat laporan stok di bawah).

### 5. Tidak ada error handling khusus

Semua `?` diteruskan ke framework. Kalau query gagal, framework akan mengembalikan 500 dengan pesan error. Untuk dashboard, ini cukup — tidak perlu pesan ramah untuk kegagalan database.

---

## 🧩 Handler `manajer::laporan_penjualan`

Tambahkan ke `src/http/handlers/manajer.rs`:

```rust
use serde::Deserialize;

#[derive(Deserialize)]
pub struct PenjualanFilter {
    pub from: Option<String>,
    pub to: Option<String>,
}

#[derive(Serialize)]
struct PenjualanRow {
    order_number: String,
    r#type: String,
    status: String,
    total: i64,
    created_at: String,
}

pub async fn laporan_penjualan(
    Query(filter): Query<PenjualanFilter>,
) -> laravel::Result<View> {
    let today = laravel::now().format("%Y-%m-%d");
    let from = filter.from.unwrap_or_else(|| {
        // Default: 30 hari terakhir
        let month_ago = (laravel::now() - chrono::Duration::days(30)).format("%Y-%m-%d");
        month_ago
    });
    let to = filter.to.unwrap_or(today);

    let from_with_time = format!("{} 00:00:00", from);
    let to_with_time = format!("{} 23:59:59", to);

    let orders = laravel::models::Order::query()
        .filter(laravel::models::Order::created_at.gte(&from_with_time))
        .filter(laravel::models::Order::created_at.lte(&to_with_time))
        .order_by(laravel::models::Order::id.desc())
        .get()
        .await?;

    let total_revenue: i64 = orders.iter().map(|o| o.total).sum();

    let rows: Vec<PenjualanRow> = orders
        .into_iter()
        .map(|o| PenjualanRow {
            order_number: o.order_number,
            r#type: o.r#type,
            status: o.status,
            total: o.total,
            created_at: o.created_at.format("%Y-%m-%d %H:%M"),
        })
        .collect();

    Ok(view("manajer.laporan_penjualan", data! {
        title => "Laporan Penjualan",
        orders => rows,
        total_revenue,
        from,
        to,
    }))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `PenjualanFilter` — filter tanggal dari query string

Filter periode memakai query string: `/manajer/laporan/penjualan?from=2024-01-01&to=2024-01-31`. Keduanya `Option<String>` — kalau tidak ada di URL, defaultnya 30 hari terakhir.

Ini konsisten dengan pola di Bab 4 — `Query<T>` untuk input dari query string.

### 2. `filter.from.unwrap_or_else(...)` — default 30 hari terakhir

Kalau `from` tidak ada, otomatis pakai 30 hari lalu. Kalau `to` tidak ada, pakai hari ini. Ini memberi default yang masuk akal — membuka laporan tanpa parameter langsung menampilkan bulan terakhir.

`unwrap_or_else` menerima closure — dipakai saat default butuh komputasi (menghitung tanggal). Untuk default yang statis (seperti `"1"`), `unwrap_or` lebih sederhana.

### 3. `from_with_time` dan `to_with_time` — batas hari penuh

`from = "2024-01-01"` → `from_with_time = "2024-01-01 00:00:00"`.
`to = "2024-01-31"` → `to_with_time = "2024-01-31 23:59:59"`.

Ini memastikan seluruh hari terakhir ikut terhitung — bukan hanya sampai tengah malam.

### 4. `PenjualanRow` — `created_at` sudah diformat

Seperti di Bab 10, `created_at` diformat jadi string sebelum dikirim ke view. Lebih enak dibaca di tabel.

### 5. Import `Order` — kalau `laravel::models::Order` tidak valid

Kode di atas mengasumsikan `Order` bisa diakses lewat `laravel::models::Order` — **ini salah**. `Order` ada di `crate::models::Order`. Perbaiki:

```rust
use crate::models::Order;
```

lalu semua referensi jadi `Order::...` bukan `laravel::models::Order::...`.

Ini jenis error yang mudah terlewat karena penulisan mirip.

---

## 🧩 Handler `manajer::laporan_produk_terlaris`

Tambahkan ke `src/http/handlers/manajer.rs`:

```rust
#[derive(Deserialize)]
pub struct ProdukTerlarisFilter {
    pub from: Option<String>,
    pub to: Option<String>,
    pub limit: Option<usize>,
}

#[derive(Serialize)]
struct ProdukTerlarisRow {
    product_id: i64,
    product_name: String,
    total_quantity: i64,
    total_revenue: i64,
}

pub async fn laporan_produk_terlaris(
    Query(filter): Query<ProdukTerlarisFilter>,
) -> laravel::Result<View> {
    let today = laravel::now().format("%Y-%m-%d");
    let from = filter.from.unwrap_or_else(|| {
        (laravel::now() - chrono::Duration::days(30)).format("%Y-%m-%d")
    });
    let to = filter.to.unwrap_or(today);
    let limit = filter.limit.unwrap_or(10).min(50);

    let from_with_time = format!("{} 00:00:00", from);
    let to_with_time = format!("{} 23:59:59", to);

    let best_sellers = stats::products::best_sellers_between(
        &from_with_time,
        &to_with_time,
        limit,
    )
    .await?;

    let rows: Vec<ProdukTerlarisRow> = best_sellers
        .into_iter()
        .map(|(id, name, qty, rev)| ProdukTerlarisRow {
            product_id: id,
            product_name: name,
            total_quantity: qty,
            total_revenue: rev,
        })
        .collect();

    Ok(view("manajer.laporan_produk_terlaris", data! {
        title => "Produk Terlaris",
        products => rows,
        from,
        to,
        limit,
    }))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `limit.min(50)` — batas atas

`filter.limit.unwrap_or(10).min(50)` — default 10, tapi tidak boleh lebih dari 50. Ini mencegah someone meminta `?limit=1000000` dan membanjiri halaman.

Sama seperti `.max(1)` pada pagination di Bab 4 — **validasi nilai dari query string**.

### 2. Struct terpisah untuk filter

`ProdukTerlarisFilter` berbeda dari `PenjualanFilter` — bedanya ada field `limit`. Bisa saja satu struct dengan semua field, tapi memisahkan keduanya lebih jelas: **setiap laporan punya filter sendiri**.

### 3. Konversi tuple → struct

`stats::products::best_sellers_between` mengembalikan `Vec<(i64, String, i64, i64)>` — tuple besar. Handler mengonversinya ke `ProdukTerlarisRow` — struct yang lebih jelas. Template mengakses `{{ p.product_name }}`, bukan `{{ p.1 }}`.

Ini pola yang baik: **fungsi domain boleh mengembalikan tuple**, tapi **view selalu menerima struct yang jelas**.

---

## 🧩 Handler `manajer::laporan_stok`

Tambahkan ke `src/http/handlers/manajer.rs`:

```rust
#[derive(Deserialize)]
pub struct StokFilter {
    pub threshold: Option<i64>,
}

#[derive(Serialize)]
struct StokRow {
    id: i64,
    sku: String,
    name: String,
    category: Option<String>,
    stock_gudang: i64,
    stock_etalase: i64,
    total_stock: i64,
    is_critical: bool,
}

pub async fn laporan_stok(
    Query(filter): Query<StokFilter>,
) -> laravel::Result<View> {
    let threshold = filter.threshold.unwrap_or(5).max(0);

    let products = crate::models::Product::query()
        .order_by(crate::models::Product::stock_etalase.asc())
        .get()
        .await?;

    let rows: Vec<StokRow> = products
        .into_iter()
        .map(|p| StokRow {
            id: p.id,
            sku: p.sku,
            name: p.name,
            category: p.category,
            stock_gudang: p.stock_gudang,
            stock_etalase: p.stock_etalase,
            total_stock: p.stock_gudang + p.stock_etalase,
            is_critical: p.stock_etalase < threshold,
        })
        .collect();

    Ok(view("manajer.laporan_stok", data! {
        title => "Laporan Stok",
        products => rows,
        threshold,
    }))
}
```

Beberapa hal yang perlu diperhatikan:

### 1. `is_critical` — boolean berdasarkan ambang batas

Setiap baris membawa `is_critical` — true kalau `stock_etalase < threshold`. Template bisa menampilkan warna merah untuk produk kritis — tanpa perlu menghitung ulang di template.

### 2. `threshold.max(0)` — pengaman

Kalau ada yang mengirim `?threshold=-1`, `max(0)` membuatnya 0. Semua produk dengan `stock_etalase < 0` (yang tidak mungkin) dianggap kritis — tidak ada yang benar-benar kritis. Ini **fail-safe**.

### 3. `order_by(stock_etalase.asc())` — urut dari yang paling sedikit

Produk dengan stok etalase paling sedikit muncul di atas — yang paling perlu perhatian manajer.

### 4. `total_stock` — dihitung di handler

`total_stock = stock_gudang + stock_etalase` — dihitung saat membuat `StokRow`, bukan di template. Ini mencegah template menghitung `{{ p.stock_gudang + p.stock_etalase }}` di setiap baris — meski MiniJinja bisa.

Lebih penting: **`is_critical` juga ditentukan di handler**. Template hanya menampilkan warna — tidak memutuskan sendiri apa yang kritis.

---

## 🧩 Daftarkan Handler di `src/http/handlers/mod.rs`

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
pub mod manajer;
pub mod pesanan;
pub mod products;
pub mod published_products;
pub mod register;
pub mod stock_history;
```

---

## 🎨 View — `resources/views/manajer/dashboard.html`

Buat file `resources/views/manajer/dashboard.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<div class="grid grid-cols-1 gap-4 md:grid-cols-3">
    <div class="rounded-lg border bg-white p-4">
        <p class="text-xs uppercase text-slate-500">Pendapatan Hari Ini</p>
        <p class="mt-2 text-2xl font-bold">Rp {{ summary.revenue_today }}</p>
        <p class="mt-1 text-xs text-slate-500">{{ summary.orders_today }} order</p>
    </div>
    <div class="rounded-lg border bg-white p-4">
        <p class="text-xs uppercase text-slate-500">7 Hari Terakhir</p>
        <p class="mt-2 text-2xl font-bold">Rp {{ summary.revenue_week }}</p>
        <p class="mt-1 text-xs text-slate-500">{{ summary.orders_week }} order</p>
    </div>
    <div class="rounded-lg border bg-white p-4">
        <p class="text-xs uppercase text-slate-500">Bulan Ini</p>
        <p class="mt-2 text-2xl font-bold">Rp {{ summary.revenue_month }}</p>
        <p class="mt-1 text-xs text-slate-500">{{ summary.orders_month }} order</p>
    </div>
</div>

<div class="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
    <div class="rounded-lg border bg-white p-4">
        <p class="text-xs uppercase text-slate-500">Pendapatan Bulan Ini — POS vs Online</p>
        <div class="mt-3 space-y-2">
            <div class="flex justify-between">
                <span class="text-sm">Kasir (POS)</span>
                <span class="font-semibold">Rp {{ summary.pos_revenue_month }}</span>
            </div>
            <div class="flex justify-between">
                <span class="text-sm">Online</span>
                <span class="font-semibold">Rp {{ summary.online_revenue_month }}</span>
            </div>
        </div>
    </div>
    <div class="rounded-lg border bg-white p-4">
        <p class="text-xs uppercase text-slate-500">Nilai Stok</p>
        <div class="mt-3 space-y-2">
            <div class="flex justify-between">
                <span class="text-sm">Gudang</span>
                <span class="font-semibold">Rp {{ summary.inventory_gudang_value }}</span>
            </div>
            <div class="flex justify-between">
                <span class="text-sm">Etalase</span>
                <span class="font-semibold">Rp {{ summary.inventory_etalase_value }}</span>
            </div>
        </div>
    </div>
</div>

{% if summary.low_stock_count > 0 %}
<div class="mt-6 rounded-lg border border-red-300 bg-red-50 p-4">
    <p class="text-sm text-red-700">
        <strong>{{ summary.low_stock_count }} produk</strong> memiliki stok etalase kritis (di bawah 5).
        <a href="/manajer/laporan/stok" class="underline">Lihat detail →</a>
    </p>
</div>
{% endif %}

<div class="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3">
    <a href="/manajer/laporan/penjualan"
       class="block rounded-lg border bg-white p-4 hover:border-slate-400 transition-colors">
        <h3 class="font-semibold">Laporan Penjualan</h3>
        <p class="mt-1 text-xs text-slate-500">Daftar transaksi dengan filter periode</p>
    </a>
    <a href="/manajer/laporan/produk-terlaris"
       class="block rounded-lg border bg-white p-4 hover:border-slate-400 transition-colors">
        <h3 class="font-semibold">Produk Terlaris</h3>
        <p class="mt-1 text-xs text-slate-500">Ranking produk berdasarkan kuantitas</p>
    </a>
    <a href="/manajer/laporan/stok"
       class="block rounded-lg border bg-white p-4 hover:border-slate-400 transition-colors">
        <h3 class="font-semibold">Laporan Stok</h3>
        <p class="mt-1 text-xs text-slate-500">Kondisi stok gudang dan etalase</p>
    </a>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Kartu angka besar di atas

Tiga kartu untuk periode berbeda: hari ini, 7 hari terakhir, bulan ini. Angka besar (`text-2xl font-bold`) supaya mudah dibaca sekilas.

### 2. Perbandingan POS vs Online

Memisahkan pendapatan POS dan online dalam satu kartu — menunjukkan **komposisi** penjualan. Manajer bisa melihat apakah jalur online sudah signifikan atau belum.

### 3. Nilai stok

Nilai total barang di gudang dan di etalase — **berdasarkan harga normal**, bukan harga beli (karena kita tidak menyimpan harga beli). Ini adalah **nilai jual potensial**, bukan **modal**. Untuk laporan keuangan yang lengkap, kamu perlu kolom `cost_price` — tapi itu di luar scope base.

### 4. Peringatan stok kritis

Kalau ada produk dengan stok kritis, tampilkan kartu merah di dashboard dengan tautan ke laporan stok.

### 5. Tautan ke laporan

Tiga kartu tautan di bawah — navigasi ke laporan detail. Ini membuat dashboard menjadi **halaman depan** laporan, bukan isolasi angka.

---

## 🎨 View — `resources/views/manajer/laporan_penjualan.html`

Buat file `resources/views/manajer/laporan_penjualan.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/manajer" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke dashboard
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<form method="GET" action="/manajer/laporan/penjualan" class="mb-6 flex flex-wrap gap-3 items-end">
    <div>
        <label class="block text-xs text-slate-500">Dari Tanggal</label>
        <input type="date" name="from" value="{{ from }}"
               class="mt-1 rounded border px-3 py-2 text-sm">
    </div>
    <div>
        <label class="block text-xs text-slate-500">Sampai Tanggal</label>
        <input type="date" name="to" value="{{ to }}"
               class="mt-1 rounded border px-3 py-2 text-sm">
    </div>
    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Filter
    </button>
</form>

<div class="mb-4 rounded-lg border bg-white p-4">
    <p class="text-xs uppercase text-slate-500">Total Pendapatan Periode Ini</p>
    <p class="mt-1 text-2xl font-bold">Rp {{ total_revenue }}</p>
</div>

<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">No. Order</th>
                <th class="px-4 py-3">Waktu</th>
                <th class="px-4 py-3">Tipe</th>
                <th class="px-4 py-3">Status</th>
                <th class="px-4 py-3 text-right">Total</th>
            </tr>
        </thead>
        <tbody>
            {% for order in orders %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 font-mono text-xs">{{ order.order_number }}</td>
                <td class="px-4 py-3 text-xs text-slate-600">{{ order.created_at }}</td>
                <td class="px-4 py-3 text-xs">
                    {% if order.type == "pos" %}
                        <span class="rounded bg-slate-100 px-2 py-0.5 text-slate-600">POS</span>
                    {% elif order.type == "online" %}
                        <span class="rounded bg-blue-100 px-2 py-0.5 text-blue-700">Online</span>
                    {% endif %}
                </td>
                <td class="px-4 py-3 text-xs">{{ order.status }}</td>
                <td class="px-4 py-3 text-right">Rp {{ order.total }}</td>
            </tr>
            {% else %}
            <tr>
                <td colspan="5" class="px-4 py-8 text-center text-slate-500">
                    Tidak ada transaksi dalam periode ini.
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Form filter tanggal

Dua input `type="date"` — HTML5 date picker. Nilai awal dari `from` dan `to` yang dikirim handler — sehingga saat halaman pertama dibuka, filter sudah menampilkan periode default.

### 2. `order.type` di template

Perhatikan: `PenjualanRow.r#type` di Rust, tapi di template diakses sebagai `order.type`. Ini konsisten dengan yang dibahas di Bab 10 — raw identifier di Rust, tapi nama kolom/JSON aslinya adalah `type`.

### 3. Total pendapatan di atas tabel

Menampilkan total periode dalam kartu terpisah — angka besar, jelas. Ini yang biasanya dicari manajer: **berapa total penjualan bulan ini** — bukan detail per transaksi.

---

## 🎨 View — `resources/views/manajer/laporan_produk_terlaris.html`

Buat file `resources/views/manajer/laporan_produk_terlaris.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/manajer" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke dashboard
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<form method="GET" action="/manajer/laporan/produk-terlaris"
      class="mb-6 flex flex-wrap gap-3 items-end">
    <div>
        <label class="block text-xs text-slate-500">Dari Tanggal</label>
        <input type="date" name="from" value="{{ from }}"
               class="mt-1 rounded border px-3 py-2 text-sm">
    </div>
    <div>
        <label class="block text-xs text-slate-500">Sampai Tanggal</label>
        <input type="date" name="to" value="{{ to }}"
               class="mt-1 rounded border px-3 py-2 text-sm">
    </div>
    <div>
        <label class="block text-xs text-slate-500">Top</label>
        <input type="number" name="limit" value="{{ limit }}" min="1" max="50"
               class="mt-1 w-20 rounded border px-3 py-2 text-sm">
    </div>
    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Filter
    </button>
</form>

<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3 w-12">#</th>
                <th class="px-4 py-3">Produk</th>
                <th class="px-4 py-3 text-right">Terjual</th>
                <th class="px-4 py-3 text-right">Pendapatan</th>
            </tr>
        </thead>
        <tbody>
            {% for p in products %}
            <tr class="border-b last:border-b-0">
                <td class="px-4 py-3 text-slate-400">{{ loop.index }}</td>
                <td class="px-4 py-3 font-medium">{{ p.product_name }}</td>
                <td class="px-4 py-3 text-right">{{ p.total_quantity }}</td>
                <td class="px-4 py-3 text-right">Rp {{ p.total_revenue }}</td>
            </tr>
            {% else %}
            <tr>
                <td colspan="4" class="px-4 py-8 text-center text-slate-500">
                    Tidak ada penjualan dalam periode ini.
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. `{{ loop.index }}` — nomor urut

MiniJinja menyediakan `loop.index` di dalam `{% for %}` — dimulai dari 1. Berguna untuk ranking: 1, 2, 3, dst.

Kalau ingin mulai dari 0, gunakan `loop.index0`.

### 2. Kolom "Terjual" dan "Pendapatan"

- **Terjual** — total quantity dari semua order yang berisi produk ini.
- **Pendapatan** — total `subtotal` produk ini.

Keduanya membentuk ranking yang sama-sama penting: produk dengan quantity banyak tapi harga rendah bisa punya pendapatan kecil — sebaliknya, produk mahal dengan quantity sedang bisa jadi penyumbang pendapatan terbesar.

### 3. Tidak ada tautan ke produk

Bisa ditambahkan `href="/katalog/{{ p.product_id }}"` di baris — tapi untuk base, tabel statistik sudah cukup.

---

## 🎨 View — `resources/views/manajer/laporan_stok.html`

Buat file `resources/views/manajer/laporan_stok.html`:

```html
{% extends "layouts/app.html" %}

{% block content %}
<div class="mb-4">
    <a href="/manajer" class="text-sm text-slate-600 hover:text-slate-900">
        ← Kembali ke dashboard
    </a>
</div>

<h1 class="mb-6 text-2xl font-bold">{{ title }}</h1>

<form method="GET" action="/manajer/laporan/stok" class="mb-6 flex flex-wrap gap-3 items-end">
    <div>
        <label class="block text-xs text-slate-500">Ambang Stok Kritis</label>
        <input type="number" name="threshold" value="{{ threshold }}" min="0"
               class="mt-1 w-24 rounded border px-3 py-2 text-sm">
    </div>
    <button type="submit" class="rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Terapkan
    </button>
</form>

<div class="overflow-hidden rounded-lg border bg-white">
    <table class="w-full text-sm">
        <thead class="border-b bg-slate-50 text-left text-xs uppercase text-slate-500">
            <tr>
                <th class="px-4 py-3">SKU</th>
                <th class="px-4 py-3">Produk</th>
                <th class="px-4 py-3 text-right">Gudang</th>
                <th class="px-4 py-3 text-right">Etalase</th>
                <th class="px-4 py-3 text-right">Total</th>
                <th class="px-4 py-3">Status</th>
            </tr>
        </thead>
        <tbody>
            {% for p in products %}
            <tr class="border-b last:border-b-0 {% if p.is_critical %}bg-red-50{% endif %}">
                <td class="px-4 py-3 font-mono text-xs">{{ p.sku }}</td>
                <td class="px-4 py-3 font-medium">{{ p.name }}</td>
                <td class="px-4 py-3 text-right">{{ p.stock_gudang }}</td>
                <td class="px-4 py-3 text-right font-semibold">{{ p.stock_etalase }}</td>
                <td class="px-4 py-3 text-right">{{ p.total_stock }}</td>
                <td class="px-4 py-3">
                    {% if p.is_critical %}
                        <span class="rounded bg-red-100 px-2 py-0.5 text-xs text-red-700">Kritis</span>
                    {% else %}
                        <span class="rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">Aman</span>
                    {% endif %}
                </td>
            </tr>
            {% else %}
            <tr>
                <td colspan="6" class="px-4 py-8 text-center text-slate-500">
                    Belum ada produk.
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
```

Beberapa hal yang perlu diperhatikan:

### 1. Baris dengan warna merah untuk produk kritis

`{% if p.is_critical %}bg-red-50{% endif %}` di kelas baris `<tr>`. Ini membuat baris kritis lebih menonjol — manajer bisa langsung melihat produk mana yang perlu perhatian.

### 2. Badge status

- **Kritis** — merah, untuk `is_critical == true`.
- **Aman** — hijau, untuk `is_critical == false`.

Ini lebih jelas daripada hanya mengandalkan warna baris.

### 3. Filter `threshold`

Input angka di form — ubah ambang batas stok kritis. Default 5, bisa berubah sesuai musim atau kebijakan.

---

## 🧩 Update Route — `src/routes/web.rs`

Tambahkan grup `/manajer`:

```rust
use crate::http::handlers::{
    admin, admin_orders, admin_products, auth, dashboard, etalase, gudang, kasir,
    keranjang, kurir, manajer, pesanan, products, published_products, register, stock_history,
};
```

dan di dalam grup `share_context`:

```rust
// Halaman manajer
route
    .prefix("/manajer")
    .middleware(require_role(&["manajer", "admin"]))
    .group(|route| {
        route.get("/", manajer::dashboard);
        route.get("/laporan/penjualan", manajer::laporan_penjualan);
        route.get("/laporan/produk-terlaris", manajer::laporan_produk_terlaris);
        route.get("/laporan/stok", manajer::laporan_stok);
    });
```

Beberapa hal yang perlu diperhatikan:

### 1. Admin juga bisa akses `/manajer`

`require_role(&["manajer", "admin"])` — admin tetap punya akses penuh. Ini konsisten dengan pola di semua grup lain (admin selalu disertakan).

### 2. Urutan route di dalam `/manajer`

- `/` — dashboard (statis)
- `/laporan/penjualan` — laporan (statis)
- `/laporan/produk-terlaris` — laporan (statis)
- `/laporan/stok` — laporan (statis)

Semua statis — tidak ada parameter dinamis di URL. Karena itu urutannya tidak krusial. Tapi tetap menjaga urutan yang baik — statis sebelum dinamis kalau ada dinamis nanti.

### 3. Tautan ke `/manajer` dari dashboard

Setelah login, admin/manajer diarahkan ke `/dashboard` (Bab 5–6). Tautan ke `/manajer` belum ada di `/dashboard`. Untuk memudahkan akses, tambahkan di `resources/views/dashboard/index.html`:

```html
{% if user.role == "manajer" %}
<div class="rounded-lg border bg-white p-6">
    <h2 class="mb-2 font-semibold">Panel Manajer</h2>
    <p class="text-sm text-slate-600">Lihat laporan penjualan dan kondisi stok.</p>
    <a href="/manajer" class="mt-4 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
        Buka Dashboard Manajer
    </a>
</div>
{% elif user.role == "admin" %}
<!-- sudah ada panel Admin dari Bab 6 -->
{% endif %}
```

Ini melengkapi `dashboard/index.html` — admin/editor sudah punya tautan dari Bab 6, manajer sekarang juga punya.

---

## 🚀 Verifikasi

Jalankan:

```bash
cargo check
cargo run
```

### Persiapan

Untuk melihat dashboard dengan angka yang bermakna, perlu ada data transaksi. Kalau database masih bersih:

1. Login sebagai kasir, buat beberapa transaksi POS.
2. Login sebagai member, buat beberapa pesanan online.
3. Login sebagai kurir, ubah status pesanan jadi `delivered`.
4. Logout, login sebagai manajer (`manajer@tokogrosir.test` / `password`).

### Skenario pengujian

| Langkah | Yang seharusnya terjadi |
|---|---|
| Buka `/manajer` | Dashboard dengan 3 kartu pendapatan, perbandingan POS vs Online, nilai stok |
| Kalau ada stok kritis | Kartu merah muncul dengan tautan ke laporan stok |
| Klik "Laporan Penjualan" | Halaman laporan penjualan dengan default 30 hari terakhir |
| Ubah tanggal `from` dan `to`, klik Filter | Daftar order dan total pendapatan berubah |
| Klik "Produk Terlaris" | Ranking produk berdasarkan quantity |
| Ubah `limit` jadi 5, klik Filter | Hanya 5 produk teratas ditampilkan |
| Klik "Laporan Stok" | Semua produk, urut dari stok etalase paling sedikit |
| Ubah `threshold` jadi 10, klik Terapkan | Lebih banyak produk ditandai "Kritis" |
| Login sebagai kasir, buka `/manajer` | **403** — kasir bukan manajer/admin |
| Login sebagai admin, buka `/manajer` | Bisa masuk — admin punya akses penuh |

### Kalau ada error

- **`no manajer in handlers`** → `pub mod manajer;` belum ditambahkan di `src/http/handlers/mod.rs`.
- **`no stats in stats`** → `pub mod stats;` belum ditambahkan di `src/lib.rs`, atau sub-modul (`orders`, `products`, `stock`) belum dideklarasikan di `src/stats/mod.rs`.
- **`no method format on Timestamp`** → API `Timestamp` mungkin berbeda. Cek dokumentasi. Alternatif: `now.to_string()` — jika hasilnya ISO 8601 dengan tanggal di depan.
- **`no method year atau month on Timestamp`** → sama, cek dokumentasi. Alternatif: ambil dari string `now.format("%Y-%m")` lalu split.
- **`chrono::Duration` tidak dikenal** → `chrono` mungkin tidak diimpor. Tambahkan `use chrono::Duration;` atau kalau `laravel::time::Timestamp` adalah tipe custom yang tidak `chrono`, cek apakah ada helper `now - days(7)` di framework.
- **Angka nol semua di dashboard** → tidak ada data transaksi. Buat beberapa transaksi dulu lewat kasir atau member.
- **`total_revenue` di laporan penjualan nol** → tanggal tidak cocok. Cek format tanggal — `from` dan `to` harus `"YYYY-MM-DD"` tanpa jam.
- **`best_sellers_between` mengembalikan kosong** → `order_ids` mungkin kosong (tidak ada order di periode), atau `order_items` tidak bisa dibaca. Cek log query.

---

## 🗓️ Perintah Harian (Bab 12)

```bash
cargo check
cargo run
laravel db:seed --class=UserSeeder
laravel route:list
```

Inspeksi data statistik manual untuk verifikasi:

```bash
# Total pendapatan hari ini
sqlite3 storage/app/database.sqlite "SELECT SUM(total) FROM orders WHERE date(created_at) = date('now');"

# Total pendapatan per tipe
sqlite3 storage/app/database.sqlite "SELECT type, SUM(total) FROM orders GROUP BY type;"

# Produk terlaris
sqlite3 storage/app/database.sqlite "SELECT product_name, SUM(quantity) as qty, SUM(subtotal) as rev FROM order_items GROUP BY product_id ORDER BY qty DESC LIMIT 10;"

# Nilai stok
sqlite3 storage/app/database.sqlite "SELECT SUM(price * stock_gudang) as gudang, SUM(price * stock_etalase) as etalase FROM products;"
```

Hasil SQL ini seharusnya cocok dengan yang ditampilkan di halaman manajer — kalau tidak, ada bug di query handler.

---

## ✅ Ringkasan Bab 12

Di akhir bab ini:

- Role `manajer` ditambahkan ke `UserSeeder` — total 8 role.
- Modul `src/stats/` dibuat — tiga sub-modul: `orders`, `products`, `stock`.
- Fungsi statistik di `stats::orders`: `revenue_between`, `count_between`, `pos_revenue_between`, `online_revenue_between`.
- Fungsi statistik di `stats::products`: `best_sellers_between`.
- Fungsi statistik di `stats::stock`: `inventory_value`, `low_stock_etalase`.
- Handler `manajer`: `dashboard`, `laporan_penjualan`, `laporan_produk_terlaris`, `laporan_stok`.
- View `manajer/dashboard.html` — kartu ringkasan angka + tautan ke laporan.
- View `manajer/laporan_penjualan.html` — daftar transaksi dengan filter tanggal.
- View `manajer/laporan_produk_terlaris.html` — ranking produk dengan filter tanggal & limit.
- View `manajer/laporan_stok.html` — semua produk dengan sorotan untuk stok kritis.
- Route `/manajer` dan `/manajer/laporan/*` dilindungi `require_role(&["manajer", "admin"])`.
- Tautan ke `/manajer` ditambahkan di dashboard untuk role manajer.

Aturan yang sudah berlaku dan akan terus dipakai:

- **Fungsi domain di modul terpisah (`stats/`), bukan di handler.** Handler hanya menerima request dan mengirim view; statistik adalah logika bisnis.
- **Query statistik boleh agregasi di memori** — untuk skala kecil ini cukup. Optimasi dilakukan saat data benar-benar besar.
- **Filter periode dari query string** — `from` dan `to` sebagai `Option<String>`, dengan default yang masuk akal.
- **Validasi nilai query string dengan `.max()` atau `.min()`** — misalnya `limit.min(50)` untuk mencegah query besar.
- **Konversi tuple → struct sebelum ke view.** Fungsi domain boleh mengembalikan tuple besar; view selalu menerima struct yang jelas.
- **Template tidak memutuskan apa yang kritis.** `is_critical` ditentukan di handler, template hanya menampilkan warna.
- **Laporan adalah bacaan, bukan aksi.** Bab ini tidak mengubah data apa pun — hanya membaca.

Yang **belum** ada dan akan muncul di bab berikutnya:

- **Pembatalan pesanan** — order `pending` tidak bisa dibatalkan.
- **Retur barang** — barang dikembalikan setelah `delivered`, stok tidak kembali.
- **Transaksi database** — `store_order` tidak atomik; kegagalan di tengah meninggalkan data parsial.
- **Export laporan** — ke PDF, Excel, atau CSV.
- **Grafik/chart** — laporan masih berupa tabel dan angka.
- **Perbandingan periode** — "bulan ini vs bulan lalu", pertumbuhan persentase.
- **Harga pokok (cost)** — untuk laporan laba kotor, bukan hanya pendapatan.
- **Laporan per kasir** — performa individual tiap kasir.

Bab berikutnya, [`13-pembatalan-retur-transaksi.md`](./13-pembatalan-retur-transaksi.md), membahas **tiga hal yang selama ini ditunda**: pembatalan pesanan, retur barang, dan **transaksi database** yang membungkus operasi multi-tabel supaya atomik. Ini adalah bab yang membuat sistem lebih kuat — bukan menambah fitur baru, tapi **membuat yang sudah ada lebih benar**.

---
###### [← Sebelumnya: 11 — Pesanan Online & Kurir](./11-pesanan-online-kurir.md) | [Daftar Isi](./README.md) | [Lanjut ke 13: Pembatalan, Retur, & Transaksi Database →](./13-pembatalan-retur-transaksi.md)