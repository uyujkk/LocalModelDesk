"""Measure a simulated desktop without touching the configured deployment."""
import gc
import json
from pathlib import Path
import tempfile
import time

import psutil
from PySide6.QtCore import QEvent, QEventLoop, Qt, QTimer


def measure(app, window_class, output: Path, *, long_idle=False):
    from controller import DEFAULT_PROFILE, MODEL
    from app import HOME, LIBRARY, MONITOR, POWER, LOGS, SETTINGS

    def settle():
        app.processEvents()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()

    def memory():
        gc.collect()
        info = process.memory_info()
        return {"rss": info.rss, "private": info.private, "widgets": len(app.allWidgets())}

    def cpu():
        usage = process.cpu_times()
        return usage.user + usage.system

    class SimulatedService:
        polls = 0

        def controller(self):
            return self

        def status(self):
            self.polls += 1
            return {"health": {"service": "strata", "model": MODEL, "loaded": True,
                               "max_context": DEFAULT_PROFILE.context}, "desktop_count": 0}

    def idle(milliseconds):
        loop = QEventLoop()
        timer = QTimer(loop)
        timer.setSingleShot(True)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.timeout.connect(loop.quit)
        timer.start(milliseconds)
        before = service.polls
        used = cpu()
        start = time.perf_counter()
        loop.exec()
        elapsed = time.perf_counter() - start
        return {"seconds": elapsed, "cpu_percent": (cpu() - used) * 100 / elapsed,
                "polls": service.polls - before, "end_interval_ms": window.timer.interval()
                if window.timer.isActive() else 0, "memory": memory()}

    service = SimulatedService()
    process = psutil.Process()
    with tempfile.TemporaryDirectory() as temp:
        window = window_class(Path(temp), test=True)
        window.show()
        settle()
        if not window.windowHandle().isExposed():
            raise RuntimeError("Window was not exposed")
        result = {"shown_ns": time.perf_counter_ns(), "home": memory()}
        if long_idle:
            # Enable only the normal status timer. No real CLI, GPU or monitor calls.
            window.setEnabled(False)
            window.deployment = lambda: service
            window.test = False
            window.sync_polling()
            window.jobs.pool.waitForDone(5000)
            settle()
        visible = idle(65000 if long_idle else 1500)
        result["idle_cpu_percent"] = visible["cpu_percent"]
        result["idle"] = visible["memory"]
        if long_idle:
            result["visible"] = visible
            window.showMinimized()
            settle()
            result["minimized"] = idle(65000)
            before = service.polls
            window.showNormal()
            settle()
            window.jobs.pool.waitForDone(5000)
            settle()
            result["restore_polls"] = service.polls - before
            window.test = True
            window.setEnabled(True)
            window.sync_polling()
        pages = {"library": LIBRARY, "monitor": MONITOR, "power": POWER, "logs": LOGS,
                 "settings": SETTINGS, "home": HOME}
        first = {}
        for cycle in range(6):
            for name, index in pages.items():
                start = time.perf_counter()
                window.navigate(index)
                settle()
                if cycle == 0:
                    first[name] = (time.perf_counter() - start) * 1000
            if cycle == 0:
                result["first_ms"] = first
                result["after_one"] = memory()
        result["after_six"] = memory()
        window.close()
        settle()
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    return 0
