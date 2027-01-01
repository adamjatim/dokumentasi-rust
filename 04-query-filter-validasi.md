# Bab 04 — Query, Filter, & Validasi

###### [← Sebelumnya: 03 — Model, Database, & Seeder](./03-model-database-seeder.md) | [Daftar Isi](./README.md) | [Lanjut ke 05: Autentikasi →](./05-autentikasi.md)

---

## 🎯 Konteks

Katalog sekarang mengambil produk dari database, tetapi belum memiliki pencarian atau filter. Bab ini membaca parameter URL seperti `/katalog?search=beras&category=Sembako&page=2` dan menerapkannya ke query produk.

Laravel for Rust v0.7.0 menyediakan `#[laravel::query]` untuk mendeklarasikan tipe query string dan extractor `Query<T>` untuk menerimanya di handler.

## 🧩 Struct ProductFilters

Tambahkan ke `src/http/handlers/products.rs`:

~~~rust
use laravel::prelude::*;
use laravel::view::View;
use serde::Serialize;

use crate::models::Product;

#[laravel::query]
#[derive(Serialize)]
pub struct ProductFilters {
    #[validate(max_length(100))]
    pub search: Option<String>,

    #[validate(max_length(50))]
    pub category: Option<String>,

    #[default = 1]
    #[validate(min_value(1))]
    pub page: u32,
}
~~~

`#[laravel::query]` menghasilkan implementasi deserialisasi dan validasi untuk struct bernama. `Serialize` tetap diturunkan secara terpisah karena filter juga dikirim kembali ke template melalui `data!`. Extractor `Query<ProductFilters>` membaca query string URL saja; ia tidak membaca body POST dan tidak mengonsumsi request body, sehingga dapat digunakan bersama extractor request lain pada signature handler.

**Aturan fallback berlaku per field.** Field bertipe `Option<T>` atau `Sometimes<T>`, field dengan `#[default]`/`#[default = value]`, serta field dengan `#[serde(default)]` bersifat lenient. Nilai hilang, kosong, gagal di-decode, atau gagal aturan validasi akan diganti dengan `None`, `Missing`, atau nilai default yang sesuai. Sebaliknya, field tanpa fallback bersifat wajib dan menghasilkan `400 Bad Request` jika hilang atau tidak valid. Satu parameter lenient yang bermasalah tidak otomatis membuang parameter lain yang valid.

Pada struct ini, `search` dan `category` adalah `Option<String>`, sedangkan `page` memiliki default `1`. Maka `/katalog?search=beras&page=abc` tetap memakai pencarian `beras` dan mengembalikan `page` ke `1`; `/katalog?search=&page=0` menghasilkan `search = None` dan `page = 1`; nilai `search` yang melampaui `max_length(100)` juga kembali ke `None`. Jika nanti sebuah filter wajib ditambahkan tanpa `Option`, `Sometimes`, atau default, klien harus mengirim nilai valid atau request akan mendapat `400 Bad Request`.

## 🔎 Handler Pencarian dan Filter

Ubah handler `index`:

~~~rust
pub async fn index(Query(filters): Query<ProductFilters>) -> laravel::Result<View> {
    let mut query = Product::query()
        .filter(Product::published_at.is_not_null())
        .order_by(Product::name.asc())
        .order_by(Product::id.asc());

    if let Some(search) = filters.search.as_deref().filter(|value| !value.is_empty()) {
        query = query.filter(Product::name.contains(search));
    }

    if let Some(category) = filters.category.as_deref().filter(|value| !value.is_empty()) {
        query = query.filter(Product::category.eq(category.to_owned()));
    }

    let per_page = 12_u64;
    let offset = u64::from(filters.page.saturating_sub(1)).saturating_mul(per_page);

    // Ambil satu baris ekstra untuk mengetahui apakah halaman berikutnya tersedia.
    let mut products = query
        .limit(per_page + 1)
        .offset(offset)
        .get()
        .await?;

    let has_next_page = products.len() > per_page as usize;

    if has_next_page {
        let _ = products.pop();
    }

    Ok(view("products.index", data! {
        title => "Katalog Produk",
        products,
        filters,
        has_next_page,
    }))
}
~~~

Predikat `published_at.is_not_null()` adalah bagian tetap dari query katalog publik sejak bab ini. Field tersebut sudah ada pada model Bab 3; record dengan `published_at: None` adalah draft dan tidak boleh bocor ke halaman publik. Halaman admin memakai query terpisah jika perlu membaca semua produk.

