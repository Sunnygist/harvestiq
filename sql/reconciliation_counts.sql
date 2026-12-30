-- =============================================================================
-- HarvestIQ Week 2 Task: Row Labeling & Reconciliation Queries (DuckDB SQL)
-- Runs against data/build/harvestiq.duckdb created by load_raw.py + label_rows.py
-- =============================================================================

-- 1. START HERE QUERY: Count rows per status after adding blank status to `raw`
--    Expected before labeling: (blank) = total raw rows (4,468)
SELECT
    CASE WHEN status = '' THEN '(blank)' ELSE status END AS status_label,
    COUNT(*) AS row_count
FROM raw
GROUP BY 1
ORDER BY 1;

-- 2. FINAL RECONCILIATION QUERY: Three labels sum to total with zero gaps
SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN status = '' THEN 1 ELSE 0 END) AS blank_rows,
    SUM(CASE WHEN status = 'loaded' THEN 1 ELSE 0 END) AS loaded_rows,
    SUM(CASE WHEN status = 'loaded with correction' THEN 1 ELSE 0 END) AS loaded_with_correction_rows,
    SUM(CASE WHEN status = 'set aside' THEN 1 ELSE 0 END) AS set_aside_rows,
    SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END) AS labeled_total,
    COUNT(*) - SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END) AS gap_count
FROM raw_labeled;

-- 3. MONTHLY RECONCILIATION QUERY (BRD R2)
SELECT
    source_file,
    COUNT(*) AS raw_rows,
    SUM(CASE WHEN status = 'loaded' THEN 1 ELSE 0 END) AS loaded,
    SUM(CASE WHEN status = 'loaded with correction' THEN 1 ELSE 0 END) AS loaded_with_correction,
    SUM(CASE WHEN status = 'set aside' THEN 1 ELSE 0 END) AS set_aside,
    COUNT(*) - SUM(CASE WHEN status IN ('loaded', 'loaded with correction', 'set aside') THEN 1 ELSE 0 END) AS gap_count
FROM raw_labeled
GROUP BY source_file
ORDER BY source_file;

-- 4. SET-ASIDE REASON COMPLETENESS CHECK (Expected: missing_reason_count = 0)
SELECT
    COUNT(*) AS total_set_aside_rows,
    SUM(CASE WHEN reason IS NULL OR TRIM(reason) = '' THEN 1 ELSE 0 END) AS missing_reason_count
FROM set_aside_transactions;
