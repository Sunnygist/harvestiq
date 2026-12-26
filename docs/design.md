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
