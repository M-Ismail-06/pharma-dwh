import pandas as pd
from pathlib import Path

RAW = Path("data/raw")
FILES = {"MFG": "02_manufacturing_data.csv",
         "DLV": "03_manufacturer_delivery_data.csv",
         "WH":  "04_warehouse_data.csv"}
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", None)
pd.set_option("display.max_rows", 300)

dfs = {k: pd.read_csv(RAW / v, low_memory=False) for k, v in FILES.items()}

def rng(s):
    try:
        return f"{s.min()} -> {s.max()}"
    except Exception:
        return "n/a"

for k, df in dfs.items():
    print("=" * 90)
    print(k, FILES[k], "shape:", df.shape)
    summ = pd.DataFrame({
        "dtype": df.dtypes.astype(str),
        "nulls": df.isna().sum(),
        "nunique": df.nunique(),
        "min->max": [rng(df[c]) for c in df.columns],
    })
    print(summ)
    print("\nFirst row:")
    print(df.iloc[0].to_string())

wh, dlv, mfg = dfs["WH"], dfs["DLV"], dfs["MFG"]

print("\n" + "=" * 90 + "\nWAREHOUSE CHECKS")
if "FEFOComplianceFlag" in wh:
    print("\nFEFOComplianceFlag values:\n", wh["FEFOComplianceFlag"].value_counts(dropna=False))
    for q in ["ShippedQuantityPacks", "PickedQuantityPacks", "TransferOutQuantityPacks"]:
        if q in wh:
            print(f"\nFEFO flag vs {q}>0:")
            print(pd.crosstab(wh["FEFOComplianceFlag"].fillna("NULL"), wh[q] > 0))
if {"ShippedQuantityPacks", "PickedQuantityPacks"} <= set(wh.columns):
    s, p = wh["ShippedQuantityPacks"], wh["PickedQuantityPacks"]
    print("\nShipped == Picked on", round((s == p).mean() * 100, 2), "% of rows; corr =", round(s.corr(p), 4))
    print("Rows where both >0:", ((s > 0) & (p > 0)).sum(), "| Shipped>0 only:", ((s > 0) & (p == 0)).sum(), "| Picked>0 only:", ((p > 0) & (s == 0)).sum())
if {"WarehouseID", "WarehouseTotalCapacityPacks"} <= set(wh.columns):
    print("\nCapacity distinct values per warehouse:\n", wh.groupby("WarehouseID")["WarehouseTotalCapacityPacks"].nunique())
if "SnapshotDate" in wh:
    d = pd.to_datetime(wh["SnapshotDate"], errors="coerce")
    print("\nSnapshotDate:", d.min(), "->", d.max(), "| distinct dates:", d.nunique())
    print("Rows per date (min/median/max):", wh.groupby(d).size().agg(["min", "median", "max"]).tolist())
for c in ["InventoryStatus", "StockoutFlag", "NearExpiryFlag", "CycleCountPerformedFlag", "StorageCondition"]:
    if c in wh:
        print(f"\n{c}:\n", wh[c].value_counts(dropna=False))
if {"ClosingQuantityPacks", "OpeningQuantityPacks"} <= set(wh.columns):
    print("\nNegative closing rows:", (wh["ClosingQuantityPacks"] < 0).sum())

print("\n" + "=" * 90 + "\nLAST IDs / DATES (for the generator)")
for k, df in dfs.items():
    for c in df.columns:
        if c.endswith("ID") or c.endswith("Date") or c == "LineNo":
            try:
                print(f"{k}.{c}: last-sorted = {df[c].dropna().sort_values().iloc[-1]}")
            except Exception:
                pass