"""Periodic reads follow window visibility. Explicit operations are independent."""
from typing import NamedTuple


class Intervals(NamedTuple):
    status: int
    monitor: int


FOREGROUND = Intervals(8000, 500)
BACKGROUND = Intervals(30000, 2000)
SUSPENDED = Intervals(0, 0)


def intervals(window):
    if not window.isVisible() or window.isMinimized():
        return SUSPENDED
    return FOREGROUND if window.isActiveWindow() else BACKGROUND


def schedule(timer, milliseconds):
    """Return True only when starting or resuming, never on a rate change."""
    if not milliseconds:
        timer.stop()
        return False
    if not timer.isActive():
        timer.start(milliseconds)
        return True
    if timer.interval() != milliseconds:
        timer.setInterval(milliseconds)
    return False
