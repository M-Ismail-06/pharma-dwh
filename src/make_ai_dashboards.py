"""Write Phase 4 (AI Constellation) Grafana dashboards (BI-9 & DE-5) to grafana/dashboards/*.json.
Run from the repo root: python src/make_ai_dashboards.py"""
import json
from pathlib import Path

import make_dashboards as md

OUT = Path(__file__).resolve().parent.parent / "grafana" / "dashboards"
DS = {"type": "grafana-postgresql-datasource", "uid": "staging-postgres"}
T_MON = "to_timestamp(year_month || '-01', 'YYYY-MM-DD')"
LINE = {"custom": {"drawStyle": "line", "showPoints": "always", "lineWidth": 2}}


def save(uid, title, tags, panels, fname):
    dash = {
        "uid": uid,
        "title": title,
        "tags": tags,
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


def bi9_360_intelligence():
    p = [
        md.stat(1, "Total Pharmacy Net Sales (USD)", DS,
                "SELECT round(sum(pharmacy_net_sales_usd)::numeric, 0) AS net_sales FROM bi_ai_medicine_360_month",
                0, 4, unit="currencyUSD", decimals=0),
        md.stat(2, "Hospital Consumption / Forecast %", DS,
                "SELECT round((100.0 * sum(hospital_consumed_packs) / NULLIF(sum(hospital_forecast_packs), 0))::numeric, 1) AS pct FROM bi_ai_medicine_360_month",
                4, 4, unit="percent", decimals=1),
        md.stat(3, "Latest Avg Closing Stock (Packs)", DS,
                "SELECT round(sum(avg_daily_closing_stock)::numeric, 0) AS stock FROM bi_ai_warehouse_360_month WHERE year_month = (SELECT max(year_month) FROM bi_ai_warehouse_360_month)",
                8, 4, decimals=0),
        md.stat(4, "Cumulative WH Stockout Events", DS,
                "SELECT sum(stockout_events) AS stockouts FROM bi_ai_warehouse_360_month",
                12, 4, color="red"),
        md.stat(5, "Inbound Replenishment OTIF %", DS,
                "SELECT round(avg(NULLIF(inbound_otif_pct, 0))::numeric, 1) AS otif FROM bi_ai_warehouse_360_month",
                16, 4, unit="percent", decimals=1),
        md.stat(6, "Cold-Chain Degree-Hours", DS,
                "SELECT round(sum(iot_degree_hours)::numeric, 1) AS deg_hrs FROM bi_ai_warehouse_360_month",
                20, 4, color="orange"),
        md.panel(7, "timeseries", "End-to-End Supply vs Demand Flow (Packs / Month)", DS,
                 f"SELECT {T_MON} AS time, sum(released_production_packs) AS produced, sum(replenished_packs) AS replenished, sum(pharmacy_packs_sold) AS pharmacy_sold, sum(hospital_consumed_packs) AS hospital_consumed FROM bi_ai_medicine_360_month GROUP BY 1 ORDER BY 1",
                 0, 5, 24, 9, md.TS, LINE, fmt="time_series"),
        bar(8, "Top 10 Medicines by Net Sales (USD)",
            "SELECT generic_name, round(sum(pharmacy_net_sales_usd)::numeric, 0) AS net_sales FROM bi_ai_medicine_360_month GROUP BY 1 ORDER BY 2 DESC LIMIT 10",
            0, 14, 12, 9, "generic_name", "currencyUSD"),
        bar(9, "Hospital Unfulfilled Demand + WH Stockouts by Therapeutic Class",
            "SELECT therapeutic_class, sum(hospital_unfulfilled_packs) AS hosp_unfulfilled, sum(stockout_events) AS wh_stockouts FROM bi_ai_medicine_360_month GROUP BY 1 ORDER BY 2 DESC",
            12, 14, 12, 9, "therapeutic_class"),
        md.panel(10, "table", "Warehouse 360 Health Matrix (Inventory, OTIF & Cold-Chain Risk)", DS,
                 "SELECT warehouse_name, us_region, round(avg(NULLIF(avg_daily_closing_stock,0))::numeric, 0) AS avg_stock, "
                 "sum(stockout_events) AS stockouts, sum(overstock_events) AS overstocks, "
                 "round(max(near_expiry_value_usd)::numeric, 0) AS peak_near_expiry_usd, "
                 "round(avg(NULLIF(fefo_compliance_pct,0))::numeric, 1) AS fefo_pct, "
                 "round(avg(NULLIF(inbound_otif_pct,0))::numeric, 1) AS inbound_otif_pct, "
                 "round(avg(NULLIF(outbound_otif_pct,0))::numeric, 1) AS outbound_otif_pct, "
                 "sum(iot_breach_readings) AS iot_breaches, round(sum(iot_degree_hours)::numeric, 1) AS degree_hours "
                 "FROM bi_ai_warehouse_360_month GROUP BY 1, 2 ORDER BY stockouts DESC",
                 0, 23, 24, 8, md.TABLE),
        md.panel(11, "table", "End-to-End Batch Lifecycle Traceability (Top 25 Batches by Revenue)", DS,
                 "SELECT production_batch_id, generic_name, therapeutic_class, plant_id, released_qty, "
                 "shipped_to_wh_qty, replenishment_otif_pct, latest_wh_closing_qty, expired_wh_qty, "
                 "iot_breach_readings, iot_degree_hours, pharmacy_packs_sold, pharmacy_net_sales_usd "
                 "FROM bi_ai_batch_lifecycle ORDER BY pharmacy_net_sales_usd DESC LIMIT 25",
                 0, 31, 24, 8, md.TABLE),
    ]
    save("bi-ai-360", "BI-9 360-Degree Inventory Intelligence (Enterprise Fact Constellation)", ["phase4", "ai", "bi"], p, "bi-9-ai-360-intelligence.json")


def de5_unified_observability():
    p = [
        md.stat(1, "Overall Batch Success Rate %", DS,
                "SELECT round((100.0 * count(*) FILTER (WHERE status='success') / NULLIF(count(*) FILTER (WHERE status IN ('success','failed')), 0))::numeric, 1) AS pct FROM ingestion_log",
                0, 4, unit="percent", decimals=1),
        md.stat(2, "Total Warehouse Fact Rows", DS,
                "SELECT coalesce(sum(row_count), 0) AS fact_rows FROM v_storage_latest WHERE table_name LIKE 'fact\\_%'",
                4, 4, decimals=0),
        md.stat(3, "Validation Drop Rate %", DS,
                "SELECT round((100.0 * coalesce(sum(rows_rejected), 0) / NULLIF(sum(rows_staged), 0))::numeric, 4) AS drop_pct FROM v_batch_quality",
                8, 4, unit="percent", decimals=4, color="orange"),
        md.stat(4, "DuckDB File Size (MB)", DS,
                "SELECT size_mb FROM v_storage_latest WHERE layer='warehouse file'",
                12, 4, unit="mbytes", decimals=1),
        md.stat(5, "Avg Analytical Query Time (ms)", DS,
                "SELECT round(avg(duration_ms)::numeric, 1) AS avg_ms FROM query_log WHERE status='success'",
                16, 4, unit="ms", decimals=1),
        md.stat(6, "Master Pipeline SLA Compliance %", DS,
                "SELECT round((100.0 * count(*) FILTER (WHERE sla_status='MET') / NULLIF(count(*), 0))::numeric, 1) AS sla_pct FROM bi_ai_sla_log",
                20, 4, unit="percent", decimals=1),
        md.panel(7, "piechart", "Storage Footprint by Source Domain (MB)", DS,
                 "SELECT domain, sum(size_mb) AS size_mb FROM v_storage_latest WHERE layer <> 'warehouse file' GROUP BY 1 ORDER BY 2 DESC",
                 0, 5, 10, 9, md.DONUT, {"unit": "mbytes"}),
        bar(8, "Query Performance: Baseline vs Optimized (All Marts, ms)",
            "SELECT query_name, round(avg(duration_ms) FILTER (WHERE run_label='baseline')::numeric, 1) AS baseline_ms, "
            "round(avg(duration_ms) FILTER (WHERE run_label='optimized')::numeric, 1) AS optimized_ms "
            "FROM query_log WHERE status='success' AND run_label IN ('baseline','optimized') GROUP BY 1 ORDER BY 1",
            10, 5, 14, 9, "query_name", "ms"),
        md.panel(9, "table", "Staging & Ingestion Health Summary by Table", DS,
                 "SELECT target_table, count(*) FILTER (WHERE status='success') AS successful_batches, "
                 "count(*) FILTER (WHERE status='failed') AS failed_batches, "
                 "coalesce(sum(rows_loaded), 0) AS total_rows_loaded, "
                 "round(avg(duration_seconds)::numeric, 2) AS avg_load_sec "
                 "FROM ingestion_log GROUP BY 1 ORDER BY total_rows_loaded DESC",
                 0, 14, 12, 8, md.TABLE),
        md.panel(10, "table", "Master Constellation SLA & Run Log", DS,
                 "SELECT run_id, dag_id, run_ts, duration_seconds, sla_target_seconds, sla_status, "
                 "sdi_rows, ier_rows, eet_rows, constellation_rows "
                 "FROM bi_ai_sla_log ORDER BY run_ts DESC LIMIT 15",
                 12, 14, 12, 8, md.TABLE),
    ]
    save("de-ai-observability", "DE-5 Unified Data Engineering Observability", ["phase4", "ai", "de"], p, "de-5-ai-observability.json")


if __name__ == "__main__":
    bi9_360_intelligence()
    de5_unified_observability()
