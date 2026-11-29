# BebasPDF

Aplikasi desktop **gratis dan open source** untuk melihat, mengedit, dan mengonversi PDF, mirip NitroPDF. Berjalan di **Windows, Linux, dan macOS**. Semua fiturnya gratis, tanpa versi berbayar, tanpa watermark, dan tanpa akun.

![Editor](docs/tangkapan-editor.png)

## Fitur

### 1. Penampil PDF
- Membuka banyak PDF sekaligus dalam tab, termasuk PDF yang dikunci kata sandi
- Thumbnail halaman di sisi kiri, navigasi halaman, zoom (Ctrl + roda mouse, sesuai lebar, sesuai halaman)
- Mencari teks (Enter = berikutnya, Shift+Enter = sebelumnya) dengan sorotan hasil
- Menyalin teks dari area tertentu atau seluruh halaman
- Mencetak
- Seret dan lepas file ke jendela untuk membukanya

### 2. Editor PDF
| Alat | Fungsi |
|---|---|
| Kotak teks | Menambah teks baru (bisa tetap jadi anotasi yang bisa diedit, atau ditanam permanen) |
| Edit teks | Mengganti teks yang sudah ada (lihat catatan di bawah) |
| Sorot / Garis bawah / Coret | Menandai teks |
| Kotak, Elips, Panah | Menggambar bentuk |
| Pena | Menggambar bebas, misalnya tanda tangan |
| Catatan | Menempel catatan (sticky note) |
| Gambar | Menyisipkan gambar atau foto tanda tangan |
| Tutup putih | Menutup area dengan kotak putih |
| Redaksi | Menghapus permanen teks dan gambar di suatu area (untuk data rahasia) |
| Hapus anotasi | Klik anotasi untuk menghapusnya |

Operasi halaman: putar, hapus, pindah urutan (seret thumbnail), sisipkan halaman kosong, sisipkan halaman dari PDF lain, ekstrak halaman, gabung, pecah.

Operasi dokumen: watermark, nomor halaman, kunci kata sandi (AES-256), kompres ukuran file.

Semua perubahan bisa dibatalkan dengan **Urungkan (Ctrl+Z)** dan **Ulangi (Ctrl+Y / Ctrl+Shift+Z)**.

### 3. Konversi dari PDF
- **PDF → Word (.docx)**: tata letak, paragraf, tabel, dan gambar dipertahankan sebisa mungkin (memakai pdf2docx)
- **PDF → Excel (.xlsx)**: tabel di tiap halaman dideteksi dan dimasukkan ke lembar Excel. Angka benar-benar jadi angka, bukan teks. Halaman tanpa tabel diekspor sebagai baris teks.
- **PDF → PowerPoint (.pptx)**: setiap halaman menjadi satu slide (sebagai gambar), dan teks halaman disalin ke catatan pembicara
- **PDF → Gambar (PNG/JPG)**: resolusi bisa diatur (50 sampai 600 dpi)

### 4. Konversi ke PDF
- **Word, Excel, PowerPoint → PDF** (.doc, .docx, .odt, .rtf, .txt, .xls, .xlsx, .ods, .csv, .ppt, .pptx, .odp) lewat **LibreOffice** (gratis, perlu dipasang terpisah)
- **Gambar → PDF** (.png, .jpg, .bmp, .gif, .tiff, .webp): satu gambar per halaman, bisa digabung jadi satu PDF, dan ukuran halaman bisa mengikuti gambar atau A4
- File Office atau gambar juga bisa langsung dibuka lewat menu **Buka**. Aplikasi akan mengonversinya ke PDF lalu menampilkannya untuk diedit.

Konversi banyak file sekaligus (batch) didukung.

---

## Cara memasang (pengguna biasa)

