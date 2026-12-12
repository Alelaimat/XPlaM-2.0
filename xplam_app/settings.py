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
"""Settings dialog: which AI reads documents (free or paid online services, or a local model), and the workspace."""
from __future__ import annotations

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from xplam_explain import ai_reader
from xplam_explain.ai_reader import PROVIDERS


class _Job(QObject):
    done = Signal(bool, object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(True, self.fn())
        except Exception as e:  # noqa: BLE001
            msg = getattr(e, "message", None) or str(e)
            hint = getattr(e, "hint", "")
            self.done.emit(False, msg + ("\n" + hint if hint else ""))


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("XPlaM 2.0 – Settings")
        self.setMinimumWidth(640)
        s = ai_reader.load_settings()
        self.state = {p: ai_reader.provider_settings(p, s) for p in PROVIDERS}
        self.current = s.get("ai_provider") or ai_reader.DEFAULT_PROVIDER
        if self.current not in PROVIDERS:
            self.current = ai_reader.DEFAULT_PROVIDER

        lay = QVBoxLayout(self)
        intro = QLabel("<b>AI reader</b><br>The plugin <i>Text to Explainable BPMN</i> can let an AI read the document. "
                       "The AI only reads; XPlaM checks every step against the text and builds the BPMN model and the "
                       "explanations. Choose a provider: a free online service, a paid service, or a model on this PC.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        self.provider = QComboBox()
        for pid, pre in PROVIDERS.items():
            self.provider.addItem(pre["label"], pid)
        form.addRow("Provider:", self.provider)
        self.base = QLineEdit()
        form.addRow("API address:", self.base)
        krow = QHBoxLayout()
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        krow.addWidget(self.key, 1)
        show = QCheckBox("Show")
        show.toggled.connect(lambda on: self.key.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        krow.addWidget(show)
        self.key_label = QLabel("API key:")
        form.addRow(self.key_label, krow)
        mrow = QHBoxLayout()
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setMinimumWidth(300)
        mrow.addWidget(self.model, 1)
        self.list_btn = QPushButton("List models")
        self.list_btn.clicked.connect(self._list)
        mrow.addWidget(self.list_btn)
        form.addRow("Model:", mrow)
        self.chars = QSpinBox()
        self.chars.setRange(1500, ai_reader.MAX_CHARS)
        self.chars.setSingleStep(1000)
        self.chars.setSuffix(" characters")
        self.chars.setToolTip("Long documents are sent in parts of at most this size. Free plans with small "
                              "token limits (e.g. Groq) need small parts; XPlaM also makes parts smaller "
                              "automatically when a provider says a request is too large.")
        form.addRow("Characters per request:", self.chars)
        lay.addLayout(form)

        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setOpenExternalLinks(True)
        self.note.setStyleSheet("color:#5d6675")
        lay.addWidget(self.note)
        where = QLabel(f"Keys are saved on this PC only, in {ai_reader.settings_path()}.")
        where.setWordWrap(True)
        where.setStyleSheet("color:#5d6675")
        lay.addWidget(where)
        ws_title = QLabel("<b>Workspace</b>")
        lay.addWidget(ws_title)
        self.keep_ws = QCheckBox("Keep my resources in the workspace between sessions")
        self.keep_ws.setToolTip("Off: XPlaM starts with an empty workspace every time (your files stay on disk).")
        self.keep_ws.setChecked(bool(s.get("keep_workspace", False)))
        lay.addWidget(self.keep_ws)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        btns = QHBoxLayout()
        self.test_btn = QPushButton("Test")
        self.test_btn.clicked.connect(self._test)
        btns.addWidget(self.test_btn)
        btns.addStretch(1)
        lay.addLayout(btns)
        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        box.accepted.connect(self._save)
        box.rejected.connect(self.reject)
        lay.addWidget(box)

        self._thread = None
        self.provider.setCurrentIndex(max(0, self.provider.findData(self.current)))
        self._load(self.current)
        self.provider.currentIndexChanged.connect(self._switch)

    # ------------------------------------------------------------------ fields <-> state
    def _load(self, pid):
        pre, st = PROVIDERS[pid], self.state[pid]
        self.base.setText(st["base"])
        self.key.setText(st["key"])
        self.key.setEnabled(True)
        self.key.setPlaceholderText("not needed for a model on this PC" if not pre["needs_key"] else "paste the key here")
        self.model.clear()
        names = list(dict.fromkeys([st["model"]] + pre["models"] if st["model"] else pre["models"]))
        self.model.addItems(names)
        self.model.setEditText(st["model"])
        self.model.lineEdit().setPlaceholderText("e.g. qwen3:14b – use 'List models'" if not pre["models"] else "")
        self.chars.setValue(int(st["max_chars"]))
        link = f" Get a key or the software at <a href='{pre['key_url']}'>{pre['key_url']}</a>." if pre["key_url"] else ""
        self.note.setText(pre["note"] + link)
        self.status.setText("")

    def _store(self, pid):
        self.state[pid] = {"key": self.key.text().strip(), "model": self.model.currentText().strip(),
                           "base": self.base.text().strip().rstrip("/"), "max_chars": self.chars.value()}

    def _switch(self, _):
        self._store(self.current)
        self.current = self.provider.currentData()
        self._load(self.current)

    def _conf(self):
        self._store(self.current)
        st, pre = self.state[self.current], PROVIDERS[self.current]
        return {"provider": self.current, "kind": pre["kind"], "label": pre["label"], "base": st["base"],
                "key": st["key"] or ("" if pre["needs_key"] else "local"), "model": st["model"],
                "needs_key": pre["needs_key"], "max_chars": st["max_chars"], "key_url": pre["key_url"]}

    # ------------------------------------------------------------------ background jobs
    def _run(self, fn, done, busy_text):
        if self._thread is not None:
            return
        self.status.setStyleSheet("color:#5d6675")
        self.status.setText(busy_text)
        self.test_btn.setEnabled(False)
        self.list_btn.setEnabled(False)
        self._thread = QThread(self)
        self._job = _Job(fn)
        self._job.moveToThread(self._thread)
        self._thread.started.connect(self._job.run)
        self._done_cb = done
        self._job.done.connect(self._finished)
        self._thread.start()

    def _finished(self, ok, payload):
        self.test_btn.setEnabled(True)
        self.list_btn.setEnabled(True)
        self._thread.quit()
        self._thread.wait(3000)
        self._thread = None
        self._done_cb(ok, payload)

    def _test(self):
        conf = self._conf()
        if not conf["base"]:
            self._show(False, "Enter the API address first.")
            return
        self._run(lambda: ai_reader.test_connection(conf), lambda ok, r: self._show(*(r if ok else (False, r))),
                  "Testing …")

    def _list(self):
        conf = self._conf()
        if not conf["base"]:
            self._show(False, "Enter the API address first.")
            return

        def done(ok, r):
            if not ok:
                self._show(False, r)
                return
            cur = self.model.currentText()
            self.model.clear()
            self.model.addItems(r)
            self.model.setEditText(cur or (r[0] if r else ""))
            self._show(True, f"{len(r)} model(s) found. Choose one from the list." if r else "The provider lists no models.")
        self._run(lambda: ai_reader.list_models(conf), done, "Asking the provider for its models …")

    def _show(self, ok, msg):
        self.status.setStyleSheet("color:#1a7f37" if ok else "color:#b42318")
        self.status.setText(("✓ " if ok else "✗ ") + str(msg))

    # ------------------------------------------------------------------ save
    def _save(self):
        self._store(self.current)
        st, pre = self.state[self.current], PROVIDERS[self.current]
        if not st["base"]:
            self._show(False, "Enter the API address.")
            return
        if pre["needs_key"] and not st["key"]:
            if QMessageBox.question(self, "XPlaM 2.0", f"{pre['label']} needs an API key, and none is entered. "
                                    "Save anyway? (The AI reader will not work until a key is added.)") != QMessageBox.Yes:
                return
        data = ai_reader.load_settings()
        provs = data.get("providers") or {}
        for pid, v in self.state.items():
            defaults = ai_reader.provider_settings(pid, {})
            if v != defaults or pid in provs:
                provs[pid] = v
        try:
            ai_reader.save_settings({"ai_provider": self.current, "providers": provs,
                                     "keep_workspace": self.keep_ws.isChecked(),
                                     "anthropic_api_key": self.state["anthropic"]["key"],
                                     "ai_model": self.state["anthropic"]["model"]})
        except OSError as e:
            QMessageBox.warning(self, "XPlaM 2.0", f"The settings could not be saved:\n{e}")
            return
        self.accept()

    def closeEvent(self, e):
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(3000)
        super().closeEvent(e)
