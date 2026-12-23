## 🔴 Yang masih kurang — harus ditambahkan

### 1. Bab 8 — `pub mod requests;` di `src/http/mod.rs` belum disebut

Bab 8 membuat file:

- `src/http/requests/mod.rs`
- `src/http/requests/product.rs`

Tapi `src/http/mod.rs` di Bab 1 hanya berisi:

```rust
pub mod handlers;
pub mod middleware;
```

Tanpa `pub mod requests;`, file `requests/mod.rs` **tidak akan dikompilasi** — struct `StoreProduct` dan `UpdateProduct` tidak akan pernah ada. Handler `admin_products::store` yang mengimpor `crate::http::requests::product::StoreProduct` akan gagal dengan error `no product in requests` (atau `no requests in http`).

**Tambahkan di Bab 8**, sebelum membuat file requests:

```markdown
### Update `src/http/mod.rs`

Tambahkan `pub mod requests;` ke daftar modul:

```rust
pub mod handlers;
pub mod middleware;
pub mod requests;
```

Tanpa ini, `requests/product.rs` tidak dikompilasi — modul harus dideklarasikan di induknya.
Ini penting. Kalau tidak, error-nya mirip dengan yang pernah muncul di Bab 5–6 (`no require_role in http::middleware`) — hanya muncul saat kompilasi, bukan saat menulis.

### 2. Bab 10 — `src/http/handlers/mod.rs` tidak eksplisit diperbarui

Bab 10 membuat handler baru: `gudang`, `etalase`, `stock_history`. Tapi tidak ada satu bagian pun yang menulis:

```rust
pub mod gudang;
pub mod etalase;
pub mod stock_history;
```

Akibatnya, saat router mengimpor:

```rust
use crate::http::handlers::{..., etalase, gudang, ..., stock_history};
```

Rust akan error: `no gudang in handlers`, `no etalase in handlers`, `no stock_history in handlers`.

**Tambahkan di Bab 10**, sebelum bagian "Update Route":

```markdown
### Update `src/http/handlers/mod.rs`

```rust
pub mod admin;
pub mod admin_products;
pub mod auth;
pub mod dashboard;
pub mod etalase;
pub mod gudang;
pub mod kasir;
pub mod products;
pub mod published_products;
pub mod register;
pub mod stock_history;
```

Sama seperti poin pertama — modul harus dideklarasikan di induknya, atau tidak akan dikompilasi.

---

## 🟡 Catatan kecil — tidak error, tapi sebaiknya dibereskan

### 3. `app_name` masih dikirim manual di handler Bab 5

Setelah Bab 6 punya `share_context`, handler `register::create` dan `auth::show_login` di Bab 5 **masih mengirim** `app_name => "Toko Grosir"` di `data!`. Ini redundant.

Yang mungkin terjadi di framework:

- Kalau `data!` menang → tetap jalan, hanya duplikat.
- Kalau `view::share` menang → `data!` diabaikan.
- Kalau keduanya bertabrakan → bisa jadi error.

Untuk keamanan, di Bab 6 (bagian `share_context`), tambahkan satu catatan:

> **Catatan:** handler yang sudah ditulis di Bab 5 (`register::create`, `auth::show_login`) masih mengirim `app_name` manual. Sekarang setelah `share_context` ada, kamu bisa menghapus `app_name => ...` dari keduanya — tapi tidak wajib, karena kalau `data!` dan `view::share` keduanya mengisi, `data!` biasanya yang menang.

Kalau ingin benar-benar bersih, sebutkan kedua handler itu dan tunjukkan versi `data!` tanpa `app_name`.

### 4. `admin/index.html` — belum ada tautan ke `/admin/products`

Bab 6 `admin/index.html` adalah placeholder tanpa tautan. Bab 8 menambahkan `/admin/products`, tapi view `admin/index.html` tidak diperbarui untuk menautkannya. Akibatnya admin yang login masuk `/admin` hanya melihat halaman placeholder — harus mengetik manual `/admin/products` di URL.

**Tambahkan di Bab 8** (bagian view admin):

### Update `resources/views/admin/index.html`

Tambahkan tautan ke daftar produk:

```html
<a href="/admin/products" class="mt-4 inline-block rounded bg-slate-900 px-4 py-2 text-sm text-white hover:bg-slate-700">
    Kelola Produk
</a>
```

Ini bukan bug, tapi UX-nya janggal kalau tidak ada tautan.

---

## 🟢 Yang sudah benar — tidak perlu diubah

### Alur basic user — **lengkap**

Basic user (member) di akhir Bab 10 bisa:

