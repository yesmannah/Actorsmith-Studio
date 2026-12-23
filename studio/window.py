"""The Actorsmith Studio window (see app.py for how it starts).

Left: the four steps, and under them two groups: what was confirmed in the programs (library.py), and the files of the
selected step: the results of the steps before it, to open in this step's program. Right: the step's own program, its real window, exactly as it is on its own: every menu,
option, viewport, timeline and shortcut (embed.py).

The programs keep their own Python, settings and files. Closing Studio closes them the normal way (they save their
settings as they do on their own).
"""
from __future__ import annotations

import ctypes
import fnmatch
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QRect, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedLayout,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import bar_icons, library, studio_link, theme
from .embed import ProgramPanel, window_picture
from .tools import LABELS as TOOL_LABELS
from .tools import MARKS, find_tools, gui_command, is_tool, process_env

ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
ICONS = Path(__file__).resolve().parent.parent / "icons"  # one per program: <program>.png

# step: (program, title in the step list, words in the program's window title)
STEPS = {
    "capture": ("vivo", "Motion from Video", "Vivo"),
    "clean": ("lissom", "Clean Up", "Lissom"),
    "character": ("autorig", "Character", "AutoRig"),
    "retarget": ("ocr", "Retarget", "One Click Retarget"),
}
ORDER = list(STEPS)
USED_IN = {"characters": ("character", "retarget"), "motions": ("clean", "retarget")}  # what the library's items open in
MOTION_EXTS = (".fbx", ".bvh", ".motion.npz")
LISSOM_EXTS = (".fbx", ".bvh", ".glb", ".gltf")
MODEL_EXTS = (".fbx", ".glb", ".gltf", ".vrm", ".obj", ".blend", ".dae")
# said next to the program's name in the step list; nothing while it is open, which is the normal case
STATE_TEXT = {None: ("Starting…", theme.INFO), "starting": ("Starting…", theme.INFO), "running": ("", ""),
              "stopped": ("Closed", theme.WARN), "missing": ("Not found", theme.WARN)}


def command(text: str, tip: str, slot, primary: bool = False) -> QToolButton:
    kind, _, text = text.partition("  ")
    icon = QPixmap()
    icon.loadFromData(bar_icons.png(kind, 54, "#ffffff" if primary else "#d8d8d8", gap=12))  # made smaller to fit the screen's scale
    button = QToolButton()
    button.setIcon(QIcon(icon))
    button.setIconSize(QSize(22, 18))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setObjectName("commandPrimary" if primary else "command")
    button.setText(text)
    button.setToolTip(tip)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.clicked.connect(slot)
    return button


def logo(size: int = 26) -> QPixmap:
    pixmap = QPixmap(ICON)
    if pixmap.isNull():
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor(theme.ACCENT))
        return pixmap
    return pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


STATE_ROLE = Qt.ItemDataRole.UserRole + 1


class StepDelegate(QStyledItemDelegate):
    """A row of the step list: the program's icon, the step's title, the program's name under it, and a
    word next to the name while the program is not open."""

    HEIGHT = 64

    def sizeHint(self, option, index) -> QSize:
        return QSize(0, self.HEIGHT)

    def paint(self, painter: QPainter, option, index) -> None:
        number, title, program = index.data(Qt.ItemDataRole.DisplayRole).split("\n")
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        area = option.rect
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(area, QColor(theme.ACCENT if selected else "#2a2a2a" if hover else theme.PANEL))
        painter.fillRect(QRect(area.left(), area.bottom(), area.width(), 1), QColor(theme.SEPARATOR))
        index.data(Qt.ItemDataRole.DecorationRole).paint(painter, QRect(area.left() + 12, area.top() + 14, 36, 36))

        text = QRect(area.left() + 60, area.top() + 10, area.width() - 60 - 10, 24)
        font = QFont(option.font)
        font.setPointSizeF(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff" if selected else "#f0f0f0"))
        painter.drawText(text, Qt.AlignmentFlag.AlignVCenter, painter.fontMetrics().elidedText(
            f"{number}. {title}", Qt.TextElideMode.ElideRight, text.width()))
        font.setPointSizeF(9)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor("#cfe3fb" if selected else theme.DIM))
        painter.drawText(text.translated(0, 22), Qt.AlignmentFlag.AlignVCenter, program)

        word, colour = STATE_TEXT[index.data(STATE_ROLE)]
        if word:
            left = painter.fontMetrics().horizontalAdvance(program + "  ·  ")
            painter.drawText(text.translated(0, 22), Qt.AlignmentFlag.AlignVCenter, program + "  ·")
            painter.setPen(QColor("#ffffff" if selected else colour))
            painter.drawText(text.adjusted(left, 22, 0, 22), Qt.AlignmentFlag.AlignVCenter, word)
        painter.restore()


