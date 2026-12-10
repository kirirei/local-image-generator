"""The logo used by every window."""
from PIL import Image, ImageTk

from paths import APP

ASSETS = APP / "assets"


def set_app_id():
    """Call before creating the window, so the taskbar shows our icon rather than Python's."""
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LocalImageGenerator")
    except (AttributeError, OSError):
        pass


def apply_icon(window):
    """Title bar and taskbar icon, also inherited by dialogs."""
    window.iconbitmap(default=str(ASSETS / "logo.ico"))


def logo(size):
    """The logo as a Tk image. Keep a reference to it or Tk drops the picture."""
    with Image.open(ASSETS / "logo.png") as picture:
        return ImageTk.PhotoImage(picture.resize((size, size), Image.LANCZOS))