| Aksi | Bab |
|---|---|
| Daftar di `/register` | 5 |
| Login di `/login` | 5 |
| Lihat `/dashboard` dengan panel member | 6 |
| Buka `/katalog` dengan search, filter, pagination | 4 |
| Lihat harga member (diskon + badge) | 7 |
| Buka detail produk `/katalog/{id}` | 7 |
| Logout via POST `/logout` | 5 |

Basic **tidak bisa** mengakses:

| Halaman | Role yang boleh | Bab |
|---|---|---|
| `/admin/*` | admin, editor | 6, 8 |
| `/kasir/*` | kasir, admin | 9 |
| `/gudang/*` | gudang, admin | 10 |
| `/etalase/*` | penata_barang, admin | 10 |
| `/stok/riwayat` | gudang, penata_barang, admin | 10 |

Semua pembatasan sudah dipasang lewat `require_role` di grup masing-masing.

### Yang **belum** bisa dilakukan basic user — memang bukan urusannya Bab 1–10

Basic user belum bisa **membeli**. Ia bisa melihat harga member, tapi belum ada keranjang atau pemesanan untuk member. Ini masuk **Bab 11 (pesanan online)** — di mana member bisa memesan dari rumah, memilih alamat, dan kurir mengantar.

Jadi kalau "basic sudah memenuhi semua" berarti:
- ✅ Basic bisa **melihat** produk dan harga member,
- ✅ Basic bisa **mengelola** akunnya (login, logout, dashboard),

maka **ya, sudah lengkap**.

Kalau yang dimaksud juga termasuk **basic bisa membeli**, maka itu **Bab 11** — bukan bagian dari scope 10 bab ini.

### Konsistensi lintas bab — oke

- Nama file di navigasi cocok dengan nama file aktual (`-view.md` di semua bab, bukan `-minijinja.md`).
- Semua modul yang ditambahkan di bab tertentu juga didaftarkan di `mod.rs` yang benar, **kecuali dua poin di atas** (requests di Bab 8, handlers baru di Bab 10).
- Setiap migrasi punya pasangan `up`/`down`.
- Setiap seeder diperbarui saat ada role atau kolom baru.
- Handler yang pakai `Auth` selalu `Auth<User>`, tidak pernah `Auth` saja.
- Middleware selalu `laravel::Result<Response>`, handler selalu `laravel::Result<View>` atau `laravel::Result<Redirect>`.
- `#[derive(Serialize)]` selalu ada pada struct yang dikirim ke `data!`.
- Route statis selalu sebelum route dinamis di dalam grup.

### Role-role yang terdaftar — konsisten

| Role | Seeder | Route group |
|---|---|---|
| `admin` | Bab 6 | Semua grup (admin, kasir, gudang, etalase, stok) |
| `editor` | Bab 6 | Admin |
| `basic` | Bab 6 | — (hanya dashboard + katalog) |
| `kasir` | Bab 9 | Kasir |
| `gudang` | Bab 10 | Gudang, stok |
| `penata_barang` | Bab 10 | Etalase, stok |

Semua role punya minimal satu tempat yang bisa diakses. Tidak ada role yang "menganggur" setelah ditambahkan.

---

## 📋 Ringkasan perubahan yang diperlukan

| # | File | Perubahan |
|---|---|---|
| 1 | Bab 8 | Tambahkan `pub mod requests;` ke `src/http/mod.rs` |
| 2 | Bab 10 | Tambahkan `pub mod gudang; pub mod etalase; pub mod stock_history;` ke `src/http/handlers/mod.rs` |
| 3 | Bab 6 | Tambahkan catatan tentang `app_name` yang masih dikirim manual oleh handler Bab 5 (opsional) |
| 4 | Bab 8 | Tambahkan tautan ke `/admin/products` di `resources/views/admin/index.html` (opsional) |

Dua yang pertama **wajib** — tanpa itu, Bab 8 dan Bab 10 akan gagal kompilasi. Dua yang terakhir adalah pembersihan.

Setelah dua yang wajib diperbaiki, **Bab 1–10 sudah bisa dijalankan dari awal sampai akhir** — basic user lengkap, admin/editor/kasir/gudang/penata_barang semua punya halaman fungsional, dan stok tercatat dengan rapi.

Kalau kamu mau, aku bisa bantu tulis **dua blok perbaikan itu** (untuk Bab 8 dan Bab 10) dalam format yang siap kamu tempel, atau lanjut ke **Bab 11 — Pesanan Online & Kurir** untuk melengkapi basic sebagai pembeli.