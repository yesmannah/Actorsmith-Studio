"""Runs a program in its own process and shows its real window inside a Actorsmith Studio panel (Windows).

The program is started as the user starts it on its own, with its own Python (launch.py only keeps its window from
flashing up first). When its main window appears,
its title bar and frame are removed and it becomes a child of the panel, so every menu, option, viewport, timeline
and shortcut of the program is there unchanged. Its dialogs (file pickers, messages) still open as normal windows.
"""
from __future__ import annotations

import ctypes
import math
import os
import subprocess
import time
from ctypes import wintypes

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

user32 = ctypes.WinDLL("user32", use_last_error=True)

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CHILD, WS_POPUP, WS_VISIBLE = 0x40000000, 0x80000000, 0x10000000
WS_CAPTION, WS_THICKFRAME, WS_SYSMENU = 0x00C00000, 0x00040000, 0x00080000
WS_MINIMIZEBOX, WS_MAXIMIZEBOX = 0x00020000, 0x00010000
WS_EX_APPWINDOW, WS_EX_WINDOWEDGE, WS_EX_DLGMODALFRAME = 0x00040000, 0x00000100, 0x00000001
WS_EX_CLIENTEDGE, WS_EX_STATICEDGE = 0x00000200, 0x00020000
SWP_NOZORDER, SWP_FRAMECHANGED, SWP_SHOWWINDOW, SWP_NOACTIVATE = 0x0004, 0x0020, 0x0040, 0x0010
SW_RESTORE = 9
WM_NULL, WM_CLOSE = 0x0000, 0x0010

user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetParent.restype = wintypes.HWND
user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowEnabled.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
user32.IsHungAppWindow.argtypes = [wintypes.HWND]
user32.SetFocus.argtypes = [wintypes.HWND]
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_uint,
                                       ctypes.c_uint, ctypes.c_void_p]
user32.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.HANDLE, ctypes.c_uint]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
GW_OWNER = 4
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
CREATE_NO_WINDOW = 0x08000000
LAUNCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "launch.py")


def answers(hwnd: int) -> bool:
    """Whether the window's program is handling messages, not still busy starting."""
    result = ctypes.c_size_t()
    return bool(user32.SendMessageTimeoutW(hwnd, 0, 0, 0, 2, 15, ctypes.byref(result)))


def message_box_open(pids: set[int]) -> bool:
    """Whether one of these processes shows a Windows message box. The one of a tkinter program belongs to the outermost
    window, which is Studio's: the program's own window stays enabled while it is open."""
    found = []

    def visit(hwnd, _):
        owner, name = wintypes.DWORD(), ctypes.create_unicode_buffer(16)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(hwnd):
            user32.GetClassNameW(hwnd, name, 16)
            if name.value == "#32770":
                found.append(hwnd)
        return not found

    user32.EnumWindows(ENUM(visit), 0)
    return bool(found)


def window_title(hwnd: int) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


def born(pid: int) -> int:
    """When a process started (0 if it cannot be read)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0
    times = [wintypes.FILETIME() for _ in range(4)]
    kernel32.GetProcessTimes(handle, *[ctypes.byref(t) for t in times])
    kernel32.CloseHandle(handle)
    return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime


def process_tree(pid: int) -> set[int]:
    """The process and all its descendants (a .venv's pythonw.exe starts the real Python as a child). Windows gives
    the numbers of ended processes to new ones, so a child must also be younger than its parent."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    parents: dict[int, int] = {}
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
    while ok:
        parents[entry.th32ProcessID] = entry.th32ParentProcessID
        ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    kernel32.CloseHandle(snap)
    tree, grew = {pid}, True
    while grew:
        grew = False
        for child, parent in parents.items():
            if parent in tree and child not in tree and born(child) >= born(parent) > 0:
                tree.add(child)
                grew = True
    return tree


def main_window(pid: int, title_hint: str) -> int:
    """The program's main window: a visible, unowned top-level window of the process (or a process it started), the
    biggest one, preferring one whose title contains title_hint."""
    found: list[tuple[int, int, int]] = []
    pids = process_tree(pid)

    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, GW_OWNER):
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            area = (rect.right - rect.left) * (rect.bottom - rect.top)
            title = window_title(hwnd)
            if area > 200 * 200 and title:
                found.append((1 if title_hint.lower() in title.lower() else 0, area, hwnd))
        return True

    user32.EnumWindows(ENUM(visit), 0)
    return max(found)[2] if found else 0


