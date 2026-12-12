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
"""XPlaM 2.0 main window: header with the three views (Workspace, Actions, View)."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from . import icons
from .views import ActionsView, ViewView, WorkspaceView
from .workspace import Workspace

STYLE = """
* { font-family: "Century Gothic", "Segoe UI", "DejaVu Sans", sans-serif; font-size: 10pt; color: #1d1d1f; }
QMainWindow, #page { background: #ffffff; }
#header { background: #ffffff; border-bottom: 2px solid #c9ccd1; }
#sectionTitle { font-size: 15pt; font-weight: bold; }
#subTitle { font-weight: bold; color: #3b3f45; margin-top: 8px; }
#muted { color: #6b7079; }
#small { color: #6b7079; font-size: 8.5pt; }
#emptyHint { color: #7a7f87; font-size: 10.5pt; padding: 30px; }
#detailName { font-weight: bold; font-size: 11pt; }
#listBox, #panel { background: #ffffff; border: 1.5px solid #c3c6cb; }
#panel { background: #f7f7f8; }
#resourceList { border: none; background: transparent; outline: none; }
#navyPanel { border: 1.5px solid #b9bcc1; background: #ffffff; }
#navyBar { background: #123c63; color: #ffffff; padding: 6px; font-size: 10.5pt; }
#navyBody { background: #ffffff; }
#info { color: #2b2f36; font-size: 9pt; }
QPushButton#slot { text-align: left; padding: 6px 10px; border: 1.5px solid #b9bcc1; background: #ffffff; color: #8a8f96; }
QPushButton#slot[filled="true"] { color: #1d1d1f; font-weight: bold; border-color: #8c9096; }
QPushButton#slot:hover { border-color: #123c63; }
QPushButton#runButton { background: #123c63; color: #ffffff; border: none; padding: 7px 22px; font-weight: bold; }
QPushButton#runButton:hover { background: #1a4d7d; }
QPushButton#runButton:disabled { background: #9aa6b2; }
QPushButton#secondary { background: #ffffff; border: 1.5px solid #123c63; color: #123c63; padding: 6px 14px; font-weight: bold; }
QPushButton#secondary:hover { background: #eef3f9; }
#pluginList, #outList { border: 1px solid #d5d8dc; background: #ffffff; outline: none; }
#pluginList::item { padding: 4px; border-bottom: 1px solid #e6e8eb; }
#pluginList::item:selected { background: #c6c6c6; color: #1d1d1f; border: 1.5px solid #8db7e6; }
#outList::item { padding: 4px; border: 1.5px solid #b9bcc1; margin: 3px; }
#outList::item:selected { background: #c6c6c6; color: #1d1d1f; }
#progressLog { border: 1px solid #d5d8dc; background: #fbfbfc; font-size: 9pt; }
#code { border: none; background: #ffffff; selection-background-color: #cfe0f6; }
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox { padding: 3px 6px; border: 1px solid #b9bcc1; background: #ffffff; min-height: 20px; }
#header QToolButton, #header QToolButton:checked, #header QToolButton:hover { background: transparent; border: none; }
QPushButton#slot { qproperty-iconSize: 26px; }
QDialog, QMessageBox, QInputDialog, QMenu, QComboBox QAbstractItemView { background: #ffffff; color: #1d1d1f; }
QMessageBox QLabel { color: #1d1d1f; background: transparent; }
QMessageBox QPushButton, QDialog QPushButton { background: #ffffff; border: 1.5px solid #123c63; color: #123c63; padding: 5px 16px; min-width: 70px; }
QMessageBox QPushButton:hover, QDialog QPushButton:hover { background: #eef3f9; }
QMessageBox QPushButton:default, QDialog QPushButton:default { background: #123c63; color: #ffffff; }
QMessageBox QTextEdit { background: #ffffff; border: 1px solid #d5d8dc; }
QMenu { border: 1px solid #c3c6cb; padding: 4px; } QMenu::item { padding: 6px 22px; color: #1d1d1f; }
QMenu::item:selected { background: #e8f0fe; color: #1d1d1f; } QMenu::item:disabled { color: #9aa0a6; }
QMenu::separator { height: 1px; background: #e3e6ea; margin: 4px 8px; }
QComboBox QAbstractItemView { selection-background-color: #e8f0fe; selection-color: #1d1d1f; border: 1px solid #c3c6cb; }
QTableView { background: #ffffff; alternate-background-color: #f5f7fa; color: #1d1d1f; gridline-color: #e3e6ea;
             selection-background-color: #d6e6fb; selection-color: #1d1d1f; border: none; }
QHeaderView::section { background: #f1f3f6; color: #1d1d1f; border: none; border-right: 1px solid #e3e6ea;
                       border-bottom: 1px solid #d5d8dc; padding: 5px 8px; font-weight: bold; }
QTableCornerButton::section { background: #f1f3f6; border: none; }
QTextBrowser, QPlainTextEdit, QLineEdit, QSpinBox, QDoubleSpinBox, QListWidget { background: #ffffff; color: #1d1d1f; }
QCheckBox { color: #1d1d1f; } QLabel { color: #1d1d1f; }
QScrollBar:horizontal { height: 12px; background: #f1f2f4; } QScrollBar::handle:horizontal { background: #c3c6cb; min-width: 30px; }
QToolTip { background: #ffffff; border: 1px solid #b9bcc1; padding: 4px; }
QProgressBar { border: none; background: #e3e6ea; } QProgressBar::chunk { background: #123c63; }
QScrollBar:vertical { width: 12px; background: #f1f2f4; } QScrollBar::handle:vertical { background: #c3c6cb; min-height: 30px; }
"""


class NavButton(QToolButton):
    def __init__(self, glyph: str, tip: str):
        super().__init__()
        self.glyph = glyph
        self.setCheckable(True)
        self.setToolTip(tip)
        self.setIconSize(QSize(38, 38))
        self.setAutoRaise(True)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(self._paint)
        self._paint(False)

    def _paint(self, on):
        self.setIcon(icons.round_icon(self.glyph, icons.NAVY if on else icons.GREY, size=38))


def setup_logging():
    """Errors are written to %LOCALAPPDATA%\\XPlaM\\xplam.log (kept small)."""
    import logging
    from logging.handlers import RotatingFileHandler
    from .workspace import app_data_dir
    log = logging.getLogger("xplam")
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    try:
        h = RotatingFileHandler(os.path.join(app_data_dir(), "xplam.log"), maxBytes=1_000_000, backupCount=2,
                                encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
    except OSError:
        log.addHandler(logging.NullHandler())
    return log


_IN_HOOK = False


def install_exception_hook():
    """Any unexpected error shows a dialog (and is logged) instead of closing XPlaM silently."""
    import threading
    import traceback
    log = setup_logging()

    def hook(etype, value, tb):
        global _IN_HOOK
        details = "".join(traceback.format_exception(etype, value, tb))
        log.error("Unhandled error:\n%s", details)
        if issubclass(etype, KeyboardInterrupt) or _IN_HOOK:
            return
        _IN_HOOK = True
        try:
            from xplam_explain.errors import friendly
            from PySide6.QtWidgets import QMessageBox
            title, msg, hint = friendly(value)
            if QApplication.instance() is not None:
                box = QMessageBox(QMessageBox.Critical, "XPlaM 2.0", f"<b>{title}</b>")
                box.setInformativeText(f"{msg}<br><br><i>{hint}</i><br><br>XPlaM is still running; you can continue. "
                                       "Details were saved in the log file.")
                box.setDetailedText(details)
                box.exec()
        except Exception:  # noqa: BLE001 - never fail inside the error handler
            pass
        finally:
            _IN_HOOK = False

    sys.excepthook = hook

    def thread_hook(args):
        log.error("Unhandled error in a background thread:\n%s",
                  "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
    threading.excepthook = thread_hook


class MainWindow(QMainWindow):
    def __init__(self, ws: Workspace | None = None):
        super().__init__()
        self.ws = ws or Workspace()
        self.setWindowTitle("XPlaM 2.0")
        ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "xplam.ico")
        self.setWindowIcon(icons.window_icon(ico))     # title bar shows only "XPlaM 2.0"; taskbar keeps the logo
        self.resize(1240, 780)
        root = QWidget()
        root.setObjectName("page")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        header.setFixedHeight(76)
        h = QHBoxLayout(header)
        h.setContentsMargins(22, 6, 22, 6)
        logo = QLabel()
        logo.setPixmap(icons.logo(38))
        logo.setToolTip("XPlaM 2.0 — eXplainable Plan Miner")
        logo.setFixedWidth(170)
        h.addWidget(logo)
        h.addStretch(1)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.nav = {}
        for i, (key, glyph, tip) in enumerate([("workspace", "workspace", "Workspace — manage your resources"),
                                               ("actions", "actions", "Actions — run a plugin"),
                                               ("view", "view", "View — look at a resource or a result")]):
            b = NavButton(glyph, tip)
            self.group.addButton(b, i)
            self.nav[key] = b
            h.addWidget(b)
            h.addSpacing(10)
        h.addStretch(1)
        right = QWidget()
        right.setFixedWidth(170)
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addStretch(1)
        self.about_btn = QToolButton()
        self.about_btn.setIcon(icons.round_icon("info", icons.GREY, size=34))
        self.about_btn.setIconSize(QSize(34, 34))
        self.about_btn.setAutoRaise(True)
        self.about_btn.setCursor(Qt.PointingHandCursor)
        self.about_btn.setToolTip("About XPlaM 2.0 — author, references and how to cite")
        self.about_btn.clicked.connect(self.open_about)
        rl.addWidget(self.about_btn)
        self.settings_btn = QToolButton()
        self.settings_btn.setIcon(icons.round_icon("gear", icons.GREY, size=34))
        self.settings_btn.setIconSize(QSize(34, 34))
        self.settings_btn.setAutoRaise(True)
        self.settings_btn.setCursor(Qt.PointingHandCursor)
        self.settings_btn.setToolTip("Settings — AI reader and workspace")
        self.settings_btn.clicked.connect(self.open_settings)
        rl.addWidget(self.settings_btn)
        h.addWidget(right)
        lay.addWidget(header)

        self.stack = QStackedWidget()
        self.workspace = WorkspaceView(self.ws)
        self.actions = ActionsView(self.ws)
        self.viewer = ViewView(self.ws)
        for w in (self.workspace, self.actions, self.viewer):
            self.stack.addWidget(w)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.group.idClicked.connect(self.stack.setCurrentIndex)

        # wiring
        self.workspace.viewRequested.connect(self.open_view)
        self.workspace.runRequested.connect(self.open_actions)
        self.workspace.changed.connect(self._ws_changed)
        self.actions.outputsReady.connect(self._outputs)
        self.actions.viewRequested.connect(self.open_view)
        self.viewer.actionRequested.connect(self._view_action)
        self.go(0)
        if self.ws.load_warning:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(300, lambda: QMessageBox.warning(self, "XPlaM 2.0", self.ws.load_warning))

    def open_about(self):
        from .about_dialog import AboutDialog
        try:
            AboutDialog(self).exec()
        except Exception as e:  # noqa: BLE001
            from .views import show_error
            show_error(self, e)

    def open_settings(self):
        from .settings import SettingsDialog
        try:
            SettingsDialog(self).exec()
        except Exception as e:  # noqa: BLE001
            from .views import show_error
            show_error(self, e)

    def closeEvent(self, e):
        """Stop a running plugin and remove temporary files when the window closes."""
        try:
            w = getattr(self.actions, "worker", None)
            if self.actions.thread is not None and self.actions.thread.isRunning():
                if QMessageBox.question(self, "XPlaM 2.0", "A plugin is still running. Stop it and close XPlaM?") != QMessageBox.Yes:
                    e.ignore()
                    return
                if w:
                    w.stop()
                self.actions.thread.quit()
                self.actions.thread.wait(3000)
            if self.viewer.save_btn.isVisible():
                if QMessageBox.question(self, "XPlaM 2.0", "You have unsaved changes in the View. Close without saving?") != QMessageBox.Yes:
                    e.ignore()
                    return
            import shutil
            shutil.rmtree(self.viewer.tmpdir, ignore_errors=True)
        except Exception:  # noqa: BLE001 - closing must always work
            pass
        e.accept()

    def go(self, i):
        self.group.button(i).setChecked(True)
        self.stack.setCurrentIndex(i)

    def open_view(self, rid):
        self.viewer.refresh()
        self.viewer.show(rid)
        self.go(2)

    def open_actions(self, rid):
        self.actions.set_input(rid)
        self.go(1)

    def _ws_changed(self):
        self.viewer.refresh()
        self.actions.refresh()

    def _outputs(self, ids):
        self.workspace.refresh(ids[-1] if ids else None)
        self.viewer.refresh()
        report = next((i for i in ids if self.ws.get(i) and self.ws.get(i).ext == ".html"), None)
        if report:
            self.open_view(report)

    def _view_action(self, action, rid):
        if action == "run":
            self.open_actions(rid)
            return
        self.workspace.do_action(action, rid)
        self.viewer.refresh()
        if not self.ws.get(rid):
            self.go(0)


def light_palette():
    """XPlaM is always white, also when Windows is in dark mode."""
    from PySide6.QtGui import QColor, QPalette
    pal = QPalette()
    white, ink, grey = QColor("#ffffff"), QColor("#1d1d1f"), QColor("#9aa0a6")
    for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        pal.setColor(group, QPalette.Window, white)
        pal.setColor(group, QPalette.Base, white)
        pal.setColor(group, QPalette.AlternateBase, QColor("#f5f7fa"))
        pal.setColor(group, QPalette.Button, white)
        pal.setColor(group, QPalette.ToolTipBase, white)
        pal.setColor(group, QPalette.ToolTipText, ink)
        pal.setColor(group, QPalette.Highlight, QColor("#d6e6fb"))
        pal.setColor(group, QPalette.HighlightedText, ink)
        pal.setColor(group, QPalette.Link, QColor("#2f6fde"))
        pal.setColor(group, QPalette.PlaceholderText, grey)
        for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText, QPalette.BrightText):
            pal.setColor(group, role, grey if group == QPalette.Disabled else ink)
    return pal


def main(argv=None):
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-logging")
    if sys.stdout is None or sys.stderr is None:   # started without a console
        devnull = open(os.devnull, "w")
        sys.stdout = sys.stdout or devnull
        sys.stderr = sys.stderr or devnull
    os.environ["MPLBACKEND"] = "Agg"        # pm4py must never create Qt widgets from the worker thread
    os.environ["TQDM_DISABLE"] = "1"        # no console progress bars (and no extra threads)
    if sys.platform.startswith("win"):
        # light window frame (title bar) even when Windows uses dark mode
        os.environ["QT_QPA_PLATFORM"] = "windows:darkmode=0"
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    try:  # must be imported before the QApplication exists
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass
    app = QApplication(argv or sys.argv)
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)     # Qt 6.8+: white title bar and dialogs
    except AttributeError:
        pass
    app.setApplicationName("XPlaM")
    app.setApplicationDisplayName("XPlaM 2.0")
    app.setApplicationVersion("2.0")
    app.setOrganizationName("XPlaM")
    ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "xplam.ico")
    app.setWindowIcon(icons.window_icon(ico))         # no icon in title bars (main window and every dialog)
    if sys.platform.startswith("win"):
        try:                                          # show XPlaM's own icon in the taskbar, not Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("XPlaM.XPlaM.2.0")
        except Exception:  # noqa: BLE001
            pass
    app.setStyle("Fusion")
    app.setPalette(light_palette())
    app.setStyleSheet(STYLE)
    f = QFont("Century Gothic")
    f.setStyleHint(QFont.SansSerif)
    f.setPointSize(10)
    app.setFont(f)
    install_exception_hook()
    try:
        w = MainWindow()
    except Exception as e:  # noqa: BLE001 - e.g. the workspace folder cannot be created
        import traceback
        setup_logging().error("XPlaM could not start:\n%s", traceback.format_exc())
        from xplam_explain.errors import friendly
        title, msg, hint = friendly(e)
        QMessageBox.critical(None, "XPlaM could not start", f"{title}\n\n{msg}\n\n{hint}")
        return 1
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
