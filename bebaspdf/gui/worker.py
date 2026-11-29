"""Menjalankan pekerjaan berat (konversi) di thread terpisah agar GUI tidak macet."""
from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, QThread, Signal


class _Worker(QObject):
    progress = Signal(int, int)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def run(self):
        try:
            result = self._fn(lambda d, t: self.progress.emit(int(d), int(t)))
        except Exception as exc:  # noqa: BLE001 - tampilkan ke pengguna
            traceback.print_exc()
            self.failed.emit(str(exc) or exc.__class__.__name__)
        else:
            self.finished.emit(result)


_running: set = set()


def run_in_thread(fn, on_done=None, on_error=None, on_progress=None):
    """Jalankan ``fn(progress)`` di thread latar. Callback dipanggil di thread GUI."""
    thread = QThread()
    worker = _Worker(fn)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    if on_progress:
        worker.progress.connect(on_progress)
    if on_done:
        worker.finished.connect(on_done)
    if on_error:
        worker.failed.connect(on_error)
    worker.finished.connect(thread.quit)
    worker.failed.connect(thread.quit)
    item = (thread, worker)
    _running.add(item)
    thread.finished.connect(lambda: _running.discard(item))
    thread.start()
    return thread
