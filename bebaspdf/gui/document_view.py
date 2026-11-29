"""Tampilan satu dokumen PDF: thumbnail, halaman, alat anotasi, undo."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pymupdf
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem,
    QMenu, QMessageBox, QScrollArea, QSplitter, QVBoxLayout, QWidget,
)

from bebaspdf.core import pdfops
from bebaspdf.gui.dialogs import TextDialog, last_dir, remember_dir

SCREEN_DPI = 96
UNDO_LIMIT = 30

# Alat yang tersedia: kunci -> (label, tooltip)
TOOLS = {
    "hand": ("Pilih", "Mode biasa: gulir dan baca"),
    "select_text": ("Salin teks", "Seret kotak di atas teks untuk menyalin ke clipboard"),
    "edit_text": ("Edit teks", "Seret di atas teks yang ingin diganti"),
    "text": ("Kotak teks", "Klik atau seret untuk menambah teks"),
    "highlight": ("Sorot", "Seret di atas teks untuk menyorot"),
    "underline": ("Garis bawah", "Seret di atas teks untuk memberi garis bawah"),
    "strikeout": ("Coret", "Seret di atas teks untuk mencoret"),
    "rect": ("Kotak", "Seret untuk menggambar kotak"),
    "ellipse": ("Elips", "Seret untuk menggambar elips"),
    "arrow": ("Panah", "Seret untuk menggambar panah"),
    "ink": ("Pena", "Gambar bebas / tanda tangan"),
    "note": ("Catatan", "Klik untuk menempel catatan"),
    "image": ("Gambar", "Seret area untuk menyisipkan gambar / tanda tangan"),
    "whiteout": ("Tutup putih", "Seret untuk menutup area dengan warna putih"),
    "redact": ("Redaksi", "Hapus permanen isi area (teks & gambar)"),
    "eraser": ("Hapus anotasi", "Klik anotasi untuk menghapusnya"),
}
DRAG_TOOLS = {"select_text", "edit_text", "text", "highlight", "underline", "strikeout", "rect",
              "ellipse", "arrow", "image", "whiteout", "redact"}


class PageWidget(QWidget):
    """Satu halaman yang dirender sesuai zoom. Render dilakukan saat terlihat."""

    def __init__(self, view: "DocumentView", index: int):
        super().__init__()
        self.view = view
        self.index = index
        self._img: QImage | None = None
        self._start: QPointF | None = None
        self._cur: QPointF | None = None
        self._stroke: list[QPointF] = []
        self.setCursor(Qt.ArrowCursor)
        self.update_size()

    # -- koordinat --------------------------------------------------------
    @property
    def page(self):
        return self.view.doc[self.index]

    def scale(self) -> float:
        return self.view.zoom * SCREEN_DPI / 72

    def update_size(self):
        r = self.page.rect
        s = self.scale()
        self.setFixedSize(int(r.width * s), int(r.height * s))

    def to_pdf(self, p: QPointF) -> pymupdf.Point:
        s = self.scale()
        return pymupdf.Point(p.x() / s, p.y() / s) * self.page.derotation_matrix

    def to_pdf_rect(self, a: QPointF, b: QPointF) -> pymupdf.Rect:
        r = pymupdf.Rect(self.to_pdf(a), self.to_pdf(b))
        r.normalize()
        return r

    def from_pdf_rect(self, r: pymupdf.Rect) -> QRectF:
        s = self.scale()
        rr = pymupdf.Rect(r) * self.page.rotation_matrix
        rr.normalize()
        return QRectF(rr.x0 * s, rr.y0 * s, rr.width * s, rr.height * s)

    def invalidate(self):
        self._img = None
        self.update()

    # -- render -----------------------------------------------------------
    def _render(self):
        dpr = self.devicePixelRatioF()
        s = self.scale() * dpr
        pix = self.page.get_pixmap(matrix=pymupdf.Matrix(s, s), alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        img.setDevicePixelRatio(dpr)
        self._img = img

    def paintEvent(self, _e):
        p = QPainter(self)
        if self._img is None:
            try:
                self._render()
            except Exception:  # halaman rusak: tampilkan kosong
                self._img = QImage(1, 1, QImage.Format_RGB888)
                self._img.fill(Qt.white)
        p.drawImage(self.rect(), self._img)
        # hasil pencarian
        for idx, rect in self.view.search_hits:
            if idx == self.index:
                current = (idx, rect) == self.view.current_hit()
                p.fillRect(self.from_pdf_rect(rect),
                           QColor(255, 120, 0, 120) if current else QColor(255, 230, 0, 100))
        # pratinjau alat yang sedang digambar
        color = QColor(self.view.color)
        pen = QPen(color, max(1.0, self.view.stroke_width * self.scale()), Qt.DashLine
                   if self.view.tool in {"select_text", "edit_text", "text", "image", "redact",
                                         "whiteout"} else Qt.SolidLine)
        p.setPen(pen)
        if self._start and self._cur:
            r = QRectF(self._start, self._cur).normalized()
            t = self.view.tool
            if t == "ellipse":
                p.drawEllipse(r)
            elif t == "arrow":
                p.drawLine(self._start, self._cur)
            elif t in {"highlight", "underline", "strikeout"}:
                p.fillRect(r, QColor(color.red(), color.green(), color.blue(), 70))
            elif t == "redact":
                p.fillRect(r, QColor(0, 0, 0, 120))
            else:
                p.drawRect(r)
        if len(self._stroke) > 1:
            for a, b in zip(self._stroke, self._stroke[1:]):
                p.drawLine(a, b)
        p.setPen(QPen(QColor(160, 160, 160)))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))

    # -- mouse ------------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        t = self.view.tool
        self.view.set_current_page(self.index, scroll=False)
        if t == "ink":
            self._stroke = [e.position()]
        elif t in DRAG_TOOLS:
            self._start = self._cur = e.position()

    def mouseMoveEvent(self, e):
        if self._stroke:
            self._stroke.append(e.position())
            self.update()
        elif self._start:
            self._cur = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        t = self.view.tool
        pos = e.position()
        try:
            if t == "ink" and len(self._stroke) > 1:
                pts = [tuple(self.to_pdf(q)) for q in self._stroke]
                self.view.apply_tool(self.index, "ink", strokes=[pts])
            elif t in DRAG_TOOLS and self._start:
                a, b = self._start, pos
                small = abs(a.x() - b.x()) < 5 and abs(a.y() - b.y()) < 5
                self.view.apply_tool(self.index, t, rect=self.to_pdf_rect(a, b),
                                     p1=self.to_pdf(a), p2=self.to_pdf(b), click=small)
            elif t in {"note", "eraser"}:
                self.view.apply_tool(self.index, t, p1=self.to_pdf(pos))
        finally:
            self._start = self._cur = None
            self._stroke = []
            self.update()


class ThumbList(QListWidget):
    """Thumbnail halaman. Seret untuk mengubah urutan halaman."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setViewMode(QListWidget.IconMode)
        self.setFlow(QListWidget.LeftToRight)
        self.setWrapping(True)
        self.setIconSize(QSize(120, 124))
        self.setGridSize(QSize(140, 168))
        self.setUniformItemSizes(True)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Snap)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setMinimumWidth(170)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def dropEvent(self, e):
        before = [self.item(i).data(Qt.UserRole) for i in range(self.count())]
        super().dropEvent(e)
        after = [self.item(i).data(Qt.UserRole) for i in range(self.count())]
        if after != before and sorted(after) == list(range(len(after))):
            QTimer.singleShot(0, lambda: self.view.reorder(after))

    def selected_pages(self) -> list[int]:
        return sorted(self.row(i) for i in self.selectedItems())

    def _menu(self, pos):
        m = QMenu(self)
        v = self.view
        m.addAction("Putar kanan 90°", lambda: v.rotate_selected(90))
        m.addAction("Putar kiri 90°", lambda: v.rotate_selected(-90))
        m.addSeparator()
        m.addAction("Sisipkan halaman kosong setelahnya", v.insert_blank)
        m.addAction("Sisipkan halaman dari PDF lain…", v.insert_from_pdf)
        m.addAction("Ekstrak halaman terpilih ke PDF baru…", v.extract_selected)
        m.addSeparator()
        m.addAction("Hapus halaman terpilih", v.delete_selected)
        m.exec(self.mapToGlobal(pos))


