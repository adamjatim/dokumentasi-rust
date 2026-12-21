[← Kembali ke 05: Auth, Registrasi, Role Dashboard, & Middleware](./05-auth-session-policy-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 07: Testing & Upgrade Framework →](./07-testing-dan-upgrade.md)
---

# Queues, Workflows, Events, & Scheduling

Dokumentasi lengkap dengan contoh kode untuk memindahkan pekerjaan lambat ke latar belakang menggunakan **Queued Jobs** (`ProcessProduct`), **Durable Workflows** (`ProductLaunch`), **Events & Listeners** (`ProductPublished`), **Scheduled Tasks**, dan **In-Process Tasks** (`laravel::task`).

## Daftar Isi Halaman Ini
- [1. Memilih Primitif yang Tepat](#1-memilih-primitif-yang-tepat)
- [2. Aturan Wajib Registrasi Modul](#2-aturan-wajib-registrasi-modul)
- [3. Queued Jobs (`src/jobs/process_product.rs`)](#3-queued-jobs-srcjobsprocess_productrs)
- [4. Durable Workflows (`src/workflows/product_launch.rs`)](#4-durable-workflows-srcworkflowsproduct_launchrs)
- [5. Events & Listeners (`src/events/mod.rs` & `src/listeners/mod.rs`)](#5-events--listeners-srceventsmodrs--srclistenersmodrs)
- [6. Scheduled Tasks (`src/console/mod.rs`)](#6-scheduled-tasks-srcconsolemodrs)
- [7. Konkurensi Ringan (`laravel::task`)](#7-konkurensi-ringan-laraveltask)

---

## 1. Memilih Primitif yang Tepat

| Kebutuhan | Primitif | Lokasi |
| --- | --- | --- |
| Tugas latar belakang dengan retry & durabilitas (webhook, upload, export) | **Queued Job** (`#[job]`) | `src/jobs/` |
| Proses multi-langkah jangka panjang (jam/hari, tidur antar langkah, tunggu callback) | **Workflow** (`#[workflow]`) | `src/workflows/` |
| Memisahkan efek samping dari aksi utama (mis. kirim log/email saat produk terbit) | **Event & Listener** (`#[listener]`) | `src/events/` & `src/listeners/` |
| Pekerjaan rutin terjadwal (harian/mingguan) | **Scheduled Task** (`#[schedule::tasks]`) | `src/console/mod.rs` |
| Konkurensi ringan di dalam satu request tanpa durabilitas crash | `laravel::task` | Di mana saja |

---

## 2. Aturan Wajib Registrasi Modul

Laravel menemukan `#[job]`, `#[workflow]`, `#[listener]`, `#[command]`, dan `#[schedule::tasks]` secara otomatis **hanya** di modul yang dikompilasi oleh Rust.

- Pastikan `pub mod jobs;`, `pub mod workflows;`, `pub mod events;`, `pub mod listeners;`, dan `pub mod console;` ada di `src/lib.rs`, serta setiap file baru diekspor di `mod.rs` folder masing-masing.
- Simpan nilai *owned* atau ID (jangan pernah menyimpan referensi pinjaman/`&`) pada struct job, workflow, dan event.

---

## 3. Queued Jobs (`src/jobs/process_product.rs`)

Untuk queue berbasis database, pastikan migrasi `0001_01_01_000003_create_jobs_table.rs` (`laravel::queue::tables!();`) sudah dijalankan.

```rust
// src/jobs/mod.rs
mod process_product;

pub use process_product::ProcessProduct;
```

```rust
// src/jobs/process_product.rs
use laravel::queue::{Queueable, job};

use crate::actions;
use crate::models::Product;

#[derive(Queueable)]
pub struct ProcessProduct {
    pub product_id: u64,
}

#[job]
impl ProcessProduct {
    pub async fn handle(self) -> laravel::Result<()> {
        let product = Product::find_or_fail(self.product_id).await?;

        // Contoh memanggil ulang action function dari job
        if product.published_at.is_none() {
            actions::products::publish(product).await?;
        }

        Ok(())
    }
}
```

Dispatch job dari handler atau action:
```rust
ProcessProduct { product_id: product.id }.dispatch().await?;
```

---

## 4. Durable Workflows (`src/workflows/product_launch.rs`)

Untuk workflow berbasis database, tambahkan migrasi baru berisi `laravel::workflow::tables!();`.

Di dalam workflow, jaga agar `handle` bersifat deterministik saat *replay*:
- Bungkus setiap efek samping atau pembacaan non-deterministik di dalam `run.step("nama_step", ...)`.
- Gunakan `run.sleep(...)` untuk menunda eksekusi—**jangan pernah** memblokir worker thread dengan `tokio::time::sleep`.

```rust
// src/workflows/mod.rs
mod product_launch;

pub use product_launch::ProductLaunch;
```

```rust
// src/workflows/product_launch.rs
use laravel::queue::Queueable;
use laravel::time::ToSpan;
use laravel::workflow::{Run, workflow};

use crate::actions;
use crate::models::Product;

#[derive(Queueable)]
pub struct ProductLaunch {
    pub product_id: u64,
}

#[workflow]
impl ProductLaunch {
    async fn handle(self, run: &Run) -> laravel::Result<()> {
        run.step("publish product", async {
            let product = Product::find_or_fail(self.product_id).await?;
            actions::products::publish(product).await?;
            Ok::<_, laravel::Error>(())
        })
        .await?;

        run.sleep(3.days()).await?;

        run.step("log follow up", async {
            tracing::info!(product_id = self.product_id, "Evaluasi peluncuran produk 3 hari");
            Ok::<_, laravel::Error>(())
        })
        .await?;

        Ok(())
    }
}
```

---

## 5. Events & Listeners (`src/events/mod.rs` & `src/listeners/mod.rs`)

Kelompokkan event terkait berdasarkan domain dalam satu file (tidak perlu memecah satu struct per file jika masih sedikit). Event `ProductPublished` ini dipicu oleh `actions::products::publish` di bab 02:

```rust
// src/events/mod.rs
use laravel::event::Event;

#[derive(Event)]
pub struct ProductPublished {
    pub product_id: u64,
    pub sku: String,
}
```

```rust
// src/listeners/mod.rs
use laravel::event::{Event, listener};

use crate::events::ProductPublished;

#[listener]
pub async fn log_product_published(event: Event<ProductPublished>) -> laravel::Result<()> {
    tracing::info!(
        product_id = event.product_id,
        sku = %event.sku,
        "Produk baru telah dipublikasikan"
    );

    Ok(())
}
```

---

## 6. Scheduled Tasks (`src/console/mod.rs`)

Jaga agar callback jadwal tetap tipis: arahkan langsung ke dispatch job atau fungsi action (`src/actions/`) agar logika bisnisnya dapat diuji langsung tanpa menjalankan `schedule:run`.

```rust
// src/console/mod.rs
use laravel::schedule::{self, Schedule};

use crate::models::Product;

#[schedule::tasks]
fn schedule(schedule: &mut Schedule) {
    schedule.call(report_low_stock).daily();
}

async fn report_low_stock() -> laravel::Result<()> {
    let low_stock = Product::query()
        .filter(Product::stock.lt(5))
        .count()
        .await?;

    tracing::info!(low_stock, "Pemeriksaan harian produk stok menipis");

    Ok(())
}
```

---

## 7. Konkurensi Ringan (`laravel::task`)

Untuk menjalankan beberapa query independen secara paralel dalam satu request (seperti pada `dashboard::show` di bab 05), gunakan `laravel::task::try_join!` alih-alih `tokio::spawn` agar context aplikasi dan tracing span tetap terbawa:

```rust
use laravel::task;

let (total_users, total_products) = task::try_join!(
    User::query().count(),
    Product::query().count(),
)?;
```

---
[← Kembali ke 05: Auth, Registrasi, Role Dashboard, & Middleware](./05-auth-session-policy-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 07: Testing & Upgrade Framework →](./07-testing-dan-upgrade.md)
