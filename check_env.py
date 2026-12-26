"""Run: python check_env.py"""
import sys
import tempfile
from pathlib import Path

import duckdb
import pandas as pd
import pandera.pandas as pa
import streamlit


def main() -> None:
    assert sys.version_info >= (3, 11), "Python 3.11 or later is required"
    df = pd.DataFrame({"qty_qtl": [1.0, 2.5]})
    pa.DataFrameSchema({"qty_qtl": pa.Column(float, pa.Check.gt(0))}).validate(df)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.parquet"
        df.to_parquet(path)
        total = duckdb.sql(f"SELECT sum(qty_qtl) FROM '{path.as_posix()}'").fetchone()[0]
    assert total == 3.5
    print("Environment OK")
    print("Python", sys.version.split()[0], "| duckdb", duckdb.__version__,
          "| pandas", pd.__version__, "| streamlit", streamlit.__version__)


if __name__ == "__main__":
    main()
