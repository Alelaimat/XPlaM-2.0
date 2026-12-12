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
"""Icons drawn as SVG (no image files needed), in the style of the original XPlaM."""
from __future__ import annotations

import os

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

NAVY = "#123c63"
GREY = "#8c8f94"

_GLYPHS = {
    # 24x24 glyphs, drawn in `{c}`
    "workspace": '<path d="M7 4h7l4 4v12H7z" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>'
                 '<path d="M14 4v4h4" fill="none" stroke="{c}" stroke-width="1.8"/>'
                 '<path d="M9.5 12h6M9.5 15h6M9.5 18h4" stroke="{c}" stroke-width="1.6" stroke-linecap="round"/>',
    "actions": '<path d="M9 6.5v11l9-5.5z" fill="{c}"/>',
    "view": '<path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" fill="none" stroke="{c}" stroke-width="1.8"/>'
            '<circle cx="12" cy="12" r="3.3" fill="{c}"/>',
    "run": '<path d="M9 6.5v11l9-5.5z" fill="{c}"/>',
    "remove": '<path d="M7.5 7.5l9 9M16.5 7.5l-9 9" stroke="{c}" stroke-width="2.4" stroke-linecap="round"/>',
    "delete": '<path d="M6.5 8h11M10 8V6h4v2M8 8l.8 10.5h6.4L16 8" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "export": '<path d="M12 5v9M8 10.5l4 4 4-4" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
              '<path d="M6 16.5v2h12v-2" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "rename": '<path d="M5 19l1-4 9-9 3 3-9 9z" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "folder": '<path d="M4 7h6l2 2h8v9H4z" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "upload": '<path d="M12 15V5M7.5 9.5L12 5l4.5 4.5" fill="none" stroke="{c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
              '<path d="M4 15v4.5h16V15" fill="none" stroke="{c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
    "info": '<circle cx="12" cy="7" r="1.6" fill="{c}"/><path d="M12 11v8" stroke="{c}" stroke-width="2.6" stroke-linecap="round"/>',
    "gear": '<circle cx="12" cy="12" r="3" fill="none" stroke="{c}" stroke-width="1.6"/>'
            '<path d="M12 3.5v2.3M12 18.2v2.3M3.5 12h2.3M18.2 12h2.3M6 6l1.6 1.6M16.4 16.4L18 18M6 18l1.6-1.6M16.4 7.6L18 6" '
            'stroke="{c}" stroke-width="1.6" stroke-linecap="round"/><circle cx="12" cy="12" r="6.2" fill="none" stroke="{c}" stroke-width="1.6"/>',
    "browser": '<rect x="3.5" y="5" width="17" height="14" rx="1.5" fill="none" stroke="{c}" stroke-width="1.8"/>'
               '<path d="M3.5 9h17" stroke="{c}" stroke-width="1.8"/><path d="M12 12v5M9.5 14.5l2.5 2.5 2.5-2.5" fill="none" stroke="{c}" stroke-width="1.6"/>',
}


def _render(svg: str, size: int) -> QPixmap:
    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.fill(Qt.transparent)
    r = QSvgRenderer(QByteArray(svg.encode()))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def glyph(name: str, color: str = "#1d1d1f", size: int = 24) -> QIcon:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{_GLYPHS[name].format(c=color)}</svg>'
    return QIcon(_render(svg, size))


def round_icon(name: str, fill: str, fg: str = "#ffffff", size: int = 40, ring: bool = True) -> QIcon:
    """Filled circle with a glyph, like XPlaM's header and action buttons."""
    ring_svg = f'<circle cx="12" cy="12" r="11.2" fill="none" stroke="{fill}" stroke-width="0.8" opacity=".45"/>' if ring else ""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{ring_svg}'
           f'<circle cx="12" cy="12" r="{10 if ring else 11.5}" fill="{fill}"/>'
           f'<g transform="translate(4.2 4.2) scale(.65)">{_GLYPHS[name].format(c=fg)}</g></svg>')
    return QIcon(_render(svg, size))


