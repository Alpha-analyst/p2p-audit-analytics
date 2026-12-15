# Procure-to-Pay Audit Analytics: Findings Report

**Entity:** Rochdale Borough Council (published supplier-payment data)
**Period:** 1 April to 28 August 2026 (payment dates; the August file ends 28 Aug)
**Prepared:** 15 December 2026, portfolio exercise
**Status:** Analytics-stage exceptions. **Nothing here is a confirmed error or irregularity.** Each item needs vouching to invoices, contracts and approvals before it becomes an audit finding.

---

## 1. Summary

The council's published payment data for April to August 2026 holds 125,162 lines across 68,761 payment vouchers: £247.5m gross, £5.7m of credits, £241.8m net. Seven test families were run on it. Most raw exceptions trace to how the council pays care: providers are paid standard weekly tariffs per service user, and that drives most "duplicate", "split" and Benford exceptions. Once care lines are separated out, a short list of items is worth vouching.

| # | Area | What the data shows | Rating* |
|---|------|---------------------|---------|
| F1 | Duplicate payments (non-care) | 297 same-supplier, same-amount, same-day groups on separate vouchers, outside care; £0.91m of potential duplicate value. Top items: two voluntary-sector grants each paid twice on the same day (£42,334.75 and £40,621.41); consultancy fee £38,015 paid twice on 11 Aug | **High** |
| F2 | Supplier master duplicates | One provider on two supplier records ("FRANKLIN CARE GROUP" £0.57m and "…LTD" £1.33m); same for Masterpalm Properties. Both records paid the same amounts on the same days | **Medium** |
| F3 | Possible split payments | 453 non-care clusters of sub-threshold payments that together exceed an assumed threshold. Example: NHS GM ICB, 3 SLA payments in 4 days totalling £199k, one at £98,631 | **Medium** (thresholds unverified) |
| F4 | Payments to a supplier in administration | "QUALIA CARE LTD IN ADMINISTRATION": 545 lines, £739,746 in the period | **Medium** |
| F5 | Non-business-day payment date | 724 lines (£1.20m, 315 vouchers, 148 suppliers) all dated Sunday 26 April 2026 | **Low** (control/data integrity) |
| F6 | Benford's law | Fails first-digit (MAD 0.0228) and first-two-digit (MAD 0.0042) tests; with 33,060 standard-tariff lines removed both reach *acceptable conformity* | **Low** (explained) |
| F7 | Coding inconsistency | Alcedo Orange Ltd: 22 payments of exactly £10,752 coded to HOME CARE (15) and PROVISIONS (7), the 7 all on 30 June on separate vouchers | **Low/Medium** |
| F8 | Round amounts and concentration | 458 round-£1,000 payments (£19.0m), 290 outside care. Concentration low: HHI 0.016, top-10 suppliers 29.7% | **Low** |

\*Ratings are the analyst's provisional view of follow-up priority, not an assurance opinion.

---

## 2. Data, scope and method

**Source.** Rochdale Borough Council, *Council Spending*, monthly CSV files for April to August 2026, published on data.gov.uk (dataset id `b7e5bb16-dc43-44d3-979d-529fd7f5af13`) under the **Open Government Licence v3.0**. Since 1 October 2018 the files cover all supplier spend, not only payments of £500 or more, so the low-value tail is present. File SHA-256 hashes are in the README.

**Fields.** Organisation, effective date, directorate, supplier name, date paid, amount, purpose (expense description) and transaction number. The transaction number is a **payment voucher** that can carry several lines.

**Limits that shape the work:**

- **No invoice number, invoice date, PO number, approver or bank details.** Fuzzy invoice-number matching (requested) was built and unit-tested, but **cannot run on this data**. Fuzzy supplier-name matching is used as a partial substitute.
- 23,658 lines (18.9%) have the supplier redacted as personal data. They stay in totals and Benford, and are excluded from supplier-level tests.
- Effective date always equals date paid, so the invoice-to-payment cycle can't be tested.
- **Approval and procurement thresholds are assumed.** Rochdale's Contract Procedure Rules are shared with Stockport and Trafford (STaR procurement), and the current thresholds could not be verified from a public source. £5k, £25k, £50k and £100k are illustrative.
- Published transparency data can be revised or incomplete. Results describe the files as downloaded on 15 Dec 2026.

**Tests** (code in `src/p2p_audit`, 23 unit/integration tests, 100% line coverage):

