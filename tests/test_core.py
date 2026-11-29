"""Uji fungsi inti (tanpa GUI). Jalankan: python -m pytest -q"""
import os
import shutil

import pymupdf
import pytest

from bebaspdf.core import converters, pdfops


def make_pdf(path, pages=3):
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Halaman {n + 1} - Laporan Penjualan", fontsize=16)
        # tabel sederhana bergaris agar terdeteksi find_tables()
        rows = [["Produk", "Jumlah", "Harga"], ["Buku", "10", "25000"], ["Pena", "5", "3000"]]
        x0, y0, cw, rh = 72, 120, 120, 24
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                rect = pymupdf.Rect(x0 + c * cw, y0 + r * rh, x0 + (c + 1) * cw, y0 + (r + 1) * rh)
                page.draw_rect(rect, color=(0, 0, 0), width=0.8)
                page.insert_text((rect.x0 + 4, rect.y0 + 16), val, fontsize=11)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def pdf(tmp_path):
    return make_pdf(str(tmp_path / "contoh.pdf"))


def test_pdf_to_docx(pdf, tmp_path):
    from docx import Document  # python-docx ikut terpasang bersama pdf2docx
    out = converters.convert(pdf, "docx", str(tmp_path))[0]
    text = "\n".join(p.text for p in Document(out).paragraphs)
    tables = Document(out).tables
    assert "Laporan Penjualan" in text
    assert tables, "tabel seharusnya ikut terkonversi"


def test_pdf_to_xlsx(pdf, tmp_path):
    from openpyxl import load_workbook
    out = converters.convert(pdf, "xlsx", str(tmp_path))[0]
    wb = load_workbook(out)
    ws = wb[wb.sheetnames[0]]
    values = [[c.value for c in row] for row in ws.iter_rows()]
    assert ["Produk", "Jumlah", "Harga"] in values
    assert ["Buku", 10, 25000] in values  # angka jadi angka sungguhan


def test_pdf_to_pptx(pdf, tmp_path):
    from pptx import Presentation
    out = converters.convert(pdf, "pptx", str(tmp_path))[0]
    prs = Presentation(out)
    assert len(prs.slides) == 3
    assert "Laporan" in prs.slides[0].notes_slide.notes_text_frame.text


def test_pdf_to_images(pdf, tmp_path):
    outs = converters.convert(pdf, "jpg", str(tmp_path / "img"), dpi=72)
    assert len(outs) == 3 and all(os.path.getsize(o) > 1000 for o in outs)


def test_images_to_pdf(pdf, tmp_path):
    imgs = converters.pdf_to_images(pdf, str(tmp_path / "img"), "png", dpi=50)
    out = converters.images_to_pdf(imgs, str(tmp_path / "foto.pdf"), "a4")
    with pymupdf.open(out) as d:
        assert d.page_count == 3
        assert round(d[0].rect.width) == 595  # A4


@pytest.mark.skipif(converters.find_soffice() is None, reason="LibreOffice tidak terpasang")
@pytest.mark.parametrize("ext", ["docx", "xlsx", "pptx"])
def test_office_to_pdf(pdf, tmp_path, ext):
    # buat file Office lewat konverter kita sendiri, lalu balik lagi ke PDF
    office = converters.convert(pdf, ext, str(tmp_path))[0]
    out = converters.convert(office, "pdf", str(tmp_path / "balik"))[0]
    with pymupdf.open(out) as d:
        assert d.page_count >= 1


def test_merge_split(pdf, tmp_path):
    merged = pdfops.merge_pdfs([pdf, pdf], str(tmp_path / "gab.pdf"))
    with pymupdf.open(merged) as d:
        assert d.page_count == 6
    parts = pdfops.split_pdf(merged, str(tmp_path / "pecah"), ranges="1-2,3-6")
    assert len(parts) == 2
    with pymupdf.open(parts[1]) as d:
        assert d.page_count == 4
    assert len(pdfops.split_pdf(merged, str(tmp_path / "p2"), every=4)) == 2


def test_page_ops(pdf):
    doc = pymupdf.open(pdf)
    pdfops.rotate_pages(doc, [0], 90)
    assert doc[0].rotation == 90
    pdfops.move_page(doc, 2, 0)
    assert "Halaman 3" in doc[0].get_text()
    pdfops.insert_blank_page(doc, 1)
    assert doc.page_count == 4 and doc[1].get_text().strip() == ""
    pdfops.delete_pages(doc, [1])
    assert doc.page_count == 3
    with pytest.raises(ValueError):
        pdfops.delete_pages(doc, [0, 1, 2])


def test_annotations_and_text(pdf):
    doc = pymupdf.open(pdf)
    page = doc[0]
    pdfops.add_highlight(page, pymupdf.Rect(60, 55, 300, 80))
    pdfops.add_rect(page, pymupdf.Rect(300, 300, 400, 400))
    pdfops.add_ink(page, [[(100, 500), (150, 520), (200, 500)]])
    pdfops.add_note(page, pymupdf.Point(500, 100), "cek lagi")
    pdfops.add_line(page, pymupdf.Point(100, 600), pymupdf.Point(300, 650))
    pdfops.add_text_box(page, pymupdf.Rect(72, 700, 400, 730), "Teks tambahan")
    assert len(list(page.annots())) == 6
    pdfops.add_text_box(page, pymupdf.Rect(72, 740, 400, 770), "Teks permanen", annotation=False)
    assert "Teks permanen" in page.get_text()
    assert pdfops.delete_annotations(page, pymupdf.Rect(290, 290, 410, 410)) == 1


def test_replace_text(pdf):
    doc = pymupdf.open(pdf)
    page = doc[0]
    rect = page.search_for("Laporan Penjualan")[0]
    pdfops.replace_text(page, rect + (-2, -2, 2, 2), "Laporan Pembelian")
    text = page.get_text()
    assert "Pembelian" in text and "Penjualan" not in text


def test_redact(pdf):
    doc = pymupdf.open(pdf)
    page = doc[0]
    rect = page.search_for("Buku")[0]
    pdfops.redact(page, rect)
    assert "Buku" not in page.get_text()


def test_watermark_pagenum(pdf):
    doc = pymupdf.open(pdf)
    pdfops.add_watermark(doc, "RAHASIA")
    pdfops.add_page_numbers(doc)
    assert "RAHASIA" in doc[0].get_text() and "1 / 3" in doc[0].get_text()


def test_encrypt_decrypt_compress(pdf, tmp_path):
    enc = pdfops.encrypt_pdf(pdf, str(tmp_path / "enc.pdf"), "rahasia123")
    with pymupdf.open(enc) as d:
        assert d.needs_pass and not d.authenticate("salah") and d.authenticate("rahasia123")
    with pytest.raises(ValueError):
        pdfops.decrypt_pdf(enc, str(tmp_path / "x.pdf"), "salah")
    dec = pdfops.decrypt_pdf(enc, str(tmp_path / "dec.pdf"), "rahasia123")
    with pymupdf.open(dec) as d:
        assert not d.needs_pass
    before, after = pdfops.compress_pdf(pdf, str(tmp_path / "kecil.pdf"))
    assert after > 0


def test_parse_ranges():
    assert pdfops.parse_page_ranges("1-3, 5, 8-", 10) == [0, 1, 2, 4, 7, 8, 9]
    assert pdfops.parse_page_ranges("", 3) == [0, 1, 2]
    with pytest.raises(ValueError):
        pdfops.parse_page_ranges("5-20", 10)
