"""Read the user's file, and guess which column is the time, the group and the answer."""

from __future__ import annotations

import io
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

MAX_COLUMNS = 100


class DataError(ValueError):
    """A problem the user can fix. The message is shown as it is."""


EMPTY = ["", "NA", "N/A", "n/a", "#N/A", "NaN", "nan", "null", "NULL", "<NA>", "#NA", "?"]
POSITIVE = {"1", "yes", "true", "y", "t", "positive", "fraud", "default", "churn", "malignant", "approved"}
TARGET_NAME = re.compile(
    r"target|label|^y$|churn|default|fraud|got_|^is_|left_|price|sales?$|rentals|diagnosis|approved|outcome|survived",
    re.I,
)
ID_NAME = re.compile(r"(^|[_ ])(id|uuid|guid|index|row|key|number|no)$", re.I)


def read_table(name: str, raw: bytes, least: int = 200) -> pd.DataFrame:
    """CSV, Excel or Parquet to a clean DataFrame: numbers, dates, or text with None for empty."""
    if not raw.strip():
        raise DataError("The file is empty.")
    ext = Path(name).suffix.lower()
    try:
        if ext in {".parquet", ".pq"}:
            df = pd.read_parquet(io.BytesIO(raw))
        elif ext in {".xlsx", ".xlsm"}:
            df = pd.read_excel(io.BytesIO(raw), keep_default_na=False, na_values=EMPTY)
        elif ext in {".csv", ".tsv", ".txt", ""}:
            df = _read_text(raw)
        else:
            raise DataError(f"Files of type {ext} are not supported. Use CSV, Excel (.xlsx) or Parquet.")
    except DataError:
        raise
    except Exception as e:
        raise DataError("This file could not be read. Open it, save it again and retry.") from e
    return _tidy(df, least)


def _read_text(raw: bytes) -> pd.DataFrame:
    if b"\x00" in raw[:4096]:
        raise DataError("This does not look like a CSV file. Export your table as CSV and try again.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    header = re.sub(r'"[^"]*"', "", text.split("\n", 1)[0])
    sep = max(",;\t|", key=header.count)
    try:
        return pd.read_csv(io.StringIO(text), sep=sep, low_memory=False, keep_default_na=False, na_values=EMPTY)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as e:
        raise DataError("The rows do not line up with the header. Check for missing quotes or commas.") from e


def _tidy(df: pd.DataFrame, least: int) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() or f"column_{i + 1}" for i, c in enumerate(df.columns)]
    dup = df.columns[df.columns.duplicated()]
    if len(dup):
        raise DataError(f"Two columns have the same name: {dup[0]}. Rename one of them.")
    df = df.dropna(axis=1, how="all").dropna(axis=0, how="all").reset_index(drop=True)
    if df.shape[1] < 2:
        raise DataError("The file needs at least two columns.")
    if df.shape[1] > MAX_COLUMNS:
        raise DataError(f"The file has {df.shape[1]} columns. The limit is {MAX_COLUMNS}.")
    if len(df) < least:
        raise DataError(f"The file has {len(df)} row{'' if len(df) == 1 else 's'}. At least {least} are needed.")
    for c in df.columns:
        s = df[c]
        if isinstance(s.dtype, pd.DatetimeTZDtype):
            df[c] = s.dt.tz_convert("UTC").dt.tz_localize(None)
        elif pd.api.types.is_bool_dtype(s):
            df[c] = s.map({True: "True", False: "False"}).astype(object).where(s.notna(), None)
        elif pd.api.types.is_numeric_dtype(s):
            df[c] = pd.to_numeric(s).astype("float64").replace([np.inf, -np.inf], np.nan)
        elif not pd.api.types.is_datetime64_any_dtype(s):
            text = s.astype(object).where(s.notna(), None)
            df[c] = text.map(lambda x: x if x is None else str(x).strip() or None).astype(object)
    return df


def is_number(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s)


def to_time(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(s, errors="coerce", format="mixed", utc=True).dt.tz_localize(None)


def is_time(s: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(s):
        return True
    if is_number(s):
        return False
    v = s.dropna().head(300)
    shape = r"\d{1,4}[-/. ]\w{1,9}[-/. ]\d{1,4}"
    return len(v) > 0 and bool(v.str.contains(shape, regex=True).mean() > 0.9) and bool(to_time(v).notna().mean() > 0.95)


def _usable(name: str, s: pd.Series, n: int, when: bool) -> tuple[bool, str]:
    """Can people and models learn something from this column?"""
    filled = int(s.notna().sum())
    if n < 2:
        return False, "Only one value"
    if when:
        return False, "A date"
    if is_number(s):
        return (False, "Looks like a row number") if ID_NAME.search(name) and n > 0.95 * filled else (True, "")
    if n > 50 and (n > 0.5 * filled or s.dropna().str.len().mean() > 60):
        return False, "Looks like an ID or free text"
    return True, ""


def show(v: object) -> str:
    """A value the way a person would write it."""
    if isinstance(v, pd.Timestamp):
        return str(v.date())
    if isinstance(v, (int, float, np.number)):
        v = float(v)
        if v.is_integer() and abs(v) < 1e12:
            return f"{int(v):,}" if abs(v) >= 10_000 else str(int(v))
        if abs(v) >= 1000:
            return f"{v:,.0f}" if abs(v) >= 10_000 else f"{v:.0f}"
        return f"{v:.3g}" if v == 0 or abs(v) >= 0.001 else f"{v:.6f}".rstrip("0")
    return str(v)


def guess_columns(df: pd.DataFrame) -> dict:
    """What the machine shows after a file was dropped: every column, and a first guess for its role."""
    cols = []
    for c in df.columns:
        s, n = df[c], int(df[c].nunique())
        when = is_time(s)
        use, why = _usable(c, s, n, when)
        share = n / max(int(s.notna().sum()), 1)
        whole = is_number(s) and bool((s.dropna() % 1 == 0).all())
        cols.append(
            {
                "name": c,
                "kind": "date" if when else "number" if is_number(s) else "text",
                "unique": n,
                "time": when or (is_number(s) and n >= 10),
                "group": not when and n >= 6 and share <= 0.5 and (not is_number(s) or whole),
                "target": not when and ((is_number(s) and n > 20) or 2 <= n <= 20),
                "values": [show(v) for v in s.value_counts().index[:20]] if 2 <= n <= 20 and not when else [],
                "use": use,
                "why": why,
            }
        )
    time = next((c["name"] for c in cols if c["kind"] == "date"), None) or next(
        (c["name"] for c in cols if c["time"] and re.search(r"time|day|date|year|month|week|hour", c["name"], re.I)), None
    )
    target = next((c["name"] for c in cols if c["target"] and TARGET_NAME.search(c["name"]) and c["name"] != time), None)
    able = [c for c in cols if c["group"] and c["name"] not in (time, target)]
    named = [
        c
        for c in able
        if re.search(r"(^|_| )id$|group|subject|patient|customer|company|user|store|shop|machine", c["name"], re.I)
    ]
    text = [c for c in able if c["kind"] == "text"]
    first = named or sorted(text, key=lambda c: -c["unique"])
    return {"rows": len(df), "columns": cols, "time": time, "target": target, "group": first[0]["name"] if first else None}


def with_time(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Turn a text column into real dates."""
    if name in df and not is_number(df[name]):
        df = df.assign(**{name: to_time(df[name])})
    return df
