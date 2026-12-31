# Week 2 Row Labeling & Reconciliation Report

Built on top of `src/harvestiq/load_raw.py` (`data/build/harvestiq.duckdb`, table `raw`).
All raw files remained untouched (`unchanged: True` for all 12 files), and PII columns
(`PARTY_NAME`, `MOBILE`) are stripped from `raw_labeled`, `loaded_transactions`,
`set_aside_transactions`, all Parquet outputs, and all CSV reports in `data/build/`.

## Step 1 — Start Here (Blank Status Before Labeling)

| status_label | row_count |
| :--- | ---: |
| `(blank)` | 4,468 |

## Step 2 — Final Reconciliation (Zero Gaps)

| Metric | Count |
| :--- | ---: |
| Total Raw Rows | 4,468 |
| Blank Rows After Labeling | 0 |
| `loaded` | 1 |
| `loaded with correction` | 3,833 |
| `set aside` | 634 |
| Labeled Total | 4,468 |
| **Gap Count** | **0** |

## Step 3 — Monthly Reconciliation

| source_file | raw_rows | loaded | loaded_with_correction | set_aside | gap_count |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `BOGM_sarson_2025_12.csv` | 197 | 0 | 162 | 35 | 0 |
| `BOGM_sarson_2026_01.csv` | 377 | 0 | 326 | 51 | 0 |
| `BOGM_sarson_2026_02.csv` | 572 | 0 | 491 | 81 | 0 |
| `BOGM_sarson_2026_03.csv` | 560 | 1 | 476 | 83 | 0 |
| `BOGM_sarson_2026_04.csv` | 645 | 0 | 555 | 90 | 0 |
| `BOGM_sarson_2026_05.csv` | 697 | 0 | 607 | 90 | 0 |
| `BOGM_sarson_2026_06.csv` | 550 | 0 | 482 | 68 | 0 |
| `BOGM_sarson_2026_07.csv` | 399 | 0 | 346 | 53 | 0 |
| `BOGM_sarson_2026_08.csv` | 216 | 0 | 182 | 34 | 0 |
| `BOGM_sarson_2026_09.csv` | 112 | 0 | 92 | 20 | 0 |
| `BOGM_sarson_2026_10.csv` | 53 | 0 | 42 | 11 | 0 |
| `BOGM_sarson_2026_11.csv` | 90 | 0 | 72 | 18 | 0 |

## Step 4 — Set-Aside Breakdown (0 Missing Reasons)

| Category | Count |
| :--- | ---: |
| Non-purchase sales record (`Sale`, `Khal bikri`, `Tel bikri` — context only per `docs/design.md`) | 476 |
| Amount mismatch (~10x / 0.1x vs `QTY * RATE`; held for Accountant review) | 72 |
| Exact duplicate row (BRD R4) | 43 |
| Payment date precedes transaction date | 36 |
| Test/demo entry (duplicate `TXN_NO` and `QTY=1`; BRD R4) | 7 |
| **Total `set aside`** | **634** |
| **Missing reason text** | **0** |

## Single Clean `loaded` Row (Zero PII)

- `BR11309` (`BOGM_sarson_2026_03.csv`, `2026-03-17`, `Purchase`, `Taramira`, `60 Qtl @ 6320 = 379122`, `Mill gate`, `OIL_PCT=40.5`, `MOISTURE=9`)

## Reproduce Locally

```powershell
python src/harvestiq/load_raw.py
python src/harvestiq/label_rows.py
pytest
```