Installer dibuat otomatis oleh GitHub Actions (lihat bagian [Membuat installer](#membuat-installer)). Setelah punya file installernya:

### Windows
1. Jalankan `BebasPDF-1.0.0-windows-setup.exe`.
2. Jika muncul peringatan **"Windows protected your PC"**, klik **More info → Run anyway**. Peringatan ini muncul karena installer tidak ditandatangani sertifikat berbayar, bukan karena berbahaya.
3. Ikuti langkah instalasi. Centang "Buka file PDF dengan BebasPDF" jika ingin menjadikannya aplikasi PDF utama.
4. Untuk konversi Word/Excel/PowerPoint → PDF, pasang **LibreOffice** dari https://www.libreoffice.org/download/

Tersedia juga versi portable (`...-windows-portable.zip`): ekstrak, lalu jalankan `BebasPDF.exe`.

### Linux (Ubuntu, Debian, Mint, Pop!_OS, dll.)
```bash
sudo apt install ./bebaspdf_1.0.0_amd64.deb
# Untuk konversi Office -> PDF:
sudo apt install libreoffice
```
BebasPDF lalu muncul di menu aplikasi, atau jalankan `bebaspdf` di terminal.

Distro lain (Fedora, Arch, dll.): ekstrak `BebasPDF-1.0.0-linux-amd64.tar.gz`, lalu jalankan `BebasPDF/BebasPDF`.

### macOS
1. Buka `BebasPDF-1.0.0-macos-arm64.dmg` (Mac M1/M2/M3/M4) atau `...-macos-x86_64.dmg` (Mac Intel).
2. Seret **BebasPDF** ke folder **Applications**.
3. Saat dibuka pertama kali, macOS akan memblokirnya karena aplikasi tidak dinotarisasi Apple. Klik kanan **BebasPDF → Open → Open**. Di macOS 15 ke atas, buka **System Settings → Privacy & Security**, lalu klik **Open Anyway**.
4. Untuk konversi Office → PDF, pasang LibreOffice dari https://www.libreoffice.org/download/

---

## Menjalankan dari source code (untuk belajar/developer)

Butuh **Python 3.10 atau lebih baru**.

```bash
# 1. Masuk ke folder proyek
cd pdf-app

# 2. Buat virtual environment (disarankan)
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# 3. Pasang pustaka
pip install -r requirements.txt

# 4. Jalankan
python run.py
python run.py dokumen.pdf     # langsung membuka file
```

Di Linux, jika muncul error `libEGL.so.1` atau `xcb`, pasang:
```bash
sudo apt install libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1
```

### Mode baris perintah (CLI)
Semua fungsi inti juga bisa dipakai tanpa GUI:
```bash
python run.py convert laporan.pdf --to docx          # PDF -> Word
python run.py convert laporan.pdf --to xlsx          # PDF -> Excel
python run.py convert laporan.pdf --to pptx          # PDF -> PowerPoint
python run.py convert laporan.pdf --to png --dpi 200 # PDF -> gambar
python run.py convert surat.docx slide.pptx --to pdf # Office -> PDF
python run.py img2pdf foto1.jpg foto2.jpg -o album.pdf --a4
python run.py merge a.pdf b.pdf c.pdf -o gabungan.pdf
python run.py split buku.pdf -o hasil/ --ranges "1-10,11-20"
python run.py compress besar.pdf -o kecil.pdf
python run.py encrypt rahasia.pdf -o terkunci.pdf --password 1234
python run.py rotate scan.pdf -o tegak.pdf --degrees 90 --pages "2,4-6"
```
Hasil build juga menerima perintah ini, misalnya `bebaspdf convert x.pdf --to docx` di Linux. Di Windows, versi installer tidak menampilkan teks di terminal, tetapi file hasilnya tetap dibuat.

### Menjalankan tes
```bash
pip install -r requirements-dev.txt
python -m pytest -q tests
```

---

## Membuat installer

### Cara otomatis (disarankan): GitHub Actions
1. Buat repositori baru di GitHub, lalu upload seluruh isi folder ini (termasuk folder `.github`).
2. GitHub akan otomatis membangun installer untuk **Windows (.exe)**, **Linux (.deb, .tar.gz)**, dan **macOS (.dmg Apple Silicon & Intel)**.
3. Unduh hasilnya di tab **Actions → run terbaru → Artifacts**.
4. Untuk membuat rilis resmi: buat tag, misalnya `git tag v1.0.0 && git push --tags`. Installer akan dilampirkan otomatis ke halaman **Releases**.

GitHub Actions gratis untuk repositori publik.

### Cara manual di komputer masing-masing
PyInstaller tidak bisa membuat installer lintas OS, jadi installer Windows harus dibuat di Windows, dan seterusnya.

Cara paling mudah:
- **Windows**: pasang Python (centang "Add Python to PATH"), lalu klik dua kali `build_windows.bat`. Pasang juga [Inno Setup](https://jrsoftware.org/isinfo.php) bila ingin file setup `.exe`; tanpa Inno Setup tetap dibuat versi portable `.zip`.
- **macOS**: buka Terminal di folder ini, lalu jalankan `bash build_macos.sh`.

Atau langkah demi langkah:

```bash
pip install -r requirements-dev.txt
python packaging/make_icons.py
pyinstaller packaging/bebaspdf.spec --noconfirm
```
Lalu:
- **Windows**: pasang [Inno Setup](https://jrsoftware.org/isinfo.php), lalu `iscc packaging\windows\bebaspdf.iss`
- **Linux**: `bash packaging/linux/build_deb.sh`
- **macOS**: `bash packaging/macos/build_dmg.sh`

Hasil akhirnya ada di folder `release/`.

---

## Struktur proyek
```
pdf-app/
├── run.py                       # titik masuk
├── bebaspdf/
│   ├── cli.py                   # perintah baris perintah
│   ├── core/
│   │   ├── converters.py        # semua konversi (tanpa GUI)
│   │   └── pdfops.py            # edit halaman, anotasi, keamanan
│   ├── gui/
│   │   ├── main_window.py       # jendela utama, menu, toolbar
│   │   ├── document_view.py     # tampilan halaman, alat edit, undo
│   │   ├── dialogs.py           # dialog konversi, gabung, pecah, dll.
│   │   └── worker.py            # proses berat di thread latar
│   └── resources/               # ikon
├── tests/                       # tes otomatis (pytest)
├── packaging/                   # spec PyInstaller, Inno Setup, .deb, .dmg
└── .github/workflows/build.yml  # build otomatis 3 OS
```

---

## Lisensi dan pustaka yang dipakai

Semua pustaka gratis dan open source:

| Pustaka | Kegunaan | Lisensi |
|---|---|---|
| [PySide6 / Qt](https://doc.qt.io/qtforpython/) | Antarmuka grafis | LGPL-3.0 |
| [PyMuPDF](https://pymupdf.readthedocs.io/) | Mesin PDF: render, edit, anotasi | **AGPL-3.0** (atau lisensi komersial Artifex) |
| [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx) | PDF → Word | MIT |
| [openpyxl](https://openpyxl.readthedocs.io/) | Menulis Excel | MIT |
| [python-pptx](https://python-pptx.readthedocs.io/) | Menulis PowerPoint | MIT |
| [Pillow](https://python-pillow.org/) | Pengolahan gambar | MIT-CMU |
| [LibreOffice](https://www.libreoffice.org/) | Office → PDF (program terpisah) | MPL-2.0 |
| [PyInstaller](https://pyinstaller.org/) | Membuat installer | GPL + pengecualian bootloader |

**Hal penting soal lisensi AGPL (karena PyMuPDF):**
- Aplikasi ini dirilis dengan lisensi **GNU AGPL v3** (lihat `LICENSE`).
- Anda **bebas** memakai, membagikan, dan mengubahnya, termasuk untuk keperluan kantor atau komersial.
- Jika Anda **membagikan** aplikasi ini (atau versi modifikasinya) ke orang lain, **source code-nya juga harus ikut dibagikan** dengan lisensi AGPL. Hal yang sama berlaku jika Anda menjalankannya sebagai layanan web untuk orang lain.
- Jika suatu saat ingin menjual versi tertutup (closed source), Anda perlu membeli lisensi komersial PyMuPDF dari Artifex, atau mengganti mesin PDF dengan pustaka berlisensi permisif (misalnya **pypdfium2**, Apache/BSD). Mengganti mesin PDF berarti menulis ulang bagian render dan anotasi.
- LibreOffice tidak disertakan di dalam installer. Pengguna memasangnya sendiri, jadi lisensinya tidak memengaruhi aplikasi ini.

---

## Keterbatasan (jujur saja)

- **Edit teks** bekerja dengan cara menghapus teks lama di area tersebut lalu menulis teks baru memakai font Helvetica. Hasilnya bagus untuk koreksi singkat, tetapi font aslinya tidak selalu sama, dan paragraf panjang tidak mengalir ulang seperti di Word. Ini batasan format PDF, dan sebagian besar editor gratis bekerja dengan cara yang sama.
- **PDF → Word** untuk dokumen dengan tata letak rumit (banyak kolom, teks melengkung) bisa bergeser. Hasilnya tetap perlu dirapikan sedikit.
- **PDF → Excel** hanya rapi untuk tabel yang punya garis atau kolom yang jelas.
- **PDF → PowerPoint** menghasilkan slide berupa gambar halaman, jadi teks di slide tidak bisa diedit langsung (teksnya ada di catatan pembicara).
- **PDF hasil scan** (gambar) belum didukung OCR, jadi teksnya tidak bisa dicari, disalin, atau dikonversi menjadi teks. OCR bisa ditambahkan dengan Tesseract (gratis) sebagai pengembangan berikutnya.
- **Office → PDF** butuh LibreOffice. Hasil dokumen Office yang rumit bisa sedikit berbeda dari tampilan di Microsoft Office.
- Ukuran installer cukup besar (sekitar 140–190 MB) karena menyertakan Qt, PyMuPDF, dan OpenCV (dibutuhkan pdf2docx).
- Installer tidak ditandatangani secara digital (sertifikat Windows dan notarisasi Apple berbayar), sehingga muncul peringatan keamanan saat pertama kali dipasang.

---

## Status pengujian

Dikembangkan dan diuji di **Linux (Ubuntu 24.04, Python 3.13)**:
- ✅ 19 tes otomatis lulus: semua konversi (termasuk Word/Excel/PowerPoint → PDF lewat LibreOffice), gabung, pecah, putar, hapus, pindah halaman, semua jenis anotasi, edit teks, redaksi, watermark, nomor halaman, enkripsi/dekripsi, kompres, serta uji GUI (membuka file, alat anotasi dengan simulasi mouse, undo/redo, susun ulang halaman, pencarian, simpan)
- ✅ Build PyInstaller Linux berhasil, paket `.deb` berhasil dipasang, dan konversi lewat aplikasi hasil build berjalan
- ⚠️ GUI hanya diuji di layar virtual (offscreen), belum dicoba langsung oleh pengguna di desktop Linux sungguhan

**Belum diuji** (tidak bisa dilakukan dari lingkungan Linux):
- ❓ Build dan installer **Windows** (Inno Setup) dan **macOS** (.dmg). Skripnya sudah disiapkan dan akan diuji otomatis oleh GitHub Actions saat repositori di-push. Jika ada langkah yang gagal, log errornya terlihat di tab Actions.
- ❓ Fitur cetak ke printer sungguhan
