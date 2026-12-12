from dashlib import panel, save, STAT
P = []
G = [{"color": "green", "value": None}]
P.append(panel("stat", "Readings loaded", "SELECT sum(readings) AS readings FROM bi_iot_stream_daily", 0, 0, 4, 4, options=STAT))
P.append(panel("stat", "Rows rejected", "SELECT coalesce(sum(rows_rejected),0) AS rejected FROM bi_stream_batch_log", 4, 0, 4, 4, steps=[{"color": "green", "value": None}, {"color": "orange", "value": 1}], options=STAT))
P.append(panel("stat", "Suspect reading rate", "SELECT 100.0*sum(suspect_readings)/sum(readings) AS suspect_pct FROM bi_iot_stream_daily", 8, 0, 4, 4, unit="percent", decimals=2, options=STAT))
P.append(panel("stat", "Avg latency", "SELECT sum(avg_latency_s*readings)/sum(readings) AS avg_latency FROM bi_iot_stream_daily", 12, 0, 4, 4, unit="s", decimals=1, options=STAT))
P.append(panel("stat", "Worst daily p95 latency", "SELECT max(p95_latency_s) AS p95 FROM bi_iot_stream_daily", 16, 0, 4, 4, unit="s", decimals=0, options=STAT))
P.append(panel("stat", "Batches loaded", "SELECT count(*) AS batches FROM bi_stream_batch_log", 20, 0, 4, 4, options=STAT))
P.append(panel("timeseries", "Readings ingested per day", "SELECT full_date::timestamp AS time, sum(readings) AS readings FROM bi_iot_stream_daily GROUP BY 1 ORDER BY 1", 0, 4, 12, 8, fmt="time_series"))
P.append(panel("timeseries", "Ingestion latency per day (avg vs p95)", "SELECT full_date::timestamp AS time, avg(avg_latency_s) AS avg_latency_s, max(p95_latency_s) AS p95_latency_s FROM bi_iot_stream_daily GROUP BY 1 ORDER BY 1", 12, 4, 12, 8, unit="s", fmt="time_series"))
P.append(panel("timeseries", "Data quality per month (late, suspect, low battery)", "SELECT (year_month||'-01')::timestamp AS time, sum(late_arrivals) AS late_arrivals, sum(suspect_readings) AS suspect, sum(low_battery_readings) AS low_battery FROM bi_iot_stream_daily GROUP BY year_month ORDER BY 1", 0, 12, 12, 8, fmt="time_series"))
P.append(panel("timeseries", "Temperature breach readings per month", "SELECT (year_month||'-01')::timestamp AS time, sum(breach_readings) AS breaches FROM bi_iot_stream_daily GROUP BY year_month ORDER BY 1", 12, 12, 12, 8, fmt="time_series"))
P.append(panel("table", "Micro-batch log", "SELECT batch_id, run_ts, source_file, rows_staged, rows_valid, rows_rejected, rows_loaded, breach_rows, suspect_rows, duration_seconds, status FROM bi_stream_batch_log ORDER BY run_ts DESC", 0, 20, 24, 7))
save("de-4-iot-streaming.json", "de-iot-streaming", "DE-4 IoT streaming ingestion", ["phase3", "data-engineering"], P)
