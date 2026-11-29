"""Operasi edit PDF (halaman, anotasi, keamanan) di atas PyMuPDF.

Fungsi di sini bekerja langsung pada objek ``pymupdf.Document`` atau pada
path file, sehingga bisa diuji tanpa GUI.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, Optional, Sequence

import pymupdf


def parse_page_ranges(text: str, page_count: int) -> list[int]:
    """Ubah teks seperti ``"1-3, 5, 8-"`` menjadi indeks halaman (mulai 0)."""
    pages: list[int] = []
    text = (text or "").strip()
    if not text:
        return list(range(page_count))
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start = int(a) if a.strip() else 1
            end = int(b) if b.strip() else page_count
        else:
            start = end = int(part)
        if start < 1 or end > page_count or start > end:
            raise ValueError(f"Rentang halaman tidak valid: {part} (dokumen berisi {page_count} halaman)")
        pages.extend(range(start - 1, end))
    return pages


# ---------------------------------------------------------------------------
# Operasi berbasis file
# ---------------------------------------------------------------------------
def merge_pdfs(files: Sequence[str], dst: str) -> str:
    out = pymupdf.open()
    try:
        for f in files:
            with pymupdf.open(f) as src:
                if src.needs_pass:
                    raise ValueError(f"{Path(f).name} terkunci kata sandi")
                out.insert_pdf(src)
        out.save(dst, garbage=3, deflate=True)
    finally:
        out.close()
    return dst


def split_pdf(src: str, out_dir: str, ranges: Optional[str] = None, every: int = 1) -> list[str]:
    """Pecah PDF.

    - Jika ``ranges`` diisi (mis. ``"1-3,4-6"``), tiap rentang jadi satu file.
    - Jika tidak, PDF dipecah tiap ``every`` halaman.
    """
    os.makedirs(out_dir, exist_ok=True)
    stem = Path(src).stem
    outputs = []
    with pymupdf.open(src) as doc:
        groups: list[list[int]] = []
        if ranges:
            for part in ranges.split(","):
                if part.strip():
                    groups.append(parse_page_ranges(part, doc.page_count))
        else:
            every = max(1, int(every))
            groups = [list(range(i, min(i + every, doc.page_count)))
                      for i in range(0, doc.page_count, every)]
        for n, group in enumerate(groups, start=1):
            out = pymupdf.open()
            for p in group:
                out.insert_pdf(doc, from_page=p, to_page=p)
            label = f"{group[0] + 1}" if len(group) == 1 else f"{group[0] + 1}-{group[-1] + 1}"
            path = os.path.join(out_dir, f"{stem}_bagian{n:02d}_hal{label}.pdf")
            out.save(path, garbage=3, deflate=True)
            out.close()
            outputs.append(path)
    return outputs


def compress_pdf(src: str, dst: str, image_dpi: Optional[int] = 120, quality: int = 70) -> tuple[int, int]:
    """Perkecil ukuran PDF. Mengembalikan (ukuran_awal, ukuran_akhir) dalam byte."""
    before = os.path.getsize(src)
    with pymupdf.open(src) as doc:
        if image_dpi:
            try:
                doc.rewrite_images(dpi_threshold=image_dpi + 30, dpi_target=image_dpi, quality=quality)
            except Exception:
                pass  # versi PyMuPDF lama: lewati kompres gambar
        doc.subset_fonts()
        doc.save(dst, garbage=4, deflate=True, clean=True, use_objstms=1)
    return before, os.path.getsize(dst)


def encrypt_pdf(src: str, dst: str, user_pw: str, owner_pw: Optional[str] = None) -> str:
    perms = (pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY | pymupdf.PDF_PERM_ANNOTATE)
    with pymupdf.open(src) as doc:
        doc.save(dst, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=user_pw,
                 owner_pw=owner_pw or user_pw, permissions=perms, garbage=3, deflate=True)
    return dst


def decrypt_pdf(src: str, dst: str, password: str) -> str:
    with pymupdf.open(src) as doc:
        if doc.needs_pass and not doc.authenticate(password):
            raise ValueError("Kata sandi salah")
        doc.save(dst, encryption=pymupdf.PDF_ENCRYPT_NONE, garbage=3, deflate=True)
    return dst


# ---------------------------------------------------------------------------
# Operasi halaman pada dokumen terbuka
# ---------------------------------------------------------------------------
def rotate_pages(doc: pymupdf.Document, pages: Iterable[int], degrees: int) -> None:
    for p in pages:
        page = doc[p]
        page.set_rotation((page.rotation + degrees) % 360)


def delete_pages(doc: pymupdf.Document, pages: Iterable[int]) -> None:
    pages = sorted(set(pages))
    if len(pages) >= doc.page_count:
        raise ValueError("Tidak bisa menghapus semua halaman")
    doc.delete_pages(pages)


def move_page(doc: pymupdf.Document, src: int, dst: int) -> None:
    """Pindahkan halaman ``src`` sehingga berada di posisi ``dst`` (indeks 0)."""
    if src == dst:
        return
    order = list(range(doc.page_count))
    order.insert(dst, order.pop(src))
    doc.select(order)


def reorder_pages(doc: pymupdf.Document, order: Sequence[int]) -> None:
    doc.select(list(order))


def insert_blank_page(doc: pymupdf.Document, at: int) -> None:
    ref = doc[min(max(at - 1, 0), doc.page_count - 1)].rect if doc.page_count else pymupdf.paper_rect("a4")
    doc.new_page(pno=at, width=ref.width, height=ref.height)


def insert_pdf_pages(doc: pymupdf.Document, other_path: str, at: int) -> int:
    with pymupdf.open(other_path) as other:
        doc.insert_pdf(other, start_at=at)
        return other.page_count


def extract_pages(doc: pymupdf.Document, pages: Sequence[int], dst: str) -> str:
    out = pymupdf.open()
    for p in pages:
        out.insert_pdf(doc, from_page=p, to_page=p)
    out.save(dst, garbage=3, deflate=True)
    out.close()
    return dst


# ---------------------------------------------------------------------------
# Anotasi & konten
# ---------------------------------------------------------------------------
def _rgb(color) -> tuple[float, float, float]:
    if isinstance(color, str):
        color = color.lstrip("#")
        return tuple(int(color[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(color)


def add_highlight(page: pymupdf.Page, rect: pymupdf.Rect, color="#ffeb3b", kind: str = "highlight"):
    """Sorot/garis bawah/coret teks yang berada di dalam ``rect``."""
    words = [pymupdf.Rect(w[:4]) for w in page.get_text("words") if pymupdf.Rect(w[:4]).intersects(rect)]
    target = words or [rect]
    fn = {"highlight": page.add_highlight_annot, "underline": page.add_underline_annot,
          "strikeout": page.add_strikeout_annot}[kind]
    annot = fn(target)
    annot.set_colors(stroke=_rgb(color))
    annot.update()
    return annot


def add_rect(page, rect, color="#e53935", width: float = 1.5, fill=None, ellipse: bool = False):
    annot = page.add_circle_annot(rect) if ellipse else page.add_rect_annot(rect)
    annot.set_colors(stroke=_rgb(color), fill=_rgb(fill) if fill else None)
    annot.set_border(width=width)
    annot.update()
    return annot


def add_line(page, p1, p2, color="#e53935", width: float = 1.5, arrow: bool = True):
    annot = page.add_line_annot(p1, p2)
    annot.set_colors(stroke=_rgb(color))
    annot.set_border(width=width)
    if arrow:
        annot.set_line_ends(pymupdf.PDF_ANNOT_LE_NONE, pymupdf.PDF_ANNOT_LE_OPEN_ARROW)
    annot.update()
    return annot


def add_ink(page, strokes: list[list[tuple[float, float]]], color="#1e88e5", width: float = 2):
    annot = page.add_ink_annot(strokes)
    annot.set_colors(stroke=_rgb(color))
    annot.set_border(width=width)
    annot.update()
    return annot


def add_note(page, point, text: str, color="#ffc107"):
    annot = page.add_text_annot(point, text, icon="Note")
    annot.set_colors(stroke=_rgb(color))
    annot.update()
    return annot


def add_text_box(page, rect, text: str, fontsize: float = 12, color="#000000",
                 annotation: bool = True):
    """Tambahkan teks. ``annotation=True`` -> kotak teks yang masih bisa diedit
    di pembaca PDF lain; ``False`` -> teks ditanam permanen ke isi halaman."""
    if annotation:
        annot = page.add_freetext_annot(rect, text, fontsize=fontsize, fontname="helv",
                                        text_color=_rgb(color), fill_color=None,
                                        rotate=page.rotation)
        annot.update()
        return annot
    rc = page.insert_textbox(rect, text, fontsize=fontsize, fontname="helv", color=_rgb(color),
                             rotate=page.rotation)
    if rc < 0:  # kotak kekecilan -> perbesar ke bawah
        bigger = pymupdf.Rect(rect.x0, rect.y0, rect.x1, rect.y1 + (-rc) + fontsize)
        page.insert_textbox(bigger, text, fontsize=fontsize, fontname="helv", color=_rgb(color),
                            rotate=page.rotation)
    return None


def add_image(page, rect, image_path: str):
    page.insert_image(rect, filename=image_path, keep_proportion=True)


def whiteout(page, rect, color="#ffffff"):
    """Tutup area dengan kotak (mis. untuk mengganti teks lama)."""
    page.draw_rect(rect, color=None, fill=_rgb(color), overlay=True)


def redact(page, rect):
    """Hapus permanen isi di area (teks dan gambar), diganti kotak hitam."""
    page.add_redact_annot(rect, fill=(0, 0, 0))
    page.apply_redactions()


def add_watermark(doc: pymupdf.Document, text: str, opacity: float = 0.15,
                  fontsize: int = 60, color="#888888") -> None:
    for page in doc:
        r = page.rect
        tw = pymupdf.get_text_length(text, fontname="helv", fontsize=fontsize)
        center = pymupdf.Point(r.width / 2, r.height / 2)
        start = pymupdf.Point(center.x - tw / 2, center.y + fontsize / 3)
        mat = pymupdf.Matrix(-45 if r.width < r.height else -30)
        page.insert_text(start, text, fontsize=fontsize, fontname="helv", color=_rgb(color),
                         fill_opacity=opacity, stroke_opacity=opacity,
                         morph=(center, mat), overlay=True)


def add_page_numbers(doc: pymupdf.Document, fmt: str = "{n} / {total}", fontsize: int = 10) -> None:
    total = doc.page_count
    for i, page in enumerate(doc):
        label = fmt.format(n=i + 1, total=total)
        r = page.rect
        tw = pymupdf.get_text_length(label, fontname="helv", fontsize=fontsize)
        page.insert_text(pymupdf.Point((r.width - tw) / 2, r.height - 20), label,
                         fontsize=fontsize, fontname="helv", color=(0.3, 0.3, 0.3))


def delete_annotations(page, rect=None) -> int:
    count = 0
    for annot in list(page.annots() or []):
        if rect is None or annot.rect.intersects(rect):
            page.delete_annot(annot)
            count += 1
    return count


def replace_text(page, rect, new_text: str, fontsize: Optional[float] = None, color=None) -> None:
    """"Edit teks": hapus teks lama di ``rect`` lalu tulis teks baru di tempat yang sama.

    PDF tidak menyimpan paragraf yang bisa diedit seperti Word, jadi cara yang
    dipakai sebagian besar editor adalah menghapus (redaksi) teks lama dan
    menulis ulang. Ukuran & warna huruf diambil dari teks asli bila tidak diisi.
    """
    spans = [s for b in page.get_text("dict", clip=rect)["blocks"] for l in b.get("lines", [])
             for s in l["spans"] if s["text"].strip()]
    if spans:
        fontsize = fontsize or round(spans[0]["size"], 1)
        if color is None:
            c = spans[0]["color"]
            color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
        # Gunakan area gabungan teks asli supaya posisi teks baru pas.
        area = pymupdf.Rect()
        for s in spans:
            area |= pymupdf.Rect(s["bbox"])
        rect = area | rect if not area.is_empty else rect
    fontsize = fontsize or 11
    color = _rgb(color) if color is not None else (0, 0, 0)
    page.add_redact_annot(rect, fill=(1, 1, 1))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                          graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    box = pymupdf.Rect(rect.x0, rect.y0, max(rect.x1, rect.x0 + 50), rect.y1 + fontsize * 0.5)
    rc = page.insert_textbox(box, new_text, fontsize=fontsize, fontname="helv", color=color,
                             rotate=page.rotation)
    if rc < 0:
        box.y1 += -rc + fontsize
        page.insert_textbox(box, new_text, fontsize=fontsize, fontname="helv", color=color,
                            rotate=page.rotation)
