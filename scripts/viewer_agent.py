"""One foreground run on this Windows computer, initiated by its local user."""
import http.client
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
HOST = "nanami.tail70150.ts.net"
BASE = "/api/v1/gateway/runs"


def sample(event):
    if "readyPort" in event:
        return dict(kind="port", counts={"port": event["readyPort"]})
    if "viewer" in event:
        return dict(kind="viewer", counts=event["viewer"])
    if event.get("kind") not in ("stage", "cleanup"):
        raise ValueError("Unexpected relay event")
    raw = event["counts"]
    counts = {k: raw.get(k, 0) for k in ("tcpConnected", "tcpUpBytes", "tcpDownBytes",
                                          "udpUpDropped", "udpDownDropped")}
    for direction in ("Up", "Down"):
        counts["udp"+direction] = sum(v for k, v in raw.items() if re.fullmatch(r"udp\d+"+direction, k))
    return dict(kind="stage" if event["kind"] == "stage" else "totals",
                atMs=event["ms"], counts=counts)


def main(viewer, wait):
    token = sys.stdin.readline().strip()
    claim = str(uuid.uuid4())

    def api(path="", payload=None):
        connection = http.client.HTTPSConnection(HOST, 8443, timeout=5)
        try:
            connection.request("POST" if payload else "GET", BASE+path,
                               json.dumps(payload) if payload else None,
                               {"Authorization":"Bearer "+token, "X-Viewer-Claim":claim,
                                "Content-Type":"application/json"})
            reply = connection.getresponse()
            if reply.status != 200:
                raise RuntimeError(f"Management API returned {reply.status}")
            data = reply.read()
            return json.loads(data) if data else None
        finally:
            connection.close()

    print("Waiting for one RelaxDesk job on the paired gateway.", flush=True)
    deadline = time.monotonic() + int(wait)
    while time.monotonic() < deadline:
        job = next((r for r in api() if r["status"] == "running" and not r["events"]
                    and r["mode"] in ("viewer-auto", "viewer-udp")
                    and r["scenarioId"] in ("N01","N11")), None)
        if job:
            break
        time.sleep(.8)
    else:
        raise TimeoutError("No Viewer job")
    run = str(uuid.UUID(job["runId"]))
    route = "/"+run+"/viewer"
    api(route, {"kind":"claim"})
    flag = ROOT / "reports/control" / (run+".cancel")
    flag.parent.mkdir(parents=True, exist_ok=True)
    status = "failed"
    child = None
    try:
        child = subprocess.Popen(["pwsh", "-NoProfile", "-File", "scripts/lan.ps1",
            "-ProfileName", "desk", "-Scenario", job["scenarioId"], "-ViewerDll", viewer,
            "-ViewerMode", job["mode"][7:]], cwd=ROOT, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, env=dict(os.environ, RELAXNETLAB_RUN_ID=run))
        events = queue.Queue()

        def read():
            for line in child.stdout:
                events.put(line)
            events.put(None)
        threading.Thread(target=read, daemon=True).start()
        check = 0
        while True:
            if time.monotonic() >= check:
                if api("/"+run)["status"] != "running":
                    flag.touch()
                check = time.monotonic()+1
            try:
                line = events.get(timeout=.25)
            except queue.Empty:
                continue
            if line is None:
                break
            if line.startswith(b"{"):
                event = json.loads(line)
                if event.get("cancelled"):
                    continue
                update = sample(event)
                print(update, flush=True)
                api(route, update)
        if child.wait(timeout=5) == 0:
            status = "cancelled" if flag.exists() else "done"
    finally:
        if child and child.poll() is None:
            flag.touch()
            child.wait(timeout=65)
        flag.unlink(missing_ok=True)
        api(route, {"kind":status})
    if status == "failed":
        raise RuntimeError("Viewer or relay failed")


if __name__ == "__main__":
    main(*sys.argv[1:])
