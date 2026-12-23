"""The characters and motions confirmed in the programs, for the left side of the window.

The programs put them into the library folder (studio_link.py); here they are listed, renamed and removed. The folder
is looked at now and then, so an item shows up by itself.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QFile, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import studio_link, theme

FOLDER = Path(os.environ.get(studio_link.LIBRARY) or Path(__file__).resolve().parent.parent / "library")
EXTS = (".fbx", ".glb", ".bvh", ".gltf", ".vrm")
SHOWN = 4  # rows before the list scrolls


def items(kind: str) -> list[tuple[str, str, float, str]]:
    """(name, file, when it was made, program), the newest first."""
    found = []
    try:
        folders = [entry for entry in os.scandir(FOLDER / kind) if entry.is_dir()]
    except OSError:
        return []
    for folder in folders:
        try:
            files = [entry.path for entry in os.scandir(folder.path) if entry.name.lower().endswith(EXTS)]
            if not files:
                continue
            info = {}
            try:
                with open(os.path.join(folder.path, "item.json"), encoding="utf-8") as handle:
                    info = json.load(handle)
            except (OSError, ValueError):  # a folder put there by hand
                pass
            found.append((folder.name, files[0], float(info.get("made") or os.path.getmtime(files[0])), str(info.get("by", ""))))
        except (OSError, ValueError, AttributeError):
            continue
    return sorted(found, key=lambda item: item[2], reverse=True)


def rename(kind: str, old: str, new: str) -> str:
    """Renames an item and its file. Returns the name it got: 'name 2' when the name is taken."""
    new = studio_link.clean_name(new)
    if new == old:
        return old
    root = FOLDER / kind
    if new.lower() != old.lower():
        new = studio_link.free_name(str(root), new)
    os.rename(root / old, root / new)
    for entry in list(os.scandir(root / new)):
        stem, ext = os.path.splitext(entry.name)
        if stem == old and ext.lower() in EXTS:
            os.rename(entry.path, root / new / (new + ext))
    return new


def clear_button(files: QListWidget, slot, tip: str) -> QPushButton:
    """The Clear button in the heading of a list; off while the list is empty."""
    button = QPushButton("Clear")
    button.setObjectName("small")
    button.setToolTip(tip)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.clicked.connect(slot)

    def update(*_) -> None:
        try:
            button.setEnabled(files.count() > 0)
        except RuntimeError:  # the window is closing and the list is gone already
            pass

    for signal in (files.model().rowsInserted, files.model().rowsRemoved, files.model().modelReset):
        signal.connect(update)
    update()
    return button


class LibraryList(QListWidget):
    """The items of one kind. A click opens one; the ✕ or the right-click menu removes it."""

    def __init__(self, kind: str, title: str, empty: str, opened):
        from .window import FileDelegate

        super().__init__()
        self.kind, self.title, self.empty, self.opened = kind, title, empty, opened
        self.cross, self.row_height = FileDelegate.cross, FileDelegate.HEIGHT
        self.setObjectName("files")
        self.setItemDelegate(FileDelegate(self))
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.shown: list | None = None
        self.refresh()

    def sizeHint(self) -> QSize:
        return QSize(200, self.row_height * min(max(self.count(), 1), SHOWN))

    def minimumSizeHint(self) -> QSize:
        return QSize(100, self.row_height)

    def refresh(self) -> None:
        now = items(self.kind)
        if now == self.shown:
            return
        self.shown = now
        self.clear()
        for name, path, made, by in now:
            item = QListWidgetItem(f"{name}\n{time.strftime('%m-%d %H:%M', time.localtime(made))}" + (f"  ·  {by}" if by else ""))
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(f"{name}\nClick to open it in the program of this step.\nRight click: rename, remove")
            self.addItem(item)
        self.updateGeometry()

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        point = event.position().toPoint()
        item = self.itemAt(point)
        if item is None or event.button() != Qt.MouseButton.LeftButton:
            return
        if self.cross(self.visualItemRect(item)).contains(point):
            self.remove(item)
        else:
            self.opened(item.data(Qt.ItemDataRole.UserRole))

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        self.viewport().update()

    def menu(self, item: QListWidgetItem) -> QMenu:
        menu = QMenu(self)
        menu.addAction("Open", lambda: self.opened(item.data(Qt.ItemDataRole.UserRole)))
        menu.addAction("Rename...", lambda: self.rename(item))
        menu.addAction("Remove...", lambda: self.remove(item))
        return menu

    def contextMenuEvent(self, event) -> None:
        item = self.itemAt(event.pos())
        if item:
            self.menu(item).exec(event.globalPos())

    @staticmethod
    def folder(item: QListWidgetItem) -> str:
        return os.path.dirname(item.data(Qt.ItemDataRole.UserRole))

    def rename(self, item: QListWidgetItem) -> None:
        old = os.path.basename(self.folder(item))
        new, ok = QInputDialog.getText(self, "Rename", "Name", text=old)
        if ok and new.strip():
            try:
                rename(self.kind, old, new)
            except OSError as error:
                QMessageBox.warning(self, "Actorsmith Studio", f"'{old}' could not be renamed. A program may be reading it.\n\n{error}")
            self.refresh()

    def remove(self, item: QListWidgetItem) -> None:
        folder = self.folder(item)
        name, buttons = os.path.basename(folder), QMessageBox.StandardButton
        if QMessageBox.question(self, "Actorsmith Studio", f"Remove '{name}' from {self.title}?\nIt goes to the Recycle Bin.",
                                buttons.Yes | buttons.No, buttons.No) != buttons.Yes:
            return
        if not QFile.moveToTrash(folder):
            QMessageBox.warning(self, "Actorsmith Studio", f"'{name}' could not be removed. A program may be reading it.")
        self.refresh()

    def remove_all(self) -> None:
        folders = [self.folder(self.item(i)) for i in range(self.count())]
        buttons = QMessageBox.StandardButton
        if not folders or QMessageBox.question(self, "Actorsmith Studio", f"Remove everything from {self.title} ({len(folders)})?\n"
                                               "It goes to the Recycle Bin.", buttons.Yes | buttons.No, buttons.No) != buttons.Yes:
            return
        left = [os.path.basename(folder) for folder in folders if not QFile.moveToTrash(folder)]
        if left:
            QMessageBox.warning(self, "Actorsmith Studio", "Could not be removed: " + ", ".join(left) + ".\nA program may be reading it.")
        self.refresh()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self.count():
            painter = QPainter(self.viewport())
            painter.setPen(QColor(theme.DIM))
            painter.drawText(self.viewport().rect().adjusted(12, 4, -12, -4), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.empty)


class LibraryPanel(QWidget):
    """A heading and its list."""

    def __init__(self, kind: str, title: str, empty: str, opened):
        super().__init__()
        self.kind = kind
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        head = QFrame()
        head.setObjectName("filesHeader")
        row = QHBoxLayout(head)
        row.setContentsMargins(12, 4, 8, 4)
        row.setSpacing(8)
        label = QLabel(title)
        label.setObjectName("filesTitle")
        row.addWidget(label, 1)
        self.note = QLabel()
        self.note.setStyleSheet(f"color: {theme.DIM}; font-size: 8pt;")
        row.addWidget(self.note)
        layout.addWidget(head)
        self.list = LibraryList(kind, title, empty, opened)
        layout.addWidget(self.list)
        row.addWidget(clear_button(self.list, self.list.remove_all, f"Removes everything from {title}. It asks first; the items go to the Recycle Bin."))
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

    def refresh(self) -> None:
        self.list.refresh()

    def set_usable(self, usable: bool) -> None:
        """Whether the current step's program can open these."""
        self.note.setText("" if usable else {"characters": "for steps 3, 4", "motions": "for steps 2, 4"}[self.kind])
