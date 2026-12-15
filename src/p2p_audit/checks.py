"""Procure-to-pay audit tests. Each takes a normalised ledger and returns exceptions.

Ledger columns: supplier, directorate, purpose, date, amount, txn, redacted.
"""

from __future__ import annotations

import re
from itertools import combinations
from typing import Sequence

import math

import holidays
import pandas as pd
from rapidfuzz import fuzz


# Purposes paid per service user at standard tariffs (placements, allowances, care
# packages). Repeated identical amounts here are expected, so they are triaged
# separately from other spend.
CARE_KEYWORDS = (
    "CARE",
    "RESIDENTIAL",
    "NURSING",
    "FOSTER",
    "ALLOWANCE",
    "SEN ",
    "SEN-",
    "PLACEMENT",
    "SUPPORTED LIVING",
    "DIRECT PAYMENT",
    "OTHER EST",
    "EBD",
    "RESPITE",
    "SHARED LIVES",
    "INDEPENDENT UNITS",
    "LEAVING CARE",
    "SPECIAL GUARDIANSHIP",
    "ADOPTION",
    "SELF - FUNDING",
    "DEFERRED PAYMENT",
)


def is_care_purpose(purpose: str) -> bool:
    """True if the payment purpose looks like a per-client care or allowance line."""
    text = f" {str(purpose).upper()} "
    return any(k in text for k in CARE_KEYWORDS)


def _named(df: pd.DataFrame, min_amount: float = 0.0) -> pd.DataFrame:
    """Payments to identifiable suppliers (not redacted) at or above min_amount."""
    return df[(~df["redacted"]) & (df["amount"] >= min_amount)]


# --- duplicates ------------------------------------------------------------


def exact_duplicates(df: pd.DataFrame, min_amount: float = 250.0) -> pd.DataFrame:
    """Same supplier, amount and date paid on two or more different vouchers."""
    base = _named(df, min_amount)
    keys = ["supplier", "amount", "date"]
    vouchers = base.groupby(keys)["txn"].transform("nunique")
    hits = base[vouchers > 1].drop_duplicates(keys + ["txn"])
    return hits.sort_values(keys + ["txn"]).reset_index(drop=True)


def near_duplicates(
    df: pd.DataFrame, window_days: int = 7, min_amount: float = 1000.0
) -> pd.DataFrame:
    """Same supplier and amount on different vouchers, 1..window_days apart.

    Compares each payment with the next one for the same supplier and amount, so a
    weekly recurring payment yields one pair per interval rather than every pair.
    """
    base = _named(df, min_amount).drop_duplicates(["supplier", "amount", "date", "txn"])
    base = base.sort_values(["supplier", "amount", "date"])
    nxt = base.groupby(["supplier", "amount"]).shift(-1)
    pairs = pd.DataFrame(
        {
            "supplier": base["supplier"],
            "amount": base["amount"],
            "date_a": base["date"],
            "txn_a": base["txn"],
            "date_b": nxt["date"],
            "txn_b": nxt["txn"],
            "directorate": base["directorate"],
            "purpose": base["purpose"],
        }
    ).dropna(subset=["date_b"])
    pairs["days_apart"] = (pairs["date_b"] - pairs["date_a"]).dt.days
    keep = (pairs["days_apart"].between(1, window_days)) & (pairs["txn_a"] != pairs["txn_b"])
    return pairs[keep].reset_index(drop=True)


def _invoice_core(invoice: str) -> str:
    """Normalise an invoice number: alphanumerics only, drop alpha prefix and leading zeros."""
    text = re.sub(r"[^A-Z0-9]", "", str(invoice).upper())
    core = text.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ").lstrip("0")
    return core or text


def fuzzy_invoice_duplicates(
    df: pd.DataFrame, invoice_col: str, min_score: float = 90.0
) -> pd.DataFrame:
    """Same supplier and amount where normalised invoice numbers are near-identical."""
    if invoice_col not in df.columns:
        raise KeyError(f"Ledger has no invoice column '{invoice_col}'")
    rows = []
    for (supplier, amount), grp in _named(df).groupby(["supplier", "amount"]):
        records = grp[[invoice_col, "txn", "date"]].to_dict("records")
        for a, b in combinations(records, 2):
            score = fuzz.ratio(_invoice_core(a[invoice_col]), _invoice_core(b[invoice_col]))
            if score >= min_score:
                rows.append(
                    {
                        "supplier": supplier,
                        "amount": amount,
                        "invoice_a": a[invoice_col],
                        "invoice_b": b[invoice_col],
                        "txn_a": a["txn"],
                        "txn_b": b["txn"],
                        "score": score,
                    }
                )
    return pd.DataFrame(rows)


