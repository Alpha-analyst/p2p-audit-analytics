"""Export the audit results to web/data/dashboard.json for the browser dashboard.

Usage:  python scripts/build_web_data.py   (after scripts/run_audit.py)

Exception tables come from outputs/*.csv, the same files behind the findings report.
The raw ledger is reloaded only to attach the underlying payment lines to each flag
(drill-down) and to build histograms around the approval thresholds.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from p2p_audit.load import load_payments  # noqa: E402
from run_audit import THRESHOLDS  # noqa: E402

OUT = ROOT / "outputs"
REPORT = ROOT / "reports" / "findings_report.md"
WEB_DATA = ROOT / "web" / "data" / "dashboard.json"
HIST_BAND = 0.2  # histogram covers threshold x (1 - band) .. x (1 + band)
HIST_BINS = 40
TOP_SUPPLIERS = 50
PARETO_POINTS = 200


class LineStore:
    """Deduplicated payment lines, referenced from flags by integer id."""

    def __init__(self, df: pd.DataFrame) -> None:
        self.df = df
        self.ids: dict[int, int] = {}
        self.rows: list[list] = []

    def add(self, index: pd.Index) -> list[int]:
        out = []
        for i in index:
            if i not in self.ids:
                r = self.df.loc[i]
                self.ids[i] = len(self.rows)
                self.rows.append([r["txn"], r["date"].strftime("%Y-%m-%d"), r["supplier"],
                                  round(float(r["amount"]), 2), r["purpose"], r["directorate"]])
            out.append(self.ids[i])
        return out


def read(name: str, **kw) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv", **kw)


def records(frame: pd.DataFrame) -> list[dict]:
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def exact_groups(df: pd.DataFrame, store: LineStore) -> list[dict]:
    groups = read("dup_exact_groups")
    named = df[~df["redacted"]].assign(dkey=df["date"].dt.strftime("%Y-%m-%d"))
    index = named.groupby(["supplier", "amount", "dkey"]).groups
    groups["lines"] = [store.add(index[(s, a, d)]) for s, a, d in
                       zip(groups["supplier"], groups["amount"], groups["date"], strict=True)]
    return records(groups.sort_values("value_at_risk", ascending=False))


def near_pairs(df: pd.DataFrame, store: LineStore) -> list[dict]:
    near = read("dup_near_7day")
    by_txn = df.groupby(["txn", "supplier", "amount"]).groups
    near["lines"] = [store.add(by_txn[(a, s, m)].append(by_txn[(b, s, m)])) for a, b, s, m in
                     zip(near["txn_a"], near["txn_b"], near["supplier"], near["amount"],
                         strict=True)]
    near["value"] = near["amount"]
    return records(near.sort_values("amount", ascending=False))


def split_clusters(df: pd.DataFrame, store: LineStore) -> list[dict]:
    splits = read("split_payments")
    by_txn = df.groupby(["txn", "supplier"]).groups
    lines = []
    for txns, supplier, threshold in zip(splits["txns"], splits["supplier"], splits["threshold"],
                                         strict=True):
        idx = pd.Index([])
        for t in txns.split(","):
            idx = idx.append(by_txn[(t, supplier)])
        lo = threshold * 0.5  # same lower_frac the split test used
        sub = df.loc[idx]
        lines.append(store.add(sub[(sub["amount"] >= lo) & (sub["amount"] < threshold)].index))
    splits["lines"] = lines
    return records(splits.sort_values("combined", ascending=False))


def line_table(df: pd.DataFrame, name: str, store: LineStore) -> list[dict]:
    """Flags that are themselves single payment lines (calendar, round amounts)."""
    flags = read(name)
    by_txn = df.groupby(["txn", "supplier", "amount"]).groups
    flags["lines"] = [store.add(by_txn[k][:1]) for k in
                      zip(flags["txn"], flags["supplier"], flags["amount"], strict=True)]
    return records(flags.drop(columns=["source_file", "redacted"]))


def threshold_histograms(df: pd.DataFrame) -> list[dict]:
    positive = df.loc[df["amount"] > 0, "amount"]
    out = []
    for t in THRESHOLDS:
        edges = [t * (1 - HIST_BAND + 2 * HIST_BAND * i / HIST_BINS) for i in range(HIST_BINS + 1)]
        counts = pd.cut(positive, edges, right=False).value_counts(sort=False)
        out.append({"threshold": t, "edges": [round(e, 2) for e in edges],
                    "counts": [int(c) for c in counts]})
    return out


def concentration() -> dict:
    table = read("vendor_concentration")
    step = max(1, len(table) // PARETO_POINTS)
    curve = table.iloc[::step]
    return {
        "top": records(table.head(TOP_SUPPLIERS)),
        "pareto": [[int(i) + 1, round(float(c), 4)] for i, c in zip(curve.index,
                                                                     curve["cum_share"],
                                                                     strict=True)],
        "by_directorate": records(read("top_supplier_by_directorate")),
    }


def benford_tables() -> dict:
    out = {}
    for label in ("all", "ex_tariffs"):
        for digits in (1, 2):
            t = read(f"benford_{label}_{digits}d", index_col=0)
            out[f"{label}_{digits}d"] = [[int(d), int(r.observed), round(r.observed_p, 5),
                                          round(r.expected_p, 5), round(r.z, 2)]
                                         for d, r in t.iterrows()]
    return out


def md_cells(row: str) -> list[str]:
    cells = [c.strip() for c in row.strip().strip("|").split("|")]
    return [re.sub(r"[*`]", "", c).replace("\\*", "") for c in cells]


def md_table(text: str, header_prefix: str) -> list[list[str]]:
    """Rows of the first pipe table whose header row starts with header_prefix."""
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith(header_prefix))
    rows = []
    for ln in lines[start + 2:]:
        if not ln.startswith("|"):
            break
        rows.append(md_cells(ln))
    return rows


def report_tables() -> dict:
    """Findings, test rules and the standards mapping, read from the findings report."""
    text = REPORT.read_text()
    findings = [dict(zip(("id", "area", "detail", "rating"), r, strict=True))
                for r in md_table(text, "| # | Area")]
    tests = [dict(zip(("test", "rule"), r, strict=True)) for r in md_table(text, "| Test | Rule")]
    mapping = [dict(zip(("element", "iia", "icai"), r, strict=True))
               for r in md_table(text, "| Work element")]
    return {"findings": findings, "tests": tests, "mapping": mapping}


def build() -> dict:
    files = sorted((ROOT / "data" / "raw").glob("rochdale_*.csv"))
    df = load_payments(files)
    store = LineStore(df)
    summary = json.loads((OUT / "summary.json").read_text())
    data = {
        "meta": {
            "source": "Rochdale Borough Council, Council Spending (data.gov.uk), Apr-Aug 2026",
            "licence": "Open Government Licence v3.0",
            "thresholds": THRESHOLDS,
            "thresholds_note": "Illustrative approval thresholds: Rochdale's current Contract "
                               "Procedure Rules values could not be verified.",
        },
        "summary": summary,
        "exact": exact_groups(df, store),
        "near": near_pairs(df, store),
        "fuzzy": records(read("dup_fuzzy_supplier_names")),
        "splits": split_clusters(df, store),
        "clustering": records(read("threshold_clustering")),
        "histograms": threshold_histograms(df),
        "benford": benford_tables(),
        "calendar": line_table(df, "weekend_holiday_payments", store),
        "round": line_table(df, "round_amounts", store),
        "concentration": concentration(),
        "report": report_tables(),
    }
    data["lines"] = store.rows
    data["line_fields"] = ["txn", "date", "supplier", "amount", "purpose", "directorate"]
    return data


def main() -> None:
    data = build()
    WEB_DATA.parent.mkdir(parents=True, exist_ok=True)
    WEB_DATA.write_text(json.dumps(data, separators=(",", ":"), default=str))
    print(f"Wrote {WEB_DATA} ({WEB_DATA.stat().st_size / 1e6:.1f} MB, {len(data['lines'])} lines)")


if __name__ == "__main__":
    main()
