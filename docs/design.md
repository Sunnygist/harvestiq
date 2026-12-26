# Design Document - Braj Oil and General Mills Pvt. Ltd.
Client: Pooja Garg, Director, Purchase
Repo: Sunnygist/harvestiq - Release 1.0

# Data Flow
- Input files: Twelve monthly mustard procurement files placed in `data/public/raw/` (currently placeholder `.gitkeep`) containing gate purchases with oil test % and gate price, plus mandi/MSP price files.
- Cleaning steps: Standardise mandi/centre names, parse dates to month, validate quantity > 0, price > 0 and oil % 0-100, remove duplicates, flag missing oil test/price, map each purchase to same-month mandi price.
- Output tables: Cleaned tables in DuckDB - `fact_gate_purchases`, `fact_mandi_prices`, `dim_centre` - for fair gate vs mandi comparison and MSP volume analysis.

# Tables
1. `fact_gate_purchases` - purchase_date, month, mandi_name, centre_name, is_msp_centre, quantity_qtl, oil_pct, gate_price_per_qtl, total_paid
2. `fact_mandi_prices` - price_date, month, mandi_name, mandi_price_per_qtl, msp_flag
3. `dim_centre` - centre_name, mandi_name, is_msp_centre

# Measures
1. Gate Price = Total Paid / Total Quantity
2. Mandi Price = Monthly average mandi price for same mandi
3. Oil-Adjusted Fair Mandi Price = Mandi Price * (Actual Oil % / Standard Oil %) - to confirm standard oil % with client
4. Price Difference = Gate Price - Oil-Adjusted Fair Mandi Price
5. Volume by Source = Quantity by MSP vs non-MSP centre, by month
6. MSP Impact = Month-on-month change in volume/share after MSP centres active
# Checks
1. Row count reconciliation: output rows = input rows - duplicates removed
2. No nulls in date, mandi, quantity, oil_pct, gate_price
3. Oil % 0-100, quantity > 0, price > 0 for all rows
4. All 12 months present, every purchase maps to a mandi price
5. Recalculated total_paid matches source total

Sent to the client for approval : 2026-12-25 (via Odekunle, single point of contact)

# Row Accounting
Every row from the twelve monthly files will be accounted for. For each month: Input rows = Output rows in fact_gate_purchases + Duplicates removed + Rejected rows. Rejected rows will be logged with reason (missing oil %, missing mandi price, invalid quantity/price). A reconciliation count per file will be kept so no row is lost without a reason.

# Public Market Data Source
Mandi prices will come from public market data (Agmarknet / eNAM published mandi prices) stored in data/public/raw/. Each price row will keep source, mandi name, and date so the comparison can be traced back to the public source.

# Risks
1. Rows with "nt" or blank oil % - we will use 42% as confirmed by client and flag those rows, this may affect fair price slightly.
2. Mandi / centre name spelling differences between purchase files and public price files - mapping errors possible.
3. Missing mandi price for some dates - those purchases will be flagged as missing, not assumed.
4. MSP centre start date not clear in files - volume comparison may need client confirmation of start month.

# Oil Basis - Common Basis for Gate vs Mandi Comparison

Common basis is 42% oil. Before any price comparison, every lot is put on this 42% basis.

For gate lots: Adjusted Price = Actual Gate Price x 42 / Gate Oil %
For mandi lots: Adjusted Price = Actual Mandi Price x 42 / Mandi Oil %

Mandi lots are treated as tested on arrival at the mill. Their oil % results are taken from the same purchase file. So both gate and mandi lots use their own tested oil % and are then converted to the same 42% basis.

Measure with oil basis applied: Gate vs Mandi difference = Adjusted Gate Price - Adjusted Mandi Price, compared for same mandi and same date window.

Lots with no oil test:
- If oil % is "nt" or blank: Use 42% as per client rule, flag the row as "nt - assumed 42%", and keep it in comparison with low confidence flag.
- If oil % is missing and not "nt": Exclude from price comparison, count in Row Accounting as rejected for comparison, and flag as missing oil test. Do not assume a value.

Oil and cake sales are kept as context only. They are not part of the gate vs mandi price comparison measure.

# Decision Log
1. Common oil basis = 42% for all lots before comparison.
2. "nt" rule: Use 42% and flag the row.
3. Mandi lots are tested on arrival at mill, oil % taken from same file.
4. Lots with no oil test and not "nt" are excluded from comparison and flagged.
5. Oil and cake sales = context only, not in price comparison.
6. Adjusted Price formula = Actual Price x 42 / Actual Oil %.
