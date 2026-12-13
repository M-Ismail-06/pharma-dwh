"""Analytical queries for Phase 3 (IoT / EET) mart: baseline (star schema) vs optimized (summary tables)."""

VALID = "JOIN dim_reading_flags f ON f.flag_key = s.flag_key"
NOSUSP = "f.reading_quality NOT ILIKE 'suspect%'"

IOT_QUERIES = [
    {
        "name": "Q21_iot_zone_hour_breaches",
        "baseline": f"""SELECT w.warehouse_id, z.storage_condition, s.time_key AS hour_of_day, SUM(s.temp_breach_flag::INT) AS breach_readings FROM fact_sensor_reading s {VALID} JOIN dim_warehouse w ON w.warehouse_key = s.warehouse_key JOIN dim_storage_zone z ON z.zone_key = s.zone_key WHERE {NOSUSP} GROUP BY w.warehouse_id, z.storage_condition, s.time_key ORDER BY 1, 2, 3""",
        "optimized": """SELECT warehouse_id, storage_condition, hour_of_day, SUM(breach_readings) AS breach_readings FROM sum_iot_excursion_heatmap GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""",
    },
    {
        "name": "Q22_iot_warehouse_month_exposure",
        "baseline": f"""SELECT w.warehouse_id, d.year_month, SUM(s.temp_breach_flag::INT) AS breach_readings, ROUND(SUM(s.degrees_outside_range) * 3.0, 2) AS degree_hours FROM fact_sensor_reading s {VALID} JOIN dim_warehouse w ON w.warehouse_key = s.warehouse_key JOIN dim_date d ON d.date_key = s.date_key WHERE {NOSUSP} GROUP BY w.warehouse_id, d.year_month ORDER BY 1, 2""",
        "optimized": """SELECT warehouse_id, year_month, SUM(breach_readings) AS breach_readings, ROUND(SUM(degree_hours), 2) AS degree_hours FROM sum_iot_excursion_heatmap GROUP BY 1, 2 ORDER BY 1, 2""",
    },
    {
        "name": "Q23_iot_worst_devices_degree_hours",
        "baseline": f"""SELECT d.device_id, ROUND(SUM(s.degrees_outside_range) * 3.0, 2) AS degree_hours FROM fact_sensor_reading s {VALID} JOIN dim_device d ON d.device_key = s.device_key WHERE {NOSUSP} GROUP BY d.device_id ORDER BY 2 DESC, 1 LIMIT 10""",
        "optimized": """SELECT d.device_id, ROUND(SUM(t.degree_hours), 2) AS degree_hours FROM sum_thermal_exposure_hourly t JOIN dim_device d ON d.device_key = t.device_key GROUP BY d.device_id ORDER BY 2 DESC, 1 LIMIT 10""",
    },
    {
        "name": "Q24_iot_suspect_rate_month",
        "baseline": f"""SELECT d.year_month, COUNT(*) AS readings, SUM((f.reading_quality ILIKE 'suspect%')::INT) AS suspect_readings FROM fact_sensor_reading s {VALID} JOIN dim_date d ON d.date_key = s.date_key GROUP BY d.year_month ORDER BY 1""",
        "optimized": """SELECT year_month, SUM(readings) AS readings, SUM(suspect_readings) AS suspect_readings FROM sum_iot_stream_daily GROUP BY 1 ORDER BY 1""",
    },
    {
        "name": "Q25_iot_carrier_scorecard",
        "baseline": """SELECT c.carrier_name, COUNT(*) AS lines, ROUND(100.0 * AVG(r.otif_flag), 2) AS otif_pct, ROUND(SUM(r.freight_cost_usd) / SUM(r.shipped_qty), 4) AS freight_per_pack FROM fact_replenishment r JOIN dim_carrier c ON c.carrier_key = r.carrier_key GROUP BY c.carrier_name ORDER BY 1""",
        "optimized": """SELECT carrier_name, SUM(lines) AS lines, ROUND(100.0 * SUM(otif_lines) / SUM(lines), 2) AS otif_pct, ROUND(SUM(freight_cost_usd) / SUM(shipped_qty), 4) AS freight_per_pack FROM sum_iot_carrier_warehouse GROUP BY 1 ORDER BY 1""",
    },
    {
        "name": "Q26_iot_otif_by_mode",
        "baseline": """SELECT c.transport_mode, COUNT(*) AS lines, ROUND(100.0 * AVG(r.otif_flag), 2) AS otif_pct FROM fact_replenishment r JOIN dim_carrier c ON c.carrier_key = r.carrier_key GROUP BY c.transport_mode ORDER BY 1""",
        "optimized": """SELECT transport_mode, SUM(lines) AS lines, ROUND(100.0 * SUM(otif_lines) / SUM(lines), 2) AS otif_pct FROM sum_iot_carrier_warehouse GROUP BY 1 ORDER BY 1""",
    },
    {
        "name": "Q27_iot_excursions_warehouse_month",
        "baseline": """SELECT w.warehouse_id, d.year_month, COUNT(*) AS episodes, ROUND(SUM(e.duration_hours), 1) AS excursion_hours, ROUND(MAX(e.max_degrees_outside), 2) AS worst_deg FROM fact_shipment_excursion e JOIN dim_warehouse w ON w.warehouse_key = e.warehouse_key JOIN dim_date d ON d.date_key = e.start_date_key GROUP BY 1, 2 ORDER BY 1, 2""",
        "optimized": """SELECT w.warehouse_id, d.year_month, COUNT(*) AS episodes, ROUND(SUM(e.duration_hours), 1) AS excursion_hours, ROUND(MAX(e.max_degrees_outside), 2) AS worst_deg FROM fact_shipment_excursion e JOIN dim_warehouse w ON w.warehouse_key = e.warehouse_key JOIN dim_date d ON d.date_key = e.start_date_key GROUP BY 1, 2 ORDER BY 1, 2""",
    },
    {
        "name": "Q28_iot_batch_trace",
        "baseline": f"""WITH zday AS (SELECT s.zone_key, s.date_key, SUM(s.temp_breach_flag::INT) AS br FROM fact_sensor_reading s {VALID} WHERE {NOSUSP} GROUP BY 1, 2), inv AS (SELECT batch_key, zone_key, snapshot_date_key FROM fact_inventory_snapshot WHERE zone_key IN (SELECT zone_key FROM zday) GROUP BY 1, 2, 3) SELECT b.production_batch_id, z.storage_zone_id, COUNT(*) AS days_stored, COUNT(*) FILTER (WHERE COALESCE(zd.br, 0) > 0) AS days_with_breach, SUM(COALESCE(zd.br, 0)) AS breach_readings FROM inv JOIN dim_batch b ON b.batch_key = inv.batch_key JOIN dim_storage_zone z ON z.zone_key = inv.zone_key LEFT JOIN zday zd ON zd.zone_key = inv.zone_key AND zd.date_key = inv.snapshot_date_key GROUP BY 1, 2 ORDER BY 1, 2""",
        "optimized": """SELECT production_batch_id, storage_zone_id, days_stored, days_with_breach, breach_readings FROM sum_batch_cold_chain_trace ORDER BY 1, 2""",
    },
    {
        "name": "Q29_iot_stream_health_batch",
        "baseline": f"""SELECT s.load_batch_id AS batch_id, COUNT(*) AS readings, SUM(s.temp_breach_flag::INT) AS breach_readings, SUM((f.reading_quality ILIKE 'suspect%')::INT) AS suspect_readings FROM fact_sensor_reading s {VALID} GROUP BY s.load_batch_id ORDER BY 1""",
        "optimized": """SELECT batch_id, SUM(readings) AS readings, SUM(breach_readings) AS breach_readings, SUM(suspect_readings) AS suspect_readings FROM sum_iot_stream_daily GROUP BY 1 ORDER BY 1""",
    },
]
