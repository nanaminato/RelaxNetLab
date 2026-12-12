"""One request per systemd-activated Unix connection. Never run caller-supplied commands."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parent
LIMITS = {"durationMs":40000, "lossPercent":100, "delayMs":60, "jitterMs":30,
          "rateMbps":100, "burstPackets":96, "queuePackets":256}


def validate(plan, profile):
    if plan.get("version") != 1 or plan.get("target") != "lab-01" or plan.get("id") != "N90":
        raise ValueError("Invalid plan")
    if plan["protocol"] not in ("all", "tcp", "udp") or len(plan["stages"]) != 3:
        raise ValueError("Invalid protocol or stages")
    stages = []
    for raw in plan["stages"]:
        s = {k:raw.get(k,0) for k in LIMITS}
        if any(type(v) is not int or not 0 <= v <= LIMITS[k] for k,v in s.items()):
            raise ValueError("Invalid stage range")
        advanced = s["lossPercent"] not in (0,100) or any(s[k] for k in LIMITS if k not in ("durationMs","lossPercent"))
        if (s["durationMs"] < (3000 if advanced else 2000) or s["durationMs"]%1000
                or s["jitterMs"]>s["delayMs"] or (s["burstPackets"] and (profile or plan["protocol"]=="tcp"))):
            raise ValueError("Unsupported impairment")
        stages.append(s)
    if sum(s["durationMs"] for s in stages)>40000:
        raise ValueError("Runtime limit")
    if profile=="probe" and (stages[0]["lossPercent"] or stages[2]["lossPercent"] or
        stages[1]["lossPercent"] not in (0,100) or stages[1]["durationMs"]>3000 or stages[2]["durationMs"]<3000):
        raise ValueError("Probe limits")
    return dict(id="N90",version=1,target="lab-01",protocol=plan["protocol"],stages=stages)


def command(req):
    profile, case = req.get("profile"), req["case"]
    if profile not in (None,"desk","rdp","probe") or case not in ("N01","N10","N11","N90","tcp-recovery"):
        raise ValueError("Unknown task")
    args = ["/usr/bin/systemd-run","--quiet","--pipe","--collect","--wait",
            "-p","RuntimeMaxSec=60","-p","TimeoutStopSec=2","-p","KillMode=control-group",
            "-p","NoNewPrivileges=yes","-p","ProtectHome=yes","-p","PrivateTmp=yes"]
    python = ["/usr/bin/python3","-I"]
    if case=="N90":
        plan = validate(req["plan"],profile)
    if profile:
        if case not in ("N01","N11","N90"):
            raise ValueError("Unsupported LAN case")
        if case!="N90":
            args += ["-p","User=nobody"]
        return args + python + [str(BASE/"relay.py"),profile,case] + ([json.dumps(plan)] if case=="N90" else [])
    if case not in ("N90","tcp-recovery"):
        plan = json.loads((BASE/"scenarios"/(case+".json")).read_text())
    args += ["-p","PrivateNetwork=yes","-p","TemporaryFileSystem=/run/netns"]
    return args + python + [str(BASE/"isolated.py"),
                            case if case=="tcp-recovery" else json.dumps(plan),"managed"]


if __name__ == "__main__":
    raw=sys.stdin.buffer.readline(8193)
    if len(raw)>8192 or not raw.endswith(b"\n"):
        sys.exit(2)
    req=json.loads(raw)
    if req=={"case":"health"}:
        print('{"ready":true}')
        sys.exit()
    cmd=command(req)
    with open("/run/relaxnetlab-agent.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # fd 0 is the private socket. The client half-closes it to request cleanup.
        outcome=subprocess.run(cmd,timeout=68,stderr=sys.stderr)
        if outcome.returncode==0:
            print('{"agentComplete":true}',flush=True)
        sys.exit(outcome.returncode)
