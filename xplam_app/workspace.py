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
"""The XPlaM Workspace: the list of resources (files) the user has imported.

Resources are *references* to files on disk:
  * Upload  - add one or more files to the workspace (the files stay where they are)
  * Remove  - take a resource off the workspace list; the file on disk is kept
  * Delete  - remove it from the workspace AND delete the file from disk
Files produced by plugins are written to the Outputs folder and added automatically.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime

from lxml import etree

from xplam_explain.errors import WorkspaceError

APP_NAME = "XPlaM"

# extension -> (badge on the file icon, resource type)
TYPES = {
    ".csv": ("CSV", "Event log"),
    ".xes": ("XES", "Event log"),
    ".gz": ("XES", "Event log"),
    ".bpmn": ("BPMN", "Process model"),
    ".pnml": ("PNML", "Process model"),
    ".ptml": ("PTML", "Process model"),
    ".yaml": ("YAML", "Configuration"),
    ".yml": ("YAML", "Configuration"),
    ".html": ("HTML", "Report"),
    ".htm": ("HTML", "Report"),
    ".json": ("JSON", "Data"),
    ".graphml": ("GRAPH", "Graph"),
    ".md": ("MD", "Text"),
    ".txt": ("TXT", "Text"),
    ".docx": ("DOCX", "Text"),
    ".pdf": ("PDF", "Text"),
    ".xml": ("XML", "XML"),
    ".asl": ("ASL", "Plan library"),
    ".java": ("JAVA", "Code"),
}
KINDS = ["Event log", "State log", "Process model", "Configuration", "Report",
         "Data", "Graph", "Text", "XML", "Plan library", "Code", "Other"]


def app_data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    path = os.path.join(base, APP_NAME)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        import tempfile
        path = os.path.join(tempfile.gettempdir(), APP_NAME)
        os.makedirs(path, exist_ok=True)
    return path


def default_output_dir() -> str:
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    path = os.path.join(docs if os.path.isdir(docs) else os.path.expanduser("~"), "XPlaM", "Outputs")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        import tempfile
        path = os.path.join(tempfile.gettempdir(), "XPlaM Outputs")
        os.makedirs(path, exist_ok=True)
    return path


def sniff_type(path: str) -> tuple[str, str]:
    ext = os.path.splitext(path)[1].lower()
    badge, kind = TYPES.get(ext, (ext[1:5].upper() or "FILE", "Other"))
    if ext == ".xml":   # an .xml file may really be XES, BPMN or PNML
        try:
            root = etree.parse(path, etree.XMLParser(recover=True, huge_tree=True)).getroot()
            tag = etree.QName(root.tag).localname.lower()
            if tag == "log":
                return "XES", "Event log"
            if tag == "definitions":
                return "BPMN", "Process model"
            if tag == "pnml":
                return "PNML", "Process model"
            if tag == "plans":
                return "XML", "Plan library"
        except Exception:  # noqa: BLE001
            pass
    if ext == ".csv":   # long-format state-transition log?
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                head = f.readline().lower()
            cols = {c.strip() for c in head.split(",")}
            if {"attribute", "value"} <= cols and "activity" not in cols:
                return "CSV", "State log"
        except OSError:
            pass
    return badge, kind


@dataclass
class Resource:
    path: str
    name: str
    kind: str
    badge: str
    added: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    origin: str = "uploaded"          # uploaded | output of <plugin>

    @property
    def ext(self) -> str:
        return os.path.splitext(self.path)[1].lower()

    @property
    def exists(self) -> bool:
        return os.path.exists(self.path)

    @property
    def size(self) -> int:
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0

    def added_text(self) -> str:
        try:
            return datetime.fromisoformat(self.added).strftime("%d/%m/%Y %I:%M:%S %p")
        except ValueError:
            return self.added


def human_size(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def keep_between_sessions() -> bool:
    """Settings ⚙ → 'Keep my resources in the workspace between sessions' (off by default)."""
    try:
        with open(os.path.join(app_data_dir(), "settings.json"), encoding="utf-8") as f:
            return bool(json.load(f).get("keep_workspace", False))
    except (OSError, ValueError, AttributeError):
        return False


class Workspace:
    def __init__(self, index_path: str | None = None):
        self.index_path = index_path or os.path.join(app_data_dir(), "workspace.json")
        self.resources: list[Resource] = []
        self.output_dir = default_output_dir()
        self.load_warning = ""
        if keep_between_sessions():
            self.load()
        else:
            self._load_output_dir()     # start empty; only remember where outputs go

    # persistence -------------------------------------------------------
    def load(self):
        if not os.path.exists(self.index_path):
            return
        try:
            with open(self.index_path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("not a workspace file")
        except (OSError, ValueError) as e:
            # keep the damaged file for inspection and start with an empty workspace
            backup = f"{self.index_path}.damaged-{datetime.now():%Y%m%d-%H%M%S}"
            try:
                os.replace(self.index_path, backup)
                where = f"It was kept as {backup}."
            except OSError:
                where = ""
            self.load_warning = (f"The workspace list could not be read ({e.__class__.__name__}), so XPlaM started "
                                 f"with an empty workspace. Your files were not touched. {where}")
            return
        skipped = 0
        fields = set(Resource.__dataclass_fields__)
        for r in data.get("resources", []) or []:
            try:
                self.resources.append(Resource(**{k: v for k, v in r.items() if k in fields}))
            except (TypeError, AttributeError):
                skipped += 1
        if skipped:
            self.load_warning = f"{skipped} damaged workspace entr{'y was' if skipped == 1 else 'ies were'} skipped."
        out = data.get("output_dir")
        if out and os.path.isdir(out) and os.access(out, os.W_OK):
            self.output_dir = out

    def _load_output_dir(self):
        try:
            with open(self.index_path, encoding="utf-8") as f:
                out = (json.load(f) or {}).get("output_dir")
        except (OSError, ValueError, AttributeError):
            return
        if out and os.path.isdir(out) and os.access(out, os.W_OK):
            self.output_dir = out

    def save(self):
        tmp = self.index_path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.index_path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"resources": [asdict(r) for r in self.resources], "output_dir": self.output_dir}, f, indent=2)
            os.replace(tmp, self.index_path)
        except OSError as e:
            raise WorkspaceError(f"The workspace list could not be saved: {e.strerror or e}\n{self.index_path}",
                                 "Check that your user folder has free space. Your change is kept until XPlaM is closed.",
                                 self.index_path) from e

    # operations --------------------------------------------------------
    def get(self, rid: str) -> Resource | None:
        return next((r for r in self.resources if r.id == rid), None)

    def find_path(self, path: str) -> Resource | None:
        p = os.path.normcase(os.path.abspath(path))
        return next((r for r in self.resources if os.path.normcase(os.path.abspath(r.path)) == p), None)

    def upload(self, path: str, name: str | None = None, origin: str = "uploaded") -> Resource:
        if not path:
            raise WorkspaceError("No file was given.")
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.exists(path):
            raise WorkspaceError(f"The file does not exist:\n{path}", "", path)
        if os.path.isdir(path):
            raise WorkspaceError(f"Folders cannot be added, only files:\n{path}", "Open the folder and choose the files in it.", path)
        if not os.access(path, os.R_OK):
            raise WorkspaceError(f"You do not have permission to read this file:\n{path}", "", path)
        existing = self.find_path(path)
        if existing:
            return existing
        try:
            badge, kind = sniff_type(path)
        except Exception:  # noqa: BLE001 - an odd file is still added, as "Other"
            badge, kind = (os.path.splitext(path)[1][1:5].upper() or "FILE"), "Other"
        r = Resource(path=path, name=name or os.path.splitext(os.path.basename(path))[0],
                     kind=kind, badge=badge, origin=origin)
        self.resources.append(r)
        self.save()
        return r

    def remove(self, rid: str):
        """Take the resource off the workspace; the file stays on disk."""
        self.resources = [r for r in self.resources if r.id != rid]
        self.save()

    def delete(self, rid: str):
        """Remove the resource and delete its file from disk."""
        r = self.get(rid)
        if r and r.exists:
            try:
                os.remove(r.path)
            except PermissionError as e:
                raise WorkspaceError(f"“{r.name}” could not be deleted because the file is in use or protected:\n{r.path}",
                                     "Close it in any program that has it open (Excel, a browser…) and try again.",
                                     r.path) from e
            except IsADirectoryError as e:
                raise WorkspaceError(f"“{r.name}” points to a folder, which XPlaM does not delete.", "", r.path) from e
            except FileNotFoundError:
                pass
            except OSError as e:
                raise WorkspaceError(f"“{r.name}” could not be deleted: {e.strerror or e}", "", r.path) from e
        self.remove(rid)

    def rename(self, rid: str, name: str):
        r = self.get(rid)
        name = " ".join((name or "").split())[:200]
        if r and name:
            r.name = name
            self.save()

    def set_kind(self, rid: str, kind: str):
        r = self.get(rid)
        if r:
            r.kind = kind
            self.save()

    def export(self, rid: str, target: str):
        r = self.get(rid)
        if not r:
            return
        if not r.exists:
            raise WorkspaceError(f"The file for “{r.name}” no longer exists:\n{r.path}", "", r.path)
        if os.path.abspath(target) == os.path.abspath(r.path):
            raise WorkspaceError("The copy cannot replace the original file.", "Choose another name or folder.")
        try:
            shutil.copy2(r.path, target)
        except PermissionError as e:
            raise WorkspaceError(f"The copy could not be written to:\n{target}",
                                 "Choose a folder you can write to, and close the file if it is open.", target) from e
        except OSError as e:
            raise WorkspaceError(f"The copy could not be made: {e.strerror or e}", "", target) from e

    def of_kind(self, *kinds: str) -> list[Resource]:
        return [r for r in self.resources if r.kind in kinds]
