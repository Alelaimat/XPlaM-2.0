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
"""The three XPlaM views: Workspace, Actions and View."""
from __future__ import annotations

import html
import os
import subprocess
import sys
import tempfile

from PySide6.QtCore import QObject, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QScrollArea, QSpinBox, QStackedWidget,
                               QTableView, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from . import icons
from .plugins import PLUGINS, Plugin
from .widgets import (ROLE_ID, CodeView, is_rtl, DetailsPanel, NavyPanel, ResourceList, round_button,
                      section_title)
from .workspace import Workspace

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
EXAMPLE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "incident")
UPLOAD_FILTER = ("Supported files (*.csv *.xes *.gz *.xml *.bpmn *.pnml *.ptml *.yaml *.yml *.html *.txt *.md *.docx *.pdf *.json *.asl *.java);;"
                 "Event logs (*.csv *.xes *.gz);;Process models (*.bpmn *.pnml *.ptml *.xml);;"
                 "Configurations (*.yaml *.yml);;Process descriptions (*.txt *.md *.docx);;All files (*)")


def show_error(parent, exc: BaseException | None = None, title: str = "", message: str = "", hint: str = "",
               details: str = ""):
    """One consistent error dialog: what happened, how to fix it, and technical details on demand."""
    import logging
    import traceback
    from xplam_explain.errors import XPlaMError, friendly
    if exc is not None:
        t, m, h = friendly(exc)
        title, message, hint = title or t, message or m, hint or h
        if not details and not isinstance(exc, XPlaMError):
            details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        logging.getLogger("xplam").warning("%s: %s", title, message, exc_info=not isinstance(exc, XPlaMError))
    box = QMessageBox(QMessageBox.Critical if exc is None or not isinstance(exc, XPlaMError) else QMessageBox.Warning,
                      "XPlaM 2.0", f"<b>{html.escape(title or 'Something went wrong')}</b>", parent=parent)
    box.setInformativeText(html.escape(message) + (f"<br><br><i>{html.escape(hint)}</i>" if hint else ""))
    if details:
        box.setDetailedText(details)
    box.exec()


def open_location(path: str):
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
    except OSError as e:
        show_error(None, e, "Cannot open the folder", f"The folder could not be opened:\n{os.path.dirname(path)}")


