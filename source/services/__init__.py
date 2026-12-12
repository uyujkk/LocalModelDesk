"""External adapters for the desktop launcher. Keep this package independent of Qt."""


class ControlError(RuntimeError):
    """A recoverable launcher error suitable for display to the user."""
