import json, sys, glob
sys.path.insert(0, "src")
import psycopg2
from config import DB
con = psycopg2.connect(**DB)
cur = con.cursor()
for f in sorted(glob.glob("grafana/dashboards/" + (sys.argv[1] if len(sys.argv) > 1 else "*") + ".json")):
    for p in json.load(open(f))["panels"]:
        try:
            cur.execute(p["targets"][0]["rawSql"])
            print("OK  ", p["title"], "->", cur.fetchall()[:1])
        except Exception as e:
            con.rollback()
            print("FAIL", p["title"], str(e).splitlines()[0])
