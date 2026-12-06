from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(object)
    progress = Signal(int, int, str)


class Worker(QRunnable):
    """Runs fn(*args, **kwargs) on the global thread pool. If `with_progress`, fn gets a
    `progress(i, n, msg)` callable as keyword `progress`."""

    def __init__(self, fn, *args, with_progress=False, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.with_progress = with_progress
        self.signals = WorkerSignals()
        self.setAutoDelete(False)  # we keep the python object (and its signals) alive ourselves

    def run(self):
        try:
            if self.with_progress:
                self.kwargs["progress"] = lambda i, n, m="": self.signals.progress.emit(int(i), int(n), str(m))
            result = self.fn(*self.args, **self.kwargs)
        except BaseException as e:  # noqa: BLE001 - surfaced to the UI
            self._emit(self.signals.failed, e)
        else:
            self._emit(self.signals.finished, result)

    @staticmethod
    def _emit(sig, value):
        try:
            sig.emit(value)
        except RuntimeError:
            pass  # app is shutting down; receiver already gone
