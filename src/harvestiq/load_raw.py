import csv
import hashlib
from pathlib import Path

import duckdb
import pandas as pd

folder = Path("data/client")
build = Path("data/build")
build.mkdir(parents=True, exist_ok=True)
db = duckdb.connect(str(build / "harvestiq.duckdb"))
db.execute("DROP TABLE IF EXISTS raw")


def fingerprint(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


for number, file in enumerate(sorted(folder.glob("*.csv"))):
    before = fingerprint(file)
    with open(file, encoding="utf-8-sig", errors="replace", newline="") as f:
        file_rows = len(list(csv.reader(f))) - 1
    data = pd.read_csv(file, dtype=str, keep_default_na=False, encoding_errors="replace")
    data["source_file"] = file.name
    if number == 0:
        db.execute("CREATE TABLE raw AS SELECT * FROM data")
    else:
        db.execute("INSERT INTO raw BY NAME SELECT * FROM data")
    query = "SELECT count(*) FROM raw WHERE source_file = ?"
    loaded = db.execute(query, [file.name]).fetchone()[0]
    unchanged = before == fingerprint(file)
    print(file.name, "file:", file_rows, "loaded:", loaded,
          "difference:", file_rows - loaded, "unchanged:", unchanged)

print("Total loaded:", db.execute("SELECT count(*) FROM raw").fetchone()[0])