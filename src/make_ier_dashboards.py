"""Write the 3 Phase 2 (IER) BI dashboards to grafana/dashboards/*.json. Grafana loads them within ~30s.
Run from the repo root: python src/make_ier_dashboards.py"""
import json
from pathlib import Path

import make_dashboards as md

OUT = Path(__file__).resolve().parent.parent / "grafana" / "dashboards"
DS = {"type": "grafana-postgresql-datasource", "uid": "staging-postgres"}
T_DAY = "snapshot_date::timestamp"
T_MON = "to_timestamp(year_month || '-01', 'YYYY-MM-DD')"
LINE = {"custom": {"drawStyle": "line", "showPoints": "always", "lineWidth": 2}}


def save(uid, title, panels, fname):
    dash = {
        "uid": uid,
        "title": title,
        "tags": ["phase2", "ier", "bi"],
        "timezone": "browser",
        "schemaVersion": 39,
        "version": 0,
        "refresh": "",
        "time": {"from": "2022-12-01T00:00:00.000Z", "to": "now"},
        "panels": panels,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / fname).write_text(json.dumps(dash, indent=2) + "\n", encoding="utf-8")
    print("wrote", fname)


def bar(pid, title, sql, x, y, w, h, field, unit=None):
    return md.panel(
        pid, "barchart", title, DS, sql, x, y, w, h,
        {**md.HBAR, "xField": field},
        {"unit": unit} if unit else {},
    )


def stockout_overstock():
    p = [
        md.stat(1, "Latest Active Closing Stock (Packs)", DS,
                "SELECT sum(total_closing_qty) AS packs FROM bi_ier_warehouse_daily WHERE snapshot_date = (SELECT max(snapshot_date) FROM bi_ier_warehouse_daily)",
                0, 6, decimals=0),
        md.stat(2, "Total Stockout Events", DS,
                "SELECT sum(stockout_events) AS stockouts FROM bi_ier_warehouse_daily",
                6, 6, color="red"),
        md.stat(3, "Overstock Events (>85% Bin Cap)", DS,
                "SELECT sum(overstock_events) AS overstocks FROM bi_ier_warehouse_daily",
                12, 6, color="orange"),
        md.stat(4, "Latest Warehouse Utilization %", DS,
                "WITH d AS (SELECT max(snapshot_date) AS mx FROM bi_ier_warehouse_daily), "
                "wh AS (SELECT warehouse_id, sum(total_closing_qty) AS stock, max(warehouse_capacity_qty) AS cap FROM bi_ier_warehouse_daily, d WHERE snapshot_date = d.mx GROUP BY 1) "
                "SELECT round((100.0 * sum(stock) / NULLIF(sum(cap), 0))::numeric, 1) AS util_pct FROM wh",
                18, 6, unit="percent", decimals=1),
        md.panel(5, "timeseries", "Daily Closing Stock by Warehouse (Packs)", DS,
                 f"SELECT {T_DAY} AS time, warehouse_name AS metric, sum(total_closing_qty) AS value FROM bi_ier_warehouse_daily GROUP BY 1, 2 ORDER BY 1",
                 0, 5, 24, 9, md.TS, LINE, fmt="time_series"),
        bar(6, "Stockout Events by Warehouse",
            "SELECT warehouse_name, sum(stockout_events) AS stockouts FROM bi_ier_warehouse_daily GROUP BY 1 ORDER BY 2 DESC",
            0, 14, 12, 9, "warehouse_name"),
        bar(7, "Overstock Events (>85% Bin Cap) by Warehouse",
            "SELECT warehouse_name, sum(overstock_events) AS overstocks FROM bi_ier_warehouse_daily GROUP BY 1 ORDER BY 2 DESC",
            12, 14, 12, 9, "warehouse_name"),
        md.panel(8, "table", "Latest Warehouse Stock & Capacity Summary", DS,
                 "WITH d AS (SELECT max(snapshot_date) AS mx FROM bi_ier_warehouse_daily) "
                 "SELECT warehouse_name, us_region, sum(total_closing_qty) AS closing_packs, "
                 "max(warehouse_capacity_qty) AS wh_capacity, "
                 "round((100.0 * sum(total_closing_qty) / NULLIF(max(warehouse_capacity_qty), 0))::numeric, 1) AS utilization_pct, "
                 "sum(stockout_events) AS latest_stockouts, sum(overstock_events) AS latest_overstocks "
                 "FROM bi_ier_warehouse_daily, d WHERE snapshot_date = d.mx GROUP BY 1, 2 ORDER BY 3 DESC",
                 0, 23, 24, 8, md.TABLE),
    ]
    save("bi-ier-stock", "BI-4 Regional Warehouse Stockout & Overstock Monitoring", p, "bi-4-ier-stockout-overstock.json")


