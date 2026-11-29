"""Fungsi konversi file. Tidak bergantung pada GUI sehingga bisa dipakai dari CLI
maupun dari aplikasi desktop.

Semua fungsi menerima parameter opsional ``progress`` berupa callable
``progress(selesai: int, total: int)`` untuk melaporkan kemajuan.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Iterable, Optional

import pymupdf

Progress = Optional[Callable[[int, int], None]]

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
OFFICE_EXTS = {
    ".doc", ".docx", ".odt", ".rtf", ".txt",
    ".xls", ".xlsx", ".ods", ".csv",
    ".ppt", ".pptx", ".odp",
}


class ConversionError(Exception):
    pass


def _report(progress: Progress, done: int, total: int) -> None:
    if progress:
        progress(done, total)


# ---------------------------------------------------------------------------
# PDF -> Word
# ---------------------------------------------------------------------------
def pdf_to_docx(src: str, dst: str, progress: Progress = None) -> str:
    """Konversi PDF ke .docx memakai pdf2docx (lisensi MIT)."""
    from pdf2docx import Converter

    _report(progress, 0, 1)
    cv = Converter(src)
    try:
        cv.convert(dst, start=0, end=None)
    finally:
        cv.close()
    _report(progress, 1, 1)
    return dst


# ---------------------------------------------------------------------------
# PDF -> Excel
# ---------------------------------------------------------------------------
def pdf_to_xlsx(src: str, dst: str, progress: Progress = None) -> str:
    """Ambil tabel dari tiap halaman PDF ke lembar Excel.

    Tabel dideteksi dengan ``Page.find_tables()`` dari PyMuPDF. Halaman tanpa
    tabel tetap diekspor sebagai baris-baris teks agar isinya tidak hilang.
    """
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter

    doc = pymupdf.open(src)
    wb = Workbook()
    wb.remove(wb.active)
    total = doc.page_count
    try:
        for i, page in enumerate(doc):
            tables = []
            try:
                tables = list(page.find_tables().tables)
            except Exception:
                tables = []
            if tables:
                for t_idx, table in enumerate(tables, start=1):
                    name = f"Hal{i + 1}" + (f"_T{t_idx}" if len(tables) > 1 else "")
                    ws = wb.create_sheet(title=name[:31])
                    for row in table.extract():
                        ws.append([_clean_cell(c) for c in row])
                    _autosize(ws, get_column_letter)
            else:
                ws = wb.create_sheet(title=f"Hal{i + 1}_teks"[:31])
                for line in _text_lines(page):
                    ws.append(line)
                _autosize(ws, get_column_letter)
            _report(progress, i + 1, total)
        if not wb.sheetnames:
            wb.create_sheet("Kosong")
        wb.save(dst)
    finally:
        doc.close()
    return dst


def _clean_cell(value):
    if value is None:
        return None
    text = str(value).strip()
    # Ubah angka yang tersimpan sebagai teks menjadi angka sungguhan.
    candidate = text.replace(" ", "")
    for conv in (int, float):
        try:
            return conv(candidate)
        except ValueError:
            pass
    return text


def _text_lines(page) -> list[list[str]]:
    """Kelompokkan kata per baris; kolom dipisah bila jarak antar kata lebar."""
    words = page.get_text("words")  # x0, y0, x1, y1, word, block, line, wordno
    rows: dict[tuple[int, int], list] = {}
    for w in words:
        rows.setdefault((w[5], w[6]), []).append(w)
    result = []
    for key in sorted(rows, key=lambda k: (min(w[1] for w in rows[k]), k)):
        ws = sorted(rows[key], key=lambda w: w[0])
        cells, current, last_x1 = [], [], None
        for w in ws:
            if last_x1 is not None and w[0] - last_x1 > 15:
                cells.append(" ".join(current))
                current = []
            current.append(w[4])
            last_x1 = w[2]
        if current:
            cells.append(" ".join(current))
        result.append(cells)
    return result


def _autosize(ws, get_column_letter) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is not None:
                widths[cell.column] = max(widths.get(cell.column, 0), len(str(cell.value)))
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = min(max(width + 2, 8), 60)


# ---------------------------------------------------------------------------
# PDF -> PowerPoint
# ---------------------------------------------------------------------------
def pdf_to_pptx(src: str, dst: str, dpi: int = 150, progress: Progress = None) -> str:
    """Setiap halaman PDF menjadi satu slide (gambar halaman) di .pptx.

    Teks halaman disalin ke catatan pembicara (speaker notes) supaya tetap
    bisa dicari/disalin. Ukuran slide mengikuti ukuran halaman pertama.
    """
    from pptx import Presentation
    from pptx.util import Emu

    doc = pymupdf.open(src)
    prs = Presentation()
    total = doc.page_count
    try:
        if total:
            first = doc[0].rect
            prs.slide_width = Emu(int(first.width * 12700))  # 1 pt = 12700 EMU
            prs.slide_height = Emu(int(first.height * 12700))
        blank = prs.slide_layouts[6]
        with tempfile.TemporaryDirectory() as tmp:
            for i, page in enumerate(doc):
                pix = page.get_pixmap(dpi=dpi)
                img = os.path.join(tmp, f"p{i}.png")
                pix.save(img)
                slide = prs.slides.add_slide(blank)
                # Paskan gambar ke slide sambil menjaga rasio.
                sw, sh = prs.slide_width, prs.slide_height
                ratio = min(sw / page.rect.width, sh / page.rect.height)
                w, h = int(page.rect.width * ratio), int(page.rect.height * ratio)
                slide.shapes.add_picture(img, (sw - w) // 2, (sh - h) // 2, w, h)
                text = page.get_text().strip()
                if text:
                    slide.notes_slide.notes_text_frame.text = text
                _report(progress, i + 1, total)
            prs.save(dst)
    finally:
        doc.close()
    return dst


# ---------------------------------------------------------------------------
# PDF -> Gambar
# ---------------------------------------------------------------------------
def pdf_to_images(src: str, out_dir: str, fmt: str = "png", dpi: int = 150,
                  pages: Optional[Iterable[int]] = None, progress: Progress = None) -> list[str]:
    """Simpan halaman PDF sebagai PNG/JPG. ``pages`` memakai indeks mulai 0."""
    fmt = fmt.lower().lstrip(".")
    if fmt == "jpeg":
        fmt = "jpg"
    if fmt not in {"png", "jpg"}:
        raise ConversionError("Format gambar harus png atau jpg")
    os.makedirs(out_dir, exist_ok=True)
    doc = pymupdf.open(src)
    stem = Path(src).stem
    out = []
    try:
        idx = list(pages) if pages is not None else list(range(doc.page_count))
        for n, i in enumerate(idx, start=1):
            pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
            path = os.path.join(out_dir, f"{stem}_hal{i + 1:03d}.{fmt}")
            if fmt == "jpg":
                pix.save(path, jpg_quality=90)
            else:
                pix.save(path)
            out.append(path)
            _report(progress, n, len(idx))
    finally:
        doc.close()
    return out


# ---------------------------------------------------------------------------
# Gambar -> PDF
# ---------------------------------------------------------------------------
def images_to_pdf(images: list[str], dst: str, page_size: str = "fit",
                  progress: Progress = None) -> str:
    """Gabungkan gambar menjadi satu PDF, satu gambar per halaman.

    ``page_size``: ``"fit"`` (halaman seukuran gambar) atau ``"a4"``.
    """
    from PIL import Image

    if not images:
        raise ConversionError("Tidak ada gambar yang dipilih")
    out = pymupdf.open()
    try:
        for n, path in enumerate(images, start=1):
            # Normalisasi lewat Pillow agar format seperti WEBP/GIF/TIFF berwarna
            # aneh tetap bisa masuk, dan orientasi EXIF dihormati.
            with Image.open(path) as im:
                from PIL import ImageOps
                im = ImageOps.exif_transpose(im)
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                buf = tempfile.SpooledTemporaryFile()
                im.save(buf, format="PNG")
                buf.seek(0)
                data = buf.read()
                w_px, h_px = im.size
            if page_size == "a4":
                rect = pymupdf.paper_rect("a4")
                if w_px > h_px:
                    rect = pymupdf.Rect(0, 0, rect.height, rect.width)
                page = out.new_page(width=rect.width, height=rect.height)
                margin = 20
                target = pymupdf.Rect(margin, margin, rect.width - margin, rect.height - margin)
                page.insert_image(target, stream=data, keep_proportion=True)
            else:
                # 96 dpi -> poin (72 per inci)
                w, h = w_px * 72 / 96, h_px * 72 / 96
                page = out.new_page(width=w, height=h)
                page.insert_image(page.rect, stream=data)
            _report(progress, n, len(images))
        out.save(dst, garbage=3, deflate=True)
    finally:
        out.close()
    return dst


# ---------------------------------------------------------------------------
# Office -> PDF (LibreOffice headless)
# ---------------------------------------------------------------------------
def find_soffice() -> Optional[str]:
    """Cari program LibreOffice (``soffice``) di sistem."""
    env = os.environ.get("BEBASPDF_SOFFICE")
    if env and os.path.exists(env):
        return env
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    candidates = []
    if sys.platform.startswith("win"):
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            candidates.append(os.path.join(base, "LibreOffice", "program", "soffice.exe"))
    elif sys.platform == "darwin":
        candidates.append("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    else:
        candidates += ["/usr/bin/soffice", "/usr/local/bin/soffice", "/opt/libreoffice/program/soffice",
                       "/snap/bin/libreoffice", "/var/lib/flatpak/exports/bin/org.libreoffice.LibreOffice"]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def office_to_pdf(src: str, dst: str, progress: Progress = None, timeout: int = 300) -> str:
    """Konversi Word/Excel/PowerPoint (dan format ODF) ke PDF lewat LibreOffice."""
    soffice = find_soffice()
    if not soffice:
        raise ConversionError(
            "LibreOffice tidak ditemukan. Pasang LibreOffice (gratis) dari "
            "https://www.libreoffice.org/download/ lalu coba lagi.")
    _report(progress, 0, 1)
    with tempfile.TemporaryDirectory() as tmp:
        # Profil terpisah supaya tidak bentrok dengan LibreOffice yang sedang dibuka.
        profile = Path(tmp, "profile").as_uri()
        cmd = [soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore",
               "--convert-to", "pdf", "--outdir", tmp, src]
        flags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              creationflags=flags)
        produced = Path(tmp, Path(src).stem + ".pdf")
        if proc.returncode != 0 or not produced.exists():
            raise ConversionError(
                f"LibreOffice gagal mengonversi {Path(src).name}:\n{proc.stderr or proc.stdout}")
        shutil.move(str(produced), dst)
    _report(progress, 1, 1)
    return dst


# ---------------------------------------------------------------------------
# Dispatcher umum
# ---------------------------------------------------------------------------
PDF_TARGETS = {"docx": pdf_to_docx, "xlsx": pdf_to_xlsx, "pptx": pdf_to_pptx}


def convert(src: str, target: str, out_dir: Optional[str] = None,
            progress: Progress = None, **opts) -> list[str]:
    """Konversi satu file ke ``target`` (docx/xlsx/pptx/png/jpg/pdf).

    Mengembalikan daftar file hasil.
    """
    src_path = Path(src)
    if not src_path.exists():
        raise ConversionError(f"File tidak ditemukan: {src}")
    out_dir = out_dir or str(src_path.parent)
    os.makedirs(out_dir, exist_ok=True)
    ext = src_path.suffix.lower()
    target = target.lower().lstrip(".")

    if ext == ".pdf":
        if target in PDF_TARGETS:
            dst = os.path.join(out_dir, f"{src_path.stem}.{target}")
            return [PDF_TARGETS[target](src, dst, progress=progress)]
        if target in {"png", "jpg", "jpeg"}:
            return pdf_to_images(src, out_dir, fmt=target, dpi=opts.get("dpi", 150), progress=progress)
        raise ConversionError(f"PDF tidak bisa dikonversi ke {target}")

    if target != "pdf":
        raise ConversionError(f"File {ext} hanya bisa dikonversi ke PDF")
    dst = os.path.join(out_dir, f"{src_path.stem}.pdf")
    if ext in IMAGE_EXTS:
        return [images_to_pdf([src], dst, page_size=opts.get("page_size", "fit"), progress=progress)]
    if ext in OFFICE_EXTS:
        return [office_to_pdf(src, dst, progress=progress)]
    raise ConversionError(f"Format {ext} belum didukung")
