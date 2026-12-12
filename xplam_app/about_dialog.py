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
"""About XPlaM 2.0: author, scientific basis, how to cite, and third-party notices."""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser,
                               QVBoxLayout)

from xplam_explain import about as A

from . import icons


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {A.NAME}")
        self.setMinimumSize(720, 620)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icons.logo(46))
        top.addWidget(logo, 0, Qt.AlignTop)
        top.addStretch(1)
        lay.addLayout(top)

        who = html.escape(A.AUTHOR)
        extra = f"<br>{html.escape(A.AFFILIATION)}" if A.AFFILIATION else ""
        if A.EMAIL:
            extra += f'<br><a href="mailto:{html.escape(A.EMAIL)}">{html.escape(A.EMAIL)}</a>'
        if A.WEBSITE:
            extra += f'<br><a href="{html.escape(A.WEBSITE)}">{html.escape(A.WEBSITE)}</a>'
        if A.SOURCE_URL:
            source = f'<a href="{html.escape(A.SOURCE_URL)}">{html.escape(A.SOURCE_URL)}</a>'
        else:
            source = "available from the author on request"
        refs = "".join(f"<li>{html.escape(r['text'])}</li>" for r in A.REFERENCES)
        parts = "".join(f"<tr><td><b>{html.escape(n)}</b></td><td>{html.escape(use)}</td><td>{html.escape(lic)}</td></tr>"
                        for n, use, lic, _ in A.THIRD_PARTY)
        body = f"""
<p style="font-size:13px">{html.escape(A.DESCRIPTION)}</p>
<p><b>Version</b> {A.VERSION}<br><b>Author</b> {who}{extra}<br><b>Copyright</b> {html.escape(A.COPYRIGHT)}</p>
<h3>Licence</h3>
<p>{html.escape(A.LICENSE_NOTICE)}
Full text: <a href="{A.LICENSE_URL}">{html.escape(A.LICENSE_NAME)}</a> ({A.LICENSE_SPDX}).</p>
<p><b>{html.escape(A.WARRANTY_NOTICE)}</b></p>
<p><b>Source code</b> {source}</p>
<h3>Scientific basis</h3>
<p>XPlaM 2.0 was developed on the basis of the following work:</p>
<ol>{refs}</ol>
<h3>How to cite</h3>
<p>{html.escape(A.how_to_cite())}</p>
<h3>Built with</h3>
<table cellspacing="0" cellpadding="3">{parts}</table>
<p style="color:#5d6675">Each component remains under its own license.</p>
"""
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.setHtml(body)
        lay.addWidget(self.text, 1)

        row = QHBoxLayout()
        copy = QPushButton("Copy BibTeX")
        copy.setToolTip("Copy the BibTeX entries of the three papers")
        copy.clicked.connect(self._copy)
        row.addWidget(copy)
        lic = QPushButton("View licence")
        lic.setToolTip("Open the full text of the GNU AGPL v3.0")
        lic.clicked.connect(self._licence)
        row.addWidget(lic)
        self.copied = QLabel("")
        self.copied.setStyleSheet("color:#1a7f37")
        row.addWidget(self.copied)
        row.addStretch(1)
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)

    def _licence(self):
        path = A.license_file()
        url = QUrl.fromLocalFile(str(path)) if path else QUrl(A.LICENSE_URL)
        if not QDesktopServices.openUrl(url) and path:
            QDesktopServices.openUrl(QUrl(A.LICENSE_URL))

    def _copy(self):
        QApplication.clipboard().setText(A.bibtex())
        self.copied.setText("✓ Copied")
