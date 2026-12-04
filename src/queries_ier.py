"""Analytical queries for Phase 2 (IER) mart: baseline (star schema) vs optimized (summary tables)."""

IER_QUERIES = [
    {
        "name": "Q11_ier_stockout_overstock_wh",
        "baseline": """
            SELECT w.warehouse_name,
                   COUNT(*) AS lot_snapshots,
                   SUM(CASE WHEN fl.stockout_flag THEN 1 ELSE 0 END) AS stockout_events,
                   SUM(CASE WHEN f.closing_qty > 0.85 * f.bin_capacity_qty THEN 1 ELSE 0 END) AS overstock_events,
                   SUM(f.expired_qty) AS expired_qty
            FROM fact_inventory_snapshot f
            JOIN dim_warehouse w ON w.warehouse_key = f.warehouse_key
            JOIN dim_inventory_flags fl ON fl.flag_key = f.flag_key
            GROUP BY w.warehouse_name
            ORDER BY w.warehouse_name""",
        "optimized": """
            SELECT warehouse_name,
                   SUM(lot_snapshots) AS lot_snapshots,
                   SUM(stockout_events) AS stockout_events,
                   SUM(overstock_events) AS overstock_events,
                   SUM(expired_qty) AS expired_qty
            FROM sum_ier_warehouse_daily
            GROUP BY warehouse_name
            ORDER BY warehouse_name""",
    },
    {
        "name": "Q12_ier_expiry_risk_matrix",
        "baseline": """
            WITH latest AS (SELECT MAX(snapshot_date_key) AS max_dk FROM fact_inventory_snapshot)
            SELECT w.warehouse_name, eb.bucket_label, eb.sort_order,
                   SUM(f.closing_qty) AS closing_qty,
                   ROUND(SUM(f.at_risk_value_usd), 2) AS at_risk_value_usd
            FROM fact_inventory_snapshot f
            JOIN latest l ON l.max_dk = f.snapshot_date_key
            JOIN dim_warehouse w ON w.warehouse_key = f.warehouse_key
            JOIN dim_expiry_bucket eb ON eb.expiry_bucket_key = f.expiry_bucket_key
            GROUP BY w.warehouse_name, eb.bucket_label, eb.sort_order
            ORDER BY w.warehouse_name, eb.sort_order""",
        "optimized": """
            SELECT warehouse_name, bucket_label, sort_order,
                   SUM(closing_qty) AS closing_qty,
                   ROUND(SUM(at_risk_value_usd), 2) AS at_risk_value_usd
            FROM sum_ier_expiry_matrix
            WHERE is_latest_snapshot
            GROUP BY warehouse_name, bucket_label, sort_order
            ORDER BY warehouse_name, sort_order""",
    },
    {
        "name": "Q13_ier_fefo_compliance_wh",
        "baseline": """
            SELECT w.warehouse_name, w.us_region,
                   COUNT(*) AS total_snapshots,
                   SUM(CASE WHEN fl.fefo_compliance_flag THEN 1 ELSE 0 END) AS fefo_compliant,
                   ROUND(100.0 * SUM(CASE WHEN fl.fefo_compliance_flag THEN 1 ELSE 0 END) / COUNT(*), 2) AS fefo_pct
            FROM fact_inventory_snapshot f
            JOIN dim_warehouse w ON w.warehouse_key = f.warehouse_key
            JOIN dim_inventory_flags fl ON fl.flag_key = f.flag_key
            GROUP BY w.warehouse_name, w.us_region
            ORDER BY fefo_pct DESC, w.warehouse_name""",
        "optimized": """
            SELECT warehouse_name, us_region,
                   SUM(total_snapshots) AS total_snapshots,
                   SUM(fefo_compliant_snapshots) AS fefo_compliant,
                   ROUND(100.0 * SUM(fefo_compliant_snapshots) / SUM(total_snapshots), 2) AS fefo_pct
            FROM sum_ier_fefo_warehouse
            GROUP BY warehouse_name, us_region
            ORDER BY fefo_pct DESC, warehouse_name""",
    },
    {
        "name": "Q14_ier_replenishment_otif",
        "baseline": """
            SELECT c.carrier_name, c.transport_mode,
                   COUNT(*) AS shipment_lines,
                   SUM(f.shipped_qty) AS shipped_qty,
                   ROUND(100.0 * SUM(f.otif_flag) / COUNT(*), 2) AS otif_pct,
                   ROUND(SUM(f.freight_cost_usd), 2) AS freight_cost_usd
            FROM fact_replenishment f
            JOIN dim_carrier c ON c.carrier_key = f.carrier_key
            GROUP BY c.carrier_name, c.transport_mode
            ORDER BY otif_pct DESC, c.carrier_name, c.transport_mode""",
        "optimized": """
            SELECT carrier_name, transport_mode,
                   SUM(shipment_lines) AS shipment_lines,
                   SUM(shipped_qty) AS shipped_qty,
                   ROUND(100.0 * SUM(otif_lines) / SUM(shipment_lines), 2) AS otif_pct,
                   ROUND(SUM(freight_cost_usd), 2) AS freight_cost_usd
            FROM sum_ier_replenishment_month
            GROUP BY carrier_name, transport_mode
            ORDER BY otif_pct DESC, carrier_name, transport_mode""",
    },
    {
        "name": "Q15_ier_batch_yield_by_plant",
        "baseline": """
            SELECT p.plant_name, m.therapeutic_class,
                   COUNT(*) AS orders_count,
                   SUM(f.released_qty) AS released_qty,
                   ROUND(SUM(f.total_cost_usd), 2) AS total_cost_usd
            FROM fact_batch_production f
            JOIN dim_plant p ON p.plant_key = f.plant_key
            JOIN dim_medicine m ON m.medicine_key = f.medicine_key
            GROUP BY p.plant_name, m.therapeutic_class
            ORDER BY p.plant_name, m.therapeutic_class""",
        "optimized": """
            SELECT plant_name, therapeutic_class,
                   SUM(orders_count) AS orders_count,
                   SUM(released_qty) AS released_qty,
                   ROUND(SUM(total_cost_usd), 2) AS total_cost_usd
            FROM sum_ier_batch_production
            GROUP BY plant_name, therapeutic_class
            ORDER BY plant_name, therapeutic_class""",
    },
]
