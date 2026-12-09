"""Synthetic data generator for Phase 3 (IoT). One refresh = next calendar month of sensor readings
(9 devices x 8 readings per day, one every 3 hours). A short cooling-failure burst is injected into each
refresh month on one cold-room device. It is SIMULATED and is documented as such in the report."""
import argparse
import json

import numpy as np
import pandas as pd

from config import RAW, DROPZONE, ROOT

STATE_FILE = ROOT / "data" / "iot_generator_state.json"
TS_FMT = "%Y-%m-%dT%H:%M:%SZ"
INTERVAL_H = 3
STATIC_COLS = ["DeviceType", "AssetType", "WarehouseID", "StorageZoneID", "Latitude", "Longitude",
               "StorageMinTempC", "StorageMaxTempC", "MaxHumidityPct", "SourceStream"]


def _read(prefix):
    return pd.read_csv(next(RAW.glob(prefix + "*.csv")), dtype=str)


def _clean(iot):
    """Drop the malformed row(s) and add numeric helper columns."""
    d = iot.dropna(subset=["TemperatureC", "EventTimestampUTC", "DeviceID"]).copy()
    d = d.sort_values(["DeviceID", "EventTimestampUTC"]).reset_index(drop=True)
    for c in ["TemperatureC", "RelativeHumidityPct", "StorageMinTempC", "StorageMaxTempC",
              "MaxHumidityPct", "DataLatencySeconds", "EventSequenceNumber"]:
        d[c + "_n"] = pd.to_numeric(d[c], errors="coerce")
    d["hour"] = pd.to_datetime(d["EventTimestampUTC"]).dt.hour
    d["dev_t"] = np.maximum.reduce([d.StorageMinTempC_n - d.TemperatureC_n,
                                    d.TemperatureC_n - d.StorageMaxTempC_n, np.zeros(len(d))])
    d["dev_h"] = np.maximum(d.RelativeHumidityPct_n - d.MaxHumidityPct_n, 0)
    return d


def learn_rules(d):
    """Learn from history: late-arrival threshold, Critical-severity cut-offs, suspect rate."""
    late = d[d.LateArrivalFlag == "Y"]
    late_thr = late.DataLatencySeconds_n.min() if len(late) else np.inf
    crit = d[d.AlertSeverity == "Critical"]
    cut_t = crit.loc[crit.dev_t > 0, "dev_t"].min()
    cut_h = crit.loc[crit.dev_h > 0, "dev_h"].min()
    return {
        "late_thr": float(late_thr),
        "cut_t": float(cut_t) if pd.notna(cut_t) else 2.0,
        "cut_h": float(cut_h) if pd.notna(cut_h) else 10.0,
        "suspect_rate": float((d.ReadingQuality == "Suspect").mean()),
    }


def learn_profiles(d):
    """Per device: fixed attributes, normal behaviour by hour of day, and value pools to resample from."""
    normal = d[d.ThresholdBreachFlag == "N"]
    profiles = {}
    for dev, g in d.groupby("DeviceID"):
        gn = normal[normal.DeviceID == dev]
        hourly = {}
        for hr, x in gn.groupby("hour"):
            hourly[int(hr)] = (x.TemperatureC_n.mean(), x.TemperatureC_n.std(),
                               x.RelativeHumidityPct_n.mean(), x.RelativeHumidityPct_n.std())
        dev_t = (gn.TemperatureC_n.mean(), gn.TemperatureC_n.std(),
                 gn.RelativeHumidityPct_n.mean(), gn.RelativeHumidityPct_n.std())
        last = g.iloc[-1]
        profiles[dev] = {
            "static": {c: last[c] for c in STATIC_COLS},
            "tmin": float(last.StorageMinTempC_n), "tmax": float(last.StorageMaxTempC_n),
            "hmax": float(last.MaxHumidityPct_n),
            "hourly": hourly, "fallback": dev_t,
            "door_rate": float((g.DoorOpenFlag == "Y").mean()),
            "shock": g.ShockG.tolist(), "battery": g.BatteryLevelPct.tolist(),
            "signal": g.SignalStrengthDbm.tolist(), "latency": g.DataLatencySeconds_n.tolist(),
            "is_cold": "COLD" in dev,
        }
    return profiles


def init_state(iot_raw, d):
    ids = pd.to_numeric(iot_raw["SensorReadingID"].str.split("-").str[-1], errors="coerce")
    return {
        "refresh_no": 0,
        "last_month": pd.to_datetime(d["EventTimestampUTC"]).max().strftime("%Y-%m"),
        "reading_serial": int(ids.max()),
        "seq": {k: int(v) for k, v in d.groupby("DeviceID").EventSequenceNumber_n.max().items()},
    }


def _norm(rng, mean, std, fb_mean, fb_std):
    m = fb_mean if pd.isna(mean) else mean
    s = fb_std if pd.isna(std) else std
    return rng.normal(m, max(float(s), 0.05))


