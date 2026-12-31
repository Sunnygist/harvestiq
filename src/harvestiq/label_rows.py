"""Week 2 row labeling and zero-gap reconciliation built on load_raw.py's `raw` table.

Usage:
    python src/harvestiq/load_raw.py
    python src/harvestiq/label_rows.py
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pandera.pandas as pa

DEFAULT_DB_PATH = Path("data/build/harvestiq.duckdb")
DEFAULT_BUILD_DIR = Path("data/build")

STATUS_BLANK = ""
STATUS_LOADED = "loaded"
STATUS_LOADED_CORRECTION = "loaded with correction"
STATUS_SET_ASIDE = "set aside"
VALID_STATUSES = (STATUS_LOADED, STATUS_LOADED_CORRECTION, STATUS_SET_ASIDE)

BORI_TO_QTL = 0.5          # Rule 1: 1 bori = 50 kg = 0.5 Qtl
KG_TO_QTL = 0.01           # 100 kg = 1 Qtl
RATE_KG_THRESHOLD = 200.0  # Rule 2: rate < 200 is per kg; else per Qtl

PURCHASE_TYPES = {"Kharid", "PUR", "Purchase"}
SALE_TYPES = {"Tel bikri", "Khal bikri", "Sale"}
MUSTARD_VARIETIES = {"Sarson", "Mustard", "Rai", "SARSO"}
TARAMIRA_VARIETIES = {"Taramira", "Tara"}
TEST_PARTY_NAMES = {"demo", "test entry"}

PII_COLUMNS = ["PARTY_NAME", "MOBILE"]
RAW_DATA_COLUMNS = [
    "TXN_NO", "TXN_DATE", "TYPE", "PARTY_CODE", "PARTY_NAME", "MOBILE",
    "VILLAGE", "VARIETY", "GRADE", "QTY", "UNIT", "RATE", "AMOUNT",
    "MARKET", "PAY_DATE", "REMARKS", "OIL_PCT", "MOISTURE",
]

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d-%b-%y")


def parse_mixed_date(value: str) -> pd.Timestamp:
    """Parse the four observed date formats from client files."""
    if value is None or str(value).strip() == "":
        return pd.NaT
    s = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt)
        except ValueError:
            continue
    return pd.NaT


def parse_numeric_strip_pct(value: str) -> float:
    """Convert strings like '41%' or '8%' to float; return NaN for blank/'nt'."""
    if value is None:
        return np.nan
    s = str(value).strip().lower()
    if s in ("", "nt"):
        return np.nan
    s = s.replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return np.nan


def ensure_blank_status_column(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Start here: add status column defaulting to blank ('') on `raw` table."""
    cols = {row[0] for row in con.execute("DESCRIBE raw").fetchall()}
    if "status" not in cols:
        con.execute("ALTER TABLE raw ADD COLUMN status VARCHAR DEFAULT ''")
        con.execute("UPDATE raw SET status = '' WHERE status IS NULL")
    if "reason" not in cols:
        con.execute("ALTER TABLE raw ADD COLUMN reason VARCHAR DEFAULT ''")
        con.execute("UPDATE raw SET reason = '' WHERE reason IS NULL")
    return con.execute("""
        SELECT
            CASE WHEN status = '' THEN '(blank)' ELSE status END AS status_label,
            COUNT(*) AS row_count
        FROM raw
        GROUP BY 1
        ORDER BY 1
    """).fetchdf()


