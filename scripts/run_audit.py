"""Run every P2P test on the Rochdale data; write exceptions, summary.json and charts.

Usage:  python scripts/run_audit.py            (from the repo root)
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from p2p_audit import benford, checks  # noqa: E402
from p2p_audit.load import load_payments  # noqa: E402

OUT, CHARTS = ROOT / "outputs", ROOT / "outputs" / "charts"
# Rochdale's current Contract Procedure Rules thresholds could not be verified;
# these are illustrative bands (STaR partnership rules mention a £25k band).
THRESHOLDS = [5_000, 25_000, 50_000, 100_000]
TARIFF_MIN_REPEATS = 100  # an amount paid this often is treated as a standard tariff
INK, ACCENT, MUTED = "#1f2937", "#2563eb", "#9ca3af"
log = logging.getLogger("p2p_audit")


def tag_care(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.assign(care=frame["purpose"].map(checks.is_care_purpose))


def save(frame: pd.DataFrame, name: str) -> None:
    frame.to_csv(OUT / f"{name}.csv", index=False)


def run_duplicates(df: pd.DataFrame) -> dict:
    exact = tag_care(checks.exact_duplicates(df, min_amount=250))
    near = tag_care(checks.near_duplicates(df, window_days=7, min_amount=1000))
    fuzzy = checks.fuzzy_supplier_duplicates(df, min_score=90, min_amount=250)
    keys = ["supplier", "amount", "date"]
    groups = (
        exact.groupby(keys)
        .agg(
            vouchers=("txn", "nunique"),
            care=("care", "first"),
            purpose=("purpose", "first"),
            directorate=("directorate", "first"),
        )
        .reset_index()
    )
    groups["value_at_risk"] = groups["amount"] * (groups["vouchers"] - 1)
    priority = groups[~groups["care"]].sort_values("value_at_risk", ascending=False)
    save(groups, "dup_exact_groups"), save(priority, "dup_exact_priority_noncare")
    save(near, "dup_near_7day"), save(fuzzy, "dup_fuzzy_supplier_names")
    pairs = fuzzy[["supplier_a", "supplier_b"]].drop_duplicates()
    return {
        "exact_groups": len(groups),
        "exact_value_at_risk": groups["value_at_risk"].sum(),
        "exact_groups_noncare": len(priority),
        "exact_value_at_risk_noncare": priority["value_at_risk"].sum(),
        "top_noncare": priority.head(10).to_dict("records"),
        "near_pairs": len(near),
        "near_pairs_noncare": int((~near["care"]).sum()),
        "near_top_suppliers": near["supplier"].value_counts().head(5).to_dict(),
        "fuzzy_matches": len(fuzzy),
        "fuzzy_name_pairs": pairs.to_dict("records"),
        "invoice_fuzzy": "Not run: the published data has no invoice-number field.",
    }


def run_thresholds(df: pd.DataFrame) -> dict:
    splits = tag_care(checks.split_payments(df, THRESHOLDS, window_days=7, lower_frac=0.5))
    clustering = checks.threshold_clustering(df[df["amount"] > 0], THRESHOLDS, band=0.1)
    save(splits, "split_payments"), save(clustering, "threshold_clustering")
    noncare = splits[~splits["care"]].sort_values("combined", ascending=False)
    save(noncare, "split_payments_priority_noncare")
    return {
        "split_clusters": len(splits),
        "split_by_threshold": splits.groupby("threshold").size().to_dict(),
        "split_clusters_noncare": len(noncare),
        "top_noncare_splits": noncare.drop(columns="txns").head(10).to_dict("records"),
        "clustering": clustering.to_dict("records"),
    }


def run_benford(df: pd.DataFrame) -> dict:
    positive = df.loc[df["amount"] > 0, "amount"]
    counts = positive.round(2).value_counts()
    tariffs = counts[counts >= TARIFF_MIN_REPEATS]
    residual = positive[~positive.round(2).isin(tariffs.index)]
    results = {}
    for label, series in (("all", positive), ("ex_tariffs", residual)):
        for digits in (1, 2):
            res = benford.test(series, digits)
            res["table"].to_csv(OUT / f"benford_{label}_{digits}d.csv")
            results[f"{label}_{digits}d"] = {k: v for k, v in res.items() if k != "table"}
    results["tariff_amounts"] = {f"{k:.2f}": int(v) for k, v in tariffs.head(10).items()}
    results["tariff_lines_removed"] = int(tariffs.sum())
    return results


def run_other(df: pd.DataFrame) -> dict:
    cal = checks.weekend_holiday_payments(df)
    rnd = tag_care(checks.round_amounts(df, min_amount=1000, multiple=1000))
    table, hhi = checks.vendor_concentration(df)
    save(cal, "weekend_holiday_payments"), save(rnd, "round_amounts")
    save(table, "vendor_concentration")
    by_dir = (
        df[~df["redacted"] & (df["amount"] > 0)]
        .groupby(["directorate", "supplier"])["amount"]
        .sum()
        .reset_index()
    )
    by_dir["share"] = by_dir["amount"] / by_dir.groupby("directorate")["amount"].transform("sum")
    top_dir = by_dir.sort_values("share", ascending=False).groupby("directorate").head(1)
    save(top_dir, "top_supplier_by_directorate")
    return {
        "calendar_lines": len(cal),
        "calendar_value": cal["amount"].sum(),
        "calendar_by_reason": cal.groupby("reason")["amount"]
        .agg(["size", "sum"])
        .reset_index()
        .to_dict("records"),
        "calendar_dates": cal["date"].dt.strftime("%Y-%m-%d").value_counts().to_dict(),
        "round_lines": len(rnd),
        "round_value": rnd["amount"].sum(),
        "round_noncare_lines": int((~rnd["care"]).sum()),
        "round_top_suppliers": rnd["supplier"].value_counts().head(8).to_dict(),
        "suppliers": len(table),
        "hhi": hhi,
        "top10_share": table["share"].head(10).sum(),
        "top10": table.head(10).to_dict("records"),
        "top_supplier_by_directorate": top_dir.to_dict("records"),
    }


def profile(df: pd.DataFrame) -> dict:
    return {
        "lines": len(df),
        "vouchers": df["txn"].nunique(),
        "named_suppliers": df.loc[~df["redacted"], "supplier"].nunique(),
        "redacted_lines": int(df["redacted"].sum()),
        "gross_payments": df.loc[df["amount"] > 0, "amount"].sum(),
        "credits": df.loc[df["amount"] < 0, "amount"].sum(),
        "credit_lines": int((df["amount"] < 0).sum()),
        "net": df["amount"].sum(),
        "date_min": df["date"].min().strftime("%Y-%m-%d"),
        "date_max": df["date"].max().strftime("%Y-%m-%d"),
        "by_month": df.groupby(df["date"].dt.strftime("%Y-%m"))["amount"]
        .agg(["size", "sum"])
        .reset_index()
        .to_dict("records"),
    }


def charts(df: pd.DataFrame) -> None:
    positive = df.loc[df["amount"] > 0, "amount"]
    counts = positive.round(2).value_counts()
    residual = positive[~positive.round(2).isin(counts[counts >= TARIFF_MIN_REPEATS].index)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, series, title in (
        (axes[0], positive, "All payments"),
        (axes[1], residual, "Standard tariff amounts removed"),
    ):
        res = benford.test(series, 1)
        tbl = res["table"]
        ax.bar(tbl.index, tbl["observed_p"], color=ACCENT, label="Observed")
        ax.plot(tbl.index, tbl["expected_p"], "o-", color=INK, label="Benford expected")
        ax.set_title(f"{title}\nMAD {res['mad']:.4f}: {res['conformity']}", fontsize=10)
        ax.set_xticks(range(1, 10)), ax.set_xlabel("First digit")
    axes[0].set_ylabel("Share of payments"), axes[0].legend(frameon=False)
    fig.suptitle("First-digit test: excess 1s are largely standard care tariffs")
    fig.tight_layout(), fig.savefig(CHARTS / "benford_first_digit.png", dpi=150), plt.close(fig)

    near = positive[(positive >= 3000) & (positive < 7000)]
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.hist(near, bins=range(3000, 7001, 100), color=MUTED, edgecolor="white")
    ax.hist(near[(near >= 4500) & (near < 5000)], bins=range(4500, 5001, 100), color=ACCENT)
    ax.axvline(5000, color=INK, linestyle="--"), ax.set_xlabel("Payment amount (£)")
    (
        ax.set_ylabel("Payments"),
        ax.set_title("£4,500-£5,000 vs £5,000-£5,500: 1.36x as many payments (1.11x expected)"),
    )
    fig.tight_layout(), fig.savefig(CHARTS / "threshold_5k.png", dpi=150), plt.close(fig)

    table, _ = checks.vendor_concentration(df)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.plot(range(1, len(table) + 1), table["cum_share"], color=ACCENT)
    ax.set_xscale("log"), ax.set_xlabel("Supplier rank (log scale)")
    (
        ax.set_ylabel("Cumulative share of spend"),
        ax.set_title("Supplier concentration (named suppliers)"),
    )
    fig.tight_layout(), fig.savefig(CHARTS / "vendor_pareto.png", dpi=150), plt.close(fig)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    OUT.mkdir(exist_ok=True), CHARTS.mkdir(exist_ok=True)
    files = sorted((ROOT / "data" / "raw").glob("rochdale_*.csv"))
    df = load_payments(files)
    log.info("Loaded %s lines from %s files", len(df), len(files))
    summary = {
        "profile": profile(df),
        "duplicates": run_duplicates(df),
        "thresholds": run_thresholds(df),
        "benford": run_benford(df),
        "other": run_other(df),
        "thresholds_assumed": THRESHOLDS,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    charts(df)
    log.info("Wrote outputs to %s", OUT)


if __name__ == "__main__":
    main()
