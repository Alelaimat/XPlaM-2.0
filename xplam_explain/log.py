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
"""Load the event log (and an optional state-transition log) and work out, for
every event, the state of the world just before and just after it ran."""
from __future__ import annotations

import os

import pandas as pd
import pm4py

from .errors import LogError, check_input_file

CASE, ACT, TS = "case:concept:name", "concept:name", "time:timestamp"
CORE = {CASE, ACT, TS, "lifecycle:transition", "org:resource", "@@index", "@@case_index"}


ALIASES = {
    "case": ["case_id", "case id", "caseid", "case", "case:concept:name", "trace", "trace_id", "process instance", "instance"],
    "activity": ["activity", "concept:name", "activity name", "activity_name", "event", "event name", "task", "action", "step"],
    "timestamp": ["timestamp", "time:timestamp", "time", "date", "datetime", "complete timestamp", "end time", "end_time",
                  "start time", "start_time", "event time"],
}


def _read_csv(path: str, sep: str | None, what: str) -> pd.DataFrame:
    import csv
    last = None
    for enc in ("utf-8-sig", "cp1256", "latin-1"):
        try:
            with open(path, encoding=enc) as f:
                sample = f.read(65536)
            use_sep = sep
            if not use_sep:
                try:
                    use_sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
                except csv.Error:
                    use_sep = ","
            df = pd.read_csv(path, sep=use_sep, encoding=enc, skipinitialspace=True)
            df.columns = [str(c).strip() for c in df.columns]
            return df
        except UnicodeDecodeError as e:
            last = e
            continue
        except pd.errors.EmptyDataError as e:
            raise LogError(f"The {what} has no rows:\n{path}", "Choose a CSV file with a header line and data.", path) from e
        except pd.errors.ParserError as e:
            raise LogError(f"The {what} could not be read as CSV:\n{path}\n{str(e).splitlines()[0]}",
                           "Check the separator (comma or semicolon; set 'columns: {separator: \";\"}' in the "
                           "configuration) and that every row has the same number of columns.", path) from e
    raise LogError(f"The {what} is not in a text encoding that could be read:\n{path}",
                   "Save it as UTF-8 CSV and try again.", path) from last


def _find_column(df, wanted: str, role: str) -> str | None:
    if wanted in df.columns:
        return wanted
    lower = {c.lower().strip(): c for c in df.columns}
    for name in [wanted.lower()] + ALIASES[role]:
        if name in lower:
            return lower[name]
    return None


def load_event_log(path: str, columns: dict | None = None) -> pd.DataFrame:
    path = check_input_file(path, "event log", (".csv", ".xes", ".gz"), max_mb=2048)
    columns = columns or {}
    ext = os.path.splitext(path)[1].lower()
    warnings_: list[str] = []
    if ext in (".xes", ".gz"):
        try:
            df = pm4py.convert_to_dataframe(pm4py.read_xes(path))
        except MemoryError:
            raise
        except Exception as e:  # noqa: BLE001 - pm4py raises many kinds
            raise LogError(f"The XES event log could not be read:\n{path}\n({e.__class__.__name__}: {str(e)[:200]})",
                           "The file may be damaged or not a real XES file. Re-export it, or use a CSV log.", path) from e
    else:
        df = _read_csv(path, columns.get("separator"), "event log")
        found = {}
        for role in ("case", "activity", "timestamp"):
            col = _find_column(df, columns.get(role, {"case": "case_id", "activity": "activity",
                                                      "timestamp": "timestamp"}[role]), role)
            if col is None:
                shown = ", ".join(map(str, list(df.columns)[:15])) + (" …" if len(df.columns) > 15 else "")
                raise LogError(f"The event log has no {role} column (looked for '{columns.get(role, role)}').\n"
                               f"Its columns are: {shown}",
                               f"Tell XPlaM which column holds the {role}: in the configuration add\n"
                               f"columns: {{case: <column>, activity: <column>, timestamp: <column>}}", path)
            found[role] = col
        if len(set(found.values())) < 3:
            raise LogError("The same column was matched for more than one of case, activity and timestamp.",
                           "Set 'columns' in the configuration explicitly.", path)
        df = df.drop(columns=[c for c in (CASE, ACT, TS) if c in df.columns and c not in found.values()])
        df = df.rename(columns={found["case"]: CASE, found["activity"]: ACT, found["timestamp"]: TS})
    missing = {CASE, ACT, TS} - set(df.columns)
    if missing:
        raise LogError(f"The event log has no {', '.join(sorted(missing))} information.",
                       "Each event needs a case id, an activity name and a timestamp.", path)
    if "lifecycle:transition" in df.columns:
        lc = df["lifecycle:transition"].astype(str).str.lower()
        if (lc == "complete").any():
            df = df[lc == "complete"]
    n0 = len(df)
    df = df.dropna(subset=[CASE, ACT])
    df[ACT] = df[ACT].astype(str).str.strip()
    df = df[df[ACT] != ""]
    if len(df) < n0:
        warnings_.append(f"{n0 - len(df)} events without a case id or activity name were ignored.")
    df[TS] = _parse_times(df[TS], path, "event log")
    bad = df[TS].isna().sum()
    if bad:
        warnings_.append(f"{bad} events with an unreadable timestamp were ignored.")
        df = df[df[TS].notna()]
    if df.empty:
        raise LogError(f"The event log has no usable events:\n{path}",
                       "Check that the case, activity and timestamp columns are filled in.", path)
    df[CASE] = df[CASE].astype(str)
    df = df.sort_values([CASE, TS], kind="stable").reset_index(drop=True)
    df.attrs["warnings"] = warnings_
    return df


