"""Receive local file and folder drops from Windows Explorer."""

import ctypes as ct
from ctypes import wintypes as win
from pathlib import Path

WM_DROPFILES = 0x0233
WM_NCDESTROY = 0x0082
GA_ROOT = 2
POINTER_INT = ct.c_size_t
LPRESULT = ct.c_ssize_t
SUBCLASS_PROC = ct.WINFUNCTYPE(
    LPRESULT, win.HWND, win.UINT, win.WPARAM, win.LPARAM, POINTER_INT, POINTER_INT
)

shell = ct.WinDLL("shell32", use_last_error=True)
controls = ct.WinDLL("comctl32", use_last_error=True)
user = ct.WinDLL("user32", use_last_error=True)
shell.DragAcceptFiles.argtypes = (win.HWND, win.BOOL)
shell.DragAcceptFiles.restype = None
shell.DragQueryFileW.argtypes = (win.HANDLE, win.UINT, win.LPWSTR, win.UINT)
shell.DragQueryFileW.restype = win.UINT
shell.DragFinish.argtypes = (win.HANDLE,)
shell.DragFinish.restype = None
user.GetAncestor.argtypes = (win.HWND, win.UINT)
user.GetAncestor.restype = win.HWND
controls.SetWindowSubclass.argtypes = (win.HWND, SUBCLASS_PROC, POINTER_INT, POINTER_INT)
controls.SetWindowSubclass.restype = win.BOOL
controls.RemoveWindowSubclass.argtypes = (win.HWND, SUBCLASS_PROC, POINTER_INT)
controls.RemoveWindowSubclass.restype = win.BOOL
controls.DefSubclassProc.argtypes = (win.HWND, win.UINT, win.WPARAM, win.LPARAM)
controls.DefSubclassProc.restype = LPRESULT


class ExplorerDrop:
    def __init__(self, root, targets, enqueue):
        self.enqueue = enqueue
        self.windows = set()
        self.subclass = SUBCLASS_PROC(self.handle_message)
        self.number = id(self)
        root.update_idletasks()
        parent = user.GetAncestor(root.winfo_id(), GA_ROOT)
        handles = {target.winfo_id() for target in targets}
        if parent:
            handles.add(parent)
        try:
            for handle in handles:
                if not controls.SetWindowSubclass(handle, self.subclass, self.number, 0):
                    raise OSError("无法注册 Windows 文件拖拽。")
                self.windows.add(handle)
                shell.DragAcceptFiles(handle, True)
        except Exception:
            self.close()
            raise

    def handle_message(self, hwnd, message, wparam, lparam, _number, _data):
        if message == WM_DROPFILES:
            paths = []
            try:
                count = shell.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                for index in range(count):
                    length = shell.DragQueryFileW(wparam, index, None, 0)
                    if length:
                        buffer = ct.create_unicode_buffer(length + 1)
                        shell.DragQueryFileW(wparam, index, buffer, len(buffer))
                        paths.append(Path(buffer.value))
            finally:
                shell.DragFinish(wparam)
            if paths:
                # A native window callback can run while Tcl owns the event loop.
                # Calling Tk here would re-enter _tkinter with an active thread state.
                self.enqueue(tuple(paths))
            return 0
        if message == WM_NCDESTROY:
            self.unregister(hwnd)
        return controls.DefSubclassProc(hwnd, message, wparam, lparam)

    def unregister(self, hwnd):
        shell.DragAcceptFiles(hwnd, False)
        controls.RemoveWindowSubclass(hwnd, self.subclass, self.number)
        self.windows.discard(hwnd)

    def close(self):
        for hwnd in tuple(self.windows):
            self.unregister(hwnd)