def fuzzy_supplier_duplicates(
    df: pd.DataFrame, min_score: float = 90.0, min_amount: float = 250.0
) -> pd.DataFrame:
    """Same amount and date paid to suppliers whose names are near-identical.

    Stand-in for fuzzy invoice matching when the data has no invoice number:
    catches the same invoice paid to duplicate supplier master records.
    """
    base = _named(df, min_amount).drop_duplicates(["supplier", "amount", "date", "txn"])
    rows = []
    for (date, amount), grp in base.groupby(["date", "amount"]):
        names = grp["supplier"].unique()
        for a, b in combinations(sorted(names), 2):
            score = fuzz.token_sort_ratio(a, b)
            if score >= min_score:
                rows.append(
                    {
                        "date": date,
                        "amount": amount,
                        "supplier_a": a,
                        "supplier_b": b,
                        "score": round(score, 1),
                    }
                )
    return pd.DataFrame(rows)


# --- thresholds ------------------------------------------------------------


def split_payments(
    df: pd.DataFrame,
    thresholds: Sequence[float],
    window_days: int = 7,
    lower_frac: float = 0.5,
) -> pd.DataFrame:
    """Clusters of 2+ payments to one supplier, each in [lower_frac*T, T),
    within window_days of the first, that together reach the threshold T."""
    rows = []
    for threshold in thresholds:
        band = _named(df)
        band = band[(band["amount"] >= lower_frac * threshold) & (band["amount"] < threshold)]
        for supplier, grp in band.sort_values("date").groupby("supplier"):
            rows.extend(_clusters(supplier, grp, threshold, window_days))
    return pd.DataFrame(rows)


def _clusters(supplier: str, grp: pd.DataFrame, threshold: float, window_days: int) -> list:
    dates, amounts, txns = grp["date"].tolist(), grp["amount"].tolist(), grp["txn"].tolist()
    purposes = grp["purpose"].tolist()
    found, i = [], 0
    while i < len(dates):
        end = dates[i] + pd.Timedelta(days=window_days)
        j = i
        while j + 1 < len(dates) and dates[j + 1] <= end:
            j += 1
        combined = sum(amounts[i : j + 1])
        if j > i and combined >= threshold:
            found.append(
                {
                    "supplier": supplier,
                    "threshold": threshold,
                    "first_date": dates[i],
                    "last_date": dates[j],
                    "n_payments": j - i + 1,
                    "combined": round(combined, 2),
                    "max_single": max(amounts[i : j + 1]),
                    "purpose": max(set(purposes[i : j + 1]), key=purposes[i : j + 1].count),
                    "txns": ",".join(sorted(set(txns[i : j + 1]))),
                }
            )
            i = j + 1
        else:
            i += 1
    return found


def threshold_clustering(
    df: pd.DataFrame, thresholds: Sequence[float], band: float = 0.1
) -> pd.DataFrame:
    """Count payments just below vs just above each threshold (± band).

    expected_ratio is the below:above ratio implied by a smooth 1/x density, a
    neutral baseline; a materially higher observed ratio suggests clustering.
    """
    amounts = df["amount"]
    rows = []
    for t in thresholds:
        below = int(((amounts >= t * (1 - band)) & (amounts < t)).sum())
        above = int(((amounts >= t) & (amounts < t * (1 + band))).sum())
        expected = math.log(1 / (1 - band)) / math.log(1 + band)
        rows.append(
            {
                "threshold": t,
                "just_below": below,
                "just_above": above,
                "ratio_below_to_above": round(below / above, 2) if above else None,
                "expected_ratio": round(expected, 4),
            }
        )
    return pd.DataFrame(rows)


# --- calendar, round sums, concentration -------------------------------------


def weekend_holiday_payments(df: pd.DataFrame) -> pd.DataFrame:
    """Payments dated on a Saturday, Sunday or an England & Wales bank holiday."""
    years = sorted(df["date"].dt.year.unique().tolist())
    bank_hols = holidays.UK(subdiv="ENG", years=years)

    def reason(day: pd.Timestamp) -> str | None:
        if day.weekday() == 5:
            return "Saturday"
        if day.weekday() == 6:
            return "Sunday"
        return bank_hols.get(day.date())

    out = df.assign(reason=df["date"].map(reason))
    return out.dropna(subset=["reason"]).reset_index(drop=True)


def round_amounts(
    df: pd.DataFrame, min_amount: float = 1000.0, multiple: float = 1000.0
) -> pd.DataFrame:
    """Positive payments of at least min_amount that are exact multiples of `multiple`."""
    hits = df[(df["amount"] >= min_amount) & ((df["amount"] % multiple).abs() < 1e-9)]
    return hits.reset_index(drop=True)


def vendor_concentration(df: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Net spend share by named supplier (positive totals only) and the HHI (0..1)."""
    spend = _named(df, min_amount=float("-inf")).groupby("supplier")["amount"].sum()
    spend = spend[spend > 0].sort_values(ascending=False)
    share = spend / spend.sum()
    table = pd.DataFrame(
        {
            "supplier": spend.index,
            "spend": spend.values,
            "share": share.values,
            "cum_share": share.cumsum().values,
        }
    )
    return table, float((share**2).sum())
