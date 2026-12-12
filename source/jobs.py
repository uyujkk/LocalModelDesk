"""Window-owned background work. Only the Qt thread owns callbacks and keys."""
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal, Slot


class _Events(QObject):
    finished = Signal(object, bool, object)
    message = Signal(object, str)


class _Worker(QRunnable):
    def __init__(self, token, events, function):
        super().__init__()
        self.token = token
        self.events = events
        self.function = function

    @Slot()
    def run(self):
        try:
            result = self.function(lambda text: self.events.message.emit(self.token, text))
        except Exception as exc:
            self.events.finished.emit(self.token, False, str(exc))
        else:
            self.events.finished.emit(self.token, True, result)


@dataclass
class _Callbacks:
    key: str | None
    success: Callable
    error: Callable
    log: Callable | None


class Jobs(QObject):
    """Invalidate obsolete reads without terminating an in-flight system call."""

    def __init__(self, parent):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self._events = _Events()
        self._events.finished.connect(self._finish, Qt.ConnectionType.QueuedConnection)
        self._events.message.connect(self._log, Qt.ConnectionType.QueuedConnection)
        self._callbacks = {}
        self._keys = {}
        self.closed = False

    @property
    def pending(self):
        return bool(self._callbacks)

    def running(self, key):
        return key in self._keys

    def invalidate(self, key):
        token = self._keys.pop(key, None)
        self._callbacks.pop(token, None)

    def submit(self, function, success, error, *, key=None, log=None):
        if self.closed or key in self._keys:
            return False
        token = object()
        self._callbacks[token] = _Callbacks(key, success, error, log)
        if key is not None:
            self._keys[key] = token
        self.pool.start(_Worker(token, self._events, function))
        return True

    @Slot(object, str)
    def _log(self, token, text):
        callbacks = self._callbacks.get(token)
        if callbacks and callbacks.log:
            callbacks.log(text)

    @Slot(object, bool, object)
    def _finish(self, token, ok, result):
        callbacks = self._callbacks.pop(token, None)
        if callbacks is None:
            return
        # Release before dispatch so a retry can start from the completion handler.
        if callbacks.key is not None:
            del self._keys[callbacks.key]
        callback = callbacks.success if ok else callbacks.error
        callback(result)

    def shutdown(self):
        # The window refuses to close during mutating operations.
        self.closed = True
        self._callbacks.clear()
        self._keys.clear()
        self.pool.clear()