def _parse_times(col: pd.Series, path: str, what: str) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(col):
        out = col
        if getattr(out.dt, "tz", None) is None:
            out = out.dt.tz_localize("UTC")
        return out
    try:
        out = pd.to_datetime(col, utc=True, format="mixed", errors="coerce")
    except (ValueError, TypeError):
        out = pd.to_datetime(col, utc=True, errors="coerce")
    if out.notna().sum() == 0:
        example = str(col.dropna().iloc[0]) if col.notna().any() else "(empty)"
        raise LogError(f"No timestamp in the {what} could be read (for example: {example!r}).",
                       "Use a date-time format such as 2026-01-31 14:05:00 or 31/01/2026 14:05.", path)
    return out


def load_state_log(path: str, columns: dict | None = None) -> pd.DataFrame:
    """Long format: one row per state change (case, timestamp, attribute, value)."""
    path = check_input_file(path, "state log", (".csv",), max_mb=2048)
    columns = columns or {}
    df = _read_csv(path, columns.get("separator"), "state log")
    lower = {c.lower(): c for c in df.columns}
    ren = {}
    for role, default, alias in (("case", "case_id", ALIASES["case"]), ("timestamp", "timestamp", ALIASES["timestamp"]),
                                 ("attribute", "attribute", ["attribute", "attr", "variable", "key", "object attribute"]),
                                 ("value", "value", ["value", "new value", "new_value", "val"])):
        want = columns.get(role, default)
        col = want if want in df.columns else next((lower[a] for a in [want.lower()] + alias if a in lower), None)
        if col is None:
            raise LogError(f"The state log has no '{want}' column. Its columns are: {', '.join(map(str, df.columns))}",
                           "A state log needs the columns case_id, timestamp, attribute and value "
                           "(one row per change), or set 'state_columns' in the configuration.", path)
        ren[col] = {"case": CASE, "timestamp": TS}.get(role, role)
    df = df.rename(columns=ren)
    df = df.dropna(subset=[CASE, "attribute"])
    df[TS] = _parse_times(df[TS], path, "state log")
    df = df[df[TS].notna()]
    df[CASE] = df[CASE].astype(str)
    return df


def _coerce(series: pd.Series) -> pd.Series:
    s = series.copy()
    lower = s.astype(str).str.strip().str.lower()
    if lower.dropna().isin(["true", "false", "nan", "none", ""]).all():
        return lower.map({"true": True, "false": False})
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().sum() == s.notna().sum() and s.notna().any():
        return num
    return s


def build_states(events: pd.DataFrame, state_attributes: list[str] | None,
                 state_log: pd.DataFrame | None, ignore: list[str] | None = None):
    """Return (before, after) DataFrames aligned with `events`' index.

    * Event attributes are read as the state *after* the event (a snapshot);
      values carry forward within a case until changed.
    * A separate state-transition log is merged on time: changes at or before an
      event's timestamp count as 'after', strictly earlier ones as 'before'.
    """
    ignore = set(ignore or [])
    if state_attributes is None:
        # automatic: every extra column that looks like process state (not who did it, not ids/amounts)
        limit = max(30, int(0.05 * len(events)))
        state_attributes = [c for c in events.columns
                            if c not in CORE and c not in ignore and not c.startswith("case:")
                            and not any(k in c.lower() for k in ("resource", "org:", "user", "lifecycle", "concept:instance"))
                            and events[c].nunique(dropna=True) <= limit]
    after = events[[CASE] + state_attributes].copy()
    for c in state_attributes:
        after[c] = _coerce(after[c])
    after[state_attributes] = after.groupby(CASE)[state_attributes].ffill()

    if state_log is not None and len(state_log):
        wide = state_log.pivot_table(index=[CASE, TS], columns="attribute", values="value",
                                     aggfunc="last").reset_index()
        attrs = [c for c in wide.columns if c not in (CASE, TS)]
        for c in attrs:
            wide[c] = _coerce(wide[c])
        wide = wide.sort_values(TS)
        wide[attrs] = wide.groupby(CASE)[attrs].ffill()
        ev = events[[CASE, TS]].reset_index().sort_values(TS)
        merged_after = pd.merge_asof(ev, wide, on=TS, by=CASE, direction="backward",
                                     allow_exact_matches=True).set_index("index").sort_index()
        merged_before = pd.merge_asof(ev, wide, on=TS, by=CASE, direction="backward",
                                      allow_exact_matches=False).set_index("index").sort_index()
        for c in attrs:
            if c in after.columns:
                after[c] = after[c].combine_first(merged_after[c])
            else:
                after[c] = merged_after[c]
        state_attributes = state_attributes + [a for a in attrs if a not in state_attributes]
        before_from_log = merged_before[attrs]
    else:
        before_from_log = None

    before = after.groupby(CASE)[state_attributes].shift(1)
    if before_from_log is not None:
        for c in before_from_log.columns:
            before[c] = before_from_log[c].combine_first(before[c])
    return before[state_attributes], after[state_attributes], state_attributes
