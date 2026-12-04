"""Synthetic data generator for Phase 2 (IER). One refresh = next calendar month of MFG, DLV, and WH snapshots."""
import argparse
import json
import re
from datetime import timedelta

import numpy as np
import pandas as pd

from config import RAW, DROPZONE, ROOT

STATE_FILE = ROOT / "data" / "ier_generator_state.json"
BATCH_RE = re.compile(r"^B(\d{2})-PLT(\d{2})-(\d{6})$")
ISO_FMT = "%Y-%m-%d"


def _read(prefix):
    return pd.read_csv(next(RAW.glob(prefix + "*.csv")), dtype=str)


def init_state(mfg, dlv, wh):
    max_snap = pd.to_datetime(wh["SnapshotDate"]).max()
    wh_sorted = wh.sort_values("SnapshotDate")
    latest_lots = wh_sorted.groupby("WarehouseLotID").tail(1)
    # Keep active lots (closing > 0) or recent lots up to 110 lots for realistic daily simulation
    active = latest_lots[pd.to_numeric(latest_lots["ClosingQuantityPacks"]) > 0].tail(110)

    batch_serial = {}
    for b in mfg["ProductionBatchID"].unique():
        m = BATCH_RE.match(str(b))
        if m:
            batch_serial[m.group(2)] = max(batch_serial.get(m.group(2), 0), int(m.group(3)))

    return {
        "refresh_no": 0,
        "last_month": max_snap.strftime("%Y-%m"),
        "mo_serial": int(mfg["ManufacturingOrderID"].str.split("-").str[-1].astype(int).max()),
        "shp_serial": int(dlv["ShipmentID"].str.split("-").str[-1].astype(int).max()),
        "sscc_serial": int(dlv["SSCC18"].astype(int).max()),
        "seal_serial": int(dlv["SealNumber"].str.split("-").str[-1].astype(int).max()),
        "inv_serial": int(wh["InventorySnapshotID"].str.split("-").str[-1].astype(int).max()),
        "lot_serial": int(wh["WarehouseLotID"].str.split("-").str[-1].astype(int).max()),
        "batch_serial": batch_serial,
        "active_lots": active.to_dict("records"),
    }


