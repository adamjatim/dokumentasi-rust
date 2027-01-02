# Bab 01 — Setup & Instalasi

###### [← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & View →](./02-routing-handler-view.md)

---

## 🎯 Tujuan Bab

Sebelum membangun katalog, login, kasir, atau pengelolaan stok, kita perlu memastikan proyek Laravel for Rust dapat dibuat dan dijalankan dengan benar.

Bab ini menggunakan **Laravel for Rust v0.7.0** sebagai baseline. Seluruh contoh harus dibaca dengan versi tersebut, bukan otomatis mengikuti API versi terbaru. Laravel for Rust masih berada dalam tahap beta, sehingga perubahan antarversi dapat memengaruhi API maupun konfigurasi.

Di akhir bab, target kita:

- Laravel CLI terpasang dan dapat dikenali oleh terminal.
- Proyek **toko-grosir** dibuat dari skeleton resmi Laravel for Rust.
- Framework menggunakan SQLite.
- Dependensi frontend terpasang.
- Migrasi bawaan berhasil dijalankan.
- Aplikasi dapat dijalankan dan halaman awal dapat diakses di **http://127.0.0.1:8000**.

> **Prinsip penting:** mulai dari skeleton resmi. Jangan membuat ulang **src/main.rs**, **src/app.rs**, konfigurasi database, atau struktur direktori secara manual sebelum memahami isi yang sudah disediakan generator. Skeleton adalah bagian dari kontrak versi framework yang sedang kita gunakan.

---

## 🔧 Prasyarat

Pastikan perangkat pengembangan sudah memiliki komponen berikut.

### Git

Git digunakan untuk mengambil skeleton proyek dan mengelola riwayat perubahan.

- **Debian / Ubuntu:**

  ~~~bash
  sudo apt update
  sudo apt install git
  ~~~

