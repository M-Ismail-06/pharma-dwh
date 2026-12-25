"""Cross-mart analytical queries for Phase 4 (AI) Enterprise Fact Constellation: baseline vs optimized."""

AI_QUERIES = [
    {
        "name": "Q31_ai_supply_vs_demand_month",
        "baseline": """
            WITH s AS (
              SELECT d.year_month, SUM(f.quantity_sold_packs) AS sold, SUM(f.net_sales_usd) AS net_usd
              FROM fact_pharmacy_sales f JOIN dim_date d ON d.date_key = f.sales_date_key GROUP BY 1
            ),
            h AS (
              SELECT d.year_month, SUM(f.consumed_quantity_packs) AS hosp_consumed, SUM(f.unfulfilled_demand_packs) AS unfulfilled
              FROM fact_hospital_demand f JOIN dim_date d ON d.date_key = f.demand_month_date_key GROUP BY 1
            ),
            p AS (
              SELECT d.year_month, SUM(f.released_qty) AS produced
              FROM fact_batch_production f JOIN dim_date d ON d.date_key = f.order_date_key GROUP BY 1
            )
            SELECT s.year_month, s.sold, ROUND(s.net_usd, 2), COALESCE(h.hosp_consumed, 0), COALESCE(h.unfulfilled, 0), COALESCE(p.produced, 0)
            FROM s LEFT JOIN h ON h.year_month = s.year_month LEFT JOIN p ON p.year_month = s.year_month
            ORDER BY 1""",
        "optimized": """
            SELECT year_month,
                   SUM(pharmacy_packs_sold),
                   ROUND(SUM(pharmacy_net_sales_usd), 2),
                   SUM(hospital_consumed_packs),
                   SUM(hospital_unfulfilled_packs),
                   SUM(released_production_packs)
            FROM sum_ai_medicine_360_month
            GROUP BY 1 ORDER BY 1""",
    },
    {
        "name": "Q32_ai_warehouse_360_health",
        "baseline": """
            WITH inv AS (
              SELECT w.warehouse_id, w.warehouse_name,
                     SUM(CASE WHEN fl.stockout_flag THEN 1 ELSE 0 END) AS stockouts,
                     SUM(CASE WHEN fl.near_expiry_flag THEN f.at_risk_value_usd ELSE 0 END) AS near_exp
              FROM fact_inventory_snapshot f
              JOIN dim_warehouse w ON w.warehouse_key = f.warehouse_key
              JOIN dim_inventory_flags fl ON fl.flag_key = f.flag_key
              GROUP BY 1, 2
            ),
            inb AS (
              SELECT w.warehouse_id, ROUND(100.0 * SUM(r.otif_flag) / COUNT(*), 2) AS inb_otif
              FROM fact_replenishment r JOIN dim_warehouse w ON w.warehouse_key = r.dest_warehouse_key GROUP BY 1
            ),
            iot AS (
              SELECT w.warehouse_id, SUM(s.temp_breach_flag::INT) AS breaches
              FROM fact_sensor_reading s
              JOIN dim_warehouse w ON w.warehouse_key = s.warehouse_key
              JOIN dim_reading_flags rf ON rf.flag_key = s.flag_key
              WHERE rf.reading_quality NOT ILIKE 'suspect%' AND w.warehouse_key > 0
              GROUP BY 1
            )
            SELECT inv.warehouse_id, inv.warehouse_name, inv.stockouts, COALESCE(inb.inb_otif, 0.0), COALESCE(iot.breaches, 0)
            FROM inv LEFT JOIN inb ON inb.warehouse_id = inv.warehouse_id LEFT JOIN iot ON iot.warehouse_id = inv.warehouse_id
            ORDER BY 1""",
        "optimized": """
            SELECT warehouse_id, warehouse_name,
                   SUM(stockout_events),
                   ROUND(AVG(NULLIF(inbound_otif_pct, 0)), 2),
                   SUM(iot_breach_readings)
            FROM sum_ai_warehouse_360_month
            GROUP BY 1, 2 ORDER BY 1""",
    },
    {
        "name": "Q33_ai_cold_chain_vs_ambient_sales",
        "baseline": """
            SELECT m.is_cold_chain, m.therapeutic_class,
                   SUM(f.quantity_sold_packs) AS packs_sold,
                   ROUND(SUM(f.net_sales_usd), 2) AS net_sales_usd
            FROM fact_pharmacy_sales f
            JOIN dim_medicine m ON m.medicine_key = f.medicine_key
            WHERE m.medicine_key > 0
            GROUP BY 1, 2 ORDER BY 4 DESC LIMIT 10""",
        "optimized": """
            SELECT is_cold_chain, therapeutic_class,
                   SUM(pharmacy_packs_sold) AS packs_sold,
                   ROUND(SUM(pharmacy_net_sales_usd), 2) AS net_sales_usd
            FROM sum_ai_medicine_360_month
            GROUP BY 1, 2 ORDER BY 4 DESC LIMIT 10""",
    },
    {
        "name": "Q34_ai_batch_end_to_end_top10",
        "baseline": """
            WITH p AS (
              SELECT b.production_batch_id, SUM(f.released_qty) AS released_qty
              FROM fact_batch_production f JOIN dim_batch b ON b.batch_key = f.batch_key WHERE b.batch_key > 0 GROUP BY 1
            ),
            s AS (
              SELECT production_batch_id, SUM(quantity_sold_packs) AS sold_packs, ROUND(SUM(net_sales_usd), 2) AS net_usd
              FROM fact_pharmacy_sales WHERE production_batch_id IS NOT NULL GROUP BY 1
            )
            SELECT p.production_batch_id, p.released_qty, COALESCE(s.sold_packs, 0), COALESCE(s.net_usd, 0.0)
            FROM p LEFT JOIN s ON s.production_batch_id = p.production_batch_id
            ORDER BY 4 DESC, 1 LIMIT 10""",
        "optimized": """
            SELECT production_batch_id, released_qty, pharmacy_packs_sold, pharmacy_net_sales_usd
            FROM sum_ai_batch_lifecycle
            ORDER BY 4 DESC, 1 LIMIT 10""",
    },
    {
        "name": "Q35_ai_unfulfilled_vs_stockouts_class",
        "baseline": """
            WITH h AS (
              SELECT m.therapeutic_class, SUM(f.unfulfilled_demand_packs) AS unfulfilled
              FROM fact_hospital_demand f JOIN dim_medicine m ON m.medicine_key = f.medicine_key WHERE m.medicine_key > 0 GROUP BY 1
            ),
            i AS (
              SELECT m.therapeutic_class, SUM(CASE WHEN fl.stockout_flag THEN 1 ELSE 0 END) AS wh_stockouts
              FROM fact_inventory_snapshot f JOIN dim_medicine m ON m.medicine_key = f.medicine_key
              JOIN dim_inventory_flags fl ON fl.flag_key = f.flag_key WHERE m.medicine_key > 0 GROUP BY 1
            )
            SELECT h.therapeutic_class, h.unfulfilled, COALESCE(i.wh_stockouts, 0)
            FROM h LEFT JOIN i ON i.therapeutic_class = h.therapeutic_class
            ORDER BY 2 DESC, 1""",
        "optimized": """
            SELECT therapeutic_class, SUM(hospital_unfulfilled_packs), SUM(stockout_events)
            FROM sum_ai_medicine_360_month
            GROUP BY 1 ORDER BY 2 DESC, 1""",
    },
]
