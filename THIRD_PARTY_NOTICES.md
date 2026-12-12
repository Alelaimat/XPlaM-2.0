# Third-party notices

XPlaM 2.0 — Copyright © 2026 Ahmad Alelaimat. Licensed under the GNU Affero General Public License v3.0 or later (see `LICENSE`).

XPlaM 2.0 includes or depends on the third-party components listed below. Each component remains under its own licence. The full licence texts referred to here are provided in the `licenses/` folder.

| Component | Used for | Licence | Project page |
|---|---|---|---|
| pm4py | Process mining: discovery, Petri nets, BPMN | AGPL-3.0 | https://github.com/process-intelligence-solutions/pm4py |
| PySide6 / Qt for Python (incl. Shiboken6 and Qt libraries) | Desktop interface | LGPL-3.0 (`licenses/LGPL-3.0.txt`, which supplements `licenses/GPL-3.0.txt`) | https://www.qt.io/qt-for-python |
| bpmn-js | Interactive BPMN viewer | bpmn.io licence (`licenses/bpmn-js.txt`) | https://bpmn.io/license/ |
| pandas | Event-log handling | BSD-3-Clause | https://pandas.pydata.org |
| NetworkX | Explainable execution graph | BSD-3-Clause | https://networkx.org |
| lxml | BPMN and PNML reading and writing | BSD-3-Clause | https://lxml.de |
| PyYAML | Configuration files | MIT | https://pyyaml.org |
| pypdf | Reading PDF documents | BSD-3-Clause | https://pypdf.readthedocs.io |
| PyInstaller (bootloader, stand-alone build only) | Packaging `XPlaM.exe` | GPL-2.0-or-later with the PyInstaller bootloader exception | https://pyinstaller.org |

The stand-alone build also contains the Python runtime (Python Software Foundation License) and the libraries that the components above depend on, such as NumPy and SciPy, each under its own licence.

## bpmn.io logo

The bpmn.io licence requires that the bpmn.io logo shown in the BPMN viewer stays visible. Do not hide or remove it.

## Qt / PySide6 (LGPL-3.0)

XPlaM uses PySide6 and the Qt libraries unmodified, as separate dynamic libraries. In the stand-alone build they are located in the `_internal\PySide6` folder next to `XPlaM.exe`. You may replace them with another compatible version of PySide6 / Qt. The source code of Qt and PySide6 is available from https://download.qt.io and https://code.qt.io.
