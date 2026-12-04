"""Run one file from sql/ against the DuckDB warehouse, then list dim/fact tables with row counts."""
import sys

import duckdb

from config import DUCKDB_PATH, SQL_DIR


def run_sql_file(con, name):
    text = (SQL_DIR / name).read_text(encoding="utf-8")
    text = "\n".join(l for l in text.splitlines() if not l.strip().startswith("--"))
    n = 0
    for stmt in text.split(";"):
        if stmt.strip():
            con.execute(stmt)
            n += 1
    return n


if __name__ == "__main__":
    name = sys.argv[1]
    con = duckdb.connect(str(DUCKDB_PATH))
    print(f"Warehouse: {DUCKDB_PATH}")
    print(f"Executed {run_sql_file(con, name)} statements from {name}\n")
    for (t,) in con.execute("SHOW TABLES").fetchall():
        if t.startswith(("dim_", "fact_")):
            print(f"  {t:<28}{con.execute(f'SELECT count(*) FROM {t}').fetchone()[0]:>12,}")
    con.close()