class DocumentView(QWidget):
    changed = Signal()          # status modifikasi/judul berubah
    page_changed = Signal(int)  # halaman aktif berubah
    message = Signal(str)       # pesan untuk status bar

    def __init__(self, path: str | None = None, data: bytes | None = None, title: str | None = None,
                 password: str | None = None):
        super().__init__()
        # Buka dari bytes supaya file asli tidak terkunci (penting di Windows saat menyimpan).
        if data is None:
            with open(path, "rb") as f:
                data = f.read()
        self.doc = pymupdf.open(stream=data, filetype="pdf")
        if self.doc.needs_pass:
            if not password or not self.doc.authenticate(password):
                raise PermissionError("Kata sandi diperlukan")
        self.password = password
        self.path = path
        self.title = title or (Path(path).name if path else "Tanpa judul.pdf")
        self.modified = path is None
        self.zoom = 1.0
        self.tool = "hand"
        self.color = "#e53935"
        self.stroke_width = 1.5
        self.search_hits: list[tuple[int, pymupdf.Rect]] = []
        self._hit_pos = -1
        self._search_term = ""
        self._undo: list[bytes] = []
        self._redo: list[bytes] = []
        self.current = 0

        self.thumbs = ThumbList(self)
        self.thumbs.itemClicked.connect(lambda it: self.set_current_page(self.thumbs.row(it)))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setAlignment(Qt.AlignHCenter)
        self.scroll.setStyleSheet("QScrollArea { background: #5a5a5a; }")
        self.container = QWidget()
        self.container.setStyleSheet("background: #5a5a5a;")
        self.pages_layout = QVBoxLayout(self.container)
        self.pages_layout.setAlignment(Qt.AlignHCenter)
        self.pages_layout.setSpacing(14)
        self.pages_layout.setContentsMargins(20, 20, 20, 20)
        self.scroll.setWidget(self.container)
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.scroll.viewport().installEventFilter(self)

        split = QSplitter()
        split.addWidget(self.thumbs)
        split.addWidget(self.scroll)
        split.setStretchFactor(1, 1)
        split.setSizes([180, 900])
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(split)

        self.page_widgets: list[PageWidget] = []
        self._thumb_queue: list[int] = []
        self._thumb_timer = QTimer(self)
        self._thumb_timer.timeout.connect(self._render_some_thumbs)
        self.rebuild()

    # ------------------------------------------------------------------ util
    def page_count(self) -> int:
        return self.doc.page_count

    def eventFilter(self, obj, e):
        # Ctrl + roda mouse = zoom
        if obj is self.scroll.viewport() and e.type() == e.Type.Wheel and \
                e.modifiers() & Qt.ControlModifier:
            self.set_zoom(self.zoom * (1.1 if e.angleDelta().y() > 0 else 1 / 1.1))
            return True
        return False

    def rebuild(self):
        """Bangun ulang semua widget halaman & thumbnail (setelah struktur berubah)."""
        for w in self.page_widgets:
            w.setParent(None)
            w.deleteLater()
        self.page_widgets = []
        for i in range(self.doc.page_count):
            w = PageWidget(self, i)
            self.page_widgets.append(w)
            self.pages_layout.addWidget(w, 0, Qt.AlignHCenter)
        self.thumbs.clear()
        placeholder = QPixmap(90, 120)
        placeholder.fill(Qt.white)
        for i in range(self.doc.page_count):
            it = QListWidgetItem(QIcon(placeholder), str(i + 1))
            it.setData(Qt.UserRole, i)
            it.setTextAlignment(Qt.AlignHCenter)
            self.thumbs.addItem(it)
        self._thumb_queue = list(range(self.doc.page_count))
        self._thumb_timer.start(0)
        self._relayout()
        self.current = min(self.current, self.doc.page_count - 1)
        QTimer.singleShot(0, lambda: self.set_current_page(self.current))

    def _render_some_thumbs(self):
        for _ in range(4):
            if not self._thumb_queue:
                self._thumb_timer.stop()
                return
            self._update_thumb(self._thumb_queue.pop(0))

    def _update_thumb(self, i):
        if i >= self.doc.page_count or i >= self.thumbs.count():
            return
        page = self.doc[i]
        s = 118 / max(page.rect.width, page.rect.height)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(s, s), alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        framed = QPixmap(img.width() + 2, img.height() + 2)
        framed.fill(QColor(150, 150, 150))
        painter = QPainter(framed)
        painter.drawImage(1, 1, img)
        painter.end()
        self.thumbs.item(i).setIcon(QIcon(framed))

    def refresh_pages(self, pages):
        for i in pages:
            if 0 <= i < len(self.page_widgets):
                self.page_widgets[i].update_size()
                self.page_widgets[i].invalidate()
                self._update_thumb(i)
        self._relayout()

    def _relayout(self):
        """Paksa tata letak dihitung ulang setelah ukuran halaman berubah."""
        self.pages_layout.invalidate()
        self.pages_layout.activate()
        self.container.adjustSize()

    # ------------------------------------------------------------ navigasi
    def set_zoom(self, z: float):
        z = max(0.1, min(z, 8.0))
        page = self.current
        self.zoom = z
        for w in self.page_widgets:
            w.update_size()
            w.invalidate()
        self._relayout()
        self.changed.emit()
        QTimer.singleShot(0, lambda: self.set_current_page(page))

    def fit_width(self):
        if not self.doc.page_count:
            return
        avail = self.scroll.viewport().width() - 60
        w = self.doc[self.current].rect.width * SCREEN_DPI / 72
        self.set_zoom(avail / w)

    def fit_page(self):
        if not self.doc.page_count:
            return
        r = self.doc[self.current].rect
        vw = self.scroll.viewport().width() - 60
        vh = self.scroll.viewport().height() - 40
        self.set_zoom(min(vw / (r.width * SCREEN_DPI / 72), vh / (r.height * SCREEN_DPI / 72)))

    def set_current_page(self, i: int, scroll: bool = True):
        if not self.page_widgets:
            return
        i = max(0, min(i, len(self.page_widgets) - 1))
        self.current = i
        if scroll:
            w = self.page_widgets[i]
            self.scroll.verticalScrollBar().setValue(w.y() - 10)
        self.thumbs.blockSignals(True)
        if self.thumbs.currentRow() != i:
            self.thumbs.setCurrentRow(i)
        self.thumbs.blockSignals(False)
        self.page_changed.emit(i)

    def _on_scroll(self, value):
        mid = value + self.scroll.viewport().height() // 3
        for i, w in enumerate(self.page_widgets):
            if w.y() <= mid <= w.y() + w.height() + self.pages_layout.spacing():
                if i != self.current:
                    self.current = i
                    self.thumbs.blockSignals(True)
                    self.thumbs.setCurrentRow(i)
                    self.thumbs.blockSignals(False)
                    self.page_changed.emit(i)
                break

    # ------------------------------------------------------------ pencarian
    def search(self, term: str, backwards=False):
        if not term:
            self.search_hits = []
            self._refresh_all_visible()
            return
        if term != self._search_term:
            self._search_term = term
            self.search_hits = [(i, r) for i in range(self.doc.page_count)
                                for r in self.doc[i].search_for(term)]
            # mulai dari hasil pertama di halaman aktif atau sesudahnya
            self._hit_pos = next((n for n, (i, _) in enumerate(self.search_hits) if i >= self.current), 0) - 1
        if not self.search_hits:
            self.message.emit(f"“{term}” tidak ditemukan")
            self._refresh_all_visible()
            return
        self._hit_pos = (self._hit_pos + (-1 if backwards else 1)) % len(self.search_hits)
        idx, rect = self.search_hits[self._hit_pos]
        w = self.page_widgets[idx]
        r = w.from_pdf_rect(rect)
        self.set_current_page(idx, scroll=False)
        self.scroll.ensureVisible(int(r.center().x()), w.y() + int(r.center().y()), 50, 150)
        self.message.emit(f"Hasil {self._hit_pos + 1} dari {len(self.search_hits)}")
        self._refresh_all_visible()

    def current_hit(self):
        if 0 <= self._hit_pos < len(self.search_hits):
            return self.search_hits[self._hit_pos]
        return None

    def _refresh_all_visible(self):
        for w in self.page_widgets:
            w.update()

    # ------------------------------------------------------------ undo/redo
    def snapshot(self):
        self._undo.append(self.doc.tobytes())
        if len(self._undo) > UNDO_LIMIT:
            self._undo.pop(0)
        self._redo.clear()

    def _restore(self, data: bytes):
        self.doc.close()
        self.doc = pymupdf.open(stream=data, filetype="pdf")
        self.search_hits = []
        self._search_term = ""
        self.rebuild()
        self.mark_modified()

    def undo(self):
        if self._undo:
            self._redo.append(self.doc.tobytes())
            self._restore(self._undo.pop())

    def redo(self):
        if self._redo:
            self._undo.append(self.doc.tobytes())
            self._restore(self._redo.pop())

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def mark_modified(self, pages=None, structure=False):
        self.modified = True
        if structure:
            self.search_hits = []
            self._search_term = ""
            self.rebuild()
        elif pages is not None:
            self.refresh_pages(pages)
        self.changed.emit()

    # ------------------------------------------------------------ alat
    def apply_tool(self, idx, tool, rect=None, p1=None, p2=None, strokes=None, click=False):
        page = self.doc[idx]
        try:
            if tool == "select_text":
                text = page.get_text("text", clip=rect).strip()
                if text:
                    QGuiApplication.clipboard().setText(text)
                    self.message.emit(f"{len(text)} karakter disalin ke clipboard")
                else:
                    self.message.emit("Tidak ada teks di area itu (mungkin hasil scan)")
                return
            if tool == "eraser":
                hit = pymupdf.Rect(p1.x - 3, p1.y - 3, p1.x + 3, p1.y + 3)
                if not any(a.rect.intersects(hit) for a in page.annots() or []):
                    self.message.emit("Tidak ada anotasi di titik itu")
                    return
                self.snapshot()
                n = pdfops.delete_annotations(page, hit)
                self.message.emit(f"{n} anotasi dihapus")
            elif tool == "text":
                dlg = TextDialog("Tambah teks", fontsize=12, color="#000000", parent=self)
                if not dlg.exec():
                    return
                text, size, color, embed = dlg.values()
                if not text.strip():
                    return
                if click:
                    lines = text.count("\n") + 1
                    longest = max(len(l) for l in text.splitlines() or [text])
                    rect = pymupdf.Rect(p1.x, p1.y, p1.x + max(60, longest * size * 0.6),
                                        p1.y + lines * size * 1.4 + 4)
                self.snapshot()
                pdfops.add_text_box(page, rect, text, size, color, annotation=not embed)
            elif tool == "edit_text":
                old = page.get_text("text", clip=rect).strip()
                if not old:
                    self.message.emit("Tidak ada teks di area itu")
                    return
                spans = [s for b in page.get_text("dict", clip=rect)["blocks"]
                         for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()]
                size = round(spans[0]["size"], 1) if spans else 11
                c = spans[0]["color"] if spans else 0
                dlg = TextDialog("Edit teks", text=old, fontsize=size,
                                 color=f"#{c:06x}", show_embed=False, parent=self)
                if not dlg.exec():
                    return
                text, size, color, _ = dlg.values()
                self.snapshot()
                pdfops.replace_text(page, rect, text, size, color)
            elif tool in {"highlight", "underline", "strikeout"}:
                self.snapshot()
                color = self.color if tool != "highlight" or self.color != "#e53935" else "#ffeb3b"
                pdfops.add_highlight(page, rect, color, tool)
            elif tool in {"rect", "ellipse"}:
                if click:
                    return
                self.snapshot()
                pdfops.add_rect(page, rect, self.color, self.stroke_width, ellipse=tool == "ellipse")
            elif tool == "arrow":
                if click:
                    return
                self.snapshot()
                pdfops.add_line(page, p1, p2, self.color, self.stroke_width)
            elif tool == "ink":
                self.snapshot()
                pdfops.add_ink(page, strokes, self.color, self.stroke_width)
            elif tool == "note":
                text, ok = QInputDialog.getMultiLineText(self, "Catatan", "Isi catatan:")
                if not ok or not text.strip():
                    return
                self.snapshot()
                pdfops.add_note(page, p1, text)
            elif tool == "image":
                path, _ = QFileDialog.getOpenFileName(
                    self, "Pilih gambar / tanda tangan", last_dir(),
                    "Gambar (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
                if not path:
                    return
                remember_dir(path)
                if click:
                    rect = pymupdf.Rect(p1.x, p1.y, p1.x + 150, p1.y + 100)
                self.snapshot()
                pdfops.add_image(page, rect, path)
            elif tool == "whiteout":
                if click:
                    return
                self.snapshot()
                pdfops.whiteout(page, rect)
            elif tool == "redact":
                if click:
                    return
                if QMessageBox.question(self, "Redaksi",
                                        "Isi di area ini akan dihapus permanen. Lanjutkan?") != QMessageBox.Yes:
                    return
                self.snapshot()
                pdfops.redact(page, rect)
            else:
                return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal", str(exc))
            return
        self.mark_modified([idx])

    # ------------------------------------------------------------ halaman
    def target_pages(self) -> list[int]:
        sel = self.thumbs.selected_pages()
        return sel or [self.current]

    def rotate_selected(self, deg):
        pages = self.target_pages()
        self.snapshot()
        pdfops.rotate_pages(self.doc, pages, deg)
        self.mark_modified(pages)

    def delete_selected(self):
        pages = self.target_pages()
        if len(pages) >= self.doc.page_count:
            QMessageBox.information(self, "Hapus", "Tidak bisa menghapus semua halaman.")
            return
        if QMessageBox.question(self, "Hapus halaman", f"Hapus {len(pages)} halaman?") != QMessageBox.Yes:
            return
        self.snapshot()
        pdfops.delete_pages(self.doc, pages)
        self.mark_modified(structure=True)

    def insert_blank(self):
        at = max(self.target_pages()) + 1
        self.snapshot()
        pdfops.insert_blank_page(self.doc, at)
        self.current = at
        self.mark_modified(structure=True)

    def insert_from_pdf(self):
        path, _ = QFileDialog.getOpenFileName(self, "Sisipkan dari PDF", last_dir(), "PDF (*.pdf)")
        if not path:
            return
        remember_dir(path)
        at = max(self.target_pages()) + 1
        self.snapshot()
        try:
            n = pdfops.insert_pdf_pages(self.doc, path, at)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal", str(exc))
            return
        self.message.emit(f"{n} halaman disisipkan")
        self.mark_modified(structure=True)

    def extract_selected(self):
        pages = self.target_pages()
        dst, _ = QFileDialog.getSaveFileName(self, "Simpan halaman terpilih",
                                             os.path.join(last_dir(), Path(self.title).stem + "_ekstrak.pdf"),
                                             "PDF (*.pdf)")
        if dst:
            pdfops.extract_pages(self.doc, pages, dst)
            self.message.emit(f"{len(pages)} halaman disimpan ke {dst}")

    def reorder(self, order):
        self.snapshot()
        cur = order.index(self.current) if self.current in order else 0
        pdfops.reorder_pages(self.doc, order)
        self.current = cur
        self.mark_modified(structure=True)

    def move_current(self, delta):
        src = self.current
        dst = src + delta
        if not (0 <= dst < self.doc.page_count):
            return
        self.snapshot()
        pdfops.move_page(self.doc, src, dst)
        self.current = dst
        self.mark_modified(structure=True)

    def apply_document_op(self, fn, *args):
        """Jalankan operasi seluruh dokumen (watermark, nomor halaman) dengan undo."""
        self.snapshot()
        fn(self.doc, *args)
        self.mark_modified(range(self.doc.page_count))

    # ------------------------------------------------------------ simpan
    def save(self, path: str | None = None) -> bool:
        path = path or self.path
        if not path:
            return False
        tmp_fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=os.path.dirname(os.path.abspath(path)))
        os.close(tmp_fd)
        try:
            kwargs = dict(garbage=3, deflate=True)
            if self.doc.is_encrypted or self.password:
                # pertahankan enkripsi dokumen asli
                kwargs.update(encryption=pymupdf.PDF_ENCRYPT_KEEP)
            self.doc.save(tmp, **kwargs)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        self.path = path
        self.title = Path(path).name
        self.modified = False
        self.changed.emit()
        return True

    def close_doc(self):
        self._thumb_timer.stop()
        self.doc.close()