# ======================================================================================= step results

def has_fbx(path: str) -> bool:
    """True for the .bvh or .motion.npz of a motion that is there as FBX too: the lists show a motion once."""
    for ending in (".bvh", ".motion.npz"):
        if path.lower().endswith(ending):
            return os.path.isfile(path[:-len(ending)] + ".fbx")
    return False


def newest(folders: list[Path], match, skip, depth: int = 4, limit: int = 15) -> list[str]:
    """The newest files under the folders (a few levels deep) that match, without those that skip(path) leaves out
    and without the other formats of a motion that is there as FBX."""
    found: dict[str, float] = {}
    for folder in folders:
        if not folder or not Path(folder).is_dir():
            continue
        base = len(Path(folder).parts)
        for root, dirs, files in os.walk(folder):
            if len(Path(root).parts) - base >= depth:
                dirs[:] = []
            for name in files:
                if match(name.lower()):
                    path = os.path.normpath(os.path.join(root, name))
                    if skip(path) or has_fbx(path):
                        continue
                    try:
                        found[path] = os.path.getmtime(path)
                    except OSError:
                        pass
    return sorted(found, key=found.get, reverse=True)[:limit]


def made(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def autorig_folders() -> list[Path]:
    """Where Rigsmith AutoRig writes: its output folder, or 'rigged' next to its model."""
    try:
        with open(os.path.join(os.path.expanduser("~"), ".autorig_settings.json"), encoding="utf-8") as handle:
            settings = json.load(handle)
    except (OSError, ValueError):
        return []
    folders = []
    if settings.get("outdir"):
        folders.append(Path(settings["outdir"]))
    if settings.get("input"):
        folders.append(Path(settings["input"]).parent / "rigged")
    return folders


# ============================================================================================== steps

def side_group(title: str, note: str, confirmed: bool = False) -> tuple[QFrame, QVBoxLayout]:
    """A framed group of lists on the left side: its title with a few words about it, and the layout for the lists."""
    group = QFrame()
    group.setObjectName("sideGroupConfirmed" if confirmed else "sideGroup")
    inside = QVBoxLayout(group)
    inside.setContentsMargins(1, 1, 1, 1)
    inside.setSpacing(0)
    row = QHBoxLayout()
    row.setContentsMargins(11, 7, 9, 7)
    row.setSpacing(8)
    name = QLabel(title)
    name.setObjectName("sideGroupTitle")
    row.addWidget(name)
    words = QLabel(note)
    words.setObjectName("sideGroupNote")
    row.addWidget(words, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    inside.addLayout(row)
    return group, inside


class FileDelegate(QStyledItemDelegate):
    """A file: its name, and under it when it was made and its folder."""

    HEIGHT = 44

    @staticmethod
    def cross(area: QRect) -> QRect:
        """Where the ✕ of a row is (it shows while the mouse is over the row)."""
        return QRect(area.right() - 30, area.top() + (area.height() - 24) // 2, 24, 24)

    def sizeHint(self, option, index) -> QSize:
        return QSize(0, self.HEIGHT)

    def paint(self, painter: QPainter, option, index) -> None:
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        area = option.rect
        painter.save()
        if selected or hover:
            painter.fillRect(area, QColor(theme.ACCENT if selected else "#2c2c2c"))
        name, detail = index.data(Qt.ItemDataRole.DisplayRole).split("\n")
        text = QRect(area.left() + 12, area.top() + 4, area.width() - (46 if hover else 20), 18)
        for line, y, size, colour, elide in (
                (name, 0, 9.5, "#ffffff" if selected else theme.TEXT, Qt.TextElideMode.ElideMiddle),
                (detail, 18, 8, "#cfe3fb" if selected else theme.DIM, Qt.TextElideMode.ElideMiddle)):
            font = QFont(option.font)
            font.setPointSizeF(size)
            painter.setFont(font)
            painter.setPen(QColor(colour))
            painter.drawText(text.translated(0, y), Qt.AlignmentFlag.AlignVCenter,
                             painter.fontMetrics().elidedText(line, elide, text.width()))
        if hover:
            box = self.cross(area)
            mouse = option.widget.viewport().mapFromGlobal(QCursor.pos()) if option.widget else None
            over = mouse is not None and box.contains(mouse)
            if over:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 90))
                painter.drawRoundedRect(box, 3, 3)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#ffffff" if over or selected else "#a0a0a0"), 1.5))
            middle = box.center()
            painter.drawLine(middle.x() - 4, middle.y() - 4, middle.x() + 4, middle.y() + 4)
            painter.drawLine(middle.x() - 4, middle.y() + 4, middle.x() + 4, middle.y() - 4)
        painter.restore()


class FileList(QListWidget):
    """The files one input can take, newest first. Files can be dropped on it and removed from it; removing only
    changes the list, never the file. A removed file comes back when it is written again, dropped or chosen."""

    def __init__(self, patterns: list[str], empty: str, settings: QSettings, name: str):
        super().__init__()
        self.settings, self.removed_key = settings, f"removed/{name}"
        self.on_refresh = lambda: None
        try:
            self.removed: dict[str, float] = json.loads(settings.value(self.removed_key, "") or "{}")
        except ValueError:
            self.removed = {}
        self.picked: tuple[str, float] | None = None  # what the user picked, and when
        self.setObjectName("files")
        self.patterns, self.empty = patterns, empty
        self.setItemDelegate(FileDelegate(self))
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(FileDelegate.HEIGHT * 2)
        self.setAcceptDrops(True)
        self.dropping = False

    def currentData(self) -> str | None:
        item = self.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def is_removed(self, path: str) -> bool:
        try:
            return path in self.removed and os.path.getmtime(path) <= self.removed[path]
        except OSError:
            return True

    def remove(self, paths: list[str]) -> None:
        """Takes files off the list. The files stay where they are."""
        row, current = self.currentRow(), self.currentData()
        for path in paths:
            if os.path.isfile(path):
                self.removed[path] = os.path.getmtime(path)
        self._save_removed()
        left = [p for p in self.paths() if p not in paths]
        near = current if current in left else left[min(row, len(left) - 1)] if left else None
        self.set_paths(left, pick=near)
        self.on_refresh()  # older files may move up

    def remove_all(self) -> None:
        """Empties the list, with the older files that would move up."""
        while self.count():
            before = self.paths()
            self.remove(before)
            if self.paths() == before:
                break

    def bring_back(self) -> None:
        self.removed = {}
        self._save_removed()
        self.on_refresh()

    def _save_removed(self) -> None:
        self.removed = {p: t for p, t in self.removed.items() if os.path.isfile(p)}
        self.settings.setValue(self.removed_key, json.dumps(self.removed))

    def mousePressEvent(self, event) -> None:
        point = event.position().toPoint()
        item = self.itemAt(point)
        if item and event.button() == Qt.MouseButton.LeftButton and FileDelegate.cross(self.visualItemRect(item)).contains(point):
            self.remove([item.data(Qt.ItemDataRole.UserRole)])
            return
        super().mousePressEvent(event)
        if item:
            self.picked = (item.data(Qt.ItemDataRole.UserRole), time.time())

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        self.viewport().update()

    def menu(self, item: QListWidgetItem | None) -> QMenu:
        menu = QMenu(self)
        if item:
            path = item.data(Qt.ItemDataRole.UserRole)
            menu.addAction("Remove from List", lambda: self.remove([path]))
        menu.addAction("Remove All from List", self.remove_all).setEnabled(self.count() > 0)
        menu.addSeparator()
        menu.addAction("Bring Back Removed Files", self.bring_back).setEnabled(bool(self.removed))
        return menu

    def contextMenuEvent(self, event) -> None:
        self.menu(self.itemAt(event.pos())).exec(event.globalPos())

    def paths(self) -> list[str]:
        return [self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())]

    def set_paths(self, paths: list[str], pick: str | None = None) -> None:
        """Shows the files. The newest one is picked, unless the user picked another one after it was made."""
        if pick is None and self.picked and self.picked[0] in paths:
            newest_made = max((os.path.getmtime(p) for p in paths if os.path.isfile(p) and not self.is_removed(p)), default=0)
            if newest_made <= self.picked[1]:
                pick = self.picked[0]
        self.clear()
        seen = set()
        for path in paths:
            if path in seen or not os.path.isfile(path) or self.is_removed(path):
                continue
            seen.add(path)
            made = time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(path)))
            item = QListWidgetItem(f"{os.path.basename(path)}\n{made}  ·  {os.path.dirname(path)}")
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.addItem(item)
            if path == pick:
                self.setCurrentItem(item)
        if self.currentRow() < 0 and self.count():
            self.setCurrentRow(0)

    def choose(self, path: str) -> None:
        """Puts a file at the top and picks it."""
        path = os.path.normpath(path)
        if self.removed.pop(path, None) is not None:
            self._save_removed()
        self.picked = (path, time.time())
        self.set_paths([path] + self.paths(), pick=path)
        self.scrollToTop()

    def _dropped(self, event) -> str | None:
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if os.path.isfile(path) and any(fnmatch.fnmatch(path.lower(), p) for p in self.patterns):
                return path
        return None

    def _show_drop(self, on: bool) -> None:
        self.dropping = on
        self.viewport().update()

    def dragEnterEvent(self, event) -> None:
        if self._dropped(event):
            event.acceptProposedAction()
            self._show_drop(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._show_drop(False)

    def dropEvent(self, event) -> None:
        self._show_drop(False)
        path = self._dropped(event)
        if path:
            event.acceptProposedAction()
            self.choose(path)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        area = self.viewport().rect()
        if not self.count():
            painter.setPen(QColor(theme.DIM))
            painter.drawText(area.adjusted(16, 8, -16, -8), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.empty)
        if self.dropping:
            painter.setPen(QPen(QColor(theme.ACCENT), 2))
            painter.drawRect(area.adjusted(1, 1, -1, -1))


class StepView(QWidget):
    """One step: its program (this widget), and its files for the left side (self.side)."""

    def __init__(self, key: str, window: "StudioWindow"):
        super().__init__()
        self.key, self.window = key, window
        self.tool_key, self.title, hint = STEPS[key]
        self.label = TOOL_LABELS[self.tool_key]
        self.inbox = os.path.join(window.inboxes.name, self.tool_key)  # what the program is told to open
        self.panel = ProgramPanel(self.label, hint)
        self.panel.state_changed.connect(lambda state: window.program_state(key, state))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.panel)

        self.inputs: list[tuple[str, FileList]] = []
        self.side = QWidget()
        outer = QVBoxLayout(self.side)
        outer.setContentsMargins(6, 0, 6, 8)
        outer.setSpacing(8)
        group, side = side_group("Files", "found automatically" if key in ("clean", "retarget") else "opened before")
        outer.addWidget(group, 1)
        if key == "capture":
            self._input(side, "Video", "Videos (*.mp4 *.mov *.m4v *.avi *.mkv *.webm)", "Drop a video here")
        elif key == "clean":
            self._input(side, "Motion", "Motions (*.fbx *.bvh *.glb *.gltf)",
                        "Motions of step 1 show here.\nOr drop a motion file.")
        elif key == "character":
            self._input(side, "Character Model",
                        "Character models (*.fbx *.glb *.gltf *.obj *.stl *.ply *.dae *.blend)",
                        "Drop a character model here.\nThe rigged character shows up in step 4.")
        else:
            self._input(side, "Motion", "Motions (*.motion.npz *.npz *.fbx *.bvh *.glb)",
                        "Motions of steps 1 and 2 show here.\nOr drop a motion file.")
            self._input(side, "Character", "Characters (*.fbx *.glb *.gltf *.vrm *.bvh)",
                        "Characters of step 3 show here.\nOr drop a character file.")
        if self.inputs:
            open_button = QPushButton(f"Open in {self.label}")
            open_button.setObjectName("primary")
            open_button.setToolTip(f"Starts {self.label} with the selected files (a running {self.label} is closed first)")
            open_button.clicked.connect(self.open_files)
            row = QHBoxLayout()
            row.setContentsMargins(8, 8, 8, 8)
            row.addWidget(open_button)
            side.addLayout(row)
        restart = QPushButton(f"Restart {self.label}")
        restart.setToolTip(f"Closes and starts {self.label} again, without a file. It asks first if something is unsaved.")
        restart.clicked.connect(self.restart)
        outer.addWidget(restart)

    def _input(self, side: QVBoxLayout, name: str, file_filter: str, empty: str) -> None:
        head = QFrame()
        head.setObjectName("filesHeader")
        row = QHBoxLayout(head)
        row.setContentsMargins(12, 4, 8, 4)
        row.setSpacing(4)
        title = QLabel(name)
        title.setObjectName("filesTitle")
        row.addWidget(title, 1)
        files = FileList(re.findall(r"\*\.[\w.]+", file_filter), empty, self.window.settings, f"{self.key}_{name}")
        files.on_refresh = self.refresh
        for text, tip, slot in (("↻", "Look for new results of the steps before", self.refresh),
                                ("...", "Choose a file", lambda: self._browse(files, name, file_filter))):
            button = QPushButton(text)
            button.setObjectName("small")
            button.setToolTip(tip)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addWidget(library.clear_button(files, files.remove_all, "Takes all files off this list. The files themselves stay.\n"
                                           "Right click on the list: Bring Back Removed Files"))
        side.addWidget(head)
        side.addWidget(files, 1)
        self.inputs.append((name, files))

    def _browse(self, files: FileList, name: str, file_filter: str) -> None:
        start = files.currentData() or ""
        path, _ = QFileDialog.getOpenFileName(self, name, os.path.dirname(start), file_filter + ";;All files (*)")
        if path:
            files.choose(path)

    def refresh(self) -> None:
        """Fills the lists with the newest results of the steps before."""
        tools = self.window.tools
        vivo_out = [Path(tools["vivo"].folder) / "outputs"] if tools["vivo"].folder else []
        opened = [Path(p).parent for p in self.window.recent("lissom_inputs")]
        for name, files in self.inputs:
            if self.key == "capture":
                paths = self.window.recent("videos")
            elif self.key == "character":
                paths = self.window.recent("models")
            elif self.key == "clean":  # Lissom's window reads FBX and BVH (not .motion.npz)
                paths = newest(vivo_out, lambda n: n.endswith(LISSOM_EXTS) and "_refined" not in n, files.is_removed)
            elif name == "Motion":
                refined = newest(vivo_out + opened, lambda n: "_refined" in n and n.endswith(MOTION_EXTS), files.is_removed)
                taken = newest(vivo_out, lambda n: n.endswith(MOTION_EXTS) and "_refined" not in n, files.is_removed)
                paths = sorted(set(refined + taken), key=made, reverse=True)  # the newest result first, whichever step made it
            else:
                paths = newest(autorig_folders(), lambda n: n.endswith(MODEL_EXTS), files.is_removed)
            files.set_paths(paths + files.paths())

    def files(self) -> list[str]:
        return [files.currentData() for _, files in self.inputs if files.currentData()]

    def open_files(self) -> None:
        files = self.files()
        if self.key == "retarget" and len(files) < 2:
            QMessageBox.information(self, "Actorsmith Studio", "Choose a motion and a character first.")
            return
        if not files:
            QMessageBox.information(self, "Actorsmith Studio", "Choose a file first.")
            return
        if not self.close_program():
            return
        if self.key == "capture":
            self.window.remember("videos", files[0])
        if self.key == "character":
            self.window.remember("models", files[0])
        if self.key == "clean":
            self.window.remember("lissom_inputs", files[0])
        self.start(files)

    def close_program(self) -> bool:
        """Closes the program. The program itself asks when there is a running job or unsaved work, and only then."""
        def force() -> bool:
            buttons = QMessageBox.StandardButton
            return QMessageBox.question(self, "Actorsmith Studio",
                                        f"{self.label} does not respond. End it anyway?\nUnsaved work in it is lost.",
                                        buttons.Yes | buttons.No, buttons.No) == buttons.Yes
        return self.panel.close_program(force)

    def restart(self) -> None:
        if self.close_program():
            self.start([])

    def start(self, files: list[str]) -> None:
        tool = self.window.tools[self.tool_key]
        python = self.window.settings.value(f"{self.tool_key}_gui_python", "") or None
        command_line, cwd = gui_command(tool, files, python)
        if not command_line:
            self.panel.command = []
            self.panel.show_note(f"{self.label} was not found ({tool.problem() or 'no Python'}).\n"
                                 "Set its folder under Programs.", button=False)
            self.window.program_state(self.key, "missing")
            return
        env = process_env(command_line[0])
        env[studio_link.LIBRARY] = str(library.FOLDER)
        env[studio_link.INBOX] = self.inbox
        self.panel.start(command_line, cwd, env)

    def open_item(self, slot: str, path: str) -> None:
        """Opens a file of the library in this step's program, without starting it again."""
        studio_link.send(self.inbox, slot, path)
        if not self.panel.running:  # it was closed: it reads the message when it is there
            self.start([])

    def ensure_started(self) -> None:
        if not self.panel.running and not self.panel.command:
            self.start([])


