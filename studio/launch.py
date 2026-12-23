"""launch.py SCRIPT ARGS...   or   launch.py -m MODULE ARGS...

Studio starts the four programs through this file, each with the program's own Python. It runs the program as it is;
the only thing it adds is that the program's windows are see-through until Studio has taken the main window in, so
that they do not flash up on the screen first. A program started on its own does not use this file.
"""
import os
import runpy
import sys


def hide_new_windows():
    import ctypes
    import time
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    ssize, hwnd_t = ctypes.c_ssize_t, wintypes.HWND
    user32.GetWindowLongPtrW.restype, user32.GetWindowLongPtrW.argtypes = ssize, [hwnd_t, ctypes.c_int]
    user32.SetWindowLongPtrW.restype, user32.SetWindowLongPtrW.argtypes = ssize, [hwnd_t, ctypes.c_int, ssize]
    user32.SetLayeredWindowAttributes.argtypes = [hwnd_t, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
    user32.GetClassNameW.argtypes = [hwnd_t, wintypes.LPWSTR, ctypes.c_int]
    user32.CallNextHookEx.restype = ssize
    user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]

    class Message(ctypes.Structure):  # CWPSTRUCT
        _fields_ = [("lParam", wintypes.LPARAM), ("wParam", wintypes.WPARAM), ("message", wintypes.UINT), ("hwnd", hwnd_t)]

    proc_type = ctypes.WINFUNCTYPE(ssize, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_type, ctypes.c_void_p, wintypes.DWORD]
    CHILD, LAYERED, TOOL = 0x40000000, 0x00080000, 0x00000080
    state = {"busy": False, "covered": set(), "until": time.monotonic() + 25}

    def cover(hwnd):
        if user32.GetWindowLongPtrW(hwnd, -16) & CHILD:
            if hwnd in state["covered"]:  # Studio has taken it in: done
                user32.UnhookWindowsHookEx(state["hook"])
            return
        name = ctypes.create_unicode_buffer(32)
        user32.GetClassNameW(hwnd, name, 32)
        if name.value == "#32770":  # a message box: to be seen
            return
        style = user32.GetWindowLongPtrW(hwnd, -20)
        if style & (LAYERED | TOOL) != LAYERED | TOOL:
            user32.SetWindowLongPtrW(hwnd, -20, style | LAYERED | TOOL)
        user32.SetLayeredWindowAttributes(hwnd, 0, 0, 2)
        state["covered"].add(hwnd)

    def hook(code, wparam, lparam):
        if code >= 0 and not state["busy"]:
            message = ctypes.cast(lparam, ctypes.POINTER(Message)).contents
            # about to be shown, or its style was changed (Tk makes its windows solid again)
            if (message.message == 0x0018 and message.wParam) or (message.message == 0x007D and message.hwnd in state["covered"]):
                state["busy"] = True
                try:
                    if time.monotonic() > state["until"]:
                        user32.UnhookWindowsHookEx(state["hook"])
                    else:
                        cover(message.hwnd)
                finally:
                    state["busy"] = False
        return user32.CallNextHookEx(None, code, wparam, lparam)

    state["proc"] = proc_type(hook)  # keep it alive
    state["hook"] = user32.SetWindowsHookExW(4, state["proc"], None, ctypes.windll.kernel32.GetCurrentThreadId())
    return state


if __name__ == "__main__":
    try:
        _studio_windows = hide_new_windows()
    except Exception:  # then they are only seen for a moment
        pass
    del sys.argv[0]
    if sys.argv[0] == "-m":
        del sys.argv[0]
        sys.path[0] = os.getcwd()
        runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
    else:
        sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))
        runpy.run_path(sys.argv[0], run_name="__main__")