def gen_mfg(mfg_pool, state, month_start, month_end, rng, n_orders=20):
    cols = list(mfg_pool.columns)
    sample = mfg_pool.iloc[rng.integers(0, len(mfg_pool), n_orders)].copy().reset_index(drop=True)
    mo_s = state["mo_serial"]
    yr = month_start.year
    yr2 = str(yr)[-2:]

    rows = []
    for i, r in sample.iterrows():
        mo_s += 1
        plt = r["PlantID"]
        plt_num = plt.replace("PLT", "")
        b_s = state["batch_serial"].get(plt_num, 0) + 1
        state["batch_serial"][plt_num] = b_s

        order_dt = month_start + timedelta(days=int(rng.integers(0, max(1, (month_end - month_start).days - 5))))
        lt = int(r["ManufacturingLeadTimeDays"])
        plan_start = order_dt + timedelta(days=int(rng.integers(3, 7)))
        plan_comp = plan_start + timedelta(days=max(7, lt - 5))
        delay = int(rng.choice([0, 0, 0, 0, 1, 2, 3, 5]))
        act_start = plan_start
        act_comp = plan_comp + timedelta(days=delay)
        q_sample = act_comp + timedelta(days=1)
        rel_dt = q_sample + timedelta(days=int(rng.integers(1, 5)))
        exp_dt = rel_dt + timedelta(days=int(rng.integers(365, 1095)))

        planned = int(r["PlannedQuantityPacks"])
        actual = max(100, int(round(planned * rng.uniform(0.96, 1.02))))
        rejected = int(round(actual * rng.uniform(0.01, 0.04)))
        released = actual - rejected
        yield_pct = round(100.0 * released / actual, 2)
        tot_cost = round(float(r["TotalManufacturingCostUSD"]) * rng.uniform(0.95, 1.05), 2)
        cost_per_pack = round(tot_cost / max(1, released), 4)

        row = r.to_dict()
        row.update({
            "ManufacturingOrderID": f"MO-{yr}-{mo_s:05d}",
            "ProductionBatchID": f"B{yr2}-PLT{plt_num}-{b_s:06d}",
            "OrderDate": order_dt.strftime(ISO_FMT),
            "PlannedStartDate": plan_start.strftime(ISO_FMT),
            "PlannedCompletionDate": plan_comp.strftime(ISO_FMT),
            "ActualStartDate": act_start.strftime(ISO_FMT),
            "ActualCompletionDate": act_comp.strftime(ISO_FMT),
            "QualitySampleDate": q_sample.strftime(ISO_FMT),
            "BatchReleaseDate": rel_dt.strftime(ISO_FMT),
            "ExpiryDate": exp_dt.strftime(ISO_FMT),
            "PlannedQuantityPacks": str(planned),
            "ActualQuantityPacks": str(actual),
            "RejectedQuantityPacks": str(rejected),
            "ReleasedQuantityPacks": str(released),
            "YieldPct": f"{yield_pct:.2f}",
            "BatchStatus": "Released",
            "QualityTestStatus": "Passed" if rng.random() < 0.92 else "Conditional pass",
            "DelayDays": str(delay),
            "TotalManufacturingCostUSD": f"{tot_cost:.2f}",
            "CostPerReleasedPackUSD": f"{cost_per_pack:.4f}",
            "RecordCreatedTimestampUTC": (rel_dt + timedelta(days=1)).strftime("%Y-%m-%dT06:00:00Z"),
        })
        rows.append(row)

    state["mo_serial"] = mo_s
    return pd.DataFrame(rows)[cols]


def gen_dlv(dlv_pool, new_mfg, state, month_start, month_end, rng, n_shipments=28):
    cols = list(dlv_pool.columns)
    sample = dlv_pool.iloc[rng.integers(0, len(dlv_pool), n_shipments)].copy().reset_index(drop=True)
    shp_s = state["shp_serial"]
    sscc_s = state["sscc_serial"]
    seal_s = state["seal_serial"]

    rows = []
    for i, r in sample.iterrows():
        shp_s += 1
        sscc_s += 1
        seal_s += 1
        mo = new_mfg.iloc[i % len(new_mfg)]

        disp_dt = month_start + timedelta(days=int(rng.integers(0, (month_end - month_start).days)))
        transit_days = int(rng.choice([1, 2, 3, 4, 5]))
        prom_dt = disp_dt + timedelta(days=transit_days)
        delay_d = int(rng.choice([0, 0, 0, 0, 1, 2]))
        act_dt = prom_dt + timedelta(days=delay_d)

        shipped = int(r["ShippedQuantityPacks"])
        damaged = 0 if rng.random() < 0.85 else int(rng.integers(1, 25))
        short = 0 if rng.random() < 0.9 else int(rng.integers(1, 15))
        received = max(0, shipped - damaged - short)
        on_time = "Y" if delay_d == 0 else "N"
        in_full = "Y" if (damaged == 0 and short == 0) else "N"
        otif = "Y" if (on_time == "Y" and in_full == "Y") else "N"

        freight = round(float(r["FreightCostUSD"]) * rng.uniform(0.95, 1.08), 2)
        fpp = round(freight / max(1, shipped), 4)

        row = r.to_dict()
        row.update({
            "ShipmentID": f"MFG-SHP-{shp_s:07d}",
            "ShipmentLineNumber": "1",
            "SSCC18": str(sscc_s),
            "ManufacturingOrderID": mo["ManufacturingOrderID"],
            "ProductionBatchID": mo["ProductionBatchID"],
            "MedicineID": mo["MedicineID"],
            "GTIN14": mo["GTIN14"],
            "OriginPlantID": mo["PlantID"],
            "DispatchDate": disp_dt.strftime(ISO_FMT),
            "PromisedDeliveryDate": prom_dt.strftime(ISO_FMT),
            "ActualDeliveryDate": act_dt.strftime(ISO_FMT),
            "ShippedQuantityPacks": str(shipped),
            "ReceivedQuantityPacks": str(received),
            "DamagedQuantityPacks": str(damaged),
            "ShortQuantityPacks": str(short),
            "TransitHours": str((transit_days + delay_d) * 24),
            "OnTimeDeliveryFlag": on_time,
            "InFullDeliveryFlag": in_full,
            "OTIFFlag": otif,
            "FreightCostUSD": f"{freight:.2f}",
            "FreightCostPerPackUSD": f"{fpp:.4f}",
            "SealNumber": f"SEAL-{seal_s:08d}",
        })
        rows.append(row)

    state["shp_serial"] = shp_s
    state["sscc_serial"] = sscc_s
    state["seal_serial"] = seal_s
    return pd.DataFrame(rows)[cols]