Penjelasan:

- `Query(filters): Query<ProductFilters>` mengambil query string, bukan body POST.
- `contains` mencari teks pada kolom nama produk.
- `eq` membandingkan kategori secara persis.
- `limit` dan `offset` membatasi hasil per halaman.
- Urutan `name` lalu `id` memberi urutan deterministik ketika beberapa produk memiliki nama yang sama.
- `saturating_sub` dan `saturating_mul` menjaga perhitungan offset agar tidak underflow/overflow. Jika nomor halaman masih dapat di-decode tetapi berada di luar jumlah halaman, query menghasilkan daftar kosong; jika nilainya tidak muat ke `u32`, fallback `#[default = 1]` mengembalikannya ke halaman pertama.
- Query mengambil `per_page + 1` baris. Dengan `per_page = 12`, database hanya diminta mengembalikan maksimal 13 baris. Baris ke-13 menjadi penanda bahwa halaman berikutnya ada, lalu dibuang sebelum data dikirim ke view. Jumlah item yang tampil tetap maksimal 12.

### Kasus tepi pagination dan batas ukuran

| Jumlah hasil tersisa dari offset | Baris yang diambil | `has_next_page` | Baris yang dikirim ke view |
|---:|---:|---:|---:|
| 0 | 0 | `false` | 0 |
| 12 | 12 | `false` | 12 |
| 13 | 13 | `true` | 12 |
| 25 | 13 | `true` | 12 |

Kasus tepat 12 hasil penting: query tidak menerima baris ke-13, sehingga tombol Berikutnya tidak muncul secara keliru. Pada 13 hasil, baris ekstra membuktikan masih ada data dan dihapus dengan `pop()`, lalu halaman kedua akan berisi satu item. Jika pengguna membuka nomor halaman yang terlalu jauh, handler mengirim daftar kosong dan `has_next_page = false`; template tetap dapat menawarkan tautan Sebelumnya untuk mengurangi nomor halaman.

`per_page` pada contoh ini adalah konstanta server `12`, bukan nilai dari query string. Karena itu, `per_page + 1` selalu `13` dan tidak mendekati batas ukuran query yang praktis. Bila ukuran halaman kelak dapat dikonfigurasi atau diminta klien, tetapkan batas maksimum aplikasi (misalnya 100) sebelum menghitung `limit`, dan jangan meneruskan nilai tak terbatas dari pengguna langsung ke query. Batas backend dapat berbeda menurut database/driver, jadi tutorial tidak mengasumsikan satu angka maksimum lintas database.

Contoh URL:

| URL | Hasil |
|---|---|
| `/katalog` | Semua produk yang sudah dipublikasikan, halaman pertama |
| `/katalog?search=beras` | Nama produk mengandung beras |
| `/katalog?category=Sembako` | Kategori Sembako |
| `/katalog?search=minyak&page=2` | Pencarian minyak, halaman kedua |

### Karakter khusus pada query string

Nilai pencarian harus dikodekan sebagai bagian dari URL. Karakter yang memiliki arti khusus dalam query string perlu memakai percent-encoding agar tidak dibaca sebagai pemisah parameter atau karakter kontrol:

| URL | Nilai `filters.search` setelah decoding | Alasan |
|---|---|---|
| `/katalog?search=kopi%20%26%20teh` | `kopi & teh` | `%26` menjaga ampersand tetap menjadi bagian nilai pencarian, bukan pemisah parameter. |
| `/katalog?search=100%25%20gula` | `100% gula` | `%25` mewakili tanda persen literal. |
| `/katalog?search=teh%2Bjahe` | `teh+jahe` | `%2B` mewakili tanda plus literal; pada query form-encoded, tanda `+` tanpa encoding biasanya dibaca sebagai spasi. |

Browser biasanya melakukan encoding saat form GET dikirim. Saat membentuk URL secara manual atau dari JavaScript, encode setiap nilai parameter, bukan seluruh URL sekaligus. Jangan menggabungkan teks mentah yang mengandung `&`, `+`, atau `%` ke query string.

## 🖼️ Update View

Di `resources/views/products/index.html`, tambahkan form pencarian:

