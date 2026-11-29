"""Antarmuka baris perintah BebasPDF.

Contoh:
    bebaspdf convert laporan.pdf --to docx
    bebaspdf convert slide.pptx --to pdf
    bebaspdf merge a.pdf b.pdf -o gabungan.pdf
    bebaspdf split buku.pdf --ranges "1-10,11-20" -o hasil/
"""
from __future__ import annotations

import argparse
import sys

from bebaspdf.core import converters, pdfops

COMMANDS = {"convert", "merge", "split", "compress", "encrypt", "decrypt", "img2pdf", "rotate"}


def _progress(done, total):
    print(f"\r  {done}/{total}", end="", file=sys.stderr, flush=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bebaspdf", description="BebasPDF - alat PDF gratis")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("convert", help="Konversi file (PDF <-> Word/Excel/PowerPoint/Gambar)")
    c.add_argument("files", nargs="+")
    c.add_argument("--to", required=True, help="docx, xlsx, pptx, png, jpg, atau pdf")
    c.add_argument("-o", "--out-dir")
    c.add_argument("--dpi", type=int, default=150)

    m = sub.add_parser("merge", help="Gabungkan beberapa PDF")
    m.add_argument("files", nargs="+")
    m.add_argument("-o", "--output", required=True)

    s = sub.add_parser("split", help="Pecah PDF")
    s.add_argument("file")
    s.add_argument("-o", "--out-dir", required=True)
    s.add_argument("--ranges", help='mis. "1-3,4-8"')
    s.add_argument("--every", type=int, default=1, help="pecah tiap N halaman")

    k = sub.add_parser("compress", help="Perkecil ukuran PDF")
    k.add_argument("file")
    k.add_argument("-o", "--output", required=True)
    k.add_argument("--dpi", type=int, default=120)

    e = sub.add_parser("encrypt", help="Kunci PDF dengan kata sandi")
    e.add_argument("file"); e.add_argument("-o", "--output", required=True)
    e.add_argument("--password", required=True)

    d = sub.add_parser("decrypt", help="Buka kunci PDF")
    d.add_argument("file"); d.add_argument("-o", "--output", required=True)
    d.add_argument("--password", required=True)

    i = sub.add_parser("img2pdf", help="Gabungkan gambar menjadi satu PDF")
    i.add_argument("files", nargs="+"); i.add_argument("-o", "--output", required=True)
    i.add_argument("--a4", action="store_true", help="pakai ukuran halaman A4")

    r = sub.add_parser("rotate", help="Putar halaman")
    r.add_argument("file"); r.add_argument("-o", "--output", required=True)
    r.add_argument("--degrees", type=int, default=90)
    r.add_argument("--pages", default="", help='mis. "1,3-5" (kosong = semua)')
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "convert":
            for f in args.files:
                print(f"Mengonversi {f} ...", file=sys.stderr)
                for out in converters.convert(f, args.to, args.out_dir, progress=_progress, dpi=args.dpi):
                    print(f"\n  -> {out}")
        elif args.cmd == "merge":
            print(pdfops.merge_pdfs(args.files, args.output))
        elif args.cmd == "split":
            for out in pdfops.split_pdf(args.file, args.out_dir, args.ranges, args.every):
                print(out)
        elif args.cmd == "compress":
            a, b = pdfops.compress_pdf(args.file, args.output, args.dpi)
            print(f"{a/1024:.0f} KB -> {b/1024:.0f} KB")
        elif args.cmd == "encrypt":
            print(pdfops.encrypt_pdf(args.file, args.output, args.password))
        elif args.cmd == "decrypt":
            print(pdfops.decrypt_pdf(args.file, args.output, args.password))
        elif args.cmd == "img2pdf":
            print(converters.images_to_pdf(args.files, args.output, "a4" if args.a4 else "fit"))
        elif args.cmd == "rotate":
            import pymupdf
            with pymupdf.open(args.file) as doc:
                pdfops.rotate_pages(doc, pdfops.parse_page_ranges(args.pages, doc.page_count), args.degrees)
                doc.save(args.output, garbage=3, deflate=True)
            print(args.output)
    except Exception as exc:  # pesan ramah untuk pengguna
        print(f"\nGagal: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
