import csv
from pathlib import Path
from collections import Counter

DIR = Path("data/client")
dups = []

def fail(f, row_num, col, reason, row):
    dups.append([f, row_num, col, reason, row])
    print(f"FAIL | {col} | row {row_num} | {reason}")

def check(rows, fname, col, typ):
    bad = 0
    for i, r in enumerate(rows, start=2):
        v = str(r.get(col, "")).strip()
        ok = True
        reason = ""
        if typ == "empty" and v == "":
            ok, reason = False, "empty"
        elif typ == "yesno" and v.upper() not in ["YES", "NO"]:
            ok, reason = False, "not YES/NO"
        elif typ == "positive":
            try:
                if float(v) <= 0: ok, reason = False, "not >0"
            except: ok, reason = False, "not number"
        elif typ == "oil":
            try:
                if float(v) < 1 or float(v) > 100: ok, reason = False, "not 1-100"
            except: ok, reason = False, "not number"
        if not ok:
            bad += 1
            fail(fname, i, col, reason, r)
    print(f"{'PASS' if bad==0 else 'FAIL'} | {fname} | {col} | failed: {bad}")
    return bad == 0

def load(p):
    with open(p, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def find(k):
    for p in DIR.glob("*.csv"):
        if k in p.name.lower(): return p
    return None

def main():
    print("=== Validation Started ===")
    checks = {
        "gate": [("purchase_date","empty"),("month","empty"),("mandi_name","empty"),("centre_name","empty"),("is_msp_centre","yesno"),("quantity_qtl","positive"),("oil_pct","oil"),("gate_price_per_qtl","positive"),("total_paid","positive")],
        "mandi_price": [("price_date","empty"),("month","empty"),("mandi_name","empty"),("mandi_price_per_qtl","positive"),("msp_flag","yesno")],
        "dim_centre": [("centre_name","empty"),("mandi_name","empty"),("is_msp_centre","yesno")]
    }
    for key, cols in checks.items():
        p = find(key)
        if not p:
            print(f"SKIP | {key} file not found"); continue
        rows = load(p)
        print(f"\n-- {p.name} : {len(rows)} rows --")
        for col, typ in cols:
            check(rows, p.name, col, typ)
        if key == "gate":
            for i, r in enumerate(rows, start=2):
                try:
                    if abs(float(r["total_paid"]) - float(r["quantity_qtl"])*float(r["gate_price_per_qtl"])) > 1:
                        fail(p.name, i, "total_paid", "formula mismatch", r)
                except: pass
        if key == "dim_centre":
            names = [r.get("centre_name","") for r in rows]
            dup = [n for n,c in Counter(names).items() if c>1 and n]
            print(f"{'FAIL' if dup else 'PASS'} | centre_name duplicate | {dup}")
    with open("duplicate_rows.csv","w",newline="",encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["source_file","row_number","column_name","reason","row_data"]); w.writerows(dups)
    print(f"\nDone. duplicate_rows.csv | failed rows: {len(dups)}")

if __name__ == "__main__":
    main()
