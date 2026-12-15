"""Load and normalise Rochdale Borough Council 'Council Spending' CSV files."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd

REDACTED_PREFIX = "REDACTED"
COLUMN_MAP = {
    "DIRECTORATE": "directorate",
    "SUPPLIER NAME": "supplier",
    "DATE PAID": "date",
    "AMOUNT (£)": "amount",
    "PURPOSE": "purpose",
    "TRANSACTION No.": "txn",
}


def parse_amount(raw: str) -> float:
    """Parse '1,234.50' or bracketed credits like '(149.99)' into a float."""
    text = str(raw).strip().replace(",", "").replace("£", "")
    if text.startswith("(") and text.endswith(")"):
        return -float(text[1:-1])
    return float(text)


def normalise(raw: pd.DataFrame) -> pd.DataFrame:
    """Return a tidy ledger: supplier, directorate, purpose, date, amount, txn, redacted."""
    df = raw.rename(columns=lambda c: c.strip()).rename(columns=COLUMN_MAP)
    missing = set(COLUMN_MAP.values()) - set(df.columns)
    if missing:
        raise ValueError(f"Input is missing expected columns: {sorted(missing)}")
    out = df[list(COLUMN_MAP.values())].copy()
    for col in ("supplier", "directorate", "purpose", "txn"):
        out[col] = out[col].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
    out["amount"] = out["amount"].map(parse_amount)
    out["date"] = pd.to_datetime(out["date"].str.strip(), format="%d-%b-%y")
    out["redacted"] = out["supplier"].str.upper().str.startswith(REDACTED_PREFIX)
    return out.reset_index(drop=True)


def load_payments(paths: Iterable[Path | str]) -> pd.DataFrame:
    """Read the monthly CSVs (Windows-1252 encoded) and return one normalised ledger."""
    frames = []
    for path in paths:
        raw = pd.read_csv(path, encoding="cp1252", dtype=str)
        frame = normalise(raw)
        frame["source_file"] = Path(path).name
        frames.append(frame)
    if not frames:
        raise FileNotFoundError("No input files supplied")
    return pd.concat(frames, ignore_index=True)