def gen_wh(wh_cols, new_dlv, state, month_start, month_end, rng):
    inv_s = state["inv_serial"]
    lot_s = state["lot_serial"]
    lots = [dict(l) for l in state["active_lots"]]

    # Replenish ~15 new lots from new deliveries so inventory grows/rotates realistically
    for i in range(min(15, len(new_dlv))):
        d = new_dlv.iloc[i]
        lot_s += 1
        template = dict(lots[i % len(lots)])
        qty = int(d["ReceivedQuantityPacks"])
        # Inject realistic expiry spread: some short-shelf-life lots to populate 30/60/90 buckets
        exp_offset = int(rng.choice([45, 75, 120, 240, 400, 600]))
        exp_dt = (month_start + timedelta(days=exp_offset)).strftime(ISO_FMT)
        template.update({
            "WarehouseLotID": f"WHLOT-{lot_s:07d}",
            "InboundShipmentID": d["ShipmentID"],
            "InboundShipmentLineNumber": d["ShipmentLineNumber"],
            "ProductionBatchID": d["ProductionBatchID"],
            "MedicineID": d["MedicineID"],
            "GTIN14": d["GTIN14"],
            "WarehouseID": d["DestinationWarehouseID"],
            "WarehouseGLN": d["DestinationWarehouseGLN"],
            "WarehouseName": d["DestinationWarehouseName"],
            "StorageZoneID": f"{d['DestinationWarehouseID']}-{'COLD' if d['ColdChainRequiredFlag']=='Y' else 'AMB'}-01",
            "StorageCondition": "2-8 C" if d["ColdChainRequiredFlag"] == "Y" else "15-25 C",
            "BatchExpiryDate": exp_dt,
            "ClosingQuantityPacks": str(qty),
            "AvailableQuantityPacks": str(qty),
            "AllocatedBinCapacityPacks": str(max(qty + 500, int(template.get("AllocatedBinCapacityPacks", 8000)))),
        })
        lots.append(template)

    # Keep active pool bounded to ~115 lots so daily snapshot volume is ~3,400 rows/month
    lots = lots[-115:]
    days = pd.date_range(month_start, month_end)
    rows = []

    for day in days:
        day_str = day.strftime(ISO_FMT)
        for lot in lots:
            inv_s += 1
            opening = int(float(lot["ClosingQuantityPacks"]))
            exp_dt = pd.to_datetime(lot["BatchExpiryDate"])
            days_to_exp = int((exp_dt - day).days)

            shipped = min(opening, int(rng.integers(20, 220))) if opening > 0 and rng.random() < 0.75 else 0
            received = int(rng.integers(500, 2500)) if opening < 200 and rng.random() < 0.08 else 0
            damaged = 1 if (opening > 10 and rng.random() < 0.03) else 0
            expired = max(0, opening - shipped) if days_to_exp <= 0 else 0
            closing = max(0, opening + received - shipped - damaged - expired)

            stockout = "Y" if closing == 0 else "N"
            near_exp = "Y" if 0 < days_to_exp <= 90 else "N"
            fefo = "N" if rng.random() < 0.04 else "Y"
            cycle_cnt = "Y" if rng.random() < 0.035 else "N"

            if expired > 0 or days_to_exp <= 0:
                status = "Expired"
            elif closing == 0:
                status = "Depleted"
            elif near_exp == "Y":
                status = "Near expiry"
            else:
                status = "Available"

            row = dict(lot)
            row.update({
                "InventorySnapshotID": f"INV-{inv_s:09d}",
                "SnapshotDate": day_str,
                "DaysToExpiry": str(max(0, days_to_exp)),
                "InventoryStatus": status,
                "OpeningQuantityPacks": str(opening),
                "ReceivedQuantityPacks": str(received),
                "PutawayQuantityPacks": str(received),
                "QuarantineQuantityPacks": "0",
                "AvailableQuantityPacks": str(closing),
                "ReservedQuantityPacks": "0",
                "PickedQuantityPacks": str(shipped),
                "ShippedQuantityPacks": str(shipped),
                "TransferInQuantityPacks": "0",
                "TransferOutQuantityPacks": "0",
                "DamagedQuantityPacks": str(damaged),
                "ExpiredQuantityPacks": str(expired),
                "AdjustmentQuantityPacks": "0",
                "ClosingQuantityPacks": str(closing),
                "StockoutFlag": stockout,
                "NearExpiryFlag": near_exp,
                "FEFOComplianceFlag": fefo,
                "CycleCountPerformedFlag": cycle_cnt,
                "CycleCountVariancePacks": "0",
                "DockToStockHours": f"{rng.uniform(5.0, 14.0):.1f}" if received > 0 else "",
                "OrderPickingAccuracyPct": f"{rng.uniform(97.5, 100.0):.1f}" if shipped > 0 else "",
                "WarehouseActivityStatus": "Storage monitoring" if shipped == 0 else "Order picking",
            })
            lot["ClosingQuantityPacks"] = str(closing)
            rows.append(row)

    state["inv_serial"] = inv_s
    state["lot_serial"] = lot_s
    state["active_lots"] = lots
    return pd.DataFrame(rows)[wh_cols]