def expiry_risk():
    p = [
        md.stat(1, "At-Risk Value <=90 Days (Latest, USD)", DS,
                "SELECT round(sum(at_risk_value_usd)::numeric, 0) AS val FROM bi_ier_expiry_matrix WHERE is_latest_snapshot = 'true' AND expiry_bucket_key IN (1,2,3,4)",
                0, 6, unit="currencyUSD", decimals=0, color="red"),
        md.stat(2, "1-30 Days At-Risk (USD)", DS,
                "SELECT round(sum(at_risk_value_usd)::numeric, 0) AS val FROM bi_ier_expiry_matrix WHERE is_latest_snapshot = 'true' AND expiry_bucket_key = 2",
                6, 6, unit="currencyUSD", decimals=0, color="red"),
        md.stat(3, "31-60 Days At-Risk (USD)", DS,
                "SELECT round(sum(at_risk_value_usd)::numeric, 0) AS val FROM bi_ier_expiry_matrix WHERE is_latest_snapshot = 'true' AND expiry_bucket_key = 3",
                12, 6, unit="currencyUSD", decimals=0, color="orange"),
        md.stat(4, "61-90 Days At-Risk (USD)", DS,
                "SELECT round(sum(at_risk_value_usd)::numeric, 0) AS val FROM bi_ier_expiry_matrix WHERE is_latest_snapshot = 'true' AND expiry_bucket_key = 4",
                18, 6, unit="currencyUSD", decimals=0, color="yellow"),
        md.panel(5, "piechart", "Latest Inventory Value by Expiry Bucket (USD)", DS,
                 "SELECT bucket_label, round(sum(at_risk_value_usd)::numeric, 0) AS at_risk_usd FROM bi_ier_expiry_matrix WHERE is_latest_snapshot = 'true' GROUP BY 1, sort_order ORDER BY sort_order",
                 0, 5, 10, 10, md.DONUT),
        bar(6, "Near-Expiry At-Risk Value (<=90d) by Therapeutic Class",
            "SELECT therapeutic_class, round(sum(at_risk_value_usd)::numeric, 0) AS at_risk_usd FROM bi_ier_expiry_matrix WHERE is_latest_snapshot = 'true' AND expiry_bucket_key IN (1,2,3,4) GROUP BY 1 ORDER BY 2 DESC",
            10, 5, 14, 10, "therapeutic_class", "currencyUSD"),
        md.panel(7, "timeseries", "Monthly Near-Expiry Value Trend (<=90 Days, USD)", DS,
                 f"SELECT {T_MON} AS time, bucket_label AS metric, sum(at_risk_value_usd) AS value FROM bi_ier_expiry_matrix WHERE expiry_bucket_key IN (2,3,4) GROUP BY 1, 2 ORDER BY 1",
                 0, 15, 24, 9, md.TS, LINE, fmt="time_series"),
        md.panel(8, "table", "Near-Expiry Risk Matrix by Warehouse & Bucket (Latest Snapshot)", DS,
                 "SELECT warehouse_name, "
                 "round(sum(CASE WHEN expiry_bucket_key = 2 THEN at_risk_value_usd ELSE 0 END)::numeric, 0) AS \"1_30_days_usd\", "
                 "round(sum(CASE WHEN expiry_bucket_key = 3 THEN at_risk_value_usd ELSE 0 END)::numeric, 0) AS \"31_60_days_usd\", "
                 "round(sum(CASE WHEN expiry_bucket_key = 4 THEN at_risk_value_usd ELSE 0 END)::numeric, 0) AS \"61_90_days_usd\", "
                 "round(sum(CASE WHEN expiry_bucket_key = 5 THEN at_risk_value_usd ELSE 0 END)::numeric, 0) AS \"90_plus_days_usd\", "
                 "sum(CASE WHEN expiry_bucket_key IN (1,2,3,4) THEN closing_qty ELSE 0 END) AS at_risk_packs "
                 "FROM bi_ier_expiry_matrix WHERE is_latest_snapshot = 'true' GROUP BY 1 ORDER BY 2 DESC",
                 0, 24, 24, 8, md.TABLE),
    ]
    save("bi-ier-expiry", "BI-5 Near-Expiry Risk Matrix (30/60/90 Days & At-Risk Value)", p, "bi-5-ier-expiry-risk.json")