user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
WS_EX_LAYERED, WS_EX_TOOLWINDOW = 0x00080000, 0x00000080


def make_solid(hwnd: int) -> None:
    """Undoes what launch.py did to a window: it is solid again and may be on the taskbar."""
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    if style & WS_EX_LAYERED:
        user32.SetLayeredWindowAttributes(hwnd, 0, 255, 2)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style & ~(WS_EX_LAYERED | WS_EX_TOOLWINDOW))
        user32.RedrawWindow(hwnd, None, None, 0x0485)  # all of it, with its frame and everything inside


class ProgramPanel(QWidget):
    """A panel that runs one program and holds its window. start(command) launches it; close_program() closes it."""

    state_changed = Signal(str)  # "starting", "running", "stopped"

    def __init__(self, name: str, title_hint: str, parent=None):
        super().__init__(parent)
        self.name, self.title_hint = name, title_hint
        self.process: subprocess.Popen | None = None
        self.hwnd = 0
        self.started = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)  # a real window for the program to live in
        self.setMinimumSize(400, 300)
        self.host = QWidget(self)  # the program's window is parented to this one
        self.host.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.note = QLabel(self)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setObjectName("dim")
        self.start_button = QPushButton(f"Start {name}", self)
        self.start_button.setObjectName("primary")
        self.start_button.setFixedWidth(220)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)
        layout.addWidget(self.note)
        layout.addSpacing(10)
        layout.addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        self.closing = False
        self.command: list[str] = []
        self.cwd = None
        self.env = None
        self.start_button.clicked.connect(lambda: self.start(self.command, self.cwd, self.env))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.show_note(f"{name} is not running.")

    # ------------------------------------------------------------------ state

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def show_note(self, text: str, button: bool = True) -> None:
        self.host.hide()
        self.note.setText(text)
        self.note.show()
        self.start_button.setVisible(button and bool(self.command))

    def start(self, command: list[str], cwd=None, env=None) -> None:
        """Starts the program (closing a running one first)."""
        self.command, self.cwd, self.env = list(command), cwd, env
        if not command:
            return
        self.kill()  # one that should be asked first is closed with close_program() before
        self.hwnd = 0
        startup = subprocess.STARTUPINFO()
        startup.dwFlags, startup.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 4  # shown without taking the keyboard
        try:
            self.process = subprocess.Popen([command[0], LAUNCH, *command[1:]], cwd=cwd, env=env, creationflags=CREATE_NO_WINDOW, startupinfo=startup,
                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as error:
            self.process = None
            self.show_note(f"{self.name} could not be started:\n{error}")
            self.state_changed.emit("stopped")
            return
        self.started = time.monotonic()
        self.show_note(f"Starting {self.name}…", button=False)
        self.state_changed.emit("starting")
        self.timer.start(50)

    def close_program(self, force) -> bool:
        """Closes the program the way its own ✕ does. A program with a running job or unsaved work asks first, and the
        answer counts: False means it stays open. Nothing is ended by force unless force() (a question) says so."""
        if not self.running:
            return True
        if not (self.hwnd and user32.IsWindow(self.hwnd)):
            self.kill()  # still starting: nothing to save
            return True
        if self.closing:
            return False
        self.closing = True
        try:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            asked, since, pids = False, time.monotonic(), process_tree(self.process.pid)
            while self.running:
                QApplication.processEvents()
                time.sleep(0.02)
                if user32.IsWindow(self.hwnd) and not user32.IsWindowEnabled(self.hwnd) or message_box_open(pids):  # its question is open
                    asked, since = True, time.monotonic()
                    continue
                waited = time.monotonic() - since
                if asked and waited > 1.5 and user32.IsWindow(self.hwnd) and user32.IsWindowVisible(self.hwnd) and answers(self.hwnd):
                    return False  # answered with No
                if waited > 15:
                    if not force():
                        return False
                    self.kill()
                    return True
            return True
        finally:
            self.closing = False

    def kill(self) -> None:
        if self.running:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True,
                           creationflags=CREATE_NO_WINDOW)

    # ------------------------------------------------------------------ window

    def poll(self) -> None:
        if not self.running:
            self.timer.stop()
            self.hwnd = 0
            code = self.process.returncode if self.process else None
            self.show_note(f"{self.name} was closed." if code in (0, None) else f"{self.name} stopped (exit code {code}).")
            self.state_changed.emit("stopped")
            return
        if self.hwnd:
            if not user32.IsWindow(self.hwnd):  # the window went away but the process lives on (closing)
                self.hwnd = 0
                return
            # A tkinter program inside another program's window can miss the wake-up for its own timers: it then stands
            # still (progress, playback, log) until the mouse moves over it. An empty message wakes it.
            if not user32.IsHungAppWindow(self.hwnd):
                user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
            if self.out_of_place() and answers(self.hwnd):
                self.fit()
            return
        hwnd = main_window(self.process.pid, self.title_hint)
        if hwnd and time.monotonic() - self.started > 12:
            make_solid(hwnd)  # something else is up first, such as a question: let it be seen
        # wait for the real main window (a splash or the first empty Tk window may come first)
        if hwnd and (self.title_hint.lower() in window_title(hwnd).lower() or time.monotonic() - self.started > 15):
            if answers(hwnd):  # taking in a window that is busy would make Studio wait for it
                self.attach(hwnd)
        elif time.monotonic() - self.started > 90:
            self.show_note(f"{self.name} is running, but its window did not appear.", button=False)

    def attach(self, hwnd: int) -> None:
        """Makes the program's window a child of the panel. Its frame is kept as it is (a program that drew its own
        layout for that frame keeps it) and pushed outside the panel, so only the window's inside shows."""
        self.hwnd = hwnd
        user32.ShowWindow(hwnd, SW_RESTORE)  # a maximised window cannot be resized by its parent
        style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_STYLE, (style & ~WS_POPUP) | WS_CHILD | WS_VISIBLE)
        ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_APPWINDOW)  # off the taskbar
        self.note.hide()
        self.start_button.hide()
        self.host.show()
        self.host.setGeometry(self.rect())
        user32.SetParent(hwnd, int(self.host.winId()))
        self.fit()
        make_solid(hwnd)
        self.timer.start(300)
        QTimer.singleShot(500, self.fit)
        self.state_changed.emit("running")

    def out_of_place(self) -> bool:
        """A program that resizes its own window does so in screen coordinates and can move itself out of the panel
        (Qt does when its smallest size grows). It is also out of place when it no longer fills the panel."""
        inner, origin, corner = wintypes.RECT(), wintypes.POINT(0, 0), wintypes.POINT(0, 0)
        user32.GetClientRect(self.hwnd, ctypes.byref(inner))
        user32.ClientToScreen(self.hwnd, ctypes.byref(origin))
        user32.ClientToScreen(int(self.host.winId()), ctypes.byref(corner))
        ratio = self.host.devicePixelRatioF()
        return (abs(origin.x - corner.x) > 1 or abs(origin.y - corner.y) > 1
                or inner.right < int(self.host.width() * ratio) - 1 or inner.bottom < int(self.host.height() * ratio) - 1)

    def fit(self) -> None:
        """Sizes the program's window so that its inside (client area) fills the panel exactly."""
        if not (self.hwnd and user32.IsWindow(self.hwnd)):
            return
        outer = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(outer))
        inner = wintypes.RECT()
        user32.GetClientRect(self.hwnd, ctypes.byref(inner))
        origin = wintypes.POINT(0, 0)
        user32.ClientToScreen(self.hwnd, ctypes.byref(origin))
        left, top = origin.x - outer.left, origin.y - outer.top
        right = outer.right - (origin.x + inner.right)
        bottom = outer.bottom - (origin.y + inner.bottom)
        ratio = self.host.devicePixelRatioF()
        w, h = int(round(self.host.width() * ratio)), int(round(self.host.height() * ratio))
        user32.SetWindowPos(self.hwnd, 0, -left, -top, w + left + right, h + top + bottom,
                            SWP_NOZORDER | SWP_SHOWWINDOW | SWP_NOACTIVATE)
        self.make_room(ratio)

    def make_room(self, ratio: float) -> None:
        """A program does not get smaller than its own smallest size: then Studio grows, as far as the screen allows,
        so that nothing of the program is cut off."""
        inner = wintypes.RECT()
        user32.GetClientRect(self.hwnd, ctypes.byref(inner))
        need_w, need_h = math.ceil(inner.right / ratio), math.ceil(inner.bottom / ratio)
        if need_w <= self.width() + 1 and need_h <= self.height() + 1:
            return
        window, screen = self.window(), self.screen().availableGeometry()
        room_w = screen.width() - (window.frameGeometry().width() - self.width())
        room_h = screen.height() - (window.frameGeometry().height() - self.height())
        self.setMinimumSize(max(self.minimumWidth(), min(need_w, room_w)) if need_w > self.width() + 1 else self.minimumWidth(),
                            max(self.minimumHeight(), min(need_h, room_h)) if need_h > self.height() + 1 else self.minimumHeight())
        QTimer.singleShot(0, self.keep_on_screen)

    def keep_on_screen(self) -> None:
        window, screen = self.window(), self.screen().availableGeometry()
        frame = window.frameGeometry()
        x = max(screen.left(), min(frame.x(), screen.right() + 1 - frame.width()))
        y = max(screen.top(), min(frame.y(), screen.bottom() + 1 - frame.height()))
        if (x, y) != (frame.x(), frame.y()):
            window.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.host.setGeometry(self.rect())
        self.fit()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.fit)

    def focus_program(self) -> None:
        if self.hwnd:
            user32.SetFocus(self.hwnd)


