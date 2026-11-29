"""Dialog: konversi, gabung, pecah, kompres, kata sandi, watermark, teks."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QUrl
from PySide6.QtGui import QDesktopServices, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from bebaspdf.core import converters, pdfops
from bebaspdf.gui.worker import run_in_thread

OFFICE_FILTER = "Dokumen Office (*.doc *.docx *.odt *.rtf *.txt *.xls *.xlsx *.ods *.csv *.ppt *.pptx *.odp)"
IMAGE_FILTER = "Gambar (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)"
PDF_FILTER = "PDF (*.pdf)"


def last_dir() -> str:
    return QSettings().value("last_dir", str(Path.home()))


def remember_dir(path: str) -> None:
    if path:
        p = Path(path)
        QSettings().setValue("last_dir", str(p if p.is_dir() else p.parent))


def open_folder(path: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


class FileListWidget(QWidget):
    """Daftar file dengan tombol tambah/hapus/naik/turun, mendukung drag & drop."""

    def __init__(self, file_filter: str, parent=None):
        super().__init__(parent)
        self.file_filter = file_filter
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.setAcceptDrops(True)
        btns = QVBoxLayout()
        for text, slot in (("Tambah…", self.add_files), ("Hapus", self.remove_selected),
                           ("Naik", lambda: self.move(-1)), ("Turun", lambda: self.move(1))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.list, 1)
        lay.addLayout(btns)

    def files(self) -> list[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def add_paths(self, paths):
        for p in paths:
            item = QListWidgetItem(Path(p).name)
            item.setData(Qt.UserRole, p)
            item.setToolTip(p)
            self.list.addItem(item)

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Pilih file", last_dir(),
                                                f"{self.file_filter};;Semua file (*)")
        if paths:
            remember_dir(paths[0])
            self.add_paths(paths)

    def remove_selected(self):
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))

    def move(self, delta):
        row = self.list.currentRow()
        new = row + delta
        if row < 0 or not (0 <= new < self.list.count()):
            return
        item = self.list.takeItem(row)
        self.list.insertItem(new, item)
        self.list.setCurrentRow(new)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])


class OutputDirRow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Kosong = simpan di folder yang sama dengan file asal")
        b = QPushButton("Pilih…")
        b.clicked.connect(self.choose)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.edit, 1)
        lay.addWidget(b)

    def choose(self):
        d = QFileDialog.getExistingDirectory(self, "Folder tujuan", self.edit.text() or last_dir())
        if d:
            self.edit.setText(d)

    def value(self):
        return self.edit.text().strip() or None


class TaskDialog(QDialog):
    """Dasar dialog yang menjalankan tugas dengan progress bar dan log."""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(640, 480)
        self.body = QVBoxLayout()
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(130)
        self.run_btn = QPushButton("Mulai")
        self.run_btn.setDefault(True)
        self.run_btn.clicked.connect(self.start)
        self.open_btn = QPushButton("Buka folder hasil")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: open_folder(self._result_dir))
        close = QPushButton("Tutup")
        close.clicked.connect(self.reject)
        btns = QHBoxLayout()
        btns.addWidget(self.open_btn)
        btns.addStretch()
        btns.addWidget(self.run_btn)
        btns.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addLayout(self.body, 1)
        lay.addWidget(self.progress)
        lay.addWidget(self.log)
        lay.addLayout(btns)
        self._result_dir = None
        self.outputs: list[str] = []

    def write(self, text):
        self.log.appendPlainText(text)

    def task(self):
        """Kembalikan fungsi ``fn(progress)`` yang akan dijalankan, atau None."""
        raise NotImplementedError

    def start(self):
        fn = self.task()
        if fn is None:
            return
        self.run_btn.setEnabled(False)
        self.progress.setValue(0)
        run_in_thread(fn, self._done, self._failed, self._on_progress)

    def _on_progress(self, d, t):
        self.progress.setMaximum(max(t, 1))
        self.progress.setValue(d)

    def _done(self, outputs):
        self.run_btn.setEnabled(True)
        self.progress.setMaximum(1)
        self.progress.setValue(1)
        self.outputs = list(outputs or [])
        for o in self.outputs:
            self.write(f"✓ {o}")
        if self.outputs:
            self._result_dir = str(Path(self.outputs[0]).parent)
            self.open_btn.setEnabled(True)
        self.write("Selesai.")

    def _failed(self, msg):
        self.run_btn.setEnabled(True)
        self.write(f"✗ Gagal: {msg}")
        QMessageBox.warning(self, "Gagal", msg)


class ConvertDialog(TaskDialog):
    """Konversi dua arah: dari PDF atau ke PDF."""

    FROM_PDF = [("Word (.docx)", "docx"), ("Excel (.xlsx)", "xlsx"),
                ("PowerPoint (.pptx)", "pptx"), ("Gambar PNG", "png"), ("Gambar JPG", "jpg")]

    def __init__(self, mode="from_pdf", files=None, target=None, parent=None):
        super().__init__("Konversi file", parent)
        self.r_from = QRadioButton("Dari PDF → Word / Excel / PowerPoint / Gambar")
        self.r_to = QRadioButton("Ke PDF ← Word / Excel / PowerPoint / Gambar")
        (self.r_from if mode == "from_pdf" else self.r_to).setChecked(True)
        self.r_from.toggled.connect(self._mode_changed)
        self.files = FileListWidget(PDF_FILTER)
        self.target = QComboBox()
        self.dpi = QSpinBox()
        self.dpi.setRange(50, 600)
        self.dpi.setValue(150)
        self.dpi.setSuffix(" dpi")
        self.combine = QCheckBox("Gabungkan semua gambar menjadi satu PDF")
        self.a4 = QCheckBox("Pakai ukuran halaman A4 untuk gambar")
        self.out = OutputDirRow()
        self.soffice_lbl = QLabel()
        self.soffice_lbl.setWordWrap(True)
        self.soffice_lbl.setOpenExternalLinks(True)
        form = QFormLayout()
        form.addRow("Format tujuan:", self.target)
        form.addRow("Resolusi gambar:", self.dpi)
        form.addRow("", self.combine)
        form.addRow("", self.a4)
        form.addRow("Simpan ke:", self.out)
        self.body.addWidget(self.r_from)
        self.body.addWidget(self.r_to)
        self.body.addWidget(QLabel("File (bisa seret & lepas ke sini):"))
        self.body.addWidget(self.files, 1)
        self.body.addLayout(form)
        self.body.addWidget(self.soffice_lbl)
        self._mode_changed()
        if files:
            self.files.add_paths(files)
        if target:
            i = self.target.findData(target)
            if i >= 0:
                self.target.setCurrentIndex(i)

    def _mode_changed(self):
        from_pdf = self.r_from.isChecked()
        self.target.clear()
        if from_pdf:
            for label, key in self.FROM_PDF:
                self.target.addItem(label, key)
            self.files.file_filter = PDF_FILTER
        else:
            self.target.addItem("PDF", "pdf")
            self.files.file_filter = f"Semua yang didukung (*.doc *.docx *.odt *.rtf *.txt *.xls *.xlsx *.ods *.csv *.ppt *.pptx *.odp *.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp);;{OFFICE_FILTER};;{IMAGE_FILTER}"
        self.combine.setVisible(not from_pdf)
        self.a4.setVisible(not from_pdf)
        self.dpi.setEnabled(from_pdf)
        soffice = converters.find_soffice()
        if not from_pdf:
            self.soffice_lbl.setText(
                f"LibreOffice terdeteksi: {soffice}" if soffice else
                "⚠ Untuk Word/Excel/PowerPoint → PDF dibutuhkan <b>LibreOffice</b> (gratis): "
                "<a href='https://www.libreoffice.org/download/'>libreoffice.org/download</a>. "
                "Gambar → PDF tetap bisa tanpa LibreOffice.")
        else:
            self.soffice_lbl.setText("")

    def task(self):
        files = self.files.files()
        if not files:
            QMessageBox.information(self, "Konversi", "Tambahkan minimal satu file.")
            return None
        target = self.target.currentData()
        out_dir = self.out.value()
        dpi = self.dpi.value()
        page_size = "a4" if self.a4.isChecked() else "fit"
        from_pdf = self.r_from.isChecked()
        if from_pdf:
            bad = [f for f in files if Path(f).suffix.lower() != ".pdf"]
            if bad:
                QMessageBox.warning(self, "Konversi", "File berikut bukan PDF:\n" + "\n".join(bad))
                return None

        combine = self.combine.isChecked() and not from_pdf
        images = [f for f in files if Path(f).suffix.lower() in converters.IMAGE_EXTS]

        def fn(progress):
            outputs = []
            rest = files
            if combine and images:
                folder = out_dir or str(Path(images[0]).parent)
                dst = os.path.join(folder, Path(images[0]).stem + "_gabungan.pdf")
                outputs.append(converters.images_to_pdf(images, dst, page_size))
                rest = [f for f in files if f not in images]
            for n, f in enumerate(rest, start=1):
                outputs += converters.convert(f, target, out_dir, dpi=dpi, page_size=page_size)
                progress(n, len(rest))
            return outputs

        self.write(f"Mengonversi {len(files)} file ke {target.upper()} …")
        return fn


class MergeDialog(TaskDialog):
    def __init__(self, files=None, parent=None):
        super().__init__("Gabungkan PDF", parent)
        self.files = FileListWidget(PDF_FILTER)
        self.body.addWidget(QLabel("Urutkan PDF sesuai keinginan (seret untuk mengubah urutan):"))
        self.body.addWidget(self.files, 1)
        if files:
            self.files.add_paths(files)

    def task(self):
        files = self.files.files()
        if len(files) < 2:
            QMessageBox.information(self, "Gabung", "Pilih minimal dua PDF.")
            return None
        dst, _ = QFileDialog.getSaveFileName(self, "Simpan PDF gabungan",
                                             os.path.join(last_dir(), "gabungan.pdf"), PDF_FILTER)
        if not dst:
            return None
        if not dst.lower().endswith(".pdf"):
            dst += ".pdf"
        return lambda progress: [pdfops.merge_pdfs(files, dst)]


class SplitDialog(TaskDialog):
    def __init__(self, path=None, parent=None):
        super().__init__("Pecah PDF", parent)
        self.path = QLineEdit(path or "")
        pick = QPushButton("Pilih…")
        pick.clicked.connect(self._pick)
        row = QHBoxLayout()
        row.addWidget(self.path, 1)
        row.addWidget(pick)
        self.r_every = QRadioButton("Pecah tiap")
        self.r_every.setChecked(True)
        self.every = QSpinBox()
        self.every.setRange(1, 10000)
        self.every.setSuffix(" halaman")
        self.r_ranges = QRadioButton("Berdasarkan rentang")
        self.ranges = QLineEdit()
        self.ranges.setPlaceholderText("mis. 1-3, 4-10, 11-  (tiap rentang jadi satu file)")
        self.out = OutputDirRow()
        form = QFormLayout()
        form.addRow("File PDF:", row)
        form.addRow(self.r_every, self.every)
        form.addRow(self.r_ranges, self.ranges)
        form.addRow("Simpan ke:", self.out)
        self.body.addLayout(form)
        self.body.addStretch()

    def _pick(self):
        p, _ = QFileDialog.getOpenFileName(self, "Pilih PDF", last_dir(), PDF_FILTER)
        if p:
            self.path.setText(p)

    def task(self):
        src = self.path.text().strip()
        if not os.path.isfile(src):
            QMessageBox.information(self, "Pecah", "Pilih file PDF terlebih dahulu.")
            return None
        out = self.out.value() or os.path.join(str(Path(src).parent), Path(src).stem + "_pecahan")
        ranges = self.ranges.text().strip() if self.r_ranges.isChecked() else None
        every = self.every.value()
        return lambda progress: pdfops.split_pdf(src, out, ranges, every)


class TextDialog(QDialog):
    """Isi teks untuk kotak teks / edit teks."""

    def __init__(self, title, text="", fontsize=12, color="#000000", show_embed=True, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.color = color
        self.edit = QPlainTextEdit(text)
        self.size = QDoubleSpinBox()
        self.size.setRange(4, 200)
        self.size.setValue(fontsize)
        self.color_btn = QPushButton()
        self._paint_color()
        self.color_btn.clicked.connect(self._pick_color)
        self.embed = QCheckBox("Tanam permanen ke halaman (tidak bisa diedit lagi di aplikasi lain)")
        self.embed.setVisible(show_embed)
        form = QFormLayout()
        form.addRow("Ukuran huruf:", self.size)
        form.addRow("Warna:", self.color_btn)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.edit)
        lay.addLayout(form)
        lay.addWidget(self.embed)
        lay.addWidget(bb)
        self.resize(420, 300)

    def _paint_color(self):
        self.color_btn.setText(self.color)
        self.color_btn.setStyleSheet(f"background:{self.color}; color:{'#fff' if QColor(self.color).lightness() < 128 else '#000'}")

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self.color), self)
        if c.isValid():
            self.color = c.name()
            self._paint_color()

    def values(self):
        return self.edit.toPlainText(), self.size.value(), self.color, self.embed.isChecked()


class WatermarkDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tambah watermark")
        self.text = QLineEdit("RAHASIA")
        self.size = QSpinBox()
        self.size.setRange(10, 300)
        self.size.setValue(60)
        self.opacity = QSpinBox()
        self.opacity.setRange(5, 100)
        self.opacity.setValue(15)
        self.opacity.setSuffix(" %")
        form = QFormLayout(self)
        form.addRow("Teks:", self.text)
        form.addRow("Ukuran:", self.size)
        form.addRow("Transparansi:", self.opacity)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)


class PasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Kunci PDF dengan kata sandi")
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        form = QFormLayout(self)
        form.addRow(QLabel("PDF akan dienkripsi AES-256. Simpan kata sandi baik-baik."))
        form.addRow("Kata sandi:", self.pw1)
        form.addRow("Ulangi:", self.pw2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _ok(self):
        if not self.pw1.text():
            QMessageBox.warning(self, "Kata sandi", "Kata sandi tidak boleh kosong.")
        elif self.pw1.text() != self.pw2.text():
            QMessageBox.warning(self, "Kata sandi", "Kata sandi tidak sama.")
        else:
            self.accept()