# ═══════════════════════════════════════════════════════════════ Workspace
class WorkspaceView(QWidget):
    viewRequested = Signal(str)
    runRequested = Signal(str)
    changed = Signal()

    def __init__(self, ws: Workspace, parent=None):
        super().__init__(parent)
        self.ws = ws
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 14, 24, 20)
        head = QHBoxLayout()
        head.addWidget(section_title("WorkPlace"))
        head.addStretch(1)
        self.count = QLabel()
        self.count.setObjectName("muted")
        head.addWidget(self.count)
        up = QToolButton()
        up.setIcon(icons.glyph("upload", "#1d1d1f", 30))
        up.setIconSize(QSize(30, 30))
        up.setAutoRaise(True)
        up.setToolTip("Upload resources (you can also drag files onto the list)")
        up.setCursor(Qt.PointingHandCursor)
        up.clicked.connect(self.upload_dialog)
        head.addWidget(up)
        lay.addLayout(head)
        lay.addSpacing(6)

        body = QHBoxLayout()
        body.setSpacing(16)
        box = QFrame()
        box.setObjectName("listBox")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(6, 6, 6, 6)
        self.list = ResourceList(ws)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.context_menu)
        self.list.currentItemChanged.connect(lambda *_: self.details.show_resource(self.current()))
        self.list.itemDoubleClicked.connect(lambda it: self.viewRequested.emit(it.data(ROLE_ID)))
        self.list.filesDropped.connect(self.add_files)
        bl.addWidget(self.list)
        self.empty_box = QWidget()
        el = QVBoxLayout(self.empty_box)
        el.addStretch(1)
        el.addWidget(QLabel(pixmap=icons.glyph("upload", "#b9bcc1", 56).pixmap(56, 56)), 0, Qt.AlignHCenter)
        self.hint = QLabel()
        self.hint.setObjectName("emptyHint")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        el.addWidget(self.hint)
        self.example_btn = QPushButton("Add the examples")
        self.example_btn.setObjectName("secondary")
        self.example_btn.clicked.connect(self.add_example)
        el.addWidget(self.example_btn, 0, Qt.AlignHCenter)
        el.addStretch(2)
        bl.addWidget(self.empty_box)
        body.addWidget(box, 3)
        self.details = DetailsPanel()
        self.details.setMinimumWidth(300)
        self.details.set_empty_text(
            "<b style='color:#1d1d1f'>Select a resource</b><br><br>Upload event logs (.csv, .xes), process models "
            "(.bpmn, .pnml), configurations (.yaml) and other files with the upload button, or drag them onto the list."
            "<br><br>Right-click a resource for more options.")
        self.details.action.connect(self.do_action)
        self.details.kindChanged.connect(lambda rid, k: (ws.set_kind(rid, k), self.changed.emit()))
        body.addWidget(self.details, 2)
        lay.addLayout(body, 1)
        self.refresh()

    # ------------------------------------------------------------------
    def current(self):
        it = self.list.currentItem()
        return self.ws.get(it.data(ROLE_ID)) if it else None

    def refresh(self, select: str | None = None):
        keep = select or (self.current().id if self.current() else None)
        self.list.clear()
        for r in self.ws.resources:
            it = QListWidgetItem()
            it.setData(ROLE_ID, r.id)
            it.setToolTip(f"{r.name}\n{r.kind} · {r.path}")
            self.list.addItem(it)
            if r.id == keep:
                self.list.setCurrentItem(it)
        n = len(self.ws.resources)
        self.count.setText(f"{n} resource{'s' if n != 1 else ''}  ")
        self.empty_box.setVisible(n == 0)
        self.list.setVisible(n > 0)
        self.example_btn.setVisible(n == 0 and os.path.isdir(EXAMPLE_DIR))
        self.hint.setText("Your workspace is empty.\nUpload resources with the button above, or drop files here.")
        self.details.show_resource(self.current())

    def upload_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Upload resources", os.path.expanduser("~"), UPLOAD_FILTER)
        self.add_files(paths)

    def add_files(self, paths):
        last, problems = None, []
        for p in paths or []:
            try:
                last = self.ws.upload(p)
            except Exception as e:  # noqa: BLE001
                from xplam_explain.errors import friendly
                problems.append(f"• {os.path.basename(p) or p}: {friendly(e)[1].splitlines()[0]}")
        if last:
            self.refresh(last.id)
            self.changed.emit()
        if problems:
            show_error(self, None, "Some files were not added", "\n".join(problems[:15]) +
                       (f"\n… and {len(problems) - 15} more" if len(problems) > 15 else ""))

    def add_example(self):
        files = [os.path.join(EXAMPLE_DIR, f) for f in ("incident_log.csv", "incident_model.bpmn", "config.yaml")]
        text_dir = os.path.join(os.path.dirname(EXAMPLE_DIR), "text")
        files += [os.path.join(text_dir, f) for f in ("incident_en.txt", "incident_ar.txt")]
        self.add_files([f for f in files if os.path.exists(f)])

    def context_menu(self, pos):
        it = self.list.itemAt(pos)
        if not it:
            m = QMenu(self)
            m.addAction("Upload resources…", self.upload_dialog)
            m.exec(self.list.mapToGlobal(pos))
            return
        rid = it.data(ROLE_ID)
        m = QMenu(self)
        for key, _, tip in DetailsPanel.ACTIONS:
            m.addAction(tip, lambda k=key: self.do_action(k, rid))
            if key in ("run", "folder"):
                m.addSeparator()
        m.exec(self.list.mapToGlobal(pos))

    def do_action(self, action: str, rid: str):
        try:
            self._do_action(action, rid)
        except Exception as e:  # noqa: BLE001
            show_error(self, e)
            self.refresh()

    def _do_action(self, action: str, rid: str):
        r = self.ws.get(rid)
        if not r:
            return
        if action == "view":
            self.viewRequested.emit(rid)
        elif action == "run":
            self.runRequested.emit(rid)
        elif action == "rename":
            name, ok = QInputDialog.getText(self, "Rename resource", "Name:", text=r.name)
            if ok:
                self.ws.rename(rid, name)
                self.refresh(rid)
                self.changed.emit()
        elif action == "export":
            target, _ = QFileDialog.getSaveFileName(self, "Export a copy", os.path.join(os.path.expanduser("~"), os.path.basename(r.path)))
            if target:
                self.ws.export(rid, target)
        elif action == "folder":
            if r.exists:
                open_location(r.path)
            else:
                show_error(self, None, "File not found", f"The file for “{r.name}” no longer exists:\n{r.path}",
                           "Remove it from the workspace, or add the file again from its new location.")
        elif action == "remove":
            if QMessageBox.question(self, "Remove resource",
                                    f"Remove “{r.name}” from the workspace?\n\nThe file stays on disk:\n{r.path}") == QMessageBox.Yes:
                self.ws.remove(rid)
                self.refresh()
                self.changed.emit()
        elif action == "delete":
            box = QMessageBox(QMessageBox.Warning, "Delete file",
                              f"Delete “{r.name}” permanently?\n\nThis removes it from the workspace and deletes the file from disk. "
                              f"This cannot be undone.\n\n{r.path}", parent=self)
            yes = box.addButton("Delete file", QMessageBox.DestructiveRole)
            box.addButton(QMessageBox.Cancel)
            box.exec()
            if box.clickedButton() is yes:
                self.ws.delete(rid)
                self.refresh()
                self.changed.emit()


