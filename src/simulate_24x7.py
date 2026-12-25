"""Multi-threaded 24/7 operational data simulator across all 3 data marts (7 source streams).
Runs SDI (master/sales/hospital), IER (mfg/delivery/warehouse), and EET (IoT sensor stream)
concurrently using ThreadPoolExecutor to simulate continuous 24/7 supply chain operations.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import time

import generator as gen_sdi
import generator_ier as gen_ier
import generator_iot as gen_iot
from config import DROPZONE


def _run_sdi(months):
    t0 = time.perf_counter()
    files = gen_sdi.run_refresh(months=months)
    return {"domain": "SDI (Master/Sales/Hospital)", "files": files, "seconds": round(time.perf_counter() - t0, 2)}


def _run_ier(months):
    t0 = time.perf_counter()
    files = gen_ier.run_refresh(months=months)
    return {"domain": "IER (Mfg/Delivery/Warehouse)", "files": files, "seconds": round(time.perf_counter() - t0, 2)}


def _run_iot(months):
    t0 = time.perf_counter()
    try:
        files = gen_iot.run_refresh(months=months)
    except StopIteration:
        # Fallback if 07_iot_streaming_data*.csv is in data/processed instead of data/raw
        from config import PROCESSED
        import pandas as pd
        p_files = sorted(PROCESSED.glob("07_iot*.csv"))
        if not p_files:
            return {"domain": "EET (IoT Stream)", "files": [], "seconds": round(time.perf_counter() - t0, 2), "note": "No raw/processed IoT seed found"}
        gen_iot._read = lambda prefix: pd.read_csv(p_files[0], dtype=str)
        files = gen_iot.run_refresh(months=months)
    return {"domain": "EET (IoT Stream)", "files": files, "seconds": round(time.perf_counter() - t0, 2)}


def simulate_24x7(months=1, max_workers=3):
    DROPZONE.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [
            pool.submit(_run_sdi, months),
            pool.submit(_run_ier, months),
            pool.submit(_run_iot, months),
        ]
        for fut in as_completed(futures):
            res = fut.result()
            results.append(res)
            print(f"[24/7 Sim] {res['domain']} -> {len(res['files'])} file(s) in {res['seconds']}s")
    print(f"[24/7 Sim] All concurrent streams finished in {time.perf_counter() - t0:.2f}s")
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=1)
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    simulate_24x7(months=a.months, max_workers=a.workers)