def gen_month(profiles, rules, state, month_start, rng, cols):
    stamps = pd.date_range(month_start, month_start + pd.offsets.MonthBegin(1) - pd.Timedelta(hours=INTERVAL_H),
                           freq=f"{INTERVAL_H}h")
    n = len(stamps)
    # --- simulated cooling failure: one cold device, a smooth rise and fall above its maximum
    cold = sorted(k for k, p in profiles.items() if p["is_cold"])
    burst_dev = cold[(state["refresh_no"] - 1) % len(cold)] if cold else None
    length = min(6 + 2 * (state["refresh_no"] - 1), 12)
    peak = 6.5 + 1.5 * (state["refresh_no"] - 1)
    start = int(rng.integers(int(n * 0.3), int(n * 0.7)))
    ramp = np.sin(np.linspace(0.15, np.pi - 0.15, length)) * peak

    rows = []
    for dev in sorted(profiles):
        p = profiles[dev]
        for i, ts in enumerate(stamps):
            tm, ts_, hm, hs = p["hourly"].get(ts.hour, p["fallback"])
            fm = p["fallback"]
            t = _norm(rng, tm, ts_, fm[0], fm[1])
            h = float(np.clip(_norm(rng, hm, hs, fm[2], fm[3]), 0, 100))
            in_burst = dev == burst_dev and start <= i < start + length
            if in_burst:
                t = p["tmax"] + float(ramp[i - start])
            lat = int(rng.choice(p["latency"]))
            dev_t = max(p["tmin"] - t, t - p["tmax"], 0.0)
            dev_h = max(h - p["hmax"], 0.0)
            temp_b, hum_b = dev_t > 0, dev_h > 0
            thr = temp_b or hum_b
            if not thr:
                sev = "Normal"
            elif dev_t >= rules["cut_t"] or dev_h >= rules["cut_h"]:
                sev = "Critical"
            else:
                sev = "Warning"
            state["seq"][dev] = state["seq"].get(dev, 0) + 1
            r = dict(p["static"])
            r.update({
                "DeviceID": dev, "ShipmentID": "", "SSCC18": "",
                "EventTimestampUTC": ts.strftime(TS_FMT),
                "IngestionTimestampUTC": (ts + pd.Timedelta(seconds=lat)).strftime(TS_FMT),
                "EventSequenceNumber": str(state["seq"][dev]),
                "TemperatureC": f"{t:.2f}", "RelativeHumidityPct": f"{h:.2f}",
                "DoorOpenFlag": "Y" if rng.random() < p["door_rate"] else "N",
                "ShockG": str(rng.choice(p["shock"])), "BatteryLevelPct": str(rng.choice(p["battery"])),
                "SignalStrengthDbm": str(rng.choice(p["signal"])),
                "TemperatureBreachFlag": "Y" if temp_b else "N", "HumidityBreachFlag": "Y" if hum_b else "N",
                "ThresholdBreachFlag": "Y" if thr else "N", "AlertSeverity": sev,
                "ReadingQuality": "Suspect" if (not in_burst and rng.random() < rules["suspect_rate"]) else "Valid",
                "DataLatencySeconds": str(lat), "LateArrivalFlag": "Y" if lat >= rules["late_thr"] else "N",
            })
            rows.append(r)
    out = pd.DataFrame(rows)
    out["_ts"] = out["EventTimestampUTC"]
    out = out.sort_values(["DeviceID", "_ts"]).reset_index(drop=True)
    serial = state["reading_serial"]
    out["SensorReadingID"] = [f"IOTR-{serial + k + 1:010d}" for k in range(len(out))]
    state["reading_serial"] = serial + len(out)
    info = {"burst_device": burst_dev, "burst_from": stamps[start].strftime(TS_FMT),
            "burst_readings": length, "peak_deg_above_max": round(float(peak), 1)}
    return out[cols], info


def run_refresh(months=1):
    iot_raw = _read("07_iot_streaming_data")
    d = _clean(iot_raw)
    rules, profiles = learn_rules(d), learn_profiles(d)
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else init_state(iot_raw, d)
    cols = list(iot_raw.columns)
    DROPZONE.mkdir(parents=True, exist_ok=True)
    written = []
    for _ in range(months):
        state["refresh_no"] += 1
        month_start = pd.Timestamp(state["last_month"] + "-01") + pd.offsets.MonthBegin(1)
        tag = month_start.strftime("%Y-%m")
        rng = np.random.default_rng(seed=3000 + state["refresh_no"])
        df, info = gen_month(profiles, rules, state, month_start, rng, cols)
        p = DROPZONE / f"07_iot_streaming_data_rev_{tag}.csv"
        df.to_csv(p, index=False)
        written.append(p.name)
        print(f"IoT refresh {state['refresh_no']} ({tag}): {p.name} ({len(df):,} rows)")
        print(f"  breaches={int((df.ThresholdBreachFlag == 'Y').sum())}  critical={int((df.AlertSeverity == 'Critical').sum())}"
              f"  suspect={int((df.ReadingQuality == 'Suspect').sum())}  late={int((df.LateArrivalFlag == 'Y').sum())}")
        print(f"  SIMULATED cooling failure: {info}")
        state["last_month"] = tag
        STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return written


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=1)
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    if a.reset and STATE_FILE.exists():
        STATE_FILE.unlink()
    run_refresh(a.months)
