# SPDX-License-Identifier: AGPL-3.0-or-later
# XPlaM 2.0 — explainable process models
# Copyright (C) 2026 Ahmad Alelaimat
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
"""Shared widgets: resource list cards, the details panel, navy-header panels, code viewer."""
from __future__ import annotations

import os

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextFormat
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QListWidget, QPlainTextEdit,
                               QSizePolicy, QStyle, QStyledItemDelegate, QTextEdit, QToolButton,
                               QVBoxLayout, QWidget)

from . import icons
from .workspace import KINDS, Resource, human_size

NAVY = icons.NAVY
ROLE_ID = Qt.UserRole + 1


class ResourceDelegate(QStyledItemDelegate):
    """Paints a resource as an XPlaM card: file icon on the left, bold name centred."""

    def __init__(self, workspace, parent=None, height=58):
        super().__init__(parent)
        self.ws, self.h = workspace, height
        self._icons = {}

    def sizeHint(self, option, index):
        return QSize(200, self.h)

    def paint(self, p: QPainter, option, index):
        r = self.ws.get(index.data(ROLE_ID))
        if r is None:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(2, 3, -2, -3)
        selected = option.state & QStyle.State_Selected
        hover = option.state & QStyle.State_MouseOver
        p.setPen(QPen(QColor("#8db7e6" if selected else ("#9aa0a6" if hover else "#b9bcc0")), 2 if selected else 1.4))
        p.setBrush(QColor("#c6c6c6" if selected else ("#f3f4f5" if hover else "#ffffff")))
        p.drawRect(rect)
        p.setPen(QPen(QColor("#d9dbde"), 1))
        p.drawLine(rect.left() + 3, rect.top() + 3, rect.right() - 3, rect.top() + 3)
        if r.badge not in self._icons:
            self._icons[r.badge] = icons.file_icon(r.badge, 34)
        p.drawPixmap(rect.left() + 10, rect.center().y() - 17, self._icons[r.badge])
        f = QFont(option.font)
        f.setBold(True)
        f.setPointSizeF(option.font.pointSizeF() + 0.5)
        p.setFont(f)
        text_rect = QRect(rect.left() + 56, rect.top(), rect.width() - 112, rect.height())
        name = r.name if r.exists else f"{r.name}  (file missing)"
        p.setPen(QColor("#b3261e" if not r.exists else "#1d1d1f"))
        p.drawText(text_rect, Qt.AlignCenter, p.fontMetrics().elidedText(name, Qt.ElideMiddle, text_rect.width()))
        p.restore()


class ResourceList(QListWidget):
    filesDropped = Signal(list)

    def __init__(self, workspace, parent=None):
        super().__init__(parent)
        self.ws = workspace
        self.setItemDelegate(ResourceDelegate(workspace, self))
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setSpacing(1)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setObjectName("resourceList")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            self.filesDropped.emit([p for p in paths if os.path.isfile(p)])
            e.acceptProposedAction()
        else:
            super().dropEvent(e)


