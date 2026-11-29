"""Titik masuk GUI."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from bebaspdf import APP_NAME, __version__


def resource_path(*parts) -> str:
    """Path ke file resource, berlaku saat dijalankan biasa maupun hasil PyInstaller."""
    base = getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent.parent
    return str(Path(base, *parts))


def run(argv=None) -> int:
    argv = argv or sys.argv
    QCoreApplication.setOrganizationName("BebasPDF")
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(__version__)
    app = QApplication(argv)
    app.setStyle("Fusion")
    icon = resource_path("bebaspdf", "resources", "icon.png")
    if not os.path.exists(icon):
        icon = resource_path("resources", "icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))

    from bebaspdf.gui.main_window import MainWindow
    win = MainWindow()
    win.show()
    for arg in argv[1:]:
        if os.path.isfile(arg):
            win.open_path(os.path.abspath(arg))
    code = app.exec()
    # Hapus jendela secara eksplisit sebelum interpreter dimatikan agar Qt tidak
    # crash saat keluar (urutan penghapusan objek Qt oleh Python tidak menentu).
    import shiboken6
    shiboken6.delete(win)
    return code