# ═══════════════════════════════════════════════════════════════ Actions
class Worker(QObject):
    """Runs a plugin in a separate process and relays its messages to the GUI."""
    progress = Signal(str)
    done = Signal(list)
    failed = Signal(str, str, str, str)      # title, message, hint, technical details

    def __init__(self, index: int, inputs, params, out_dir):
        super().__init__()
        self.index, self.inputs, self.params, self.out_dir = index, inputs, params, out_dir
        self.proc = None
        self.stopped = False

    def run(self):
        try:
            self._run()
        except Exception as e:  # noqa: BLE001 - the GUI must always hear back
            import traceback as tb
            from xplam_explain.errors import friendly
            title, msg, hint = friendly(e)
            self.failed.emit(title, msg, hint, tb.format_exc())

    def _run(self):
        import multiprocessing as mp
        import queue as _q
        from .plugins import child_main
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        self.proc = ctx.Process(target=child_main, args=(self.index, self.inputs, self.params, self.out_dir, q),
                                daemon=True)
        try:
            self.proc.start()
        except OSError as e:
            self.failed.emit("The plugin could not be started",
                             f"Windows did not allow XPlaM to start its worker process ({e.strerror or e}).",
                             "Security software may be blocking it. Allow XPlaM in your antivirus and try again.", "")
            return
        while True:
            try:
                kind, payload = q.get(timeout=0.25)
            except _q.Empty:
                if self.proc.is_alive():
                    continue
                try:                                  # a last message may still be on its way
                    kind, payload = q.get(timeout=1.0)
                except (_q.Empty, EOFError, OSError):
                    self._died()
                    return
            except (EOFError, OSError, ValueError):
                self._died()
                return
            if kind == "progress":
                self.progress.emit(str(payload))
            elif kind == "done":
                self.proc.join(5)
                self.done.emit([tuple(x) for x in payload])
                return
            else:
                self.proc.join(5)
                if isinstance(payload, (list, tuple)) and len(payload) == 4:
                    self.failed.emit(*[str(x) for x in payload])
                else:
                    self.failed.emit("The plugin failed", str(payload), "", "")
                return

    def _died(self):
        code = self.proc.exitcode if self.proc else None
        if self.stopped:
            self.failed.emit("Stopped", "Stopped by the user.", "", "")
        elif code is not None and code < 0 or code in (137, 3221225477, -1073741819):
            self.failed.emit("The plugin stopped unexpectedly",
                             f"The worker process was ended by the system (code {code}).",
                             "This usually means the computer ran out of memory. Close other programs, or use a "
                             "smaller event log (filter it to fewer cases).", "")
        else:
            self.failed.emit("The plugin stopped unexpectedly", f"The worker process ended without a result (code {code}).",
                             "Try again. If it happens again, see the log file (Help: %LOCALAPPDATA%\\XPlaM\\xplam.log).", "")

    def stop(self):
        self.stopped = True
        try:
            if self.proc is not None and self.proc.is_alive():
                self.proc.terminate()
        except (OSError, AttributeError, ValueError):
            pass


class SlotButton(QPushButton):
    def __init__(self, slot, parent=None):
        super().__init__(parent)
        self.slot, self.rid = slot, None
        self.setObjectName("slot")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(46)
        self.setIconSize(QSize(28, 28))
        self.set_resource(None)

    def set_resource(self, r):
        self.rid = r.id if r else None
        if r:
            self.setIcon(icons.file_icon(r.badge, 28))
            self.setText(self.fontMetrics().elidedText(r.name, Qt.ElideMiddle, 190))
            self.setToolTip(f"{self.slot.label}: {r.name}\n{r.path}\nClick to change")
            self.setProperty("filled", True)
        else:
            self.setIcon(icons.glyph("workspace", "#a0a4aa", 24))
            req = "" if self.slot.required else "  (optional)"
            self.setText(f"{self.slot.label}{req}")
            self.setToolTip(f"{self.slot.label}: {self.slot.hint or ('required' if self.slot.required else 'optional')}\nClick to choose a resource")
            self.setProperty("filled", False)
        self.style().unpolish(self)
        self.style().polish(self)


