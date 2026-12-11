import psycopg2
from config import DB
c = psycopg2.connect(**DB).cursor()
c.execute("select table_name from information_schema.tables where table_schema=%s order by 1", ("public",))
print([r[0] for r in c.fetchall()])
