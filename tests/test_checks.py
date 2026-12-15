"""Behavioural tests for the P2P audit checks, on small synthetic ledgers."""

import pandas as pd
import pytest

from p2p_audit.load import parse_amount, normalise
from p2p_audit import checks, benford


def ledger(rows):
    """Build a normalised ledger from (supplier, date, amount, txn) tuples."""
    return pd.DataFrame(
        [
            {
                "supplier": s,
                "date": pd.Timestamp(d),
                "amount": a,
                "txn": t,
                "directorate": "D1",
                "purpose": "P1",
                "redacted": False,
            }
            for s, d, a, t in rows
        ]
    )


# --- loading -------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1,234.50", 1234.50),
        ("(149.99)", -149.99),
        ("0.00", 0.0),
        (" 77.00 ", 77.0),
    ],
)
def test_parse_amount_handles_commas_and_bracket_credits(raw, expected):
    assert parse_amount(raw) == pytest.approx(expected)


def test_normalise_maps_columns_and_flags_redacted_suppliers():
    raw = pd.DataFrame(
        {
            "ORGANISATION NAME": ["X", "X"],
            "EFFECTIVE DATE": ["14-Aug-26"] * 2,
            "DIRECTORATE": ["A", "B"],
            "SUPPLIER NAME": ["ACME LTD", "REDACTED - PERSONAL DATA"],
            "DATE PAID": ["14-Aug-26", "15-Aug-26"],
            "AMOUNT (£)": ["(10.00)", "5,000.00"],
            "PURPOSE": ["P", "Q"],
            "TRANSACTION No.": ["V1", "V2"],
        }
    )
    out = normalise(raw)
    assert list(out["amount"]) == [-10.0, 5000.0]
    assert list(out["redacted"]) == [False, True]
    assert out["date"].iloc[0] == pd.Timestamp("2026-08-14")


# --- duplicates ----------------------------------------------------------


def test_exact_duplicates_flags_same_supplier_amount_date_across_vouchers():
    df = ledger(
        [
            ("ACME", "2026-05-01", 1200.0, "V1"),
            ("ACME", "2026-05-01", 1200.0, "V2"),  # duplicate on another voucher
            ("ACME", "2026-05-01", 1200.0, "V1"),  # same voucher line repeat: not cross-voucher
            ("OTHER", "2026-05-01", 1200.0, "V3"),
        ]
    )
    out = checks.exact_duplicates(df, min_amount=0)
    assert set(out["txn"]) == {"V1", "V2"}
    assert out["supplier"].unique().tolist() == ["ACME"]


def test_exact_duplicates_ignores_redacted_and_small_amounts():
    df = ledger(
        [
            ("R", "2026-05-01", 900.0, "V1"),
            ("R", "2026-05-01", 900.0, "V2"),
            ("S", "2026-05-01", 10.0, "V3"),
            ("S", "2026-05-01", 10.0, "V4"),
        ]
    )
    df.loc[[0, 1], "redacted"] = True
    assert checks.exact_duplicates(df, min_amount=100).empty


def test_near_duplicates_within_window_but_not_same_day():
    df = ledger(
        [
            ("ACME", "2026-05-01", 5000.0, "V1"),
            ("ACME", "2026-05-04", 5000.0, "V2"),  # 3 days later: flagged
            ("ACME", "2026-05-30", 5000.0, "V3"),  # outside window
        ]
    )
    out = checks.near_duplicates(df, window_days=7, min_amount=0)
    assert len(out) == 1
    assert {out.iloc[0]["txn_a"], out.iloc[0]["txn_b"]} == {"V1", "V2"}
    assert out.iloc[0]["days_apart"] == 3


def test_fuzzy_invoice_duplicates_matches_formatting_variants():
    df = ledger(
        [
            ("ACME", "2026-05-01", 750.0, "V1"),
            ("ACME", "2026-05-09", 750.0, "V2"),
            ("ACME", "2026-05-09", 750.0, "V3"),
        ]
    )
    df["invoice"] = ["INV-000123", "inv 123", "INV-999999"]
    out = checks.fuzzy_invoice_duplicates(df, invoice_col="invoice", min_score=90)
    assert len(out) == 1
    assert {out.iloc[0]["invoice_a"], out.iloc[0]["invoice_b"]} == {"INV-000123", "inv 123"}


def test_fuzzy_invoice_duplicates_requires_invoice_column():
    with pytest.raises(KeyError):
        checks.fuzzy_invoice_duplicates(ledger([("A", "2026-05-01", 1.0, "V1")]), "invoice")


def test_fuzzy_supplier_duplicates_finds_name_variants_same_amount_date():
    df = ledger(
        [
            ("WATERMAN ASPEN LTD", "2026-05-01", 2580.0, "V1"),
            ("WATERMAN ASPEN LIMITED", "2026-05-01", 2580.0, "V2"),
            ("TOTALLY DIFFERENT CO", "2026-05-01", 2580.0, "V3"),
        ]
    )
    out = checks.fuzzy_supplier_duplicates(df, min_score=85, min_amount=0)
    assert len(out) == 1
    assert {out.iloc[0]["supplier_a"], out.iloc[0]["supplier_b"]} == {
        "WATERMAN ASPEN LTD",
        "WATERMAN ASPEN LIMITED",
    }


# --- split payments ------------------------------------------------------