def fefo_replenishment():
    p = [
        md.stat(1, "Overall FEFO Compliance %", DS,
                "SELECT round((100.0 * sum(fefo_compliant_snapshots) / NULLIF(sum(total_snapshots), 0))::numeric, 2) AS pct FROM bi_ier_fefo_warehouse",
                0, 6, unit="percent", decimals=2),
        md.stat(2, "Replenishment OTIF %", DS,
                "SELECT round((100.0 * sum(otif_lines) / NULLIF(sum(shipment_lines), 0))::numeric, 1) AS pct FROM bi_ier_replenishment_month",
                6, 6, unit="percent", decimals=1),
        md.stat(3, "Total Replenishment Freight Cost (USD)", DS,
                "SELECT round(sum(freight_cost_usd)::numeric, 0) AS cost FROM bi_ier_replenishment_month",
                12, 6, unit="currencyUSD", decimals=0),
        md.stat(4, "Avg Batch Production Yield %", DS,
                "SELECT round((100.0 * sum(released_qty) / NULLIF(sum(actual_qty), 0))::numeric, 2) AS yield_pct FROM bi_ier_batch_production",
                18, 6, unit="percent", decimals=2),
        bar(5, "FEFO Compliance Score (%) by Warehouse",
            "SELECT warehouse_name, round((100.0 * sum(fefo_compliant_snapshots) / NULLIF(sum(total_snapshots), 0))::numeric, 2) AS fefo_pct FROM bi_ier_fefo_warehouse GROUP BY 1 ORDER BY 2 DESC",
            0, 5, 12, 9, "warehouse_name", "percent"),
        bar(6, "Replenishment OTIF % by Carrier",
            "SELECT carrier_name, round((100.0 * sum(otif_lines) / NULLIF(sum(shipment_lines), 0))::numeric, 1) AS otif_pct FROM bi_ier_replenishment_month GROUP BY 1 ORDER BY 2 DESC",
            12, 5, 12, 9, "carrier_name", "percent"),
        md.panel(7, "timeseries", "Monthly FEFO Compliance % by Warehouse", DS,
                 f"SELECT {T_MON} AS time, warehouse_name AS metric, round((100.0 * sum(fefo_compliant_snapshots) / NULLIF(sum(total_snapshots), 0))::numeric, 2) AS value FROM bi_ier_fefo_warehouse GROUP BY 1, 2 ORDER BY 1",
                 0, 14, 12, 9, md.TS, LINE, fmt="time_series"),
        md.panel(8, "timeseries", "Monthly Released Batch Packs by Plant", DS,
                 f"SELECT {T_MON} AS time, plant_name AS metric, sum(released_qty) AS value FROM bi_ier_batch_production GROUP BY 1, 2 ORDER BY 1",
                 12, 14, 12, 9, md.TS, LINE, fmt="time_series"),
        md.panel(9, "table", "Replenishment Performance by Carrier & Mode", DS,
                 "SELECT carrier_name, transport_mode, sum(shipment_lines) AS lines, sum(shipped_qty) AS shipped_packs, "
                 "sum(damaged_qty) AS damaged_packs, round((100.0 * sum(otif_lines) / NULLIF(sum(shipment_lines), 0))::numeric, 1) AS otif_pct, "
                 "round(sum(freight_cost_usd)::numeric, 0) AS freight_usd "
                 "FROM bi_ier_replenishment_month GROUP BY 1, 2 ORDER BY otif_pct DESC",
                 0, 23, 24, 8, md.TABLE),
    ]
    save("bi-ier-fefo", "BI-6 FEFO Compliance, Replenishment OTIF & Batch Yield", p, "bi-6-ier-fefo-replenishment.json")


if __name__ == "__main__":
    stockout_overstock()
    expiry_risk()
    fefo_replenishment()
