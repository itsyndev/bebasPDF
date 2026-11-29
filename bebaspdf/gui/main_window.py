"""Jendela utama BebasPDF."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout, QInputDialog,
    QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox, QProgressDialog, QPushButton,
    QSpinBox, QStyle, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

from bebaspdf import APP_NAME, __version__
from bebaspdf.core import converters, pdfops
from bebaspdf.gui.dialogs import (
    ConvertDialog, MergeDialog, PasswordDialog, SplitDialog, WatermarkDialog, last_dir, remember_dir,
)
from bebaspdf.gui.document_view import TOOLS, DocumentView
from bebaspdf.gui.worker import run_in_thread

OPENABLE = ("Semua yang didukung (*.pdf *.doc *.docx *.odt *.rtf *.xls *.xlsx *.ods *.ppt *.pptx "
            "*.odp *.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp);;PDF (*.pdf);;Semua file (*)")


class HomePage(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        title = QLabel(f"<h1>{APP_NAME}</h1><p>Penampil, editor, dan konverter PDF — gratis dan "
                       "open source. Seret file ke jendela ini untuk membukanya.</p>")
        title.setAlignment(Qt.AlignCenter)
        grid = QGridLayout()
        items = [
            ("Buka PDF", "Lihat && edit PDF", win.open_dialog),
            ("PDF → Word", "Konversi ke .docx", lambda: win.convert_dialog("from_pdf", "docx")),
            ("PDF → Excel", "Ambil tabel ke .xlsx", lambda: win.convert_dialog("from_pdf", "xlsx")),
            ("PDF → PowerPoint", "Tiap halaman jadi slide", lambda: win.convert_dialog("from_pdf", "pptx")),
            ("PDF → Gambar", "PNG atau JPG", lambda: win.convert_dialog("from_pdf", "png")),
            ("Office/Gambar → PDF", "Word, Excel, PowerPoint, foto", lambda: win.convert_dialog("to_pdf")),
            ("Gabung PDF", "Satukan beberapa PDF", win.merge_dialog),
            ("Pecah PDF", "Bagi PDF jadi beberapa file", win.split_dialog),
            ("Kompres PDF", "Perkecil ukuran file", win.compress_file),
        ]
        for n, (head, sub, slot) in enumerate(items):
            b = QPushButton(f"{head}\n{sub}")
            b.setMinimumSize(QSize(200, 70))
            b.setStyleSheet("QPushButton { font-size: 14px; text-align: center; padding: 8px; }")
            b.clicked.connect(slot)
            grid.addWidget(b, n // 3, n % 3)
        self.recent = QListWidget()
        self.recent.setMaximumHeight(160)
        self.recent.itemDoubleClicked.connect(lambda it: win.open_path(it.toolTip()))
        lay = QVBoxLayout(self)
        lay.addStretch()
        lay.addWidget(title)
        lay.addLayout(grid)
        lay.addWidget(QLabel("File terakhir (klik dua kali untuk membuka):"))
        lay.addWidget(self.recent)
        lay.addStretch()
        lay.setContentsMargins(60, 20, 60, 20)
        self.refresh_recent()

    def refresh_recent(self):
        self.recent.clear()
        for p in QSettings().value("recent", []) or []:
            if os.path.exists(p):
                self.recent.addItem(Path(p).name)
                self.recent.item(self.recent.count() - 1).setToolTip(p)


def color_icon(color: str) -> QIcon:
    pm = QPixmap(16, 16)
    pm.fill(QColor(color))
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 860)
        self.setAcceptDrops(True)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.home = HomePage(self)
        self.tabs.addTab(self.home, "Beranda")
        self.tabs.tabBar().setTabButton(0, self.tabs.tabBar().ButtonPosition.RightSide, None)
        self.setCentralWidget(self.tabs)
        self.color = "#e53935"
        self._build_actions()
        self._build_menus()
        self._build_toolbars()
        self.statusBar().showMessage("Siap")
        self.tabs.currentChanged.connect(self._tab_changed)
        self._tab_changed()

    # ------------------------------------------------------------------ UI
    def _act(self, text, slot=None, shortcut=None, icon=None, checkable=False, doc=True):
        a = QAction(text, self)
        if icon is not None:
            a.setIcon(self.style().standardIcon(icon))
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if slot:
            a.triggered.connect(slot)
        a.setCheckable(checkable)
        if doc:
            self._doc_actions.append(a)
        return a

    def _build_actions(self):
        self._doc_actions: list[QAction] = []
        SP = QStyle.StandardPixmap
        self.a_open = self._act("&Buka…", self.open_dialog, QKeySequence.Open, SP.SP_DialogOpenButton, doc=False)
        self.a_save = self._act("&Simpan", self.save, QKeySequence.Save, SP.SP_DialogSaveButton)
        self.a_save_as = self._act("Simpan &sebagai…", self.save_as, QKeySequence.SaveAs)
        self.a_print = self._act("&Cetak…", self.print_doc, QKeySequence.Print)
        self.a_close = self._act("&Tutup tab", lambda: self.close_tab(self.tabs.currentIndex()), QKeySequence.Close)
        self.a_quit = self._act("&Keluar", self.close, QKeySequence.Quit, doc=False)
        self.a_undo = self._act("&Urungkan", lambda: self._doc() and self._doc().undo(), QKeySequence.Undo, SP.SP_ArrowBack)
        self.a_redo = self._act("&Ulangi", lambda: self._doc() and self._doc().redo(), QKeySequence.Redo, SP.SP_ArrowForward)
        self.a_copy_page = self._act("Salin teks halaman ini", self.copy_page_text)
        self.a_find = self._act("&Cari…", lambda: (self.search_box.setFocus(), self.search_box.selectAll()), QKeySequence.Find)
        self.a_zoom_in = self._act("Perbesar", lambda: self._zoom(1.25), QKeySequence.ZoomIn)
        self.a_zoom_out = self._act("Perkecil", lambda: self._zoom(0.8), QKeySequence.ZoomOut)
        self.a_fit_w = self._act("Sesuai lebar", lambda: self._doc() and self._doc().fit_width(), "Ctrl+2")
        self.a_fit_p = self._act("Sesuai halaman", lambda: self._doc() and self._doc().fit_page(), "Ctrl+1")
        self.a_prev = self._act("Halaman sebelumnya", lambda: self._go(-1), "PgUp", SP.SP_ArrowUp)
        self.a_next = self._act("Halaman berikutnya", lambda: self._go(1), "PgDown", SP.SP_ArrowDown)
        self.a_rot_r = self._act("Putar kanan 90°", lambda: self._doc().rotate_selected(90), "Ctrl+R")
        self.a_rot_l = self._act("Putar kiri 90°", lambda: self._doc().rotate_selected(-90), "Ctrl+Shift+R")
        self.a_del = self._act("Hapus halaman", lambda: self._doc().delete_selected(), "Ctrl+Delete")
        self.a_blank = self._act("Sisipkan halaman kosong", lambda: self._doc().insert_blank())
        self.a_ins_pdf = self._act("Sisipkan dari PDF…", lambda: self._doc().insert_from_pdf())
        self.a_extract = self._act("Ekstrak halaman…", lambda: self._doc().extract_selected())
        self.a_mv_up = self._act("Pindah halaman ke atas", lambda: self._doc().move_current(-1), "Ctrl+Shift+Up")
        self.a_mv_down = self._act("Pindah halaman ke bawah", lambda: self._doc().move_current(1), "Ctrl+Shift+Down")
        self.a_split_cur = self._act("Pecah dokumen ini…", self.split_current)
        self.a_watermark = self._act("Tambah watermark…", self.watermark)
        self.a_pagenum = self._act("Tambah nomor halaman", self.page_numbers)
        self.a_encrypt = self._act("Kunci dengan kata sandi…", self.encrypt)
        self.a_compress_cur = self._act("Simpan versi terkompres…", self.compress_current)
        self.a_export = {k: self._act(label, lambda _=False, k=k: self.export_current(k))
                         for k, label in (("docx", "Ekspor ke Word…"), ("xlsx", "Ekspor ke Excel…"),
                                          ("pptx", "Ekspor ke PowerPoint…"), ("png", "Ekspor ke gambar PNG…"),
                                          ("jpg", "Ekspor ke gambar JPG…"))}
        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_actions = {}
        for key, (label, tip) in TOOLS.items():
            a = self._act(label, lambda _=False, k=key: self._set_tool(k), checkable=True)
            a.setToolTip(f"{label}: {tip}")
            a.setStatusTip(tip)
            self.tool_group.addAction(a)
            self.tool_actions[key] = a
        self.tool_actions["hand"].setChecked(True)

    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&Berkas")
        for a in (self.a_open, self.a_save, self.a_save_as, None, self.a_print, None, self.a_close, self.a_quit):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Edit")
        for a in (self.a_undo, self.a_redo, None, self.a_copy_page, self.a_find):
            m.addSeparator() if a is None else m.addAction(a)
        m.addSeparator()
        tm = m.addMenu("Alat")
        for a in self.tool_actions.values():
            tm.addAction(a)
        m = mb.addMenu("&Tampilan")
        for a in (self.a_zoom_in, self.a_zoom_out, self.a_fit_w, self.a_fit_p, None, self.a_prev, self.a_next):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Halaman")
        for a in (self.a_rot_r, self.a_rot_l, None, self.a_mv_up, self.a_mv_down, None, self.a_blank,
                  self.a_ins_pdf, self.a_extract, self.a_del, None, self.a_split_cur):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Dokumen")
        for a in (self.a_watermark, self.a_pagenum, None, self.a_encrypt, self.a_compress_cur):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Konversi")
        for a in self.a_export.values():
            m.addAction(a)
        m.addSeparator()
        m.addAction("Konversi banyak file dari PDF…", lambda: self.convert_dialog("from_pdf"))
        m.addAction("Konversi Word/Excel/PowerPoint/Gambar ke PDF…", lambda: self.convert_dialog("to_pdf"))
        m.addAction("Gabungkan PDF…", self.merge_dialog)
        m.addAction("Pecah PDF…", self.split_dialog)
        m.addAction("Kompres PDF…", self.compress_file)
        m = mb.addMenu("Ban&tuan")
        m.addAction("Tentang", self.about)

    def _build_toolbars(self):
        tb = QToolBar("Utama")
        tb.setObjectName("main")
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)
        tb.addAction(self.a_open)
        tb.addAction(self.a_save)
        tb.addAction(self.a_undo)
        tb.addAction(self.a_redo)
        tb.addSeparator()
        tb.addAction(self.a_prev)
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.valueChanged.connect(lambda v: self._doc() and self._doc().set_current_page(v - 1))
        tb.addWidget(self.page_spin)
        self.page_total = QLabel(" / 0 ")
        tb.addWidget(self.page_total)
        tb.addAction(self.a_next)
        tb.addSeparator()
        tb.addAction(self.a_zoom_out)
        self.zoom_box = QComboBox()
        self.zoom_box.setEditable(True)
        for z in (50, 75, 100, 125, 150, 200, 300, 400):
            self.zoom_box.addItem(f"{z}%")
        self.zoom_box.addItem("Sesuai lebar")
        self.zoom_box.addItem("Sesuai halaman")
        self.zoom_box.textActivated.connect(self._zoom_text)
        tb.addWidget(self.zoom_box)
        tb.addAction(self.a_zoom_in)
        tb.addSeparator()
        tb.addAction(self.a_rot_l)
        tb.addAction(self.a_rot_r)
        tb.addSeparator()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Cari teks… (Enter)")
        self.search_box.setMaximumWidth(220)
        self.search_box.returnPressed.connect(self._search)
        tb.addWidget(self.search_box)
        self._doc_actions_widgets = [self.page_spin, self.zoom_box, self.search_box]

        tb2 = QToolBar("Alat edit")
        tb2.setObjectName("tools")
        self.addToolBarBreak()
        self.addToolBar(tb2)
        for a in self.tool_actions.values():
            tb2.addAction(a)
        tb2.addSeparator()
        self.a_color = self._act("Warna", self.pick_color)
        self.a_color.setIcon(color_icon(self.color))
        tb2.addAction(self.a_color)
        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(0.5, 20)
        self.width_spin.setSingleStep(0.5)
        self.width_spin.setValue(1.5)
        self.width_spin.setPrefix("Tebal ")
        self.width_spin.valueChanged.connect(self._apply_style)
        tb2.addWidget(self.width_spin)
        self._doc_actions_widgets.append(self.width_spin)

    # ------------------------------------------------------------ helpers
    def _doc(self) -> DocumentView | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, DocumentView) else None

    def _docs(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count())
                if isinstance(self.tabs.widget(i), DocumentView)]

    def _tab_changed(self, *_):
        d = self._doc()
        for a in self._doc_actions:
            a.setEnabled(d is not None)
        for w in self._doc_actions_widgets:
            w.setEnabled(d is not None)
        if d:
            self._set_tool(d.tool)
            self._apply_style()
            self._update_status()
        else:
            self.setWindowTitle(APP_NAME)
            self.home.refresh_recent()

    def _update_status(self, *_):
        d = self._doc()
        if not d:
            return
        i = self.tabs.indexOf(d)
        self.tabs.setTabText(i, ("● " if d.modified else "") + d.title)
        self.tabs.setTabToolTip(i, d.path or d.title)
        self.setWindowTitle(f"{'*' if d.modified else ''}{d.title} — {APP_NAME}")
        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(max(1, d.page_count()))
        self.page_spin.setValue(d.current + 1)
        self.page_spin.blockSignals(False)
        self.page_total.setText(f" / {d.page_count()} ")
        self.zoom_box.setEditText(f"{round(d.zoom * 100)}%")
        self.a_undo.setEnabled(d.can_undo())
        self.a_redo.setEnabled(d.can_redo())

    def _set_tool(self, key):
        d = self._doc()
        if d:
            d.tool = key
            cursor = Qt.ArrowCursor if key == "hand" else (Qt.IBeamCursor if key in {"select_text", "edit_text", "text"} else Qt.CrossCursor)
            for w in d.page_widgets:
                w.setCursor(cursor)
        self.tool_actions[key].setChecked(True)

    def _apply_style(self, *_):
        d = self._doc()
        if d:
            d.color = self.color
            d.stroke_width = self.width_spin.value()

    def pick_color(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Pilih warna")
        if c.isValid():
            self.color = c.name()
            self.a_color.setIcon(color_icon(self.color))
            self._apply_style()

    def _zoom(self, factor):
        d = self._doc()
        if d:
            d.set_zoom(d.zoom * factor)

    def _zoom_text(self, text):
        d = self._doc()
        if not d:
            return
        if text == "Sesuai lebar":
            d.fit_width()
        elif text == "Sesuai halaman":
            d.fit_page()
        else:
            try:
                d.set_zoom(float(text.strip().rstrip("%")) / 100)
            except ValueError:
                pass

    def _go(self, delta):
        d = self._doc()
        if d:
            d.set_current_page(d.current + delta)

    def _search(self):
        d = self._doc()
        if d:
            back = QApplication.keyboardModifiers() & Qt.ShiftModifier
            d.search(self.search_box.text().strip(), backwards=bool(back))

    # ------------------------------------------------------------ berkas
    def add_recent(self, path):
        s = QSettings()
        rec = [p for p in (s.value("recent", []) or []) if p != path]
        s.setValue("recent", [path] + rec[:9])

    def open_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Buka file", last_dir(), OPENABLE)
        for p in paths:
            self.open_path(p)

    def open_path(self, path: str):
        if not path or not os.path.exists(path):
            QMessageBox.warning(self, "Buka", f"File tidak ditemukan:\n{path}")
            return
        remember_dir(path)
        for d in self._docs():
            if d.path and os.path.samefile(d.path, path):
                self.tabs.setCurrentWidget(d)
                return
        ext = Path(path).suffix.lower()
        if ext != ".pdf":
            self._open_converted(path)
            return
        password = None
        try:
            import pymupdf
            with pymupdf.open(path) as probe:
                if probe.needs_pass:
                    password, ok = QInputDialog.getText(self, "PDF terkunci",
                                                        f"Kata sandi untuk {Path(path).name}:",
                                                        QLineEdit.Password)
                    if not ok:
                        return
            view = DocumentView(path, password=password)
        except PermissionError:
            QMessageBox.warning(self, "Buka", "Kata sandi salah.")
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Buka", f"Tidak bisa membuka file:\n{exc}")
            return
        self._add_view(view)
        self.add_recent(path)

    def _open_converted(self, path):
        """Buka Word/Excel/PowerPoint/gambar: konversi dulu ke PDF sementara."""
        ext = Path(path).suffix.lower()
        if ext not in converters.IMAGE_EXTS | converters.OFFICE_EXTS:
            QMessageBox.warning(self, "Buka", f"Format {ext} tidak didukung.")
            return
        tmpdir = tempfile.mkdtemp(prefix="bebaspdf_")
        dlg = QProgressDialog(f"Mengonversi {Path(path).name} ke PDF…", None, 0, 0, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.show()

        def done(outs):
            dlg.close()
            with open(outs[0], "rb") as f:
                data = f.read()
            view = DocumentView(None, data=data, title=Path(path).stem + ".pdf")
            self._add_view(view)
            self.statusBar().showMessage("Dikonversi ke PDF. Simpan dengan Ctrl+S.", 8000)

        def fail(msg):
            dlg.close()
            QMessageBox.warning(self, "Konversi gagal", msg)

        run_in_thread(lambda progress: converters.convert(path, "pdf", tmpdir), done, fail)

    def _add_view(self, view: DocumentView):
        view.changed.connect(self._update_status)
        view.page_changed.connect(self._update_status)
        view.message.connect(lambda m: self.statusBar().showMessage(m, 6000))
        i = self.tabs.addTab(view, view.title)
        self.tabs.setCurrentIndex(i)
        self._tab_changed()

    def save(self):
        d = self._doc()
        if not d:
            return False
        if not d.path:
            return self.save_as()
        try:
            d.save()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Simpan", f"Gagal menyimpan:\n{exc}")
            return False
        self.statusBar().showMessage(f"Tersimpan: {d.path}", 5000)
        return True

    def save_as(self):
        d = self._doc()
        if not d:
            return False
        start = d.path or os.path.join(last_dir(), d.title)
        path, _ = QFileDialog.getSaveFileName(self, "Simpan sebagai", start, "PDF (*.pdf)")
        if not path:
            return False
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            d.save(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Simpan", f"Gagal menyimpan:\n{exc}")
            return False
        remember_dir(path)
        self.add_recent(path)
        self.statusBar().showMessage(f"Tersimpan: {path}", 5000)
        return True

    def _confirm_close(self, d: DocumentView) -> bool:
        if not d.modified:
            return True
        self.tabs.setCurrentWidget(d)
        r = QMessageBox.question(self, "Simpan perubahan?",
                                 f"“{d.title}” punya perubahan yang belum disimpan. Simpan?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def close_tab(self, index):
        w = self.tabs.widget(index)
        if not isinstance(w, DocumentView):
            return
        if self._confirm_close(w):
            self.tabs.removeTab(index)
            w.close_doc()
            w.deleteLater()

    def closeEvent(self, e):
        for d in self._docs():
            if not self._confirm_close(d):
                e.ignore()
                return
        e.accept()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.isLocalFile():
                self.open_path(u.toLocalFile())

    # ------------------------------------------------------------ cetak
    def print_doc(self):
        d = self._doc()
        if not d:
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        import pymupdf
        from PySide6.QtGui import QImage

        printer = QPrinter(QPrinter.HighResolution)
        printer.setFromTo(1, d.page_count())
        dlg = QPrintDialog(printer, self)
        dlg.setMinMax(1, d.page_count())
        if dlg.exec() != QPrintDialog.Accepted:
            return
        first, last = printer.fromPage() or 1, printer.toPage() or d.page_count()
        dpi = min(printer.resolution(), 300)
        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.warning(self, "Cetak", "Printer tidak bisa dibuka.")
            return
        try:
            for n, i in enumerate(range(first - 1, last)):
                if n:
                    printer.newPage()
                pix = d.doc[i].get_pixmap(dpi=dpi, alpha=False)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
                area = painter.viewport()
                size = img.size()
                size.scale(area.size(), Qt.KeepAspectRatio)
                painter.setViewport(area.x(), area.y(), size.width(), size.height())
                painter.setWindow(img.rect())
                painter.drawImage(0, 0, img)
                painter.setViewport(area)
        finally:
            painter.end()
        self.statusBar().showMessage("Dikirim ke printer", 5000)

    # ------------------------------------------------------------ edit/dokumen
    def copy_page_text(self):
        d = self._doc()
        if d:
            text = d.doc[d.current].get_text()
            QApplication.clipboard().setText(text)
            self.statusBar().showMessage(f"Teks halaman {d.current + 1} disalin ({len(text)} karakter)", 5000)

    def watermark(self):
        d = self._doc()
        dlg = WatermarkDialog(self)
        if d and dlg.exec():
            d.apply_document_op(lambda doc: pdfops.add_watermark(
                doc, dlg.text.text(), dlg.opacity.value() / 100, dlg.size.value()))

    def page_numbers(self):
        d = self._doc()
        if d:
            fmt, ok = QInputDialog.getText(self, "Nomor halaman",
                                           "Format ({n} = nomor, {total} = jumlah):", text="{n} / {total}")
            if ok and fmt:
                d.apply_document_op(lambda doc: pdfops.add_page_numbers(doc, fmt))

    def _save_target(self, title, suffix, filt="PDF (*.pdf)"):
        d = self._doc()
        base = Path(d.path).stem if d.path else Path(d.title).stem
        folder = str(Path(d.path).parent) if d.path else last_dir()
        path, _ = QFileDialog.getSaveFileName(self, title, os.path.join(folder, base + suffix), filt)
        return path

    def _doc_to_temp(self) -> str:
        """Simpan dokumen aktif (beserta perubahan yang belum disimpan) ke file sementara."""
        d = self._doc()
        fd, tmp = tempfile.mkstemp(suffix=".pdf", prefix="bebaspdf_")
        os.close(fd)
        d.doc.save(tmp, garbage=3, deflate=True)
        return tmp

    def encrypt(self):
        d = self._doc()
        dlg = PasswordDialog(self)
        if not d or not dlg.exec():
            return
        dst = self._save_target("Simpan PDF terkunci", "_terkunci.pdf")
        if dst:
            tmp = self._doc_to_temp()
            try:
                pdfops.encrypt_pdf(tmp, dst, dlg.pw1.text())
            finally:
                os.remove(tmp)
            QMessageBox.information(self, "Kunci PDF", f"PDF terkunci disimpan ke:\n{dst}")

    def compress_current(self):
        d = self._doc()
        if not d:
            return
        dst = self._save_target("Simpan versi terkompres", "_kecil.pdf")
        if dst:
            tmp = self._doc_to_temp()
            try:
                before, after = pdfops.compress_pdf(tmp, dst)
            finally:
                os.remove(tmp)
            QMessageBox.information(self, "Kompres", f"{before / 1024:.0f} KB → {after / 1024:.0f} KB\n{dst}")

    def compress_file(self):
        src, _ = QFileDialog.getOpenFileName(self, "Pilih PDF untuk dikompres", last_dir(), "PDF (*.pdf)")
        if not src:
            return
        dst, _ = QFileDialog.getSaveFileName(self, "Simpan hasil", str(Path(src).with_name(Path(src).stem + "_kecil.pdf")),
                                             "PDF (*.pdf)")
        if not dst:
            return

        def done(res):
            before, after = res
            QMessageBox.information(self, "Kompres", f"{before / 1024:.0f} KB → {after / 1024:.0f} KB\n{dst}")

        run_in_thread(lambda p: pdfops.compress_pdf(src, dst), done,
                      lambda m: QMessageBox.warning(self, "Kompres", m))

    def export_current(self, target):
        d = self._doc()
        if not d:
            return
        if target in {"png", "jpg"}:
            out_dir = QFileDialog.getExistingDirectory(self, "Folder untuk gambar",
                                                       str(Path(d.path).parent) if d.path else last_dir())
            if not out_dir:
                return
        else:
            filt = {"docx": "Word (*.docx)", "xlsx": "Excel (*.xlsx)", "pptx": "PowerPoint (*.pptx)"}[target]
            dst = self._save_target("Simpan hasil konversi", f".{target}", filt)
            if not dst:
                return
        tmp = self._doc_to_temp()
        prog = QProgressDialog("Mengonversi…", None, 0, 0, self)
        prog.setWindowModality(Qt.WindowModal)
        prog.show()

        def fn(progress):
            try:
                if target in {"png", "jpg"}:
                    stemmed = os.path.join(os.path.dirname(tmp), Path(d.title).stem + ".pdf")
                    os.replace(tmp, stemmed)
                    try:
                        return converters.pdf_to_images(stemmed, out_dir, target, progress=progress)
                    finally:
                        os.remove(stemmed)
                return [converters.PDF_TARGETS[target](tmp, dst, progress=progress)]
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)

        def on_progress(a, b):
            prog.setMaximum(b)
            prog.setValue(a)

        def done(outs):
            prog.close()
            QMessageBox.information(self, "Konversi selesai",
                                    f"{len(outs)} file dibuat:\n" + "\n".join(outs[:5]) +
                                    ("\n…" if len(outs) > 5 else ""))

        def fail(m):
            prog.close()
            QMessageBox.warning(self, "Konversi gagal", m)

        run_in_thread(fn, done, fail, on_progress)

    def split_current(self):
        d = self._doc()
        if d and d.path and not d.modified:
            SplitDialog(d.path, self).exec()
        elif d:
            QMessageBox.information(self, "Pecah", "Simpan dokumen dulu sebelum memecahnya.")

    # ------------------------------------------------------------ dialog alat
    def convert_dialog(self, mode="from_pdf", target=None):
        files = [self._doc().path] if mode == "from_pdf" and self._doc() and self._doc().path else None
        ConvertDialog(mode, files, target, self).exec()

    def merge_dialog(self):
        files = [d.path for d in self._docs() if d.path]
        MergeDialog(files if len(files) > 1 else None, self).exec()

    def split_dialog(self):
        SplitDialog(None, self).exec()

    def about(self):
        QMessageBox.about(self, f"Tentang {APP_NAME}",
                          f"<h3>{APP_NAME} {__version__}</h3>"
                          "<p>Penampil, editor, dan konverter PDF gratis &amp; open source.</p>"
                          "<p>Dibangun dengan PySide6 (Qt, LGPL), PyMuPDF (AGPL), pdf2docx (MIT), "
                          "openpyxl (MIT), python-pptx (MIT), Pillow (MIT-CMU), dan LibreOffice (MPL).</p>"
                          "<p>Lisensi: GNU AGPL v3.</p>")
