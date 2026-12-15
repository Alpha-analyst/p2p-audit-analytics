"""Benford's law first-digit and first-two-digit tests (Nigrini MAD conformity)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

# Nigrini (2012), Forensic Analytics, MAD conformity ranges.
MAD_LIMITS = {
    1: [
        (0.006, "Close conformity"),
        (0.012, "Acceptable conformity"),
        (0.015, "Marginally acceptable conformity"),
    ],
    2: [
        (0.0012, "Close conformity"),
        (0.0018, "Acceptable conformity"),
        (0.0022, "Marginally acceptable conformity"),
    ],
}


def expected(digits: int = 1) -> pd.Series:
    """Benford probability for each leading 1- or 2-digit value."""
    lo, hi = 10 ** (digits - 1), 10**digits
    idx = np.arange(lo, hi)
    return pd.Series(np.log10(1 + 1 / idx), index=idx)


def leading(amounts: pd.Series, digits: int = 1) -> pd.Series:
    """Leading digits of absolute amounts >= 10 (Nigrini's usual floor)."""
    values = amounts.abs()
    values = values[values >= 10]
    exponent = np.floor(np.log10(values)) - (digits - 1)
    return (values // 10**exponent).astype(int)


def test(amounts: pd.Series, digits: int = 1) -> dict:
    """Return counts, MAD, chi-square and conformity verdict."""
    lead = leading(amounts, digits)
    n = len(lead)
    exp = expected(digits)
    observed = lead.value_counts().reindex(exp.index, fill_value=0)
    obs_p = observed / n
    mad = float((obs_p - exp).abs().mean())
    chi2, p_value = stats.chisquare(observed, exp * n)
    verdict = next((label for limit, label in MAD_LIMITS[digits] if mad <= limit), "Nonconformity")
    table = pd.DataFrame(
        {"observed": observed, "observed_p": obs_p, "expected_p": exp, "excess": observed - exp * n}
    )
    z = (obs_p - exp).abs() / np.sqrt(exp * (1 - exp) / n)
    table["z"] = z
    return {
        "n": n,
        "mad": mad,
        "chi2": float(chi2),
        "p_value": float(p_value),
        "conformity": verdict,
        "table": table,
    }
