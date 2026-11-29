"""Uji asap GUI (tanpa layar): QT_QPA_PLATFORM=offscreen python -m pytest tests/test_gui_smoke.py"""
import os

import pymupdf
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from PySide6.QtTest import QTest  # noqa: E402

from tests.test_core import make_pdf  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_open_edit_save(app, tmp_path, monkeypatch):
    from bebaspdf.gui.main_window import MainWindow
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    src = make_pdf(str(tmp_path / "a.pdf"), pages=4)
    win = MainWindow()
    win.resize(1200, 800)
    win.show()
    win.open_path(src)
    d = win._doc()
    assert d and d.page_count() == 4
    app.processEvents()
    d.fit_width()
    app.processEvents()

    # Alat anotasi lewat simulasi mouse pada widget halaman
    pw = d.page_widgets[0]
    win._set_tool("rect")
    QTest.mousePress(pw, Qt.LeftButton, pos=pw.rect().center() - pw.rect().center() / 2)
    QTest.mouseMove(pw, pw.rect().center())
    QTest.mouseRelease(pw, Qt.LeftButton, pos=pw.rect().center())
    assert len(list(d.doc[0].annots())) == 1
    win._set_tool("highlight")
    s = pw.scale()
    QTest.mousePress(pw, Qt.LeftButton, pos=QPoint(int(60 * s), int(55 * s)))
    QTest.mouseMove(pw, QPoint(int(300 * s), int(78 * s)))
    QTest.mouseRelease(pw, Qt.LeftButton, pos=QPoint(int(300 * s), int(78 * s)))
    assert len(list(d.doc[0].annots())) == 2

    # undo / redo
    d.undo()
    assert len(list(d.doc[0].annots())) == 1
    d.redo()
    assert len(list(d.doc[0].annots())) == 2

    # operasi halaman
    d.rotate_selected(90)
    assert d.doc[0].rotation == 90
    d.reorder([3, 2, 1, 0])
    assert "Halaman 4" in d.doc[0].get_text()
    d.insert_blank()
    assert d.page_count() == 5
    d.thumbs.clearSelection()
    d.set_current_page(1)
    d.delete_selected()
    assert d.page_count() == 4

    # pencarian (3 halaman berteks + 1 halaman kosong)
    d.search("Penjualan")
    assert len(d.search_hits) == 3

    for _ in range(20):
        app.processEvents()
    d.set_current_page(0)
    win.grab().save(os.environ.get("SHOT_DIR", str(tmp_path)) + "/main.png")
    out = str(tmp_path / "hasil.pdf")
    assert d.save(out)
    with pymupdf.open(out) as r:
        assert r.page_count == 4
    assert not d.modified


def test_dialogs_construct(app):
    from bebaspdf.gui.dialogs import ConvertDialog, MergeDialog, SplitDialog
    for dlg in (ConvertDialog("from_pdf"), ConvertDialog("to_pdf"), MergeDialog(), SplitDialog()):
        dlg.show()
        app.processEvents()
    ConvertDialog("to_pdf").grab().save(os.environ.get("SHOT_DIR", "/tmp") + "/convert.png")


def test_convert_dialog_runs(app, tmp_path):
    from bebaspdf.gui.dialogs import ConvertDialog
    src = make_pdf(str(tmp_path / "k.pdf"), pages=2)
    dlg = ConvertDialog("from_pdf", [src], "xlsx")
    dlg.out.edit.setText(str(tmp_path / "out"))
    fn = dlg.task()
    outs = fn(lambda d, t: None)
    assert outs and outs[0].endswith(".xlsx") and os.path.exists(outs[0])