def run_refresh(months=1):
    mfg_raw = _read("02_manufacturing_data")
    dlv_raw = _read("03_manufacturer_delivery_data")
    wh_raw = _read("04_warehouse_data")

    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else init_state(mfg_raw, dlv_raw, wh_raw)
    DROPZONE.mkdir(parents=True, exist_ok=True)
    written = []

    for _ in range(months):
        state["refresh_no"] += 1
        month_start = pd.Timestamp(state["last_month"] + "-01") + pd.offsets.MonthBegin(1)
        month_end = month_start + pd.offsets.MonthEnd(0)
        tag = month_start.strftime("%Y-%m")
        rng = np.random.default_rng(seed=2000 + state["refresh_no"])

        new_mfg = gen_mfg(mfg_raw, state, month_start, month_end, rng)
        new_dlv = gen_dlv(dlv_raw, new_mfg, state, month_start, month_end, rng)
        new_wh = gen_wh(list(wh_raw.columns), new_dlv, state, month_start, month_end, rng)

        for prefix, df in [
            ("02_manufacturing_data", new_mfg),
            ("03_manufacturer_delivery_data", new_dlv),
            ("04_warehouse_data", new_wh),
        ]:
            p = DROPZONE / f"{prefix}_rev_{tag}.csv"
            df.to_csv(p, index=False)
            written.append(str(p.name))
            print(f"IER refresh {state['refresh_no']} ({tag}): {p.name} ({len(df):,} rows)")

        state["last_month"] = tag
        STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")

    return written


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=1)
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    if a.reset and STATE_FILE.exists():
        STATE_FILE.unlink()
    run_refresh(a.months)