| Test | Rule |
|------|------|
| Exact duplicate | Same named supplier, amount (≥ £250) and date on ≥ 2 different vouchers |
| Near duplicate | Same supplier and amount (≥ £1,000) on another voucher 1 to 7 days later (consecutive pairs) |
| Fuzzy supplier | Same date and amount (≥ £250) to names with token-sort similarity ≥ 90 |
| Fuzzy invoice | Same supplier and amount, normalised invoice numbers ≥ 90 similar (not runnable here) |
| Split payment | ≥ 2 payments to a supplier, each 50% to 100% of threshold T, within 7 days, sum ≥ T |
| Threshold clustering | Count in 10% band below vs above T, against the 1.105 ratio a smooth 1/x density implies |
| Benford | First and first-two digits, amounts ≥ £10; Nigrini MAD bands; rerun without amounts paid ≥ 100 times |
| Calendar | Saturday, Sunday or England & Wales bank holiday (`holidays` library) |
| Round amount | ≥ £1,000 and an exact multiple of £1,000 |
| Concentration | Supplier share of net positive spend; Herfindahl-Hirschman index; top supplier per directorate |

**Care triage.** Purposes such as residential and nursing care, foster allowances, SEN placements, supported living and direct payments are tagged *care*. These are typically paid per service user at standard rates, so identical amounts to the same provider on the same day are expected. Care exceptions are kept in the outputs but ranked below non-care items. The keyword list is in `checks.CARE_KEYWORDS` and is a judgement that should be agreed with the council.

---

## 3. Findings

### F1: Same-day duplicate payments outside care (High)

**Condition.** 2,705 supplier/amount/date groups were paid on more than one voucher, £25.4m of value beyond the first payment. 2,408 of these groups are care lines, consistent with per-client tariffs. The **297 non-care groups carry £911,744** of potential duplicate value. Highest priority:

| Supplier | Amount | Date | Vouchers | Purpose |
|----------|-------:|------|---------:|---------|
| The Bond Board Ltd (operational a/c) | £42,334.75 | 10 Jun 2026 | 2 | Grants to voluntary sector |
| Stepping Stone Projects | £40,621.41 | 12 Aug 2026 | 2 | Grants to voluntary sector |
| Channel 3 Consulting Ltd | £38,015.00 | 11 Aug 2026 | 2 (+1 on 28 Aug) | Consultant fees |
| IPL Plastics UK Ltd | £15,456.00 | 15 Jul 2026 | 2 | Furniture and equipment |
| Womens Housing Action Group | £15,040.85 / £13,250.00 | 12 Jun / 7 Aug | 2 each | SP block payment / grant |
| Groundwork Landscapes Ltd | £11,176.00 | 13 Apr 2026 | 2 | Minor building works |

Also seen: a single voucher (V002599043, Hollingworth Academy) carries two identical £76,018 "New Construction" lines. The cross-voucher test does not flag within-voucher repeats by design, so this item should be vouched separately.

Near-duplicate test: 538 pairs of identical amounts 1 to 7 days apart. 313 are Reed Specialist Recruitment (agency staff timesheets, plausibly recurring). The rest are in `outputs/dup_near_7day.csv`.

**Criteria.** Each invoice should be paid once. Duplicate-invoice checks should block same supplier, amount and reference.
**Possible cause.** Grants and fees entered against separate payment requests or schedules. Duplicate checks in the AP system may key on invoice number only.
**Next step.** Vouch the six items above to invoices or grant agreements and remittances. Confirm with the suppliers that nothing was overpaid. Review the AP duplicate-check configuration.

### F2: Duplicate supplier master records (Medium)

Fuzzy supplier matching found 28 same-day, same-amount payments split across two name variants of two suppliers:

| Record A | Record B | Paid in period |
|----------|----------|----------------|
| FRANKLIN CARE GROUP | FRANKLIN CARE GROUP LTD | £568,424 / £1,325,137 |
| MASTERPALM PROPERTIES LIMITED | MASTERPALM PROPERTIES LTD | £35,506 / £17,753 |

The payments look like different service users at the same rate, so they may not be overpayments. Still, duplicate vendor records weaken duplicate-invoice controls, spend reporting and bank-detail change controls.
**Next step.** Confirm with procurement whether these are one legal entity. Merge or block one record, and check that the bank details match.

### F3: Possible split payments around assumed thresholds (Medium)

1,154 clusters met the split rule: 855 at £5k, 195 at £25k, 90 at £50k, 14 at £100k. 453 are outside care. Largest non-care clusters:

| Supplier | Assumed T | Dates | Payments | Combined | Largest | Purpose |
|----------|---------:|-------|---------:|---------:|--------:|---------|
| NHS Greater Manchester ICB | £100k | 22 to 24 Jun | 2 | £159,100 | £98,631 | Service level agreements |
| Hollingworth Academy | £100k | 15 May | 2 | £152,036 | £76,018 | New construction |
| Brahm Fundco 2 Ltd | £50k | 4 Aug | 4 | £150,470 | £37,617 | PFI schemes |
| Arthur J Gallagher Insurance Brokers | £50k | 18 Aug | 4 | £136,244 | £46,275 | Transactions-expenditure |
| Big Life Services Ltd | £100k | 13 to 19 May | 2 | £132,873 | £82,873 | Contracted services |
| H Bell and Sons (Rochdale) Ltd | £50k | 16 Jun | 4 | £124,580 | £41,678 | Minor building works |

Threshold clustering: at £5k there are 742 payments in the £4,500 to £5,000 band against 546 in £5,000 to £5,500, a **ratio of 1.36 against 1.11 expected**. That is a mild excess. At £25k, £50k and £100k the ratio is at or below expectation (0.94, 0.89, 0.73).

**Caveat.** Several clusters (PFI unitary charges, insurance, SLAs) are naturally paid in instalments. A split is only an exception if one requirement was divided to avoid a procurement or approval step.
**Next step.** Get the actual Contract Procedure Rules and scheme of delegation thresholds and rerun (one constant in `scripts/run_audit.py`). Then sample the £5k band clusters and the NHS GM ICB and H Bell items against contracts and approvals.

### F4: Supplier in administration still being paid (Medium)

"QUALIA CARE LTD IN ADMINISTRATION" received 545 payments (£739,746) between 2 April and 21 August 2026, mostly nursing and residential long-term care. Paying a care provider through administration to keep residents' care going is expected. It is also a known window for bank-detail fraud and for overpayment against shrinking capacity.
**Next step.** Confirm the administrators' appointment, any change of bank details and how it was verified, and that payments reconcile to residents actually in placement.

### F5: Single Sunday payment date (Low, control and data integrity)

All 724 non-business-day lines (£1.20m, 315 vouchers, 148 suppliers, nine directorates) are dated **Sunday 26 April 2026**. No lines fall on Saturdays or on England & Wales bank holidays. The pattern points to one batch posted with a Sunday payment date, for example a run processed or re-dated over a weekend, rather than scattered out-of-hours activity.
**Next step.** Ask finance to explain the 26 April run. Confirm the bank settlement date and whether the system allows payment dates on non-banking days.

### F6: Benford's law (Low, explained)

| Population | n | First-digit MAD | First-two MAD | Verdict |
|---|---:|---:|---:|---|
| All positive payments ≥ £10 | 97,984 | 0.0228 | 0.0042 | Nonconformity (both) |
| Excluding amounts paid ≥ 100 times | 71,876 | 0.0115 | 0.0016 | Acceptable conformity (both) |

The excess of leading 1s and the first-two-digit spikes at 15, 35, 66 and 40 come from standard tariffs. **£1,512.00** (residential long-term care, 5,065 lines), **£352.32**, **£660.62** and **£402.00** (foster allowances) are the largest. Removing amounts paid 100 or more times (33,060 lines) brings both tests into acceptable conformity. Chi-square stays significant at this sample size, which is expected. MAD is the better guide for large populations.
**Use.** Benford adds little here beyond confirming the tariff structure. The residual first-digit-1 excess (34.8% vs 30.1%) could be profiled by directorate in a later phase.

### F7: Same amount, different expense coding (Low/Medium)

Alcedo Orange Ltd received 22 payments of exactly £10,752.00 between 8 June and 18 August. 15 are coded *HOME CARE - CHILDRENS SERVICES*; seven, all dated 30 June on separate vouchers, are coded *PROVISIONS*. The seven may be correct (for example several placements), but the coding switch and the same-day cluster call for a vouch.

### F8: Round amounts and supplier concentration (Low)

458 payments are round multiples of £1,000, worth £18.97m. 290 are outside care. The heaviest are Qualia Care (44, see F4), Deeplish Academy (16), and legal or professional suppliers such as Deans Court Chambers (10). Round sums are typical of grants, retainers and estimates, so these are worth a sample, not a conclusion.

