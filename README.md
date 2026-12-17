# P2P Audit Analytics: UK council supplier payments

> This project is **Episode 7: The twin invoices** of [Alpha Analyst](https://alpha-analyst.github.io/#ep-p2p-audit-analytics), my portfolio told as a manga.

Procure-to-pay (P2P) internal-audit analytics on real, licence-clean data: **Rochdale Borough Council's** published supplier payments for April to August 2026, which cover all spend, not only payments over £500. Python/pandas tests for duplicate payments, split payments, Benford's law, weekend and bank-holiday payments, round amounts and supplier concentration. Findings are mapped to the **IIA Global Internal Audit Standards** (effective 9 Jan 2025) and the **ICAI Standards on Internal Audit** (compendium as on Feb 2026).

**Read first:** [`reports/findings_report.md`](reports/findings_report.md) (also as [PDF](reports/findings_report.pdf)) · walkthrough notebook [`notebooks/p2p_audit.ipynb`](notebooks/p2p_audit.ipynb)

![Pipeline](docs/pipeline.svg)

## Interactive dashboard

**Live:** [https://alpha-analyst.github.io/p2p-audit-analytics/](https://alpha-analyst.github.io/p2p-audit-analytics/)

![Dashboard overview](docs/web-dashboard.png)

A static web dashboard over the real results in `outputs/`. It has nine pages: an overview of the eight findings, then duplicates (exact, same amount within 7 days, similar supplier names), split payments, threshold clustering, Benford's law, weekend and bank-holiday payments, round amounts, supplier concentration, and about/method. On the test pages you can filter by directorate, supplier, minimum amount and care payments. Charts have hover tooltips, tables sort and export to CSV, and every flagged group drills down to its payment lines. It is plain HTML, CSS and JavaScript with no dependencies or build step. It works on phones and supports dark mode.

```bash
.venv/bin/python scripts/build_web_data.py      # rebuilds web/data/dashboard.json from data/ and outputs/
python3 -m http.server -d web 8000              # then open http://localhost:8000
.venv/bin/pip install playwright && .venv/bin/python -m pytest -m e2e   # 18 browser tests (uses local Chrome)
```

`.github/workflows/pages.yml` publishes `web/` to GitHub Pages on every push to `main`. It needs a one-time setting: Settings → Pages → Source: GitHub Actions.

## Headline results

| | |
|---|---|
| Population | 125,162 lines, 68,761 vouchers, £247.5m gross / £241.8m net, 1 Apr to 28 Aug 2026 |
| Duplicates | 2,705 same-supplier/amount/day groups on separate vouchers. Most are per-client care tariffs; **297 non-care groups, £0.91m** to vouch (e.g. two grants each paid twice on the same day) |
| Vendor master | 2 suppliers held on two records each (Franklin Care Group, Masterpalm Properties) |
| Splits | 453 non-care sub-threshold clusters at *assumed* thresholds. Mild bunching under £5k (1.36 below:above vs 1.11 expected) |
| Benford | Fails on all payments (MAD 0.0228). Passes as *acceptable* once 33,060 standard-tariff lines are removed |
| Calendar | 724 lines (£1.2m) all dated one Sunday (26 Apr 2026). No bank-holiday payments |
| Concentration | Low: HHI 0.016, top-10 suppliers 29.7% |

All are **analytics exceptions, not audit conclusions**. See the report for ratings, caveats and next steps.

## Data source and licence

- **Publisher:** Rochdale Borough Council, *Council Spending* dataset on data.gov.uk (id `b7e5bb16-dc43-44d3-979d-529fd7f5af13`), files `https://data.rochdale.gov.uk/files/2026_<MON>_Spend.csv`.
- **Licence:** [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). *Contains public sector information licensed under the Open Government Licence v3.0.* The raw files are redistributed unchanged in `data/raw/`, as the OGL permits with attribution.
- **Downloaded:** 15 Dec 2026. Encoding Windows-1252.

| File | SHA-256 |
|---|---|
| `rochdale_2026_APR_spend.csv` | `4e7ec4df36d570a7a2716dd31d08bb31bcb6ab99bf0a37abe43ab7dfad3079cc` |
| `rochdale_2026_MAY_spend.csv` | `1ed83589d5892eac2697411aa3687b6c9223f26fe731fdac2de20ada968e808d` |
| `rochdale_2026_JUN_spend.csv` | `b1570e45bd70bcd1bd01912dd1fb7787d0d7a7a4ab6ce4ceb5f7e990c1fc9ac3` |
| `rochdale_2026_JUL_spend.csv` | `0394308ae390881ef1193d66d1b51bfaa5c0874c0035bf68c3bc783bb827ed96` |
| `rochdale_2026_AUG_spend.csv` | `060538bc70bc50c717b7f1a1d7a9190d8de31b28884dbe77306db8adb7fa377d` |

Lines where the supplier is `REDACTED - PERSONAL DATA` are the council's own redaction of payments to individuals. The analysis does not try to re-identify them.

*Why Rochdale:* its files include every payment (the low-value tail helps Benford and split tests), carry an explicit OGL tag, and download directly. Uttlesford's 2026 file was also OGL but sits behind a bot challenge.

## Method

| Test | Rule (parameters in `scripts/run_audit.py`) |
|---|---|
| Exact duplicate | Same named supplier, amount ≥ £250 and date on ≥ 2 vouchers |
| Near duplicate | Same supplier and amount ≥ £1,000 on another voucher 1 to 7 days later |
| Fuzzy supplier name | Same date and amount to names with token-sort similarity ≥ 90 (rapidfuzz) |
| Fuzzy invoice number | Normalised invoice numbers ≥ 90 similar. **Built and tested, not runnable: the data has no invoice field** |
| Split payments | ≥ 2 payments each 50% to 100% of threshold within 7 days, summing ≥ threshold |
| Threshold clustering | 10% band below vs above, compared with the 1/x baseline ratio ln(1/0.9)/ln(1.1) ≈ 1.105 |
| Benford | First and first-two digits, amounts ≥ £10, Nigrini MAD bands; rerun without amounts paid ≥ 100 times |
| Weekend / holiday | Saturday, Sunday, England & Wales bank holidays (`holidays`) |
| Round amounts | ≥ £1,000 and a multiple of £1,000 |
| Concentration | Net spend share, HHI, top supplier per directorate |

**Care triage.** Care placements, allowances and similar purposes (`checks.CARE_KEYWORDS`) repeat standard per-client tariffs, so they are flagged and ranked below other spend rather than dropped.

## Assumptions and limits

- **Approval and procurement thresholds (£5k / £25k / £50k / £100k) are assumptions, not verified.** Rochdale's Contract Procedure Rules are shared with Stockport and Trafford (STaR), and current values were not found in a public source.
- No invoice number or date, PO, approver or bank data. Effective date always equals paid date.
- ICAI SIA mapping is by standard number and title from ICAI's Dec 2026 *Significant Achievements* list. The compendium text itself is behind a subscription and was not read.

## Reproduce

```bash
python -m venv .venv && .venv/bin/pip install pandas rapidfuzz holidays scipy matplotlib pytest pytest-cov nbconvert ipykernel reportlab
.venv/bin/python -m pytest --cov=src           # 41 tests (18 browser tests need Chrome + playwright), 100% line coverage of src/
.venv/bin/python scripts/run_audit.py          # writes outputs/ and charts
.venv/bin/python scripts/build_notebook.py && .venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/p2p_audit.ipynb
.venv/bin/python scripts/md_to_pdf.py reports/findings_report.md reports/findings_report.pdf   # needs macOS Arial fonts
```

## Layout

```
src/p2p_audit/   load.py (parse, normalise) · checks.py (tests) · benford.py
tests/           behavioural tests on synthetic ledgers + file-loading tests
scripts/         run_audit.py · build_notebook.py · md_to_pdf.py
notebooks/       executed walkthrough
outputs/         exception CSVs, summary.json, charts/
reports/         findings_report.md / .pdf
web/             static dashboard (index.html, js/, data/dashboard.json)
docs/            pipeline diagram (Archify HTML + SVG); .archify/ holds its source JSON
```

## Tools

Built with Claude Code using installed skill packs: Anthropic document skills (PDF), K-Dense data-analysis skills (EDA and statistical-testing approach), Karpathy guidelines (simplicity), Matt Pocock / Addy Osmani (tests first, source-driven claims), Superpowers (verification before completion), and Archify (pipeline diagram).
