import csv
from pathlib import Path

folder = Path("data/client")
total = 0

for file in sorted(folder.glob("*.csv")):
    with open(file, encoding="utf-8-sig", errors="replace", newline="") as f:
        rows = list(csv.reader(f))
    count = len(rows) - 1
    total = total + count
    print(file.name, count)

print("Total rows:", total)