def test_split_payments_flags_sub_threshold_payments_that_sum_over_threshold():
    df = ledger(
        [
            ("ACME", "2026-05-01", 4800.0, "V1"),
            ("ACME", "2026-05-03", 4900.0, "V2"),  # 9,700 combined, but threshold is 5,000
            ("ACME", "2026-06-20", 4700.0, "V3"),  # isolated
            ("SMALL", "2026-05-01", 100.0, "V4"),
            ("SMALL", "2026-05-02", 100.0, "V5"),
        ]
    )
    out = checks.split_payments(df, thresholds=[5000], window_days=7, lower_frac=0.5)
    assert len(out) == 1
    row = out.iloc[0]
    assert row["supplier"] == "ACME" and row["n_payments"] == 2
    assert row["combined"] == pytest.approx(9700.0) and row["threshold"] == 5000
    assert row["purpose"] == "P1"


def test_threshold_clustering_counts_just_below_vs_just_above():
    df = ledger(
        [("A", "2026-05-01", a, f"V{i}") for i, a in enumerate([4600, 4700, 4950, 4990, 5100])]
    )
    out = checks.threshold_clustering(df, thresholds=[5000], band=0.1)
    row = out.iloc[0]
    assert row["just_below"] == 4 and row["just_above"] == 1
    # Under a smooth 1/x (Benford-like) density the expected below:above ratio
    # is ln(1/0.9) / ln(1.1), about 1.105, so 4:1 is an excess.
    assert row["expected_ratio"] == pytest.approx(1.1054, abs=1e-3)


# --- calendar, round sums, concentration ---------------------------------


def test_weekend_and_holiday_payments():
    df = ledger(
        [
            ("A", "2026-05-02", 10.0, "V1"),  # Saturday
            ("A", "2026-05-03", 10.0, "V2"),  # Sunday
            ("A", "2026-05-04", 10.0, "V3"),  # Early May bank holiday (England)
            ("A", "2026-05-05", 10.0, "V4"),  # Tuesday
        ]
    )
    out = checks.weekend_holiday_payments(df)
    assert out.set_index("txn")["reason"].to_dict() == {
        "V1": "Saturday",
        "V2": "Sunday",
        "V3": "May Day",
    }


def test_purpose_category_separates_per_client_care_lines():
    assert checks.is_care_purpose("RESIDENTIAL LONG TERM")
    assert checks.is_care_purpose("FOSTER PARENTS BASIC ALLOWANCE")
    assert checks.is_care_purpose("OTHER EST - SEN PROVISION")
    assert checks.is_care_purpose("SELF - FUNDING DEFERRED PAYMENTS")
    assert not checks.is_care_purpose("CONSULTANTS FEES")


def test_round_amounts():
    df = ledger(
        [
            ("A", "2026-05-01", a, f"V{i}")
            for i, a in enumerate([5000.0, 2500.0, 1234.56, 100.0, 12000.0])
        ]
    )
    out = checks.round_amounts(df, min_amount=1000, multiple=1000)
    assert sorted(out["amount"]) == [5000.0, 12000.0]


def test_vendor_concentration_shares_and_hhi():
    df = ledger(
        [
            ("A", "2026-05-01", 600.0, "V1"),
            ("B", "2026-05-01", 300.0, "V2"),
            ("C", "2026-05-01", 100.0, "V3"),
        ]
    )
    table, hhi = checks.vendor_concentration(df)
    assert table.iloc[0]["supplier"] == "A"
    assert table.iloc[0]["share"] == pytest.approx(0.6)
    assert hhi == pytest.approx(0.6**2 + 0.3**2 + 0.1**2)


# --- Benford ---------------------------------------------------------------


def test_benford_expected_first_digit_probabilities_sum_to_one():
    exp = benford.expected(digits=1)
    assert exp.sum() == pytest.approx(1.0)
    assert exp.loc[1] == pytest.approx(0.30103, abs=1e-5)


def test_benford_conforming_sample_has_low_mad():
    # Exact Benford frequencies of first digits -> MAD ~ 0
    exp = benford.expected(digits=1)
    amounts = [d * 10.0 for d, p in exp.items() for _ in range(int(round(p * 10000)))]
    res = benford.test(pd.Series(amounts), digits=1)
    assert res["mad"] < 0.001 and res["conformity"] == "Close conformity"


def test_benford_uniform_digits_are_nonconforming():
    amounts = pd.Series([d * 10.0 for d in range(1, 10) for _ in range(1000)])
    assert benford.test(amounts, digits=1)["conformity"] == "Nonconformity"


def test_benford_first_two_digits_ignores_amounts_below_ten():
    res = benford.test(pd.Series([5.0, 12.0, 12.5, 99.0]), digits=2)
    assert res["n"] == 3


# --- integration: file loading ---------------------------------------------


def test_load_payments_reads_cp1252_csv(tmp_path):
    from p2p_audit.load import load_payments

    path = tmp_path / "sample.csv"
    path.write_bytes(
        "ORGANISATION NAME,EFFECTIVE DATE,DIRECTORATE,SUPPLIER NAME,DATE PAID,AMOUNT (£),"
        'PURPOSE,TRANSACTION No.\nRBC,14-Aug-26,A,ACME,14-Aug-26,"1,000.00",P,V1\n'.encode("cp1252")
    )
    out = load_payments([path])
    assert out.loc[0, "amount"] == 1000.0 and out.loc[0, "source_file"] == "sample.csv"


def test_load_payments_rejects_wrong_schema_and_empty_input(tmp_path):
    from p2p_audit.load import load_payments

    path = tmp_path / "bad.csv"
    path.write_text("A,B\n1,2\n")
    with pytest.raises(ValueError, match="missing expected columns"):
        load_payments([path])
    with pytest.raises(FileNotFoundError):
        load_payments([])