- **Windows:** pasang melalui [Git for Windows](https://git-scm.com/install/windows).
- **macOS:** pasang melalui Xcode Command Line Tools atau installer Git.

Atur identitas Git jika belum pernah dilakukan:

~~~console
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
~~~

### Rust 1.99 atau lebih baru

Laravel for Rust v0.7.0 membutuhkan Rust **1.99 atau lebih baru**. Gunakan rustup agar toolchain dapat dikelola dan diperbarui.

- **Linux / macOS:**

  ~~~bash
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
  source "$HOME/.cargo/env"
  ~~~

- **Windows:** unduh dan jalankan installer dari [rustup.rs](https://rustup.rs).

Jika Rust sudah terpasang, perbarui toolchain stable:

~~~console
rustup update stable
rustup default stable
~~~

Verifikasi:

~~~console
rustc --version
cargo --version
~~~

Pastikan versi rustc yang tampil tidak lebih rendah dari 1.99. Jika terminal masih menemukan versi lama, periksa toolchain aktif dengan:

~~~console
rustup show
~~~

### C Compiler dan linker

Sebagian dependensi Rust dapat membutuhkan compiler native dan linker. Pilih toolchain yang sesuai dengan target sistem operasi.

- **Debian / Ubuntu:**

  ~~~bash
  sudo apt install build-essential
  ~~~

- **macOS:**

  ~~~bash
  xcode-select --install
  ~~~

- **Windows:** untuk target MSVC, pasang **Visual Studio Build Tools** dengan workload *Desktop development with C++*. Ikuti kebutuhan target Rust yang digunakan. MSYS2/GCC hanya diperlukan jika memang menggunakan target GNU; jangan mencampur toolchain MSVC dan GNU tanpa alasan.

### Node.js

Node.js digunakan untuk memasang dan membangun aset frontend melalui Vite Plus pada skeleton Laravel Rust v0.7.0. Ikuti rentang `engines` yang tercantum pada `package.json` skeleton; baseline v0.7.0 mendukung Node `^22.18.0 || ^24.11.0 || >=26.0.0`:

- Node.js 22.18.x atau lebih baru pada major 22.
- Node.js 24.11.x atau lebih baru pada major 24.
- Node.js 26 atau lebih baru.

Gunakan versi LTS yang memenuhi rentang tersebut. Unduh dari [nodejs.org](https://nodejs.org/en/download).

Verifikasi:

~~~console
node --version
npm --version
~~~

### Toolchain C/C++ di Windows: MSYS2 (opsional)

Jika kamu juga mengembangkan program C/C++ di VS Code, MSYS2 tetap menjadi pilihan yang valid untuk memasang GCC, GDB, dan toolchain MinGW-w64. Untuk instalasi baru, pilih environment **UCRT64**; jangan mengikuti tutorial lama yang masih mengarahkan ke MINGW64.

1. Unduh installer dari [situs resmi MSYS2](https://www.msys2.org/).
2. Buka terminal **MSYS2 UCRT64** dari Start Menu.
3. Perbarui paket dan pasang toolchain:

~~~bash
pacman -Syu
# Jika terminal diminta ditutup, buka kembali MSYS2 UCRT64, lalu:
pacman -S --needed base-devel mingw-w64-ucrt-x86_64-toolchain
~~~

Direktori binari default adalah `C:\msys64\\ucrt64\\bin`. Untuk VS Code C/C++, arahkan `compilerPath` ke `C:\msys64\\ucrt64\\bin\\g++.exe` dan pastikan direktori tersebut tersedia di PATH bila compiler dipanggil dari terminal Windows.

**Penting untuk Rust:** toolchain GCC dari MSYS2 tidak menggantikan linker dan library Visual C++ yang dibutuhkan target Rust Windows MSVC (default rustup). Gunakan Visual Studio Build Tools untuk target MSVC. MSYS2/MinGW-w64 relevan jika kamu memang memilih target Rust GNU, misalnya `x86_64-pc-windows-gnu` (pasang dengan `rustup target add x86_64-pc-windows-gnu`, lalu build menggunakan `cargo build --target x86_64-pc-windows-gnu`); jangan mencampur kedua ABI dalam satu build.

### Laravel CLI

Laravel CLI adalah alat resmi untuk membuat proyek Laravel dan menjalankan perintah aplikasi. CLI ini berbeda dari Laravel Installer lama yang biasa digunakan pada proyek PHP.

- **Linux / macOS:**

  ~~~bash
  curl -fsSL https://laravel.com/install.sh | sh
  ~~~

- **Windows PowerShell:**

  ~~~powershell
  powershell -ExecutionPolicy Bypass -c "irm https://laravel.com/install.ps1 | iex"
  ~~~

Installer menempatkan executable Laravel CLI di **~/.laravel/bin** pada Linux/macOS atau direktori **%USERPROFILE%\\.laravel\\bin** pada Windows, lalu menambahkan lokasi tersebut ke PATH. Buka terminal baru setelah instalasi.

Verifikasi:

~~~console
laravel --version
~~~

Pastikan output menunjukkan **Laravel CLI**, bukan Laravel Installer versi Composer atau executable lain yang kebetulan bernama laravel.

Jika ada konflik PATH:

- Linux/macOS: periksa semua executable dengan **which -a laravel**.
- Windows PowerShell: periksa dengan **Get-Command laravel -All**.

Atur urutan PATH agar Laravel CLI yang baru terpasang ditemukan lebih dahulu.

> **Catatan:** https://laravel.com/install.sh dan https://laravel.com/install.ps1 adalah installer Laravel CLI resmi. Keduanya bukan installer khusus Laravel PHP. CLI tersebut dapat digunakan untuk membuat aplikasi Laravel dalam bahasa yang didukung, termasuk Rust.

---

## 🆕 Membuat Proyek

Buat proyek dari direktori kerja:

~~~console
laravel new toko-grosir --rust
cd toko-grosir
~~~

Flag **--rust** memilih Laravel for Rust tanpa perlu menjawab pilihan bahasa secara interaktif.

Generator akan mengambil skeleton aplikasi Laravel for Rust, membuat konfigurasi awal termasuk .env dan APP_KEY, memasang dependensi frontend, serta melakukan kompilasi awal. Proses pertama dapat memerlukan waktu karena dependensi Rust perlu diunduh dan dikompilasi.

Periksa versi framework pada Cargo.toml. Untuk tutorial ini, dependensi utama harus berada pada seri **0.7**:

~~~toml
laravel-rust = { version = "=0.7.0", features = ["database-postgres", "redis", "sqs"] }
~~~

Contoh di atas menggambarkan konfigurasi awal skeleton v0.7.0. Kita akan mengganti driver database pada bagian SQLite berikutnya. Jangan mengganti versi framework ke branch `main` tanpa meninjau perubahan API.

### Mengapa menggunakan skeleton resmi?

Skeleton bukan sekadar kumpulan folder kosong. Di dalamnya sudah ada pola bootstrap aplikasi, konfigurasi, route awal, migration, dan integrasi frontend yang disesuaikan dengan framework. Mengganti file inti dengan contoh dari versi lain dapat menyebabkan API tidak cocok atau aplikasi gagal dikompilasi.

---

## 🗂️ Mengenali Struktur Proyek

Setelah generator selesai, periksa struktur proyek yang benar-benar dibuat. Skeleton v0.7.0 menyediakan beberapa bagian utama berikut:

~~~text
toko-grosir/
├── .cargo/
├── .env
├── .env.example
├── Cargo.toml
├── package.json
├── vite.config.ts
├── resources/
│   ├── css/
│   ├── js/
│   └── views/
├── database/
│   ├── migrations/
│   └── schema/
└── src/
    ├── app.rs
    ├── config/
    ├── console/
    ├── events/
    ├── http/
    │   ├── handlers/
    │   └── middleware/
    ├── listeners/
    ├── models/
    ├── routes/
    ├── lib.rs
    └── main.rs
~~~

Daftar di atas adalah gambaran direktori penting, bukan daftar lengkap seluruh file. File tambahan seperti Cargo.lock, src/testing.rs, dan konfigurasi lain dapat dibuat oleh generator.

Beberapa file yang perlu dikenali:

| File / direktori | Tanggung jawab |
|---|---|
| Cargo.toml | Metadata paket, versi Rust, dependensi, dan fitur Cargo |
| src/main.rs | Entry point executable |
| src/lib.rs | Deklarasi modul library aplikasi |
| src/app.rs | Perakitan aplikasi: routing, middleware, migration, dan konfigurasi |
| src/routes/ | Route aplikasi; `web.rs` menjadi aggregator dan `web/` menyimpan modul route per domain |
| src/http/handlers/ | Handler untuk menangani request |
| src/http/middleware/ | Middleware HTTP |
| src/models/ | Model dan representasi domain |
| src/config/ | Konfigurasi aplikasi |
| database/migrations/ | Definisi perubahan skema database |
| resources/views/ | Template server-rendered |
| resources/css/ dan resources/js/ | Aset frontend |
| vite.config.ts | Konfigurasi Vite Plus dan plugin frontend |

> **Jangan menghapus direktori bawaan hanya karena belum digunakan pada Bab 1.** Beberapa direktori dan modul sudah menjadi bagian dari struktur skeleton resmi. Kita akan menambah atau mengubah isinya secara bertahap ketika fitur terkait dibahas.

---

## 🧱 Mengenali Bootstrap Aplikasi

Ada tiga file yang perlu dibedakan.

### src/main.rs

Pada skeleton v0.7.0, entry point menjalankan konfigurasi aplikasi melalui library crate bernama app. Bentuk dasarnya:

~~~rust
fn main() -> std::process::ExitCode {
    app::configure().run()
}
~~~

Jangan mengganti entry point tersebut dengan pola inisialisasi dari contoh Laravel Rust versi lain. Skeleton resmi juga dapat memuat allocator global dan konfigurasi tambahan; pertahankan isi hasil generator.

### src/lib.rs

File ini mendeklarasikan modul aplikasi dan mengekspor fungsi konfigurasi dari src/app.rs. Skeleton memberi nama library crate sebagai app melalui bagian [lib] di Cargo.toml.

Karena itu, jangan mengasumsikan bahwa crate:: di main.rs merujuk ke library crate. Binary dan library adalah crate yang berbeda.

### src/app.rs

File ini merupakan tempat utama aplikasi dirakit. Skeleton v0.7.0 menggunakannya untuk menghubungkan route, middleware, migration, dan konfigurasi aplikasi.

Dengan demikian, kita **tidak** membuat bootstrap kedua di main.rs atau membuat konfigurasi route terpisah yang tidak pernah dipanggil aplikasi. Ketika Bab 2 membahas routing, kita akan mengubah route yang memang terhubung melalui konfigurasi aplikasi ini.

---

## 🗄️ Menggunakan SQLite

Skeleton awal Laravel Rust v0.7.0 menggunakan PostgreSQL. Untuk tutorial Toko Grosir, kita memilih SQLite agar pengembangan awal tidak membutuhkan server database terpisah.

### 1. Mengubah fitur database di Cargo.toml

Cari dependensi laravel-rust yang dihasilkan generator. Ganti fitur PostgreSQL dengan SQLite:

~~~toml
laravel-rust = { version = "=0.7.0", features = ["database-sqlite", "redis", "sqs"] }
~~~

Pada tahap awal, fitur redis dan sqs boleh dihilangkan jika aplikasi belum menggunakannya. Jangan menghapus atau mengganti dependensi lain secara membabi buta; pertahankan dependensi yang memang dibutuhkan file skeleton.

Jika ingin memulai dengan fitur database saja, konfigurasi dependensinya dapat disederhanakan menjadi:

~~~toml
laravel-rust = { version = "=0.7.0", features = ["database-sqlite"] }
~~~

Pastikan pilihan fitur tersebut konsisten dengan fitur lain yang digunakan aplikasi. Jika nanti mengaktifkan queue, cache, atau layanan lain, tambahkan driver yang dibutuhkan pada saat fitur tersebut diperkenalkan.

### 2. Mengubah konfigurasi .env

Buka .env, lalu ubah konfigurasi database menjadi:

~~~env
DB_CONNECTION=sqlite
DATABASE_URL=sqlite://storage/app/database.sqlite?mode=rwc
APP_LOCALE=en
APP_FALLBACK_LOCALE=en
~~~

Pastikan tidak ada definisi DB_CONNECTION atau DATABASE_URL lain yang bertentangan di file yang sama.

Parameter mode=rwc meminta SQLite membuka database untuk membaca dan menulis, serta membuat file database apabila belum tersedia. Direktori induknya tetap harus dapat diakses oleh proses aplikasi.

> **Penting:** jangan menambahkan konfigurasi database manual ke src/config/database.rs sebelum memeriksa konfigurasi yang sudah dihasilkan skeleton. Konfigurasi bawaan framework membaca environment dan menghubungkan driver berdasarkan fitur Cargo yang diaktifkan. Hindari mendaftarkan koneksi yang sama dua kali.

### 3. Menjalankan migrasi

Setelah driver SQLite dan .env disesuaikan, jalankan migration dan seeder default pada database development:

~~~console
laravel migrate:fresh --seed
~~~

Perintah ini menggunakan console command milik aplikasi. Pastikan proses migrasi selesai tanpa error.

Jika terjadi error driver database, periksa tiga hal berikut:

1. Fitur database-sqlite sudah diaktifkan di Cargo.toml.
2. DB_CONNECTION bernilai sqlite.
3. DATABASE_URL menunjuk ke lokasi database yang benar dan direktori induknya dapat ditulis.

---

## 🎨 Frontend: Tailwind CSS, Vite Plus, dan daisyUI

Skeleton resmi v0.7.0 sudah membawa integrasi frontend berbasis Vite Plus dan Tailwind CSS v4. File `.env.example` juga menyediakan `APP_LOCALE` dan `APP_FALLBACK_LOCALE`; salin/pertahankan konfigurasi tersebut saat menyiapkan `.env`. Pertahankan stack frontend yang dihasilkan generator.

Dokumentasi Toko Grosir menggunakan **MiniJinja untuk server-rendered view** dan **daisyUI 5 sebagai component/design system** di atas Tailwind CSS v4:

- **MiniJinja** merender template HTML di sisi server.
- **Tailwind CSS v4** menyediakan utility class untuk layout dan komposisi halaman.
- **daisyUI 5** menyediakan komponen semantik seperti `navbar`, `card`, `btn`, `input`, `select`, `badge`, `alert`, dan `table`.
- **Vite Plus** menjalankan toolchain frontend; entry point tetap dikelola melalui `vite.config.ts`.

Laravel Rust v0.7.0 sudah menyediakan dukungan MiniJinja. Kita tidak perlu membuat ulang integrasi framework untuk mengaktifkan template. Styling tidak mengubah route, handler, context, validasi, otorisasi, atau alur bisnis.

Untuk saat ini:

1. Pertahankan `vite.config.ts` hasil generator.
2. Pertahankan konfigurasi Tailwind CSS v4 dan plugin Vite bawaan.
3. Jangan menyalin konfigurasi Vite dari tutorial Tailwind versi lama.
4. Jangan menghapus paket Inertia/React dari skeleton sebelum memastikan tidak ada konfigurasi atau script yang masih bergantung padanya.

### Menambahkan daisyUI 5

Kita menggunakan **daisyUI 5** sebagai component library untuk template MiniJinja. daisyUI berupa class CSS, bukan komponen React/Vue, sehingga template HTML server-rendered dapat menggunakannya secara langsung.

Pasang sebagai development dependency:

~~~bash
npm install -D daisyui@^5
~~~

Buka `resources/css/app.css`. Pertahankan import Tailwind CSS yang sudah ada, tambahkan source template MiniJinja, lalu aktifkan plugin daisyUI:

~~~css
@import "tailwindcss";

/* Pastikan class yang hanya muncul di template MiniJinja ikut dipindai. */
@source "../views";

@theme {
    --font-sans:
        'Instrument Sans', ui-sans-serif, system-ui, -apple-system, sans-serif, 'Apple Color Emoji', 'Segoe UI Emoji',
        'Segoe UI Symbol', 'Noto Color Emoji';
}

@plugin "daisyui" {
    themes: light --default;
}
~~~

Jika file tersebut sudah memiliki `@source "../js"` atau pengecualian source lain dari skeleton, pertahankan directive tersebut. Jangan menambahkan `@import "tailwindcss"` untuk kedua kalinya.

### Palet warna dan komposisi tema

Tampilan mengikuti arah visual `sembako-rs`: latar warm-neutral, surface putih, teks zinc gelap, border tipis, dan tombol utama hampir hitam. DaisyUI tetap digunakan untuk seluruh komponen; kita hanya menyesuaikan token tema agar warna antarkomponen konsisten.

Tambahkan custom theme berikut setelah konfigurasi plugin daisyUI:

~~~css
@plugin "daisyui/theme" {
    name: "light";
    default: true;
    color-scheme: light;

    --color-base-100: #ffffff;
    --color-base-200: #f6f6f4;
    --color-base-300: #e4e4e7;
    --color-base-content: #18181b;

    --color-primary: #18181b;
    --color-primary-content: #ffffff;

    --color-secondary: #52525b;
    --color-secondary-content: #ffffff;

    --color-accent: #71717a;
    --color-accent-content: #ffffff;

    --color-neutral: #27272a;
    --color-neutral-content: #fafafa;

    --color-info: #52525b;
    --color-info-content: #ffffff;

    --color-success: #047857;
    --color-success-content: #ffffff;

    --color-warning: #b45309;
    --color-warning-content: #ffffff;

    --color-error: #b91c1c;
    --color-error-content: #ffffff;

    --radius-selector: 0.375rem;
    --radius-field: 0.375rem;
    --radius-box: 0.5rem;

    --depth: 0;
    --noise: 0;
}
~~~

Gunakan semantic class DaisyUI dalam template, bukan warna hard-coded pada setiap komponen:

| Area | Pola tampilan |
|---|---|
| Latar halaman | `bg-base-200` |
| Panel/card | `card card-border bg-base-100` |
| Teks utama | `text-base-content` |
| Tombol utama | `btn btn-primary` |
| Tombol sekunder | `btn btn-outline` atau `btn btn-ghost` |
| Field form | `input`, `select`, `textarea` |
| Status | `badge` dengan varian semantic |
| Notifikasi | `alert` dengan varian semantic |
| Tabel | `table` atau `table table-zebra` |

Warna primary sengaja dibuat gelap dan netral agar tombol utama tidak terlalu menonjol secara kromatis. Warna success, warning, dan error tetap dipertahankan sebagai penanda status; gunakan seperlunya. Hindari shadow besar, gradasi dekoratif, radius berlebihan, serta penggunaan warna primer pada setiap judul dan angka.

**Batas tanggung jawab:** daisyUI hanya mengatur tampilan. Form submit, CSRF, validasi, otorisasi, dropdown interaktif, dan state aplikasi tetap ditangani oleh HTML, MiniJinja, handler, serta JavaScript/native browser API jika memang diperlukan.

Jika dependensi frontend perlu dipasang ulang, jalankan dari direktori proyek:

~~~console
npm install
~~~

Untuk tahap ini kita tidak perlu membuat ulang `vite.config.ts` atau menambahkan konfigurasi Vite kedua.

---

## 🔐 Memahami .env dan APP_KEY

File .env menyimpan konfigurasi lokal seperti nama aplikasi, URL, database, dan kredensial layanan.

Beberapa variabel penting:

| Variabel | Kegunaan |
|---|---|
| APP_NAME | Nama aplikasi |
| APP_ENV | Lingkungan aplikasi, misalnya local |
| APP_KEY | Kunci enkripsi aplikasi |
| APP_DEBUG | Mengaktifkan detail debug |
| APP_URL | URL dasar aplikasi |
| ASSET_URL | URL dasar CDN untuk aset hasil build Vite; opsional |
| DB_CONNECTION | Driver database |
| DATABASE_URL | Alamat koneksi database |

Generator Laravel CLI membuat file .env dan menghasilkan APP_KEY secara otomatis. Jangan mengosongkan atau membagikan nilai tersebut. Jangan commit .env ke repository karena file ini dapat berisi rahasia.

Untuk contoh aplikasi pada dokumentasi ini, atur setidaknya dua nilai berikut pada `.env`:

~~~env
APP_NAME="Toko Grosir"
APP_URL=http://127.0.0.1:8000
~~~

Nilai `APP_NAME` digunakan global `app_name` pada template MiniJinja, sedangkan `APP_URL` menjadi URL dasar saat aplikasi membuat URL di luar request. Pada Laravel Rust v0.7.0, `ASSET_URL` juga digunakan oleh helper `vite()` untuk membentuk URL aset. Biarkan kosong untuk menyajikan aset dari host aplikasi; isi hanya jika `public/build` benar-benar dipublikasikan ke CDN dan manifest tetap tersedia di server.

Untuk pengembangan lokal, konfigurasi APP_DEBUG=true dapat membantu diagnosis. Sebelum deployment, ubah konfigurasi lingkungan ke mode produksi dan nonaktifkan debug.

---

## 🚀 Menjalankan Aplikasi

Sebelum menjalankan server, pastikan migrasi database telah berhasil:

~~~console
laravel migrate:fresh --seed
~~~

Kemudian jalankan seluruh proses pengembangan:

~~~console
npm run dev
~~~

Script `dev` pada `package.json` skeleton v0.7.0 menjalankan server aplikasi, queue worker, dan Vite Plus (`vp dev`) secara bersamaan melalui script `dev:server`, `dev:queue`, dan `dev:vite`.

Buka alamat berikut di browser:

~~~text
http://127.0.0.1:8000
~~~

Jika ingin menjalankan server Rust saja tanpa watcher dan proses frontend:

~~~console
cargo run
~~~

Perlu diingat, cargo run tidak menggantikan seluruh proses yang dijalankan npm run dev. Untuk pengembangan tampilan dengan hot reload, gunakan npm run dev.

### Memeriksa route

Untuk melihat route yang telah didaftarkan:

~~~console
laravel route:list
~~~

Skeleton resmi memiliki route awal, sehingga jangan mengharapkan hasil 404 kosong seperti proyek yang belum mendaftarkan route sama sekali.

---

## 🧪 Pemeriksaan Dasar

Gunakan perintah berikut untuk memeriksa proyek:

~~~console
cargo check
cargo fmt --check
cargo test
npm run check
~~~

Keterangan:

- cargo check memeriksa kompilasi Rust tanpa menghasilkan executable final.
- cargo fmt --check memeriksa format kode Rust.
- cargo test menjalankan pengujian Rust.
- npm run check menjalankan pemeriksaan frontend sesuai script skeleton.

Tidak semua pemeriksaan harus menghasilkan output yang panjang. Yang penting, proses selesai dengan status sukses dan tidak ada error.

---

## 🧯 Masalah yang Sering Ditemui

### Perintah laravel tidak ditemukan

Buka terminal baru setelah instalasi CLI. Periksa PATH dan pastikan direktori ~/.laravel/bin atau %USERPROFILE%\.laravel\bin sudah masuk.

### laravel --version menunjukkan Laravel Installer

Ada executable lain bernama laravel yang ditemukan lebih dahulu. Periksa dengan which -a laravel atau Get-Command laravel -All, kemudian atur urutan PATH.

### Error linker atau C compiler

Pastikan compiler dan linker yang sesuai dengan target Rust sudah terpasang. Pada Windows, pastikan workload C++ untuk MSVC tersedia jika menggunakan target MSVC.

### Error database SQLite

Pastikan fitur Cargo dan konfigurasi .env sama-sama menunjuk ke SQLite. Periksa juga izin tulis direktori storage/app.

### Aset frontend tidak ditemukan

Jalankan `npm install` dari direktori proyek dan periksa output Vite Plus. Jangan membuat ulang konfigurasi Vite sebelum memastikan file konfigurasi bawaan tidak sekadar belum dijalankan.

---

## ✅ Ringkasan Bab 1

Pada akhir bab ini, proyek Toko Grosir seharusnya:

- Menggunakan Laravel for Rust seri **0.7**.
- Dibuat dari skeleton resmi dengan laravel new toko-grosir --rust.
- Memiliki Rust 1.99 atau lebih baru dan Node.js yang memenuhi rentang versi skeleton.
- Menggunakan Laravel CLI resmi.
- Menggunakan SQLite melalui fitur database-sqlite.
- Memiliki .env dengan APP_KEY yang dihasilkan CLI.
- Mempertahankan bootstrap resmi di src/main.rs, src/lib.rs, dan src/app.rs.
- Berhasil menjalankan migrasi.
- Dapat dijalankan melalui npm run dev.
- Dapat diperiksa melalui cargo check, cargo test, dan npm run check.

Bab ini sengaja belum membangun katalog produk, model, autentikasi, role, kasir, atau stok. Kita akan menambahkan fitur tersebut secara bertahap pada bab berikutnya.

Bab selanjutnya, [02-routing-handler-view.md](./02-routing-handler-view.md), mulai membahas routing, handler, dan view MiniJinja berdasarkan API Laravel Rust v0.7.0.

---

###### [← Kembali ke Daftar Isi](./README.md) | [Lanjut ke 02: Routing, Handler, & View →](./02-routing-handler-view.md)