Spend is **not concentrated**: 2,181 suppliers with net positive spend, HHI 0.016, top 10 at 29.7%. The largest is the GMCA (£20.3m, 9.0%, statutory levies). Some directorates depend heavily on one supplier: Neighbourhoods and Environment, GM Waste Disposal Authority 41.8%; Economy, Wilson Bowden Developments 24.0%. These are expected for statutory and capital programmes.

---

## 4. Mapping to professional standards

The **IIA Global Internal Audit Standards** (published January 2024, effective **9 January 2025**) and the **ICAI Standards on Internal Audit** (*Compendium of Standards on Internal Audit, as on February 2026*, applicable from **1 April 2026**) govern how the internal auditor plans, performs and reports this work. The mapping below shows which requirement each part of the work serves. The standards apply to the auditor, not to the council.

> **Verification note.** IIA standard numbers and titles were checked against a published copy of the GIAS (2024). ICAI SIA numbers and titles were checked against the ICAI Internal Audit Standards Board's *Significant Achievements* report (14 Dec 2026), which lists the standards in the Feb 2026 compendium. That compendium replaced the older numbering (e.g. SIA 110 *Nature of Assurance*, SIA 320 *Review and Supervision*). **The compendium text sits behind ICAI's subscription page and was not read.** The ICAI mapping is therefore by standard title and scope, and should be checked against the full text. For a UK council the operative framework is the GIAS with the UK public-sector application note. ICAI is included as the requested comparator.

| Work element / finding | IIA GIAS (2024) | ICAI SIA (Feb 2026 compendium) |
|---|---|---|
| Risk-based choice of P2P tests; scope; assumed thresholds stated | 13.2 Engagement Risk Assessment; 13.3 Engagement Objectives and Scope; 13.4 Evaluation Criteria | SIA 210 Knowledge of the Entity and its Environment; SIA 220 Internal Audit Planning |
| Data analytics on 100% of payments | 10.3 Technological Resources; 14.1 Gathering Information for Analyses and Evaluation | SIA 240 Use of Tools; SIA 230 Internal Audit Evidence |
| Handling redacted personal data | 5.1 Use of Information; 5.2 Protection of Information | SIA 250 Internal Audit Documentation |
| Treating exceptions as *potential* findings; care triage; Benford rerun | 4.3 Professional Skepticism; 14.2 Analyses and Potential Engagement Findings | SIA 230 Internal Audit Evidence |
| F1 duplicates, F3 splits, F4 administration, F7 coding | 14.2; 14.3 Evaluation of Findings (significance, root cause) | SIA 280 Irregularities and Fraud; SIA 140 Internal Controls |
| F2 vendor master; F5 payment-date control | 14.3 Evaluation of Findings | SIA 140 Internal Controls |
| F3 thresholds and procurement rules | 14.3; 13.4 Evaluation Criteria | SIA 160 Compliance with Laws and Regulations; SIA 140 |
| F8 concentration / dependency | 9.1 Understanding Governance, Risk Management, and Control Processes | SIA 150 Risk Management |
| Recommended next steps | 14.4 Recommendations and Action Plans; 14.5 Engagement Conclusions | SIA 290 Communication with Management and Those Charged with Governance |
| Reproducible code, outputs, file hashes | 14.6 Engagement Documentation | SIA 250 Internal Audit Documentation |
| This report | 15.1 Final Engagement Communication; 11.3 Communicating Results | SIA 310 Presentation and Communication of Internal Audit Report |
| Follow-up of items | 15.2 Confirming the Implementation of Recommendations or Action Plans | SIA 290 |

---

## 5. What would make this an audit rather than analytics

1. Real thresholds and the scheme of delegation, then rerun F3.
2. Invoice-level data (invoice number and date, PO, approver, bank account) from the finance system, to run the fuzzy-invoice test and payment-cycle tests.
3. Vouching of F1 and F3 samples, and supplier statements for F1.
4. Management responses and agreed actions.

## Appendix: output files

`outputs/summary.json` (all headline numbers), `dup_exact_groups.csv`, `dup_exact_priority_noncare.csv`, `dup_near_7day.csv`, `dup_fuzzy_supplier_names.csv`, `split_payments.csv`, `split_payments_priority_noncare.csv`, `threshold_clustering.csv`, `benford_*.csv`, `weekend_holiday_payments.csv`, `round_amounts.csv`, `vendor_concentration.csv`, `top_supplier_by_directorate.csv`, `charts/*.png`.

![First-digit Benford test](../outputs/charts/benford_first_digit.png)

![Threshold band at £5,000](../outputs/charts/threshold_5k.png)