def label_and_standardize(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Assign exactly one status label per row plus written reason / corrections."""
    df = raw_df.copy()
    missing_cols = [c for c in RAW_DATA_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Schema check failed (missing columns): {missing_cols}")

    txn_dt = df["TXN_DATE"].apply(parse_mixed_date)
    pay_dt = df["PAY_DATE"].apply(parse_mixed_date)
    days_to_pay = (pay_dt - txn_dt).dt.days

    type_clean = df["TYPE"].astype(str).str.strip()
    unit_clean = df["UNIT"].astype(str).str.strip()
    variety_clean = df["VARIETY"].astype(str).str.strip()

    qty_num = pd.to_numeric(df["QTY"], errors="coerce")
    unit_mult = unit_clean.map({"Qtl": 1.0, "Bori": BORI_TO_QTL, "Kg": KG_TO_QTL})
    qty_qtl = qty_num * unit_mult

    rate_num = pd.to_numeric(df["RATE"], errors="coerce")
    rate_qtl = np.where(rate_num < RATE_KG_THRESHOLD, rate_num * 100.0, rate_num)

    expected_amt = qty_qtl * rate_qtl
    actual_amt = pd.to_numeric(df["AMOUNT"], errors="coerce")
    amt_ratio = pd.Series(
        np.where(expected_amt > 0, actual_amt / expected_amt, np.nan),
        index=df.index,
        dtype=float,
    )

    exact_dup = df.duplicated(subset=RAW_DATA_COLUMNS, keep="first")
    dup_txn_no = df["TXN_NO"].astype(str).str.strip().duplicated(keep=False)
    test_row = df["PARTY_NAME"].astype(str).str.strip().str.lower().isin(TEST_PARTY_NAMES)
    is_sale = type_clean.isin(SALE_TYPES)
    unexpected_type = ~type_clean.isin(PURCHASE_TYPES | SALE_TYPES)
    is_taramira = variety_clean.isin(TARAMIRA_VARIETIES)
    unparseable_date = txn_dt.isna()
    invalid_qty_or_rate = qty_qtl.isna() | (qty_qtl <= 0) | pd.isna(rate_qtl) | (rate_qtl <= 0)
    invalid_amount = actual_amt.isna() | (actual_amt <= 0)
    amt_mismatch = pd.notna(amt_ratio) & ((amt_ratio > 1.2) | (amt_ratio < 0.8))
    pay_before_txn = days_to_pay.notna() & (days_to_pay < 0)

    date_non_iso = ~df["TXN_DATE"].astype(str).str.match(ISO_DATE_RE)
    pay_date_non_iso = (df["PAY_DATE"].astype(str).str.strip() != "") & (
        ~df["PAY_DATE"].astype(str).str.match(ISO_DATE_RE)
    )
    unit_conv = unit_clean != "Qtl"
    rate_conv = rate_num < RATE_KG_THRESHOLD
    type_std = type_clean.isin(["Kharid", "PUR"])
    var_std = variety_clean.isin(["Sarson", "Rai", "SARSO", "Tara"])
    oil_pct_sym = df["OIL_PCT"].astype(str).str.contains("%", regex=False)
    moist_sym = df["MOISTURE"].astype(str).str.contains("%", regex=False)
    oil_nt_or_blank = df["OIL_PCT"].astype(str).str.strip().isin(["nt", ""])
    missing_party_code = df["PARTY_CODE"].astype(str).str.strip() == ""
    missing_market = df["MARKET"].astype(str).str.strip() == ""

    statuses: list[str] = []
    reasons: list[str] = []

    for i in range(len(df)):
        if exact_dup.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append("Exact duplicate row (BRD R4)")
            continue
        if test_row.iat[i]:
            details = []
            if dup_txn_no.iat[i]:
                details.append("duplicate TXN_NO")
            qty_raw = str(df["QTY"].iat[i]).strip()
            if qty_raw:
                details.append(f"QTY={qty_raw}")
            detail_str = f" with {' and '.join(details)}" if details else ""
            statuses.append(STATUS_SET_ASIDE)
            reasons.append(f"Test/demo entry{detail_str} (BRD R4)")
            continue
        if is_sale.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append(
                f"Non-purchase sales record (TYPE={type_clean.iat[i]}; context only per docs/design.md)"
            )
            continue
        if unexpected_type.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append(
                f"Unrecognized transaction type (TYPE={type_clean.iat[i]}; held for review)"
            )
            continue
        if unparseable_date.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append(f"Unparseable transaction date ({df['TXN_DATE'].iat[i]})")
            continue
        if invalid_qty_or_rate.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append("Invalid or non-positive quantity/rate")
            continue
        if invalid_amount.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append("Missing, non-numeric, or non-positive amount; held for Accountant review")
            continue
        if amt_mismatch.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append("Amount mismatch (~10x or 0.1x vs QTY*RATE); held for Accountant review")
            continue
        if pay_before_txn.iat[i]:
            statuses.append(STATUS_SET_ASIDE)
            reasons.append(
                f"Payment date ({df['PAY_DATE'].iat[i]}) precedes transaction date ({df['TXN_DATE'].iat[i]}); held for review"
            )
            continue

        corrections = []
        if date_non_iso.iat[i] or pay_date_non_iso.iat[i]:
            corrections.append("Date format standardized to YYYY-MM-DD")
        if unit_conv.iat[i]:
            corrections.append(f"Quantity converted from {unit_clean.iat[i]} to Qtl (Rule 1)")
        if rate_conv.iat[i]:
            corrections.append("Rate < 200 converted from per-kg to per-Qtl (Rule 2)")
        if oil_pct_sym.iat[i] or moist_sym.iat[i]:
            corrections.append("Stripped % symbol from Oil/Moisture (BRD R16)")
        if type_std.iat[i]:
            corrections.append(f"TYPE standardized ({type_clean.iat[i]} -> Purchase)")
        if var_std.iat[i]:
            target = "Taramira" if is_taramira.iat[i] else "Mustard"
            corrections.append(f"VARIETY standardized ({variety_clean.iat[i]} -> {target})")
        if oil_nt_or_blank.iat[i]:
            lbl = "'nt'" if str(df["OIL_PCT"].iat[i]).strip() == "nt" else "blank"
            corrections.append(f"OIL_PCT is {lbl} (assumed 42% and flagged per docs/design.md)")
        if missing_party_code.iat[i]:
            corrections.append("Missing PARTY_CODE (assigned anonymous code per R11/A.4)")
        if missing_market.iat[i]:
            corrections.append("Missing MARKET (flagged as Unknown)")

        if corrections:
            statuses.append(STATUS_LOADED_CORRECTION)
            reasons.append("; ".join(corrections))
        else:
            statuses.append(STATUS_LOADED)
            reasons.append("Valid record meeting all BRD rules")

    df["status"] = statuses
    df["reason"] = reasons

    df["txn_date_iso"] = txn_dt.dt.strftime("%Y-%m-%d").fillna("")
    df["pay_date_iso"] = pay_dt.dt.strftime("%Y-%m-%d").fillna("")
    df["days_to_pay"] = days_to_pay
    df["qty_qtl"] = qty_qtl.round(4)
    df["rate_per_qtl"] = pd.Series(rate_qtl, index=df.index).round(2)
    df["oil_pct_num"] = df["OIL_PCT"].apply(parse_numeric_strip_pct)
    df["moisture_num"] = df["MOISTURE"].apply(parse_numeric_strip_pct)
    df["crop_group"] = np.where(
        is_sale,
        "Sale",
        np.where(is_taramira, "Taramira", np.where(variety_clean.isin(MUSTARD_VARIETIES), "Mustard", "Other")),
    )
    df["farmer_code"] = np.where(
        df["PARTY_CODE"].astype(str).str.strip() == "",
        "ANON_" + df["TXN_NO"].astype(str),
        df["PARTY_CODE"].astype(str).str.strip(),
    )
    return df


def strip_pii(df: pd.DataFrame) -> pd.DataFrame:
    """Drop personal data columns (PARTY_NAME, MOBILE) per BRD Annexure A.4."""
    return df.drop(columns=[c for c in PII_COLUMNS if c in df.columns])


def validate_labeled_output(df: pd.DataFrame) -> pd.DataFrame:
    """Validate zero PII, valid status labels, and written reasons on set-aside rows."""
    pii_present = [c for c in PII_COLUMNS if c in df.columns]
    if pii_present:
        raise ValueError(f"PII violation (BRD Annexure A.4): found columns {pii_present}")

    schema = pa.DataFrameSchema(
        {
            "status": pa.Column(str, checks=pa.Check.isin(list(VALID_STATUSES)), nullable=False),
            "reason": pa.Column(str, nullable=False),
        },
        checks=pa.Check(
            lambda d: (
                d.loc[d["status"] == STATUS_SET_ASIDE, "reason"].str.strip() != ""
            ).all(),
            name="set_aside_rows_have_written_reason",
        ),
        strict=False,
    )
    return schema.validate(df)


def run_labeling(db_path: Path = DEFAULT_DB_PATH, build_dir: Path = DEFAULT_BUILD_DIR) -> dict:
    """Label every row in DuckDB `raw` table and persist PII-free outputs to `data/build/`."""
    build_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    try:
        # 1. Start here: add blank status column to `raw` and count
        start_counts = ensure_blank_status_column(con)
        print("\n=== STEP 1 (Start Here): Initial Status Count on `raw` ===")
        print(start_counts.to_string(index=False))

        raw_df = con.execute("SELECT * FROM raw").fetchdf()
        labeled_clean = validate_labeled_output(strip_pii(label_and_standardize(raw_df)))

        loaded_df = labeled_clean[
            labeled_clean["status"].isin([STATUS_LOADED, STATUS_LOADED_CORRECTION])
        ].copy()
        set_aside_df = labeled_clean[labeled_clean["status"] == STATUS_SET_ASIDE].copy()

        # 2. Persist DuckDB tables & Parquet outputs (all PII-free, in gitignored data/build/)
        con.execute("CREATE OR REPLACE TABLE raw_labeled AS SELECT * FROM labeled_clean")
        con.execute("CREATE OR REPLACE TABLE loaded_transactions AS SELECT * FROM loaded_df")
        con.execute("CREATE OR REPLACE TABLE set_aside_transactions AS SELECT * FROM set_aside_df")

        for tbl in ("raw_labeled", "loaded_transactions", "set_aside_transactions"):
            out_path = (build_dir / f"{tbl}.parquet").as_posix()
            con.execute(f"COPY {tbl} TO '{out_path}' (FORMAT PARQUET)")

        # 3. Reconciliation queries
        overall = con.execute("""
            SELECT
                COUNT(*) AS total_raw_rows,
                SUM(CASE WHEN status = '' THEN 1 ELSE 0 END) AS blank_rows,
                SUM(CASE WHEN status = 'loaded' THEN 1 ELSE 0 END) AS loaded_rows,
                SUM(CASE WHEN status = 'loaded with correction' THEN 1 ELSE 0 END) AS loaded_with_correction_rows,
                SUM(CASE WHEN status = 'set aside' THEN 1 ELSE 0 END) AS set_aside_rows,
                SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END) AS labeled_total,
                COUNT(*) - SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END) AS gap_count
            FROM raw_labeled
        """).fetchdf()

        monthly = con.execute("""
            SELECT
                source_file,
                COUNT(*) AS raw_rows,
                SUM(CASE WHEN status = 'loaded' THEN 1 ELSE 0 END) AS loaded,
                SUM(CASE WHEN status = 'loaded with correction' THEN 1 ELSE 0 END) AS loaded_with_correction,
                SUM(CASE WHEN status = 'set aside' THEN 1 ELSE 0 END) AS set_aside,
                COUNT(*) - SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END) AS gap_count
            FROM raw_labeled
            GROUP BY source_file
            ORDER BY source_file
        """).fetchdf()

        sa_check = con.execute("""
            SELECT
                COUNT(*) AS total_set_aside_rows,
                SUM(CASE WHEN reason IS NULL OR TRIM(reason) = '' THEN 1 ELSE 0 END) AS missing_reason_count
            FROM set_aside_transactions
        """).fetchdf()
    finally:
        con.close()

    gap = int(overall["gap_count"].iloc[0])
    blanks = int(overall["blank_rows"].iloc[0])
    missing_reasons = int(sa_check["missing_reason_count"].iloc[0])
    if gap != 0 or blanks != 0:
        raise AssertionError(f"Reconciliation failed: gap={gap}, blanks={blanks}")
    if missing_reasons != 0:
        raise AssertionError(f"Set-aside check failed: {missing_reasons} rows missing reason text")

    monthly.to_csv(build_dir / "monthly_reconciliation.csv", index=False)
    set_aside_cols = [
        c for c in [
            "source_file", "TXN_NO", "status", "reason", "TXN_DATE",
            "TYPE", "VARIETY", "QTY", "UNIT", "RATE", "AMOUNT", "PAY_DATE",
        ] if c in set_aside_df.columns
    ]
    set_aside_df[set_aside_cols].to_csv(build_dir / "set_aside_table.csv", index=False)

    print("\n=== STEP 2: Overall Reconciliation Count Query (Zero Gaps) ===")
    print(overall.to_string(index=False))
    print("\n=== STEP 3: Monthly Reconciliation ===")
    print(monthly.to_string(index=False))
    print("\n=== STEP 4: Set-Aside Reason Completeness Check ===")
    print(sa_check.to_string(index=False))
    print(f"\nOutputs saved in: {build_dir}")

    return {"start_counts": start_counts, "overall": overall, "monthly": monthly, "set_aside_check": sa_check}


def main() -> None:
    parser = argparse.ArgumentParser(description="Label every row in HarvestIQ `raw` table.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    args = parser.parse_args()
    run_labeling(db_path=args.db, build_dir=args.build_dir)


if __name__ == "__main__":
    main()
