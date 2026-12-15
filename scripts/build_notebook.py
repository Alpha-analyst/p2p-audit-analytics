"""Generate notebooks/p2p_audit.ipynb (then execute it with nbconvert)."""

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
    md(
        "# Procure-to-pay audit analytics: Rochdale Borough Council, Apr-Aug 2026\n\n"
        "Walkthrough of the tests in `src/p2p_audit`. Data: Rochdale Borough Council "
        "*Council Spending* files (all supplier payments), Open Government Licence v3.0. "
        "See README for source, licence and limits. Findings and standards mapping are in "
        "`reports/findings_report.md`."
    ),
    code(
        "import sys, glob\nsys.path.insert(0, '../src')\nimport pandas as pd\n"
        "from p2p_audit.load import load_payments\nfrom p2p_audit import checks, benford\n"
        "pd.set_option('display.max_columns', 12); pd.set_option('display.width', 160)\n"
        "df = load_payments(sorted(glob.glob('../data/raw/rochdale_*.csv')))\n"
        "df['care'] = df['purpose'].map(checks.is_care_purpose)\n"
        "print(f'{len(df):,} lines, {df.txn.nunique():,} vouchers, '\n"
        "      f'{df.loc[~df.redacted, \"supplier\"].nunique():,} named suppliers, '\n"
        "      f'£{df.amount[df.amount > 0].sum()/1e6:,.1f}m gross, {df.date.min():%d %b} to {df.date.max():%d %b %Y}')"
    ),
    md(
        "## 1. Data profile\nCredits appear in brackets and are parsed as negatives. "
        "Lines where the supplier is `REDACTED - PERSONAL DATA` (payments to individuals) "
        "are excluded from supplier-level tests."
    ),
    code(
        "df.groupby(df.date.dt.strftime('%Y-%m')).agg(lines=('amount','size'), gross=('amount', lambda s: s[s>0].sum()), credits=('amount', lambda s: s[s<0].sum())).round(0)"
    ),
    code(
        "pd.Series({'redacted lines': df.redacted.sum(), 'credit lines': (df.amount<0).sum(), "
        "'zero-value lines': (df.amount==0).sum(), 'care/allowance lines': df.care.sum()})"
    ),
    md(
        "## 2. Duplicate payments\n**Exact:** same supplier, amount and date on 2+ vouchers. "
        "Care placements and allowances repeat standard tariffs per service user, so they are "
        "triaged apart from other spend."
    ),
    code(
        "ex = checks.exact_duplicates(df, min_amount=250)\n"
        "g = ex.groupby(['supplier','amount','date']).agg(vouchers=('txn','nunique'), purpose=('purpose','first')).reset_index()\n"
        "g['care'] = g.purpose.map(checks.is_care_purpose); g['value_at_risk'] = g.amount*(g.vouchers-1)\n"
        "g.groupby('care').agg(groups=('amount','size'), value_at_risk=('value_at_risk','sum')).round(0)"
    ),
    code("g[~g.care].sort_values('value_at_risk', ascending=False).head(10)"),
    md(
        "**Near-duplicates:** same supplier and amount on another voucher 1 to 7 days later (£1,000+)."
    ),
    code(
        "nd = checks.near_duplicates(df, window_days=7, min_amount=1000)\n"
        "print(len(nd), 'pairs'); nd.supplier.value_counts().head(5)"
    ),
    md(
        "**Fuzzy matching.** The published data has **no invoice-number field**, so "
        "`fuzzy_invoice_duplicates` (tested in `tests/`) cannot run here. As a stand-in, "
        "same amount and date paid to near-identical supplier names points to duplicate "
        "vendor-master records."
    ),
    code(
        "fz = checks.fuzzy_supplier_duplicates(df, min_score=90, min_amount=250)\n"
        "fz.groupby(['supplier_a','supplier_b']).agg(matches=('amount','size'), value=('amount','sum'))"
    ),
    md(
        "## 3. Split payments and threshold clustering\nRochdale's current Contract Procedure "
        "Rule thresholds were **not verified**, so £5k/£25k/£50k/£100k are illustrative. A split "
        "is 2+ payments to one supplier, each between 50% and 100% of the threshold, within 7 "
        "days of the first, that together reach it."
    ),
    code(
        "T = [5_000, 25_000, 50_000, 100_000]\nsp = checks.split_payments(df, T, window_days=7, lower_frac=0.5)\n"
        "sp['care'] = sp.purpose.map(checks.is_care_purpose)\n"
        "print(sp.groupby(['threshold','care']).size().unstack(fill_value=0))\n"
        "sp[~sp.care].sort_values('combined', ascending=False).drop(columns='txns').head(8)"
    ),
    code("checks.threshold_clustering(df[df.amount>0], T, band=0.1)"),
    md(
        "Under a smooth 1/x distribution about 1.11 payments fall in the 10% band below a "
        "threshold for every one in the 10% above. At £5k the observed ratio is 1.36, a mild excess "
        "worth sampling. The higher thresholds show no excess."
    ),
    md(
        "## 4. Benford's law\nFirst-digit and first-two-digit tests on positive amounts of £10 "
        "or more, judged by Nigrini's MAD bands. Then rerun without standard tariffs "
        "(amounts paid 100+ times)."
    ),
    code(
        "pos = df.amount[df.amount>0]\ncounts = pos.round(2).value_counts(); tariffs = counts[counts>=100]\n"
        "resid = pos[~pos.round(2).isin(tariffs.index)]\n"
        "pd.DataFrame({(lab, d): {k: v for k, v in benford.test(s, d).items() if k != 'table'}\n"
        "              for lab, s in [('all', pos), ('ex-tariff', resid)] for d in (1, 2)}).T"
    ),
    code("tariffs.head(8)"),
    code("benford.test(pos, 2)['table'].sort_values('z', ascending=False).head(6)"),
    md("## 5. Weekend and bank-holiday payments"),
    code(
        "wh = checks.weekend_holiday_payments(df)\nwh.groupby(['date','reason']).agg(lines=('amount','size'), value=('amount','sum'), vouchers=('txn','nunique'))"
    ),
    md(
        "All non-business-day lines carry one date, Sunday 26 April 2026, across a wide voucher "
        "range. That points to one batch posted with a Sunday payment date, not to dispersed "
        "weekend activity."
    ),
    md("## 6. Round amounts and vendor concentration"),
    code(
        "rnd = checks.round_amounts(df, min_amount=1000, multiple=1000)\n"
        "print(len(rnd), 'lines, £', f'{rnd.amount.sum():,.0f}'); rnd.supplier.value_counts().head(8)"
    ),
    code(
        "table, hhi = checks.vendor_concentration(df)\nprint(f'HHI {hhi:.4f}; top-10 share {table.share.head(10).sum():.1%}')\ntable.head(10)"
    ),
    md(
        "## 7. Charts\n![Benford](../outputs/charts/benford_first_digit.png)\n\n"
        "![£5k threshold](../outputs/charts/threshold_5k.png)\n\n![Pareto](../outputs/charts/vendor_pareto.png)"
    ),
]
nb = nbf.v4.new_notebook(
    cells=cells,
    metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
)
nbf.write(nb, "notebooks/p2p_audit.ipynb")
