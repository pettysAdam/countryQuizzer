"""Fingers on one window of a Windows touch screen, which Tk does not report itself."""
import ctypes
from ctypes import wintypes

UPDATE, DOWN, UP, LOST = 0x0245, 0x0246, 0x0247, 0x024C  # pointer messages
GONE = 0x0082  # the window's last message
TOUCH = 2  # the kind of pointer; pens and mice are left to Tk


class Fingers:
    def __init__(self, window):
        self.down = {}  # finger: (x, y) on the screen
        self.landed = {}  # new fingers and where each first touched; the reader empties this
        if not hasattr(ctypes, "windll"):
            return
        user, controls = ctypes.WinDLL("user32"), ctypes.WinDLL("comctl32")
        number = ctypes.c_size_t
        message_types = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        handler = ctypes.WINFUNCTYPE(wintypes.LPARAM, *message_types, number, number)
        user.GetPointerType.argtypes = wintypes.UINT, ctypes.POINTER(wintypes.DWORD)
        controls.DefSubclassProc.argtypes, controls.DefSubclassProc.restype = message_types, wintypes.LPARAM
        controls.SetWindowSubclass.argtypes = wintypes.HWND, handler, number, number
        controls.RemoveWindowSubclass.argtypes = wintypes.HWND, handler, number

        def listen(hwnd, message, wparam, lparam, ident, data):
            # Runs inside Tk's event loop, so it must only take notes: calling Tk here can crash.
            if message in (DOWN, UPDATE, UP, LOST):
                finger, kind = wparam & 0xFFFF, wintypes.DWORD()
                user.GetPointerType(finger, ctypes.byref(kind))
                if finger in self.down or kind.value == TOUCH:
                    if message in (UP, LOST):
                        self.down.pop(finger, None)
                    elif message == DOWN or finger in self.down:
                        self.down[finger] = tuple(ctypes.c_short(lparam >> s).value for s in (0, 16))
                        if message == DOWN:
                            self.landed[finger] = self.down[finger]
                    return 0  # handled: Windows adds no mouse clicks or gestures of its own
            elif message == GONE:
                controls.RemoveWindowSubclass(hwnd, self.handler, 1)
            return controls.DefSubclassProc(hwnd, message, wparam, lparam)

        self.handler = handler(listen)  # must live as long as the window does
        controls.SetWindowSubclass(window, self.handler, 1, 0)
