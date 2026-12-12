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
"""Error types with plain-language messages and hints.

Every error a user can cause (a missing file, a log with the wrong columns, a broken
configuration…) is raised as an XPlaMError with a short message and a hint on how to
fix it. `friendly()` turns any other exception into the same shape, so the command
line and the desktop app can always show something useful instead of a traceback.
"""
from __future__ import annotations

import os


class XPlaMError(Exception):
    """An error the user can act on."""
    title = "Something went wrong"

    def __init__(self, message: str, hint: str = "", path: str | None = None):
        super().__init__(message)
        self.message, self.hint, self.path = message, hint, path

    def __str__(self):
        return self.message + (f"\n\nHint: {self.hint}" if self.hint else "")


class InputFileError(XPlaMError):
    title = "Cannot read the input file"


class ConfigError(XPlaMError):
    title = "Problem in the configuration"


class LogError(XPlaMError):
    title = "Problem with the event log"


class ModelError(XPlaMError):
    title = "Problem with the process model"


class TextError(XPlaMError):
    title = "Problem with the text"


class AIError(XPlaMError):
    title = "Problem with the AI reader"


class OutputError(XPlaMError):
    title = "Cannot write the results"


class WorkspaceError(XPlaMError):
    title = "Workspace problem"


def check_input_file(path: str | None, what: str, exts: tuple | None = None, max_mb: float | None = None) -> str:
    """Make sure an input file exists, is a readable non-empty file and has an expected extension."""
    if not path:
        raise InputFileError(f"No {what} was given.", f"Choose a {what} file.")
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.exists(path):
        raise InputFileError(f"The {what} file does not exist:\n{path}",
                             "Check the path. If the file was moved or renamed, add it again.", path)
    if os.path.isdir(path):
        raise InputFileError(f"The {what} path is a folder, not a file:\n{path}", f"Choose the {what} file itself.", path)
    if not os.access(path, os.R_OK):
        raise InputFileError(f"You do not have permission to read the {what} file:\n{path}",
                             "Check the file's permissions, or copy it to a folder you own.", path)
    size = os.path.getsize(path)
    if size == 0:
        raise InputFileError(f"The {what} file is empty:\n{path}", "Choose a file that has content.", path)
    if max_mb and size > max_mb * 1024 * 1024:
        raise InputFileError(f"The {what} file is very large ({size / 1048576:.0f} MB):\n{path}",
                             f"Files up to {max_mb:.0f} MB are supported. Split or filter it first.", path)
    if exts:
        ext = os.path.splitext(path)[1].lower()
        if path.lower().endswith(".xes.gz"):
            ext = ".gz"
        if ext not in exts:
            raise InputFileError(f"The {what} must be one of {', '.join(exts)}, but this file is '{ext or 'without extension'}':\n{path}",
                                 "Convert it to a supported format, or choose another file.", path)
    return path


def ensure_output_dir(path: str) -> str:
    """Create the output folder if needed and check that it can be written to."""
    path = os.path.abspath(os.path.expanduser(path))
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".xplam_write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
    except PermissionError as e:
        raise OutputError(f"You do not have permission to write to this folder:\n{path}",
                          "Choose another output folder (for example in Documents).", path) from e
    except OSError as e:
        raise OutputError(f"The output folder cannot be used:\n{path}\n({e.strerror or e})",
                          "Check that the drive is connected and has free space, or choose another folder.", path) from e
    return path


def friendly(exc: BaseException) -> tuple[str, str, str]:
    """(title, message, hint) for any exception."""
    if isinstance(exc, XPlaMError):
        return exc.title, exc.message, exc.hint
    name = exc.__class__.__name__
    fn = getattr(exc, "filename", None)
    where = f"\n{fn}" if fn else ""
    if isinstance(exc, FileNotFoundError):
        return "File not found", f"A file could not be found.{where}", "Check that the file still exists and has not been moved."
    if isinstance(exc, PermissionError):
        return ("Permission denied", f"The file or folder could not be accessed.{where}",
                "Close the file if it is open in another program (e.g. Excel), or check its permissions.")
    if isinstance(exc, IsADirectoryError):
        return "Folder instead of file", f"A folder was given where a file was expected.{where}", "Choose a file."
    if isinstance(exc, UnicodeError):
        return ("Text encoding problem", "The file is not in a text encoding that could be read.",
                "Save the file as UTF-8 (in Notepad: File > Save as > Encoding: UTF-8) and try again.")
    if isinstance(exc, MemoryError):
        return ("Not enough memory", "The computer ran out of memory while processing the data.",
                "Close other programs, or filter the event log to fewer cases first.")
    if isinstance(exc, KeyboardInterrupt):
        return "Stopped", "The run was stopped.", ""
    if "yaml" in type(exc).__module__:
        mark = getattr(exc, "problem_mark", None)
        at = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
        return ("Configuration is not valid YAML", f"The configuration file could not be read{at}:\n{exc}",
                "Check the indentation (spaces, not tabs) and that every 'key: value' has a space after the colon.")
    if name == "XMLSyntaxError":
        return ("File is not valid XML", f"The file could not be read as XML:\n{exc}",
                "The file may be damaged or not really XML/BPMN/PNML/XES. Re-export it from the tool that made it.")
    if name in ("ParserError", "EmptyDataError") and "pandas" in type(exc).__module__:
        return ("CSV file could not be read", f"The CSV file could not be parsed:\n{exc}",
                "Check the separator (comma or semicolon) and that every row has the same number of columns.")
    if name == "BadZipFile":
        return ("Damaged file", "The file is not a valid .docx/.gz archive.", "Open it in its program and save it again.")
    if isinstance(exc, OSError):
        return ("File system error", f"{exc.strerror or exc}{where}",
                "Check that the drive is available and has free space.")
    return ("Unexpected error", f"{name}: {exc}",
            "This looks like a bug. Please report it with the details shown below.")


def describe(exc: BaseException) -> str:
    title, msg, hint = friendly(exc)
    return f"{title}: {msg}" + (f"\nHint: {hint}" if hint else "")
