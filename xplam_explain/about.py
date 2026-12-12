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
"""Authorship, version, scientific basis and third-party notices of XPlaM 2.0 (one place for all of them)."""
from __future__ import annotations

NAME = "XPlaM 2.0"
VERSION = "2.0.0"
YEAR = 2026
AUTHOR = "Ahmad Alelaimat"
AFFILIATION = "SHEA"          # e.g. "Department of …, University of …" — shown in About and in reports when filled
EMAIL = "ahmad.alelaimat@shea.edu.au"            # shown in About when filled
WEBSITE = ""                # e.g. the GitHub or Zenodo page, once published
COPYRIGHT = f"© {YEAR} {AUTHOR}"

# Licence (AGPL-3.0-or-later). The About window shows these, as the AGPL requires.
LICENSE_SPDX = "AGPL-3.0-or-later"
LICENSE_NAME = "GNU Affero General Public License v3.0 or later"
LICENSE_URL = "https://www.gnu.org/licenses/agpl-3.0.html"
SOURCE_URL = "https://github.com/Alelaimat/XPlaM-2.0"           # the public source-code repository, e.g. "https://github.com/<user>/xplam"
LICENSE_NOTICE = ("XPlaM 2.0 is free software: you can redistribute it and/or modify it under the terms of the "
                  "GNU Affero General Public License as published by the Free Software Foundation, either "
                  "version 3 of the License, or (at your option) any later version.")
WARRANTY_NOTICE = ("This program comes with ABSOLUTELY NO WARRANTY; without even the implied warranty of "
                   "MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public "
                   "License for more details.")
DESCRIPTION = ("Explainable process models from event logs, process models and process descriptions "
               "(English and Arabic): every task is explained by its goal, its conditions and what it makes "
               "possible next.")

# The scientific basis of XPlaM 2.0
REFERENCES = [
    {
        "key": "alelaimat2023xplam",
        "text": "Alelaimat, A., Ghose, A. and Dam, H.K. (2023). XPlaM: A toolkit for automating the acquisition of "
                "BDI agent-based Digital Twins of organizations. Computers in Industry, 145, 103805. Elsevier.",
        "short": "Alelaimat, Ghose & Dam (2023), XPlaM toolkit, Computers in Industry 145:103805",
        "bibtex": """@article{alelaimat2023xplam,
  title={XPlaM: A toolkit for automating the acquisition of BDI agent-based Digital Twins of organizations},
  author={Alelaimat, Ahmad and Ghose, Aditya and Dam, Hoa Khanh},
  journal={Computers in Industry},
  volume={145},
  pages={103805},
  year={2023},
  publisher={Elsevier}
}""",
    },
    {
        "key": "alelaimat2023mining",
        "text": "Alelaimat, A., Ghose, A. and Dam, H.K. (2023). Mining and validating belief-based agent explanations. "
                "In International Workshop on Explainable, Transparent Autonomous Agents and Multi-Agent Systems "
                "(EXTRAAMAS), pp. 3–17. Springer.",
        "short": "Alelaimat, Ghose & Dam (2023), Mining and validating belief-based agent explanations, EXTRAAMAS",
        "bibtex": """@inproceedings{alelaimat2023mining,
  title={Mining and validating belief-based agent explanations},
  author={Alelaimat, Ahmad and Ghose, Aditya and Dam, Hoa Khanh},
  booktitle={International Workshop on Explainable, Transparent Autonomous Agents and Multi-Agent Systems},
  pages={3--17},
  year={2023},
  organization={Springer}
}""",
    },
    {
        "key": "alelaimat2025explainable",
        "text": "Alelaimat, A., Hussein, F. and Aljaafreh, A. (2025). Explainable Execution of Socio-Technical "
                "Processes. In 2025 IEEE International Conference on E-Business Engineering (ICEBE), pp. 138–143. IEEE.",
        "short": "Alelaimat, Hussein & Aljaafreh (2025), Explainable Execution of Socio-Technical Processes, IEEE ICEBE",
        "bibtex": """@inproceedings{alelaimat2025explainable,
  title={Explainable Execution of Socio-Technical Processes},
  author={Alelaimat, Ahmad and Hussein, Fairouz and Aljaafreh, Ali},
  booktitle={2025 IEEE International Conference on E-Business Engineering (ICEBE)},
  pages={138--143},
  year={2025},
  organization={IEEE}
}""",
    },
]
REF = {r["key"]: r for r in REFERENCES}

# Components XPlaM 2.0 is built with, and their licenses
THIRD_PARTY = [
    ("pm4py", "process mining (discovery, Petri nets, BPMN)", "AGPL-3.0", "https://github.com/process-intelligence-solutions/pm4py"),
    ("bpmn-js", "BPMN diagram viewer in the reports (the bpmn.io logo must stay visible)", "bpmn.io license",
     "https://bpmn.io/license/"),
    ("PySide6 / Qt", "desktop interface", "LGPL-3.0", "https://www.qt.io/qt-for-python"),
    ("pandas", "event-log handling", "BSD-3-Clause", "https://pandas.pydata.org"),
    ("NetworkX", "explainable execution graph", "BSD-3-Clause", "https://networkx.org"),
    ("lxml", "BPMN / PNML reading and writing", "BSD-3-Clause", "https://lxml.de"),
    ("PyYAML", "configuration files", "MIT", "https://pyyaml.org"),
    ("pypdf", "reading PDF documents", "BSD-3-Clause", "https://pypdf.readthedocs.io"),
]


def license_file():
    """The LICENSE file shipped with XPlaM (source folder or next to XPlaM.exe), or None."""
    import sys
    from pathlib import Path
    roots = [Path(sys.executable).resolve().parent] if getattr(sys, "frozen", False) else []
    roots.append(Path(__file__).resolve().parent.parent)
    for root in roots:
        for name in ("LICENSE", "LICENSE.txt"):
            if (root / name).is_file():
                return root / name
    return None


def credit_line() -> str:
    """One line for the foot of reports and files."""
    return f"Generated by {NAME} — {COPYRIGHT}" + (f", {AFFILIATION}" if AFFILIATION else "") + "."


def how_to_cite() -> str:
    return ("If you use XPlaM 2.0 in your work, please cite: " +
            "; ".join(REF[k]["short"] for k in ("alelaimat2025explainable", "alelaimat2023mining", "alelaimat2023xplam")))


def bibtex() -> str:
    return "\n\n".join(r["bibtex"] for r in REFERENCES) + "\n"


def generator() -> dict:
    """Stored in every JSON result."""
    return {"tool": NAME, "version": VERSION, "author": AUTHOR, "copyright": COPYRIGHT,
            "license": LICENSE_SPDX, "references": [r["text"] for r in REFERENCES]}