def pythonw(python: str) -> str:
    """pythonw.exe next to python.exe, so no console window opens."""
    candidate = os.path.join(os.path.dirname(python), "pythonw.exe")
    return candidate if os.path.isfile(candidate) else python


def window_picture(hwnd: int):
    """A picture of one window and the programs inside it, never of other windows on the screen (for testing)."""
    from PySide6.QtGui import QImage
    gdi32 = ctypes.WinDLL("gdi32")
    H, I = ctypes.c_void_p, ctypes.c_int
    user32.GetDC.restype, user32.GetDC.argtypes = H, [H]
    user32.ReleaseDC.argtypes = [H, H]
    user32.PrintWindow.argtypes = [H, H, ctypes.c_uint]
    gdi32.CreateCompatibleDC.restype, gdi32.CreateCompatibleDC.argtypes = H, [H]
    gdi32.CreateCompatibleBitmap.restype, gdi32.CreateCompatibleBitmap.argtypes = H, [H, I, I]
    gdi32.SelectObject.restype, gdi32.SelectObject.argtypes = H, [H, H]
    gdi32.GetDIBits.argtypes = [H, H, ctypes.c_uint, ctypes.c_uint, H, H, ctypes.c_uint]
    gdi32.DeleteObject.argtypes = gdi32.DeleteDC.argtypes = [H]
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(dc, bitmap)
    user32.PrintWindow(hwnd, dc, 2)  # PW_RENDERFULLCONTENT: OpenGL views too
    gdi32.SelectObject(dc, old)
    header = (ctypes.c_int32 * 10)(40, w, -h, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)  # BITMAPINFOHEADER, top row first
    data = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(dc, bitmap, 0, h, data, header, 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    return QImage(data, w, h, w * 4, QImage.Format.Format_RGB32).copy()