class ActionsView(QWidget):
    outputsReady = Signal(list)
    viewRequested = Signal(str)

    def __init__(self, ws: Workspace, parent=None):
        super().__init__(parent)
        self.ws = ws
        self.thread = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 14, 24, 20)
        lay.addWidget(section_title("Actions"))
        lay.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(14)

        self.input_panel = NavyPanel("Input")
        self.input_panel.setMinimumWidth(250)
        self.slots_box = QVBoxLayout()
        self.slots_box.setSpacing(8)
        self.input_panel.body_layout.addLayout(self.slots_box)
        self.input_panel.body_layout.addStretch(1)
        row.addWidget(self.input_panel, 3)

        center = NavyPanel("Actions")
        self.plugin_list = QListWidget()
        self.plugin_list.setObjectName("pluginList")
        self.plugin_list.setIconSize(QSize(26, 26))
        for p in PLUGINS:
            it = QListWidgetItem(icons.glyph("gear", "#3b3f45", 26), f"{p.name}\n{p.summary}")
            it.setSizeHint(QSize(100, 52))
            self.plugin_list.addItem(it)
        self.plugin_list.setFixedHeight(52 * len(PLUGINS) + 8)
        self.plugin_list.currentRowChanged.connect(self.select_plugin)
        center.body_layout.addWidget(self.plugin_list)
        plab = QLabel("Parameters")
        plab.setObjectName("subTitle")
        center.body_layout.addWidget(plab)
        self.form_host = QWidget()
        self.form = QFormLayout(self.form_host)
        self.form.setLabelAlignment(Qt.AlignLeft)
        self.form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.form_host)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        center.body_layout.addWidget(scroll, 1)
        run_row = QHBoxLayout()
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setMaximumHeight(6)
        self.busy.setTextVisible(False)
        self.busy.hide()
        run_row.addWidget(self.busy, 1)
        self.run_btn = QPushButton("  Run")
        self.run_btn.setObjectName("runButton")
        self.run_btn.setIcon(icons.glyph("gear", "#ffffff", 20))
        self.run_btn.setCursor(Qt.PointingHandCursor)
        self.run_btn.clicked.connect(self.run)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("secondary")
        self.stop_btn.hide()
        self.stop_btn.clicked.connect(lambda: self.worker.stop())
        run_row.addWidget(self.stop_btn, 0, Qt.AlignRight)
        run_row.addWidget(self.run_btn, 0, Qt.AlignRight)
        center.body_layout.addLayout(run_row)
        row.addWidget(center, 5)

        out = NavyPanel("Output")
        out.setMinimumWidth(250)
        self.out_list = QListWidget()
        self.out_list.setObjectName("outList")
        self.out_list.setIconSize(QSize(28, 28))
        self.out_list.setWordWrap(True)
        self.out_list.itemDoubleClicked.connect(lambda it: it.data(ROLE_ID) and self.viewRequested.emit(it.data(ROLE_ID)))
        self.out_list.setToolTip("Double-click an output to view it")
        out.body_layout.addWidget(self.out_list, 3)
        lg = QLabel("Progress")
        lg.setObjectName("subTitle")
        out.body_layout.addWidget(lg)
        self.log = QTextBrowser()
        self.log.setObjectName("progressLog")
        out.body_layout.addWidget(self.log, 2)
        row.addWidget(out, 3)
        lay.addLayout(row, 1)
        lay.addSpacing(12)

        info = NavyPanel("Action information")
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setObjectName("info")
        self.info.setTextFormat(Qt.RichText)
        info_scroll = QScrollArea()
        info_scroll.setWidgetResizable(True)
        info_scroll.setFrameShape(QFrame.NoFrame)
        info_scroll.setWidget(self.info)
        info.body_layout.addWidget(info_scroll)
        info.setFixedHeight(150)
        lay.addWidget(info)

        self.plugin_list.setCurrentRow(0)

    # ------------------------------------------------------------------
    @property
    def plugin(self) -> Plugin:
        return PLUGINS[max(0, self.plugin_list.currentRow())]

    def select_plugin(self, row):
        p = PLUGINS[row]
        keep = {s.slot.key: s.rid for s in getattr(self, "slot_buttons", [])}
        while self.slots_box.count():
            w = self.slots_box.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)        # detach now; deleteLater alone can leave it on screen
                w.deleteLater()
        self.slot_buttons = []
        for slot in p.inputs:
            b = SlotButton(slot)
            b.clicked.connect(lambda _=False, btn=b: self.choose_input(btn))
            r = self.ws.get(keep.get(slot.key)) if keep.get(slot.key) else None
            if r is None and slot.required:
                cands = self.ws.of_kind(*slot.kinds)
                r = cands[-1] if len(cands) == 1 else None
            b.set_resource(r)
            self.slots_box.addWidget(b)
            self.slot_buttons.append(b)
        while self.form.rowCount():
            self.form.removeRow(0)
        self.editors = {}
        for prm in p.params:
            if prm.kind == "choice":
                w = QComboBox()
                w.addItems(prm.choices)
                w.setCurrentText(str(prm.default))
            elif prm.kind == "float":
                w = QDoubleSpinBox()
                w.setRange(prm.minimum, prm.maximum)
                w.setSingleStep(prm.step)
                w.setDecimals(2)
                w.setValue(float(prm.default))
            elif prm.kind == "int":
                w = QSpinBox()
                w.setRange(int(prm.minimum), int(prm.maximum))
                w.setValue(int(prm.default))
            elif prm.kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(prm.default))
            else:
                w = QLineEdit(str(prm.default))
                w.setPlaceholderText("e.g. gemini-3.8-flash" if prm.key == "ai_model" else "e.g. C0001, C0088")
            if prm.help:
                w.setToolTip(prm.help)
            self.editors[prm.key] = w
            lab = QLabel(prm.label)
            lab.setToolTip(prm.help)
            self.form.addRow(lab, w)
        self.show_expected(p)
        ref = html.escape(p.reference)
        ins = "".join(f"<br>({i + 1}) {html.escape(s.label)}{'' if s.required else ' (optional)'}" for i, s in enumerate(p.inputs))
        self.info.setText(f"{html.escape(p.info)}<br><span style='color:#5d6675'>Inputs:{ins}<br>Outputs: "
                          f"{html.escape(p.outputs)}</span><br>► {ref}")

    def show_expected(self, p):
        """Before a run, the Output panel says in one line what the action will produce."""
        self.out_list.clear()
        if not p.expected:
            return
        it = QListWidgetItem(icons.glyph("view", "#8a94a6", 28), f"Expected output:\n{p.expected}")
        it.setFlags(Qt.NoItemFlags)
        it.setForeground(QColor("#5d6675"))
        it.setToolTip(p.outputs)
        self.out_list.addItem(it)

    def set_input(self, rid: str):
        """Put a workspace resource into the first matching input slot (from the Workspace's Run button)."""
        r = self.ws.get(rid)
        if not r:
            return
        for i, p in enumerate(PLUGINS):
            if any(r.kind in s.kinds for s in p.inputs) and i != self.plugin_list.currentRow() \
                    and not any(r.kind in s.kinds for s in self.plugin.inputs):
                self.plugin_list.setCurrentRow(i)
                break
        for b in self.slot_buttons:
            if r.kind in b.slot.kinds and (b.rid is None or b.slot.key != "state_log"):
                b.set_resource(r)
                break

    def choose_input(self, btn: SlotButton):
        m = QMenu(self)
        cands = self.ws.of_kind(*btn.slot.kinds)
        for r in cands:
            a = m.addAction(icons.file_icon(r.badge, 20), r.name)
            a.triggered.connect(lambda _=False, rr=r: btn.set_resource(rr))
        if not cands:
            a = m.addAction(f"No {btn.slot.label.lower()} in the workspace yet")
            a.setEnabled(False)
        m.addSeparator()
        m.addAction("Upload a file…", lambda: self._browse(btn))
        if btn.rid:
            m.addAction("Clear", lambda: btn.set_resource(None))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _browse(self, btn):
        path, _ = QFileDialog.getOpenFileName(self, f"Choose {btn.slot.label.lower()}", os.path.expanduser("~"), UPLOAD_FILTER)
        if path:
            try:
                r = self.ws.upload(path)
            except Exception as e:  # noqa: BLE001
                show_error(self, e)
                return
            if r.kind not in btn.slot.kinds:
                self.ws.set_kind(r.id, btn.slot.kinds[0])
            btn.set_resource(r)
            self.outputsReady.emit([])

    def params(self):
        out = {}
        for k, w in self.editors.items():
            if isinstance(w, QComboBox):
                out[k] = w.currentText()
            elif isinstance(w, (QDoubleSpinBox, QSpinBox)):
                out[k] = w.value()
            elif isinstance(w, QCheckBox):
                out[k] = w.isChecked()
            else:
                out[k] = w.text()
        return out

    def run(self):
        try:
            self._start()
        except Exception as e:  # noqa: BLE001
            self._finish()
            show_error(self, e)

    def _start(self):
        from xplam_explain.errors import check_input_file, ensure_output_dir
        if self.thread is not None and self.thread.isRunning():
            show_error(self, None, "A plugin is already running", "Wait for it to finish, or click Stop first.")
            return
        p = self.plugin
        inputs = {}
        for b in self.slot_buttons:
            r = self.ws.get(b.rid) if b.rid else None
            if b.rid and r is None:                          # removed from the workspace meanwhile
                b.set_resource(None)
            if r:
                check_input_file(r.path, b.slot.label.lower())   # exists, readable, not empty
                inputs[b.slot.key] = r.path
            elif b.slot.required:
                show_error(self, None, "An input is missing", f"{p.name} needs an input: {b.slot.label}.",
                           "Click the input box to choose a resource from the workspace, or upload one.")
                return
        if len(set(inputs.values())) < len(inputs):
            show_error(self, None, "The same file is used twice",
                       "Each input should be a different file (for example, the event log cannot also be the state log).")
            return
        try:
            ensure_output_dir(self.ws.output_dir)
        except Exception:  # noqa: BLE001 - fall back to a folder that always works
            from xplam_app.workspace import default_output_dir
            self.ws.output_dir = default_output_dir()
            ensure_output_dir(self.ws.output_dir)
        self.log.clear()
        self.out_list.clear()
        self._say(f"<b>{html.escape(p.name)}</b> started.")
        self.run_btn.setEnabled(False)
        self.stop_btn.show()
        self.busy.show()
        self.thread = QThread(self)
        self.worker = Worker(PLUGINS.index(p), inputs, self.params(), self.ws.output_dir)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._progress)   # a method (not a lambda) so it runs on the GUI thread
        self.worker.done.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.worker.done.connect(self.thread.quit)
        self.worker.failed.connect(self.thread.quit)
        self.thread.start()

    def _say(self, msg):
        self.log.append(msg)

    def _progress(self, msg):
        self._say(html.escape(msg))

    def _finish(self):
        self.run_btn.setEnabled(True)
        self.stop_btn.hide()
        self.busy.hide()

    def _done(self, files):
        self._finish()
        added, problems = [], []
        for path, name in files:
            try:
                r = self.ws.upload(path, name=name, origin=self.plugin.name)
            except Exception as e:  # noqa: BLE001
                from xplam_explain.errors import friendly
                problems.append(f"{os.path.basename(path)}: {friendly(e)[1].splitlines()[0]}")
                continue
            added.append(r.id)
            it = QListWidgetItem(icons.file_icon(r.badge, 28), r.name)
            it.setData(ROLE_ID, r.id)
            it.setSizeHint(QSize(100, 44))
            self.out_list.addItem(it)
        if not files:
            self._say("<span style='color:#b3261e'>The plugin finished but produced no files.</span>")
        else:
            self._say(f"<span style='color:#26703a'>Done. {len(added)} output(s) added to the workspace.</span>")
        for pr in problems:
            self._say(f"<span style='color:#b3261e'>Not added: {html.escape(pr)}</span>")
        self.outputsReady.emit(added)

    def _failed(self, title, msg, hint, details):
        self._finish()
        if title == "Stopped":
            self._say("<span style='color:#8a5a00'>Stopped.</span>")
            return
        self._say(f"<span style='color:#b3261e'>Failed — {html.escape(title)}: {html.escape(msg)}</span>")
        if hint:
            self._say(f"<i>{html.escape(hint)}</i>")
        show_error(self, None, f"{self.plugin.name}: {title}", msg, hint, details)

    def refresh(self):
        for b in getattr(self, "slot_buttons", []):
            r = self.ws.get(b.rid) if b.rid else None
            b.set_resource(r)


