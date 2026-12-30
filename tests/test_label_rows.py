"""CI-safe tests for HarvestIQ Week 2 row labeling (no client PII files required)."""

from pathlib import Path

import duckdb
import pandas as pd
import pytest

from harvestiq.label_rows import (
    PII_COLUMNS,
    STATUS_BLANK,
    STATUS_LOADED,
    STATUS_LOADED_CORRECTION,
    STATUS_SET_ASIDE,
    VALID_STATUSES,
    label_and_standardize,
    run_labeling,
    strip_pii,
    validate_labeled_output,
)


def make_row(**overrides) -> dict:
    base = {
        "TXN_NO": "BR90001",
        "TXN_DATE": "2026-03-15",
        "TYPE": "Purchase",
        "PARTY_CODE": "F1001",
        "PARTY_NAME": "Sample Farmer",
        "MOBILE": "9000000000",
        "VILLAGE": "Sewar",
        "VARIETY": "Mustard",
        "GRADE": "42",
        "QTY": "10",
        "UNIT": "Qtl",
        "RATE": "6000",
        "AMOUNT": "60000",
        "MARKET": "Mill gate",
        "PAY_DATE": "2026-03-17",
        "REMARKS": "",
        "OIL_PCT": "42",
        "MOISTURE": "7",
        "source_file": "sample_2026_03.csv",
    }
    base.update(overrides)
    return base


def test_clean_row_labeled_loaded():
    res = label_and_standardize(pd.DataFrame([make_row()]))
    assert res["status"].iloc[0] == STATUS_LOADED


def test_unit_and_rate_conversion_labeled_loaded_with_correction():
    res = label_and_standardize(
        pd.DataFrame([make_row(TXN_NO="BR2", QTY="20", UNIT="Bori", RATE="60.00", AMOUNT="60000")])
    )
    assert res["status"].iloc[0] == STATUS_LOADED_CORRECTION
    assert res["qty_qtl"].iloc[0] == pytest.approx(10.0)
    assert res["rate_per_qtl"].iloc[0] == pytest.approx(6000.0)


def test_exact_duplicate_set_aside_with_reason():
    r = make_row(TXN_NO="BR3")
    res = label_and_standardize(pd.DataFrame([r, r]))
    assert res["status"].iloc[0] == STATUS_LOADED
    assert res["status"].iloc[1] == STATUS_SET_ASIDE
    assert "Exact duplicate" in res["reason"].iloc[1]


def test_demo_test_row_reason_reflects_actual_qty():
    res = label_and_standardize(pd.DataFrame([make_row(TXN_NO="BR4", PARTY_NAME="Test Entry", QTY="5")]))
    assert res["status"].iloc[0] == STATUS_SET_ASIDE
    assert "QTY=5" in res["reason"].iloc[0]
    assert "duplicate TXN_NO" not in res["reason"].iloc[0]


def test_sale_and_unexpected_type_set_aside():
    res = label_and_standardize(
        pd.DataFrame([
            make_row(TXN_NO="BR5", TYPE="Khal bikri"),
            make_row(TXN_NO="BR6", TYPE="UnknownType"),
        ])
    )
    assert (res["status"] == STATUS_SET_ASIDE).all()
    assert "Non-purchase sales" in res["reason"].iloc[0]
    assert "Unrecognized transaction type" in res["reason"].iloc[1]


def test_blank_or_invalid_amount_and_mismatch_set_aside():
    res = label_and_standardize(
        pd.DataFrame([
            make_row(TXN_NO="BR7", AMOUNT=""),
            make_row(TXN_NO="BR8", AMOUNT="abc"),
            make_row(TXN_NO="BR9", QTY="10", RATE="6000", AMOUNT="600000"),
        ])
    )
    assert (res["status"] == STATUS_SET_ASIDE).all()


def test_pay_date_before_txn_date_set_aside():
    res = label_and_standardize(
        pd.DataFrame([make_row(TXN_NO="BR10", TXN_DATE="2026-03-15", PAY_DATE="2026-03-12")])
    )
    assert res["status"].iloc[0] == STATUS_SET_ASIDE
    assert "precedes transaction date" in res["reason"].iloc[0]


def test_schema_contract_rejects_pii():
    full = label_and_standardize(pd.DataFrame([make_row(TXN_NO="BR11")]))
    with pytest.raises(ValueError, match="PII violation"):
        validate_labeled_output(full)
    clean = strip_pii(full)
    validated = validate_labeled_output(clean)
    assert set(validated["status"]).issubset(VALID_STATUSES)
    for col in PII_COLUMNS:
        assert col not in validated.columns


def test_end_to_end_raw_table_labeling_and_sql(tmp_path: Path):
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    db_path = build_dir / "harvestiq.duckdb"

    df = pd.DataFrame([
        make_row(TXN_NO="BR100", source_file="m1.csv"),
        make_row(TXN_NO="BR101", TXN_DATE="15-01-2026", UNIT="Bori", QTY="20", RATE="60", AMOUNT="60000", source_file="m1.csv"),
        make_row(TXN_NO="BR102", TYPE="Tel bikri", source_file="m2.csv"),
        make_row(TXN_NO="BR103", AMOUNT="", source_file="m2.csv"),
    ])

    con = duckdb.connect(str(db_path))
    con.execute("CREATE TABLE raw AS SELECT * FROM df")
    con.close()

    result = run_labeling(db_path=db_path, build_dir=build_dir)
    assert result["start_counts"]["status_label"].iloc[0] == "(blank)"
    assert int(result["start_counts"]["row_count"].iloc[0]) == 4

    overall = result["overall"].iloc[0]
    assert int(overall["total_raw_rows"]) == 4
    assert int(overall["blank_rows"]) == 0
    assert int(overall["loaded_rows"]) == 1
    assert int(overall["loaded_with_correction_rows"]) == 1
    assert int(overall["set_aside_rows"]) == 2
    assert int(overall["gap_count"]) == 0

    for fname in ("raw_labeled.parquet", "loaded_transactions.parquet", "set_aside_transactions.parquet"):
        assert (build_dir / fname).exists()

    # Verify standalone SQL file executes cleanly against DuckDB
    sql_text = Path("sql/reconciliation_counts.sql").read_text(encoding="utf-8")
    stmts = [s.strip() for s in sql_text.split(";") if s.strip()]
    con = duckdb.connect(str(db_path))
    try:
        assert len(stmts) == 4
        q1 = con.execute(stmts[0]).fetchdf()
        q2 = con.execute(stmts[1]).fetchdf()
        q3 = con.execute(stmts[2]).fetchdf()
        q4 = con.execute(stmts[3]).fetchdf()
        assert int(q1["row_count"].iloc[0]) == 4
        assert int(q2["gap_count"].iloc[0]) == 0
        assert len(q3) == 2
        assert int(q4["missing_reason_count"].iloc[0]) == 0
    finally:
        con.close()

    assert STATUS_BLANK == ""
