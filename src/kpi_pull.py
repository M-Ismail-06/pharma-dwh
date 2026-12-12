import duckdb, sys
sys.path.insert(0, "src")
c = duckdb.connect("data/warehouse/pharma_dwh.duckdb", read_only=True)
Q = """select count(*), sum((f.reading_quality ilike 'suspect%')::int), sum((s.temp_breach_flag and f.reading_quality not ilike 'suspect%')::int), sum((f.reading_quality not ilike 'suspect%')::int), sum((f.alert_severity = 'Critical')::int), round(sum(case when f.reading_quality not ilike 'suspect%' then s.degrees_outside_range else 0 end) * 3, 2), round(avg(s.latency_seconds), 2) from fact_sensor_reading s join dim_reading_flags f on f.flag_key = s.flag_key where s.date_key <= """
print("cols: readings, suspect, breaches_valid, valid_readings, critical, degree_hours, avg_latency")
for lab, k in [("initial", 20251231), ("refresh1", 20260131), ("refresh2", 20260228)]:
    print(lab, c.execute(Q + str(k)).fetchone())
print(c.execute("select alert_severity, count(*) from fact_sensor_reading s join dim_reading_flags f on f.flag_key = s.flag_key group by 1").fetchall())
import psycopg2
from config import DB
p = psycopg2.connect(**DB)
cur = p.cursor()
cur.execute("select table_name from information_schema.tables where table_schema='public' and (table_name ilike '%reject%' or table_name ilike '%violation%' or table_name ilike '%validation%' or table_name ilike '%manufacturer_deliv%') order by 1")
for (t,) in cur.fetchall():
    cur.execute("select column_name from information_schema.columns where table_name=%s order by ordinal_position", (t,))
    cols = [r[0] for r in cur.fetchall()]
    cur.execute(f"select count(*) from {t}")
    print("==", t, cur.fetchone()[0], "rows;", cols)
    if "batch_id" in cols and "temperatureexcursionflag" not in cols:
        cur.execute(f"select batch_id, count(*) from {t} group by 1 order by 1")
        print("   by batch:", cur.fetchall())
    if "temperatureexcursionflag" in cols:
        try:
            cur.execute(f"select count(*), count(*) filter (where temperaturemonitoringrequiredflag='Y'), count(*) filter (where temperatureexcursionflag='Y') from {t}")
            print("   lines, monitored, excursions:", cur.fetchone())
        except Exception as e:
            print("   count failed:", str(e).splitlines()[0])
            p.rollback()