# ============================================================================================ programs

class ProgramsDialog(QDialog):
    """Where the four programs are. Empty means: look next to this program's folder."""

    def __init__(self, parent, settings: QSettings, tools):
        super().__init__(parent)
        self.setWindowTitle("Programs")
        self.settings = settings
        self.edits: dict[str, QLineEdit] = {}
        grid = QGridLayout(self)
        for row, (key, tool) in enumerate(tools.items()):
            edit = QLineEdit(settings.value(f"{key}_dir", "") or "")
            edit.setPlaceholderText(tool.folder or "not found")
            browse = QPushButton("...")
            browse.setObjectName("small")
            browse.clicked.connect(lambda _=False, e=edit: self._browse(e))
            state = QLabel("●  Found" if tool.ok else "●  " + (tool.problem() or "Not found"))
            state.setStyleSheet(f"color: {theme.OK if tool.ok else theme.ERROR}")
            grid.addWidget(QLabel(TOOL_LABELS[key]), row, 0)
            grid.addWidget(edit, row, 1)
            grid.addWidget(browse, row, 2)
            grid.addWidget(state, row, 3)
            self.edits[key] = edit
        note = QLabel("Leave a field empty to find the program next to this program's folder.")
        note.setObjectName("dim")
        grid.addWidget(note, len(tools), 0, 1, 4)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        grid.addWidget(buttons, len(tools) + 1, 0, 1, 4)
        self.resize(800, 0)

    def _browse(self, edit: QLineEdit) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Program Folder", edit.text() or edit.placeholderText())
        if folder:
            edit.setText(folder)

    def _accept(self) -> None:
        for key, edit in self.edits.items():
            text = edit.text().strip()
            if text and not is_tool(key, text):
                QMessageBox.warning(self, "Programs", f"{text} is not a {TOOL_LABELS[key]} folder "
                                    f"(it should hold {', '.join(MARKS[key])}).")
                return
            self.settings.setValue(f"{key}_dir", text)
        self.accept()


