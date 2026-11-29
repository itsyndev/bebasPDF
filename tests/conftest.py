"""Pengaturan pytest.

PySide6 kadang crash (segfault/abort) saat Python mematikan interpreter setelah
semua tes selesai, karena urutan penghapusan objek Qt tidak menentu. Tesnya sendiri
sudah lulus, jadi di akhir sesi jendela ditutup dengan rapi lalu proses diakhiri
langsung dengan kode hasil tes.
"""
import os
import sys


def pytest_sessionfinish(session, exitstatus):
    app = None
    if "PySide6.QtWidgets" in sys.modules:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
    if app is not None:
        for w in QApplication.topLevelWidgets():
            w.close()
            w.deleteLater()
        app.processEvents()
        sys.stdout.flush()
        sys.stderr.flush()
        session.config._bebaspdf_exit = int(exitstatus)


def pytest_unconfigure(config):
    code = getattr(config, "_bebaspdf_exit", None)
    if code is not None:
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
