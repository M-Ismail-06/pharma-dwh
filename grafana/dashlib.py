import json
DS = {"type": "grafana-postgresql-datasource", "uid": "staging-postgres"}
STAT = {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}
_n = [0]


def panel(kind, title, sql, x, y, w, h, unit=None, fmt="table", steps=None, options=None, decimals=None):
    _n[0] += 1
    d = {}
    if unit:
        d["unit"] = unit
    if decimals is not None:
        d["decimals"] = decimals
    if steps:
        d["thresholds"] = {"mode": "absolute", "steps": steps}
    p = {"id": _n[0], "type": kind, "title": title, "datasource": DS,
         "gridPos": {"x": x, "y": y, "w": w, "h": h},
         "targets": [{"refId": "A", "datasource": DS, "format": fmt, "rawQuery": True, "editorMode": "code", "rawSql": sql}],
         "fieldConfig": {"defaults": d, "overrides": []}}
    if options:
        p["options"] = options
    return p


def save(fname, uid, title, tags, panels, t_from="2023-01-01T00:00:00Z", t_to="2026-03-01T00:00:00Z"):
    d = {"uid": uid, "title": title, "tags": tags, "timezone": "browser", "schemaVersion": 39,
         "version": 0, "refresh": "", "time": {"from": t_from, "to": t_to}, "panels": panels}
    with open(f"grafana/dashboards/{fname}", "w") as f:
        json.dump(d, f, indent=1)
    print("wrote", fname, len(panels), "panels")