def round_button(name: str, tip: str, size: int = 30, fill: str = "#111111") -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.round_icon(name, fill, size=size, ring=False))
    b.setIconSize(QSize(size, size))
    b.setToolTip(tip)
    b.setAutoRaise(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setObjectName("roundAction")
    return b


class DetailsPanel(QFrame):
    """Right-hand panel of the Workspace and View: details of the selected resource + actions."""
    action = Signal(str, str)        # (action, resource id)
    kindChanged = Signal(str, str)

    ACTIONS = [("view", "view", "View"), ("run", "run", "Run an action on it"),
               ("rename", "rename", "Rename"), ("export", "export", "Export a copy…"),
               ("folder", "folder", "Open file location"),
               ("remove", "remove", "Remove from the workspace (the file is kept)"),
               ("delete", "delete", "Delete the file from disk")]

    def __init__(self, compact=False, parent=None):
        super().__init__(parent)
        self.setObjectName("panel")
        self.rid = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        top = QHBoxLayout()
        self.icon = QLabel()
        self.icon.setFixedSize(40, 40)
        top.addWidget(self.icon, 0, Qt.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(2)
        self.name = QLabel()
        self.name.setObjectName("detailName")
        self.name.setWordWrap(True)
        self.ext = QLabel()
        self.ext.setObjectName("muted")
        self.date = QLabel()
        self.date.setObjectName("small")
        for w in (self.name, self.ext, self.date):
            info.addWidget(w)
        top.addLayout(info, 1)
        lay.addLayout(top)
        lay.addSpacing(10)
        self.meta = QLabel()
        self.meta.setObjectName("small")
        self.meta.setWordWrap(True)
        self.meta.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.meta)
        kind_row = QHBoxLayout()
        kl = self.kind_label = QLabel("Use as:")
        kl.setObjectName("small")
        self.kind = QComboBox()
        self.kind.addItems(KINDS)
        self.kind.currentTextChanged.connect(lambda k: self.rid and self.kindChanged.emit(self.rid, k))
        kind_row.addWidget(kl)
        kind_row.addWidget(self.kind, 1)
        lay.addLayout(kind_row)
        lay.addSpacing(18)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch(1)
        self.buttons = {}
        for key, glyph_name, tip in self.ACTIONS:
            if compact and key in ("view",):
                continue
            b = round_button(glyph_name, tip, 30, "#b3261e" if key == "delete" else "#111111")
            b.clicked.connect(lambda _=False, k=key: self.rid and self.action.emit(k, self.rid))
            self.buttons[key] = b
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.empty = QLabel()
        self.empty.setObjectName("muted")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lay.insertWidget(0, self.empty)
        lay.addStretch(1)
        self.show_resource(None)

    def set_empty_text(self, html: str):
        self.empty.setText(html)

    def show_resource(self, r: Resource | None):
        self.rid = r.id if r else None
        has = r is not None
        for w in (self.icon, self.name, self.ext, self.date, self.meta, self.kind, self.kind_label):
            w.setVisible(has)
        for b in self.buttons.values():
            b.setVisible(has)
        self.empty.setVisible(not has)
        if not has:
            return
        self.icon.setPixmap(icons.file_icon(r.badge, 40))
        self.name.setText(r.name)
        self.ext.setText(r.ext or "—")
        self.date.setText(r.added_text())
        where = os.path.dirname(r.path)
        status = human_size(r.size) if r.exists else "<span style='color:#b3261e'>File not found</span>"
        origin = "" if r.origin == "uploaded" else f"<br>Produced by {r.origin}"
        self.meta.setText(f"{status}<br><span title='{r.path}'>{os.path.basename(r.path)}</span>"
                          f"<br><span style='color:#7a7f87'>{where}</span>{origin}")
        self.kind.blockSignals(True)
        self.kind.setCurrentText(r.kind)
        self.kind.blockSignals(False)


class NavyPanel(QFrame):
    """A white panel with a navy title bar, as in XPlaM's Actions view."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("navyPanel")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QLabel(title)
        bar.setObjectName("navyBar")
        bar.setAlignment(Qt.AlignCenter)
        lay.addWidget(bar)
        self.body = QWidget()
        self.body.setObjectName("navyBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(10, 10, 10, 10)
        lay.addWidget(self.body, 1)


class _LineArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_area_width(), 0)

    def paintEvent(self, e):
        self.editor.paint_lines(e)


def is_rtl(text: str) -> bool:
    """True when most letters of the text are Arabic (or Hebrew, Persian, Urdu …)."""
    sample = (text or "")[:20000]
    rtl = sum(1 for c in sample if "\u0590" <= c <= "\u08ff" or "\ufb1d" <= c <= "\ufefc")
    ltr = sum(1 for c in sample if c.isascii() and c.isalpha())
    return rtl > 0 and rtl >= ltr


class CodeView(QPlainTextEdit):
    """Plain-text viewer/editor with line numbers (like XPlaM's View)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("code")
        self.area = _LineArea(self)
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        f.setPointSize(10)
        self.setFont(f)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.blockCountChanged.connect(lambda _: self.setViewportMargins(self.line_area_width(), 0, 0, 0))
        self.updateRequest.connect(self._update_area)
        self.cursorPositionChanged.connect(self._highlight)
        self.setViewportMargins(self.line_area_width(), 0, 0, 0)

    def set_text(self, text: str):
        """Show a text; Arabic (or other right-to-left) text starts at the right-hand side."""
        rtl = is_rtl(text)
        self.setPlainText(text)
        opt = self.document().defaultTextOption()
        opt.setTextDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        opt.setAlignment((Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignAbsolute)
        self.document().setDefaultTextOption(opt)
        # right-aligned lines need the view's width as their edge, so long Arabic lines wrap
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth if rtl else QPlainTextEdit.NoWrap)
        self.rtl = rtl

    def line_area_width(self):
        digits = max(3, len(str(self.blockCount())))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_area(self, rect, dy):
        if dy:
            self.area.scroll(0, dy)
        else:
            self.area.update(0, rect.y(), self.area.width(), rect.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        self.area.setGeometry(QRect(cr.left(), cr.top(), self.line_area_width(), cr.height()))

    def paint_lines(self, e):
        p = QPainter(self.area)
        p.fillRect(e.rect(), QColor("#f4f5f7"))
        block = self.firstVisibleBlock()
        n = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        p.setPen(QColor("#9aa0a6"))
        while block.isValid() and top <= e.rect().bottom():
            if block.isVisible() and bottom >= e.rect().top():
                p.drawText(0, top, self.area.width() - 6, self.fontMetrics().height(), Qt.AlignRight, str(n + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            n += 1

    def _highlight(self):
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor("#eef3fb"))
        sel.format.setProperty(QTextFormat.FullWidthSelection, True)
        sel.cursor = self.textCursor()
        sel.cursor.clearSelection()
        self.setExtraSelections([sel])


def section_title(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("sectionTitle")
    lab.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    return lab