# ============================================================================================== window

def carry_over(settings: QSettings, old: QSettings) -> QSettings:
    """The settings, taken over once from those saved under the program's earlier name."""
    if not settings.allKeys():
        for key in old.allKeys():
            settings.setValue(key, old.value(key))
    return settings


class StudioWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Actorsmith Studio")
        self.settings = carry_over(QSettings("ActorsmithStudio", "ActorsmithStudio"),
                                   QSettings("CharacterStudio", "CharacterStudio"))
        self.tools = find_tools(self._saved_dirs())

        self.inboxes = tempfile.TemporaryDirectory(prefix="actorsmith_", ignore_cleanup_errors=True)
        self.prepared: set[str] = set()  # steps whose program was started, or tried
        self.closing = False

        self.steps = QListWidget()
        self.steps.setObjectName("steps")
        self.steps.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.steps.setMouseTracking(True)
        self.steps.setItemDelegate(StepDelegate(self.steps))
        self.views: dict[str, StepView] = {}
        self.stack, self.side = QStackedWidget(), QStackedWidget()
        # the programs lie on top of each other, the current one in front: a Tk program that is taken into a hidden
        # page would stay blank
        self.stack.layout().setStackingMode(QStackedLayout.StackingMode.StackAll)
        for number, key in enumerate(ORDER, 1):
            tool_key, title, _ = STEPS[key]
            item = QListWidgetItem(QIcon(str(ICONS / f"{tool_key}.png")), f"{number}\n{title}\n{TOOL_LABELS[tool_key]}")
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.steps.addItem(item)
            view = StepView(key, self)
            self.views[key] = view
            self.stack.addWidget(view)
            self.side.addWidget(view.side)
        self.steps.currentRowChanged.connect(self.select_step)

        left = QWidget()
        left.setObjectName("sidePanel")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        header = QLabel("Steps")
        header.setObjectName("stepsHeader")
        left_layout.addWidget(header)
        self.steps.setFixedHeight(StepDelegate.HEIGHT * len(ORDER) + 2)
        self.steps.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_layout.addWidget(self.steps)
        self.library = [library.LibraryPanel("characters", "My Characters", "Press ✔ Confirm in step 3 to keep a character here.",
                                             lambda path: self.open_item("character", path)),
                        library.LibraryPanel("motions", "My Motions", "Press ✔ Confirm in step 1 or 2 to keep a motion here.",
                                             lambda path: self.open_item("motion", path))]
        group, inside = side_group("Confirmed", "kept with ✔ Confirm", confirmed=True)
        for panel in self.library:
            inside.addWidget(panel)
        group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        around = QVBoxLayout()
        around.setContentsMargins(6, 8, 6, 10)
        around.addWidget(group)
        left_layout.addLayout(around)
        left_layout.addWidget(self.side, 1)
        self.library_timer = QTimer(self)
        self.library_timer.timeout.connect(lambda: [panel.refresh() for panel in self.library])
        self.library_timer.start(700)
        left.setMinimumWidth(240)
        left.setMaximumWidth(420)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left)
        splitter.addWidget(self.stack)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([290, 1410])
        splitter.setChildrenCollapsible(False)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_command_bar())
        layout.addWidget(splitter, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready.")
        screen = self.screen().availableGeometry()
        self.resize(min(1970, screen.width() - 40), min(1040, screen.height() - 60))  # wide enough for Vivo VideoMocap
        missing = [tool.problem() for tool in self.tools.values() if not tool.ok]
        if missing:
            self.statusBar().showMessage("  ·  ".join(missing) + "   (Programs: set the folders)")

    def _build_command_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("commandBar")
        bar.setFixedHeight(43)  # 42 and the line under it, as in every program
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(4)
        icon = QLabel()
        icon.setPixmap(logo(26))
        layout.addWidget(icon)
        layout.addSpacing(4)
        brand = QLabel("Actorsmith Studio")
        brand.setObjectName("brand")
        layout.addWidget(brand)
        tagline = QLabel("  Video → Motion → Character")
        tagline.setObjectName("tagline")
        layout.addWidget(tagline)
        layout.addSpacing(24)
        layout.addWidget(command("gear  Programs", "Where the four programs are", self.edit_programs))
        layout.addStretch(1)
        return bar

    def open_last_step(self) -> None:
        last = self.settings.value("step", ORDER[0])
        self.steps.setCurrentRow(ORDER.index(last) if last in ORDER else 0)

    # ------------------------------------------------------------------ steps

    def select_step(self, row: int) -> None:
        if row < 0:
            return
        key = ORDER[row]
        self.settings.setValue("step", key)
        self.stack.setCurrentIndex(row)
        self.side.setCurrentIndex(row)
        for panel in self.library:
            panel.set_usable(key in USED_IN[panel.kind])
        view = self.views[key]
        view.refresh()
        self.prepared.add(key)
        view.ensure_started()

    def open_item(self, slot: str, path: str) -> None:
        """A character or motion of the library was picked: the program of the current step opens it."""
        key = ORDER[self.steps.currentRow()]
        kind = slot + "s"
        if key not in USED_IN[kind]:
            steps = " and ".join(f"{ORDER.index(k) + 1}. {STEPS[k][1]}" for k in USED_IN[kind])
            self.statusBar().showMessage(f"A {slot} opens in {steps}. Go to that step and pick it again.")
            return
        self.views[key].open_item(slot, path)
        self.statusBar().showMessage(f"Opening {os.path.splitext(os.path.basename(path))[0]} in {self.views[key].label}…")

    def program_state(self, key: str, state: str) -> None:
        self.steps.item(ORDER.index(key)).setData(STATE_ROLE, state)
        label = self.views[key].label
        self.statusBar().showMessage({"starting": f"Starting {label}…", "running": f"{label} is open.",
                                      "stopped": f"{label} was closed.",
                                      "missing": f"{label} was not found."}.get(state, ""))
        if state != "starting" and not self.closing:
            QTimer.singleShot(200, self.start_next)

    def start_next(self) -> None:
        """Starts the programs not opened yet, one after another, so that going to their step takes no time."""
        if self.closing or any(view.panel.running and not view.panel.hwnd for view in self.views.values()):
            return
        for key in ORDER:
            if key not in self.prepared:
                self.prepared.add(key)
                view = self.views[key]
                if not view.panel.running and not view.panel.command:
                    view.start([])
                    if view.panel.running:
                        return

    # ------------------------------------------------------------------ settings

    def recent(self, name: str) -> list[str]:
        value = self.settings.value(name, []) or []
        if isinstance(value, str):
            value = [value]
        return [p for p in value if os.path.isfile(p)]

    def remember(self, name: str, path: str) -> None:
        items = [path] + [p for p in self.recent(name) if p != path]
        self.settings.setValue(name, items[:15])

    def _saved_dirs(self) -> dict:
        return {f"{key}_dir": self.settings.value(f"{key}_dir", "") or None for key in MARKS}

    def edit_programs(self) -> None:
        if ProgramsDialog(self, self.settings, self.tools).exec():
            self.tools = find_tools(self._saved_dirs())

    def closeEvent(self, event) -> None:
        if self.closing:  # already at it: a program is asking something
            event.ignore()
            return
        self.closing = True
        for row, key in enumerate(ORDER):
            view = self.views[key]
            if not view.panel.running:
                continue
            if view.panel.hwnd and not view.close_program():  # its job or unsaved work is to be kept: Studio stays too
                self.closing = False
                self.steps.setCurrentRow(row)
                for other in self.views.values():  # the ones closed before it are there again
                    if not other.panel.running and other.panel.command:
                        other.start([])
                self.statusBar().showMessage(f"{view.label} is still in use. Actorsmith Studio stays open.")
                event.ignore()
                return
            view.panel.kill()
        event.accept()


def run_window() -> int:
    if os.name == "nt":  # its own icon on the taskbar, not Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ActorsmithStudio")
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Actorsmith Studio")
    theme.apply(app)
    app.setWindowIcon(QIcon(ICON.replace(".png", ".ico")))
    window = StudioWindow()
    theme.dark_title_bar(window)
    window.show()
    if "--step" in sys.argv:
        key = sys.argv[sys.argv.index("--step") + 1]
        window.steps.setCurrentRow(ORDER.index(key) if key in ORDER else 0)
    else:
        window.open_last_step()
    if "--screenshot" in sys.argv:  # testing: a picture of this window only, with the program in it
        path = sys.argv[sys.argv.index("--screenshot") + 1]
        delay = int(sys.argv[sys.argv.index("--wait") + 1]) if "--wait" in sys.argv else 15000

        def grab() -> None:
            window_picture(int(window.winId())).save(path)
            window.close()

        QTimer.singleShot(delay, grab)
    return app.exec()
