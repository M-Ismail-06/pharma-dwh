from dashlib import panel, save, STAT
HRS = [0, 3, 6, 9, 12, 15, 18, 21]
cols = ", ".join(f'sum(breach_readings) FILTER (WHERE hour_of_day={h}) AS "{h:02d}h"' for h in HRS)
P = []
P.append(panel("stat", "Excursion episodes", "SELECT count(*) AS episodes FROM bi_iot_excursions", 0, 0, 4, 4, options=STAT))
P.append(panel("stat", "Breach rate (valid readings)", "SELECT 100.0*sum(breach_readings)/sum(readings) AS pct FROM bi_iot_excursion_heatmap", 4, 0, 4, 4, unit="percent", decimals=2, options=STAT))
P.append(panel("stat", "Thermal exposure (degree-hours)", "SELECT sum(degree_hours) AS dh FROM bi_iot_excursion_heatmap", 8, 0, 4, 4, decimals=0, options=STAT))
P.append(panel("stat", "Worst excursion (deg outside range)", "SELECT max(max_degrees_outside) AS worst FROM bi_iot_excursions", 12, 0, 4, 4, decimals=2, options=STAT))
P.append(panel("stat", "Longest excursion (hours)", "SELECT max(duration_hours) AS hrs FROM bi_iot_excursions", 16, 0, 4, 4, decimals=1, options=STAT))
P.append(panel("stat", "Night share of breaches", "SELECT 100.0*sum(breach_readings) FILTER (WHERE shift_name='Night')/NULLIF(sum(breach_readings),0) AS pct FROM bi_iot_excursion_heatmap", 20, 0, 4, 4, unit="percent", decimals=1, options=STAT))
h1 = panel("table", "Heatmap: breaches by warehouse / zone and hour of day", f"SELECT warehouse_id || ' ' || storage_condition AS \"Warehouse / zone\", {cols} FROM bi_iot_excursion_heatmap GROUP BY 1 ORDER BY 1", 0, 4, 12, 8)
h2 = panel("table", "Heatmap: breaches by weekday and hour of day", f"SELECT day_name AS \"Weekday\", {cols} FROM bi_iot_excursion_heatmap GROUP BY day_of_week, day_name ORDER BY day_of_week", 12, 4, 12, 8)
for h in (h1, h2):
    d = h["fieldConfig"]["defaults"]
    d["color"] = {"mode": "continuous-GrYlRd"}
    d["custom"] = {"cellOptions": {"type": "color-background", "mode": "gradient"}}
    h["fieldConfig"]["overrides"] = [{"matcher": {"id": "byRegexp", "options": "Warehouse.*|Weekday"}, "properties": [{"id": "custom.cellOptions", "value": {"type": "auto"}}]}]
P += [h1, h2]
P.append(panel("barchart", "Thermal exposure (degree-hours) by shift", "SELECT shift_name AS shift, sum(degree_hours) AS degree_hours, sum(breach_readings) AS breaches FROM bi_iot_excursion_heatmap GROUP BY shift_name ORDER BY 2 DESC", 0, 12, 8, 8))
P.append(panel("timeseries", "Excursion episodes per month", "SELECT date_trunc('month', to_date(start_date_key::text,'YYYYMMDD'))::timestamp AS time, count(*) AS episodes FROM bi_iot_excursions GROUP BY 1 ORDER BY 1", 8, 12, 16, 8, fmt="time_series"))
P.append(panel("table", "Worst 10 excursions", "SELECT d.device_id, d.warehouse_id, d.storage_zone_id, e.start_ts, e.readings_count, e.duration_hours, round(e.max_degrees_outside::numeric,2) AS max_deg_outside, e.peak_temp_c FROM bi_iot_excursions e JOIN bi_dim_device d ON d.device_key = e.device_key ORDER BY e.max_degrees_outside DESC, e.duration_hours DESC LIMIT 10", 0, 20, 14, 8))
P.append(panel("table", "Exposure by device", "SELECT d.device_id, d.warehouse_id, d.asset_type, count(*) AS episodes, round(sum(e.duration_hours)::numeric,1) AS excursion_hours, round(max(e.max_degrees_outside)::numeric,2) AS worst_deg FROM bi_iot_excursions e JOIN bi_dim_device d ON d.device_key = e.device_key GROUP BY 1,2,3 ORDER BY 4 DESC", 14, 20, 10, 8))
T = "bi_batch_cold_chain_trace"
P.append(panel("stat", "Batches stored in monitored zones", f"SELECT count(DISTINCT production_batch_id) AS batches FROM {T}", 0, 28, 6, 4, options=STAT))
P.append(panel("stat", "Batches with excursion exposure", f"SELECT count(DISTINCT production_batch_id) FILTER (WHERE cold_chain_status = 'Excursion exposure') AS batches FROM {T}", 6, 28, 6, 4, options=STAT))
Q = "SELECT production_batch_id AS batch, medicine_id, carriers, shipment_lines, otif_pct, warehouse_id, storage_zone_id AS zone, days_stored, days_with_breach, breach_readings, degree_hours, max_deg_outside, unit_days_on_breach_days, cold_chain_status, quality_test_status FROM " + T + " ORDER BY degree_hours DESC, production_batch_id"
t = panel("table", "Batch trace: carrier, storage zone and cold-chain exposure (filter by batch, medicine or zone)", Q, 0, 32, 24, 9)
t["fieldConfig"]["defaults"]["custom"] = {"filterable": True}
P.append(t)
save("bi-7-iot-excursion-heatmap.json", "bi-iot-excursions", "BI-7 Cold-chain excursion heatmap and batch trace", ["phase3", "bi"], P)