# ═══════════════════════════════════════════════════════════════ View
class ViewView(QWidget):
    actionRequested = Signal(str, str)

    def __init__(self, ws: Workspace, parent=None):
        super().__init__(parent)
        self.ws = ws
        self.rid = None
        self.tmpdir = tempfile.mkdtemp(prefix="xplam_view_")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 14, 24, 20)
        head = QHBoxLayout()
        head.addWidget(section_title("View"))
        head.addSpacing(20)
        self.picker = QComboBox()
        self.picker.setMinimumWidth(320)
        self.picker.currentIndexChanged.connect(lambda i: i >= 0 and self.show(self.picker.itemData(i)))
        head.addWidget(self.picker)
        head.addStretch(1)
        self.save_btn = QPushButton("Save changes")
        self.save_btn.setObjectName("secondary")
        self.save_btn.clicked.connect(self.save)
        self.save_btn.hide()
        head.addWidget(self.save_btn)
        self.details_btn = QPushButton("Details")
        self.details_btn.setObjectName("secondary")
        self.details_btn.setCheckable(True)
        self.details_btn.setChecked(True)
        self.details_btn.toggled.connect(lambda on: self.details.setVisible(on))
        head.addWidget(self.details_btn)
        self.browser_btn = round_button("browser", "Open in your web browser", 30)
        self.browser_btn.clicked.connect(self._open_in_browser)
        head.addWidget(self.browser_btn)
        lay.addLayout(head)
        lay.addSpacing(6)

        body = QHBoxLayout()
        body.setSpacing(16)
        frame = QFrame()
        frame.setObjectName("listBox")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(4, 4, 4, 4)
        self.stack = QStackedWidget()
        self.empty = QLabel("Select a resource in the Workspace and click View,\nor pick one above.")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("emptyHint")
        self.code = CodeView()
        self.code.textChanged.connect(self._edited)
        self.table = QTableView()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.md = QTextBrowser()
        self.md.setOpenExternalLinks(True)
        self.web = None
        for w in (self.empty, self.code, self.table, self.md):
            self.stack.addWidget(w)
        fl.addWidget(self.stack)
        body.addWidget(frame, 3)
        self.details = DetailsPanel(compact=True)
        self.details.setMinimumWidth(280)
        self.details.setMaximumWidth(340)
        self.details.set_empty_text("Nothing selected.")
        self.details.action.connect(lambda a, rid: self.actionRequested.emit(a, rid))
        self.details.kindChanged.connect(lambda rid, k: ws.set_kind(rid, k))
        body.addWidget(self.details, 1)
        lay.addLayout(body, 1)
        self.status = QLabel()
        self.status.setObjectName("small")
        lay.addWidget(self.status)
        self.refresh()

    def _web(self):
        if self.web is None:
            try:
                from PySide6.QtWebEngineWidgets import QWebEngineView
                self.web = QWebEngineView()
                self.web.loadFinished.connect(self._web_loaded)
            except Exception:  # noqa: BLE001 - e.g. QtWebEngine missing or no graphics support
                self.web = False
                return None
            self.stack.addWidget(self.web)
        return self.web or None

    def _web_loaded(self, ok):
        if not ok and self.rid:
            self.status.setText("The page could not be shown here. Use the browser button to open it in your web browser.")

    def _no_web(self, r):
        self.empty.setText(f"“{r.name}” cannot be shown inside XPlaM on this computer\n"
                           "(the built-in web view is not available).\n\nUse the browser button above to open it "
                           "in your web browser.")
        self.browser_btn.setVisible(r.ext in (".html", ".htm"))
        self.stack.setCurrentWidget(self.empty)

    def _open_in_browser(self):
        r = self.ws.get(self.rid) if self.rid else None
        if not r or not r.exists:
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(r.path)):
            show_error(self, None, "Cannot open the browser", "No program to open web pages was found.",
                       f"Open this file yourself:\n{r.path}")

    def refresh(self):
        self.picker.blockSignals(True)
        self.picker.clear()
        for r in self.ws.resources:
            self.picker.addItem(icons.file_icon(r.badge, 18), r.name, r.id)
        idx = self.picker.findData(self.rid)
        self.picker.setCurrentIndex(idx)
        self.picker.blockSignals(False)
        if self.rid and not self.ws.get(self.rid):
            self.rid = None
            self.stack.setCurrentWidget(self.empty)
            self.details.show_resource(None)
        elif self.rid:
            self.details.show_resource(self.ws.get(self.rid))

    def _edited(self):
        r = self.ws.get(self.rid) if self.rid else None
        if r and self.stack.currentWidget() is self.code and not self.code.isReadOnly():
            self.save_btn.setVisible(self.code.document().isModified())

    def save(self):
        r = self.ws.get(self.rid)
        if not r:
            return
        text = self.code.toPlainText()
        if r.ext in (".yaml", ".yml"):
            import yaml
            try:
                yaml.safe_load(text)
            except yaml.YAMLError as e:
                mark = getattr(e, "problem_mark", None)
                where = f" at line {mark.line + 1}" if mark else ""
                if QMessageBox.question(self, "XPlaM 2.0", f"The configuration has a YAML error{where}:\n"
                                        f"{getattr(e, 'problem', e)}\n\nSave it anyway?") != QMessageBox.Yes:
                    return
        try:
            tmp = r.path + ".xplam-saving"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, r.path)          # never leave a half-written file behind
            self.code.document().setModified(False)
            self.save_btn.hide()
            self.status.setText(f"Saved {r.path}")
        except OSError as e:
            try:
                os.remove(r.path + ".xplam-saving")
            except OSError:
                pass
            show_error(self, e, "Could not save the file", f"Your changes could not be saved to:\n{r.path}",
                       "Close the file in other programs, or check that you may write to its folder.")

    def show(self, rid):
        if self.save_btn.isVisible() and rid != self.rid:
            if QMessageBox.question(self, "Unsaved changes", "Discard your changes to this file?") != QMessageBox.Yes:
                self.picker.blockSignals(True)
                self.picker.setCurrentIndex(self.picker.findData(self.rid))
                self.picker.blockSignals(False)
                return
        r = self.ws.get(rid)
        self.rid = rid
        self.save_btn.hide()
        self.details.show_resource(r)
        self.picker.blockSignals(True)
        self.picker.setCurrentIndex(self.picker.findData(rid))
        self.picker.blockSignals(False)
        self.browser_btn.setVisible(bool(r) and r.ext in (".html", ".htm"))
        # reports get the full width; the details panel can be shown again with "Details"
        self.details_btn.setChecked(not (r and r.ext in (".html", ".htm")))
        if not r or not r.exists:
            self.empty.setText("The file for this resource cannot be found." if r else "Nothing selected.")
            self.stack.setCurrentWidget(self.empty)
            return
        try:
            self._render(r)
        except Exception as e:  # noqa: BLE001
            from xplam_explain.errors import friendly
            title, msg, hint = friendly(e)
            self.empty.setText(f"This file cannot be displayed.\n\n{title}: {msg}" + (f"\n\n{hint}" if hint else ""))
            self.stack.setCurrentWidget(self.empty)
            self.status.setText(r.path)

    def _render(self, r):
        ext = r.ext
        self.status.setText(r.path)
        if ext in (".html", ".htm"):
            web = self._web()
            if web is None:
                return self._no_web(r)
            web.load(QUrl.fromLocalFile(self._offline_copy(r.path)))
            self.stack.setCurrentWidget(web)
        elif ext == ".bpmn" or (ext == ".xml" and r.kind == "Process model" and r.badge == "BPMN"):
            web = self._web()
            if web is None:
                return self._show_text(r)
            web.load(QUrl.fromLocalFile(self._bpmn_page(r)))
            self.stack.setCurrentWidget(web)
        elif ext == ".csv":
            import csv

            import pandas as pd
            df = None
            for enc in ("utf-8-sig", "cp1256", "latin-1"):
                try:
                    with open(r.path, encoding=enc) as f:
                        sample = f.read(65536)
                    try:
                        sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
                    except csv.Error:
                        sep = ","
                    df = pd.read_csv(r.path, nrows=5000, sep=sep, encoding=enc, on_bad_lines="skip")
                    break
                except UnicodeDecodeError:
                    continue
            if df is None:
                raise UnicodeError("unreadable encoding")
            self._table(df, f"{r.path} — showing the first {len(df)} rows")
        elif ext in (".xes", ".gz"):
            from xplam_explain.log import load_event_log
            df = load_event_log(r.path)
            self._table(df.head(5000), f"{df['case:concept:name'].nunique()} cases, {len(df)} events — showing the first {min(5000, len(df))}")
        elif ext == ".md":
            with open(r.path, encoding="utf-8", errors="replace") as f:
                md_text = f.read()
                self.md.setMarkdown(md_text)
                rtl = is_rtl(md_text)
                self.md.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
                opt = self.md.document().defaultTextOption()
                opt.setTextDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
                opt.setAlignment((Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignAbsolute)
                self.md.document().setDefaultTextOption(opt)
            self.stack.setCurrentWidget(self.md)
        elif ext in (".docx", ".pdf"):
            from xplam_explain.text2bpmn import read_text_file
            self.code.blockSignals(True)
            self.code.set_text(read_text_file(r.path))
            self.code.blockSignals(False)
            self.code.setReadOnly(True)
            self.stack.setCurrentWidget(self.code)
            self.status.setText(f"{r.path} — text of the {'PDF' if ext == '.pdf' else 'Word'} document (read-only)")
        else:
            self._show_text(r)

    def _show_text(self, r):
        ext = r.ext
        LIMIT = 4_000_000
        if True:
            with open(r.path, "rb") as fb:
                head = fb.read(8192)
            if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
                self.empty.setText(f"“{r.name}” is not a text file, so it cannot be shown here.\n\n"
                                   "Use the folder button to open its location.")
                self.stack.setCurrentWidget(self.empty)
                return
            text = None
            utf16 = head.startswith((b"\xff\xfe", b"\xfe\xff"))
            for enc in (("utf-16",) if utf16 else ("utf-8-sig", "cp1256", "latin-1")):
                try:
                    with open(r.path, encoding=enc) as f:
                        text = f.read(LIMIT + 1)
                    break
                except UnicodeError:
                    continue
            text = text or ""
            truncated = len(text) > LIMIT
            text = text[:LIMIT]
            editable = not truncated and ext in (".yaml", ".yml", ".txt", ".asl", ".java", ".md", ".json", ".xml",
                                                 ".pnml", ".ptml", ".bpmn")
            self.code.blockSignals(True)
            self.code.set_text(text)
            self.code.blockSignals(False)
            self.code.document().setModified(False)
            self.code.setReadOnly(not editable)
            self.stack.setCurrentWidget(self.code)
            if editable:
                self.status.setText(f"{r.path} — you can edit this file; click “Save changes” to keep your edits")
            elif truncated:
                self.status.setText(f"{r.path} — the file is large; only its beginning is shown (read-only)")

    def _table(self, df, note):
        m = QStandardItemModel(len(df), len(df.columns))
        m.setHorizontalHeaderLabels([str(c) for c in df.columns])
        for i, row in enumerate(df.itertuples(index=False)):
            for j, v in enumerate(row):
                m.setItem(i, j, QStandardItem("" if v is None or (isinstance(v, float) and v != v) else str(v)))
        self.table.setModel(m)
        self.table.resizeColumnsToContents()
        self.stack.setCurrentWidget(self.table)
        self.status.setText(note)

    def _offline_copy(self, path):
        """Point the report at the bundled BPMN viewer so it works without internet."""
        with open(path, encoding="utf-8", errors="replace") as f:
            doc = f.read()
        local = QUrl.fromLocalFile(os.path.join(ASSETS, "bpmn-js")).toString()
        import re
        doc = re.sub(r"https://cdn\.jsdelivr\.net/npm/bpmn-js@[^/]+/dist(/assets)?", local, doc)
        out = os.path.join(self.tmpdir, f"view_{abs(hash(path))}.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(doc)
        return out

    def _bpmn_page(self, r):
        with open(r.path, encoding="utf-8", errors="replace") as f:
            xml = f.read()
        from xplam_explain import bpmn_view as bv
        if not bv.has_layout(xml.encode("utf-8", "replace")):
            d = bv.diagram_from_xml(xml.encode("utf-8", "replace"))
            xml = bv.to_bpmn_xml(d, {}, r.name)
        import json
        local = QUrl.fromLocalFile(os.path.join(ASSETS, "bpmn-js")).toString()
        page = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{local}/diagram-js.css"><link rel="stylesheet" href="{local}/bpmn-js.css">
<script src="{local}/bpmn-navigated-viewer.production.min.js"></script>
<style>html,body,#c{{margin:0;height:100%;background:#fff}}#d{{position:absolute;left:12px;bottom:10px;
font:13px Segoe UI,sans-serif;color:#5d6675;max-width:60%}}</style></head><body><div id="c"></div><div id="d"></div>
<script>(async()=>{{const v=new BpmnJS({{container:'#c'}});try{{await v.importXML({json.dumps(xml)});v.get('canvas').zoom('fit-viewport','auto');
v.get('eventBus').on('element.click',e=>{{const d=(e.element.businessObject.documentation||[])[0];
document.getElementById('d').textContent=d?d.text:'';}});}}catch(err){{document.body.innerText='Could not draw this BPMN file: '+err.message}}}})();</script></body></html>"""
        out = os.path.join(self.tmpdir, f"bpmn_{abs(hash(r.path))}.html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(page)
        return out
