###### [← Kembali ke 05: Auth, Session, Policy, & Middleware](./05-auth-session-policy-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 07: Testing & Upgrade Framework →](./07-testing-dan-upgrade.md)
---

# Queues, Workflows, Events, & Scheduling

Dokumentasi untuk memindahkan pekerjaan lambat ke latar belakang menggunakan **Queued Jobs**, **Durable Workflows**, **Events & Listeners**, **Scheduled Tasks**, dan **In-Process Tasks**.

## Daftar Isi Halaman Ini
- [1. Memilih Primitif yang Tepat](#1-memilih-primitif-yang-tepat)
- [2. Aturan Wajib Registrasi Modul](#2-aturan-wajib-registrasi-modul)
- [3. Queued Jobs (`#[job]`)](#3-queued-jobs-job)
- [4. Durable Workflows (`#[workflow]`)](#4-durable-workflows-workflow)
- [5. Events & Listeners (`#[listener]`)](#5-events--listeners-listener)
- [6. Scheduled Tasks (`#[schedule::tasks]`)](#6-scheduled-tasks-scheduletasks)

---

## 1. Memilih Primitif yang Tepat

| Kebutuhan | Primitif | Lokasi |
| --- | --- | --- |
| Tugas latar belakang dengan retry & durabilitas (webhook, upload, export) | **Queued Job** (`#[job]`) | `src/jobs/` |
| Proses multi-langkah jangka panjang (jam/hari, tidur antar langkah, tunggu callback) | **Workflow** (`#[workflow]`) | `src/workflows/` |
| Memisahkan efek samping dari aksi utama (mis. kirim email saat order dibuat) | **Event & Listener** (`#[listener]`) | `src/events/` & `src/listeners/` |
| Konkurensi ringan di dalam proses tanpa durabilitas crash | `laravel::task` | Di mana saja |

---

## 2. Aturan Wajib Registrasi Modul

Laravel menemukan `#[job]`, `#[workflow]`, `#[listener]`, `#[command]`, dan `#[schedule::tasks]` secara otomatis **hanya** di modul yang dikompilasi oleh Rust.

- Selalu deklarasikan modul baru di `src/lib.rs` dan submodul di `mod.rs` terkait. Jika lupa menulis baris `mod`, Rust akan melewati file tersebut tanpa peringatan dan tidak ada yang berjalan.
- Simpan nilai *owned* atau ID (jangan pernah menyimpan referensi pinjaman/`&`) pada struct job, workflow, dan event.

---

## 3. Queued Jobs (`#[job]`)

Untuk queue berbasis database, pastikan migrasi `create_jobs_table` (atau `laravel::queue::tables!()`) sudah dijalankan.

```rust
// src/jobs/process_podcast.rs
use laravel::queue::{Queueable, job};

use crate::models::Podcast;

#[derive(Queueable)]
pub struct ProcessPodcast {
    pub podcast_id: u64,
}

#[job]
impl ProcessPodcast {
    pub async fn handle(self) -> laravel::Result<()> {
        let podcast = Podcast::find_or_fail(self.podcast_id).await?;

        // Proses podcast...
        let _ = podcast;

        Ok(())
    }
}
```

Dispatch job dari handler atau action:
```rust
ProcessPodcast { podcast_id: podcast.id }.dispatch().await?;
```

---

## 4. Durable Workflows (`#[workflow]`)

Untuk workflow berbasis database, tambahkan migrasi dengan `laravel::workflow::tables!()`.

Di dalam workflow, jaga agar `handle` bersifat deterministik saat *replay*:
- Bungkus setiap efek samping atau pembacaan non-deterministik di dalam `run.step("nama_step", ...)`.
- Gunakan `run.sleep(...)` untuk menunda eksekusi—**jangan pernah** memblokir worker thread dengan `tokio::time::sleep`.

---

## 5. Events & Listeners (`#[listener]`)

Kelompokkan event terkait berdasarkan domain dalam satu file (tidak perlu memecah setiap struct menjadi satu file jika jumlahnya masih sedikit).

- Struct event menurunkan `#[derive(Event)]`.
- Fungsi listener ditandai dengan `#[listener]` di `src/listeners/`.

---

## 6. Scheduled Tasks (`#[schedule::tasks]`)

Jaga agar callback jadwal di `src/console/mod.rs` tetap tipis: arahkan langsung ke dispatch job atau fungsi action (`src/actions/`) agar logika bisnisnya dapat diuji langsung tanpa harus menjalankan `schedule:run`.

---
[← Kembali ke 05: Auth, Session, Policy, & Middleware](./05-auth-session-policy-middleware.md) | [Daftar Isi](./README.md) | [Lanjut ke 07: Testing & Upgrade Framework →](./07-testing-dan-upgrade.md)