~~~html
<form method="GET" action="{{ route("products::index") }}" class="card card-border mb-6 bg-base-100 shadow-sm">
    <div class="card-body">
        <div class="grid grid-cols-1 gap-3 md:grid-cols-[1fr_16rem_auto] md:items-end">
            <fieldset class="fieldset w-full">
                <legend class="fieldset-legend">Cari produk</legend>
                <input
                    type="search"
                    name="search"
                    value="{{ filters.search or "" }}"
                    placeholder="Nama produk..."
                    class="input w-full"
                >
            </fieldset>

            <fieldset class="fieldset w-full">
                <legend class="fieldset-legend">Kategori</legend>
                <select name="category" class="select w-full">
        <option value="">Semua Kategori</option>
        <option value="Sembako" {% if filters.category == "Sembako" %}selected{% endif %}>Sembako</option>
        <option value="Minuman" {% if filters.category == "Minuman" %}selected{% endif %}>Minuman</option>
        <option value="Makanan Ringan" {% if filters.category == "Makanan Ringan" %}selected{% endif %}>Makanan Ringan</option>
                </select>
            </fieldset>

            <button type="submit" class="btn btn-primary">Terapkan filter</button>
        </div>
    </div>
</form>
~~~

Untuk pagination, gunakan helper route dan keyword arguments agar parameter query di-encode dengan benar:

~~~html
<nav class="join mt-8 flex justify-center" aria-label="Pagination">
    {% if filters.page > 1 %}
        <a class="btn join-item btn-outline" href="{{ route(
            "products::index",
            page=filters.page - 1,
            search=filters.search|default("", true),
            category=filters.category|default("", true)
        ) }}">
            « Sebelumnya
        </a>
    {% endif %}

    <span class="btn join-item btn-active" aria-current="page">Halaman {{ filters.page }}</span>

    {% if has_next_page %}
        <a class="btn join-item btn-outline" href="{{ route(
            "products::index",
            page=filters.page + 1,
            search=filters.search|default("", true),
            category=filters.category|default("", true)
        ) }}">
            Berikutnya »
        </a>
    {% endif %}
</nav>
~~~

Parameter `search` dan `category` bertipe `Option<String>`, sehingga keduanya dapat bernilai `None` ketika pengguna membuka katalog tanpa filter. Helper `route()` membutuhkan nilai parameter berupa string, angka, atau map dengan `id`; karena itu, normalisasikan nilai opsional di template dengan `|default("", true)` sebelum meneruskannya. Argumen `true` juga mengganti nilai kosong/none, bukan hanya variabel yang tidak terdefinisi.

Status halaman berikutnya ditentukan oleh `has_next_page`, bukan dari banyaknya baris yang akhirnya ditampilkan. Pola satu-baris-ekstra hanya dipakai untuk mengetahui apakah masih ada hasil setelah halaman saat ini; ia tidak menghitung total record atau jumlah seluruh halaman. Jika UI kelak membutuhkan nomor halaman terakhir atau jumlah hasil, gunakan paginator resmi framework atau query count yang sesuai.

## 🧯 Catatan Jebakan

- **Query struct tidak dapat dikirim ke view** — tambahkan `#[derive(Serialize)]`.
- **`page=0` menyebabkan underflow** — gunakan default dan aturan `min_value(1)`.
- **Parameter buruk membuat seluruh halaman gagal** — field dengan fallback seperti `Option<T>` dan `#[default]` diproses secara lenient.
- **Pagination tidak stabil** — selalu gunakan urutan deterministik, termasuk tie-breaker seperti kolom `id`.
- **Parameter route bernilai `None`** — normalisasikan `Option<String>` dengan `|default("", true)` sebelum mengirimkannya ke helper `route()`.
- **Tombol Berikutnya muncul pada halaman terakhir** — ambil satu baris ekstra dan kirimkan boolean `has_next_page` ke view.

## ✅ Ringkasan Bab 4

- Query string dibaca melalui `Query<ProductFilters>`.
- Struct filter menggunakan `#[laravel::query]` dengan fallback lenient per field.
- Query katalog publik selalu mengecualikan produk dengan `published_at: None`.
- Validasi angka memakai `min_value`, bukan `min`.
- Pencarian dan kategori diterapkan dengan typed query builder.
- Nilai filter dikirim kembali ke view.

Bab berikutnya membangun register, login, logout, dan session menggunakan sistem autentikasi bawaan framework.
