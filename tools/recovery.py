"""Observe four explicitly selected pixels. Store only decoded marker changes."""
import argparse
import ctypes
from datetime import datetime
import json
import os
from pathlib import Path
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]


def decode(colors):
    if any(c == 0xffffffff for c in colors):
        return None
    rgb = [(c & 255, c >> 8 & 255, c >> 16 & 255) for c in colors]
    a, b, c, d = rgb
    if not (a[0] < 80 and min(a[1:]) > 170 and d[1] < 80 and min(d[0], d[2]) > 170):
        return None
    if any(not (max(v) < 80 or min(v) > 170) for v in (b, c)):
        return None
    return int(b[0] > 170) + 2 * int(c[0] > 170)


def measure(samples, blocked, restored):
    before = [t for t, n in samples if n is not None and blocked-2000 <= t < blocked]
    if len(before) < 5:
        raise ValueError("Insufficient visible marker changes before interruption")
    window = [(t, n) for t, n in samples if before[-1] <= t <= restored+18000]
    if any(n is None for t, n in window):
        raise ValueError("Marker lost or sampling stalled")
    after = [t for t, n in window if t >= restored]
    if not after:
        raise ValueError("No observed change after restoration")
    changes = [t for t, n in window if t <= after[0]]
    return {"firstChangeAfterRestoreMs": after[0]-restored,
            "maxChangeGapMs": max(b-a for a, b in zip(changes, changes[1:])),
            "changesDuringBlock": sum(blocked <= t < restored for t in changes)}


def capture(x, y, step):
    user = ctypes.windll.user32
    user.SetProcessDPIAware()
    user.GetDC.restype = ctypes.c_void_p
    dc = ctypes.c_void_p(user.GetDC(None))
    pixel = ctypes.windll.gdi32.GetPixel
    pixel.restype = ctypes.c_uint32
    samples = []
    end = time.monotonic()+75
    last = None
    previous = None
    try:
        while time.monotonic() < end:
            colors = [pixel(dc, round(x+i*step), y) for i in (-1.5,-.5,.5,1.5)]
            n = decode(colors)
            now = time.time_ns()//1000000
            if previous is not None and not 0 <= now-previous <= 150:
                samples.append([now, None])
                last = None
            if n != last:
                samples.append([now, n])
                last = n
            previous = now
            time.sleep(.02)
    finally:
        user.ReleaseDC(None, dc)
    return samples


def fetch(run_id):
    token = os.getenv("RELAXNETLAB_READ_TOKEN") or os.environ["RELAXNETLAB_TOKEN"]
    url = f"http://127.0.0.1:5187/api/v1/gateway/runs/{run_id}"
    req = urllib.request.Request(url, headers={"Authorization": "Bearer "+token})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=4) as data:
        return json.load(data)


def analyze(samples, run):
    if (run["mode"] not in ("lan-desk", "lan-rdp") or run["scenarioId"] != "N11"
            or run["status"] != "completed"):
        raise ValueError("Expected completed N11 LAN desktop run")
    stages = [e for e in run["events"] if e["kind"] == "stage"]
    if [e["lossPercent"] for e in stages] != [0, 100, 0]:
        raise ValueError("Unexpected timeline")
    times = [round(datetime.fromisoformat(e["observedUtc"]).timestamp()*1000) for e in stages]
    return measure(samples, times[1], times[2])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("x", type=int)
    parser.add_argument("y", type=int)
    parser.add_argument("--step", type=int, default=80)
    args = parser.parse_args()
    print("Sampling for 75 seconds. Start the desktop N11 run now.", flush=True)
    samples = capture(args.x, args.y, args.step)
    run_id = uuid.UUID(input("Run UUID: ").strip())
    result = analyze(samples, fetch(run_id))
    path = ROOT / "reports" / "lan" / f"{run_id}.recovery.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(runId=str(run_id), **result, samples=samples)), encoding="utf8")
    print(result, path)