def file_icon(badge: str, size: int = 34) -> QPixmap:
    """A page with a folded corner and a black badge (CSV, XML, BPMN...) as in XPlaM."""
    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(ratio)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size
    page = QPainterPath()
    page.moveTo(s * .22, s * .06)
    page.lineTo(s * .64, s * .06)
    page.lineTo(s * .86, s * .28)
    page.lineTo(s * .86, s * .94)
    page.lineTo(s * .22, s * .94)
    page.closeSubpath()
    p.setPen(QPen(QColor("#1d1d1f"), max(1.2, s / 22)))
    p.setBrush(QColor("#ffffff"))
    p.drawPath(page)
    fold = QPainterPath()
    fold.moveTo(s * .64, s * .06)
    fold.lineTo(s * .64, s * .28)
    fold.lineTo(s * .86, s * .28)
    p.setBrush(Qt.NoBrush)
    p.drawPath(fold)
    text = badge[:4]
    bw = s * (.7 if len(text) <= 3 else .86)
    box = QRectF(s * .04, s * .4, bw, s * .32)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#1d1d1f"))
    p.drawRoundedRect(box, s * .04, s * .04)
    f = QFont("Arial", 1)
    f.setPixelSize(max(7, int(s * (.24 if len(text) <= 3 else .19))))
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(box, Qt.AlignCenter, text)
    p.end()
    return pm


LOGO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "xplam_logo.png")


def logo(height: int = 30, version: str = "2.0") -> QPixmap:
    """The XPlaM wordmark (brush-stroke red X, navy 'PlaM') followed by the version in red."""
    ratio = 2
    src = QPixmap(LOGO_FILE)
    if src.isNull():                                   # assets missing: draw a plain text wordmark
        src = _text_wordmark(height * ratio)
    word = src.scaledToHeight(height * ratio, Qt.SmoothTransformation)
    ww = word.width() / ratio
    f = QFont("Century Gothic")
    f.setStyleHint(QFont.SansSerif)
    f.setPixelSize(max(8, int(height * .42)))
    f.setWeight(QFont.Bold)
    vw = (QFontMetrics(f).horizontalAdvance(version) + height * .16) if version else 0
    pm = QPixmap(int((ww + vw + 2) * ratio), height * ratio)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(ratio)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawPixmap(QRectF(0, 0, ww, height), word, QRectF(word.rect()))
    if version:
        p.setFont(f)
        p.setPen(QColor("#d7262e"))
        p.drawText(QRectF(ww + height * .1, 0, vw + 2, height * .55), Qt.AlignTop | Qt.AlignLeft, version)
    p.end()
    return pm


def _text_wordmark(h: int) -> QPixmap:
    pm = QPixmap(int(h * 3.4), h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    f = QFont("Century Gothic")
    f.setPixelSize(int(h * .9))
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#d7262e"))
    p.drawText(QRectF(0, 0, h, h), Qt.AlignVCenter | Qt.AlignLeft, "X")
    p.setPen(QColor(NAVY))
    p.drawText(QRectF(p.fontMetrics().horizontalAdvance("X"), 0, h * 3, h), Qt.AlignVCenter | Qt.AlignLeft, "PlaM")
    p.end()
    return pm


def window_icon(ico_path: str | None = None) -> QIcon:
    """The window icon without the small title-bar icon: the small sizes Windows draws in the title bar
    (16–24 px) are transparent, the larger ones (taskbar, Alt+Tab) show the XPlaM logo."""
    src = QIcon(ico_path) if ico_path and os.path.exists(ico_path) else QIcon(logo(48))
    icon = QIcon()
    for n in (16, 20, 24, 28):
        blank = QPixmap(n, n)
        blank.fill(Qt.transparent)
        icon.addPixmap(blank)
    for n in (32, 40, 48, 64, 96, 128, 256):
        pm = src.pixmap(n, n)
        if not pm.isNull():
            icon.addPixmap(pm)
    return icon
