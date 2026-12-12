"""Windows SSH test launcher. Password arrives only through stdin."""
import base64
import json
from pathlib import Path
import shlex
import sys
import uuid
import os
import threading
import datetime
import zlib

import paramiko

root = Path(__file__).resolve().parents[1]
source = (root / "src/RelaxNetLab.Linux/isolated.py").read_bytes()
blob = base64.b64encode(zlib.compress(source)).decode("ascii")
loader = f"import zlib,base64;exec(zlib.decompress(base64.b64decode('{blob}')))"
unit = ["systemd-run", "--quiet", "--pipe", "--collect", "--wait",
        "-p", "PrivateNetwork=yes", "-p", "TemporaryFileSystem=/run/netns",
        "-p", "RuntimeMaxSec=60", "-p", "TimeoutStopSec=3", "-p", "KillMode=control-group",
        "-p", "ProtectHome=yes", "-p", "PrivateTmp=yes", "-p", "NoNewPrivileges=yes",
        "/usr/bin/python3", "-I", "-c", loader]
if len(sys.argv) != 4:
    raise ValueError("Expected host, user and scenario")
case = sys.argv[3]
name = "relaxnetlab-check-" + uuid.uuid4().hex
unit.insert(1, "--unit=" + name)
if case == "expiry":
    unit.remove("--quiet")
    unit[unit.index("RuntimeMaxSec=60")] = "RuntimeMaxSec=8"
if case in ("tcp-recovery", "congestion", "calibrate", "disconnect", "crash", "expiry"):
    unit.append(sys.argv[3])
elif case == "N90":
    if not os.getenv("RELAXNETLAB_RUN_ID"):
        raise ValueError("Custom plans require a managed run")
    plan = json.loads(os.environ["RELAXNETLAB_PLAN"])
    if plan["id"] != case or plan["target"] != "lab-01":
        raise ValueError("Invalid custom plan")
    unit.append(json.dumps(plan))
elif sys.argv[3] != "baseline":
    scenario = sys.argv[3]
    if scenario not in ("N01", "N10", "N11"):
        raise ValueError("Unsupported scenario")
    plan = json.loads((root / "scenarios" / (scenario + ".json")).read_text(encoding="utf8"))
    unit.append(json.dumps(plan))
run_id = os.getenv("RELAXNETLAB_RUN_ID")
if run_id:
    if case not in ("N01", "N10", "N11", "N90", "tcp-recovery") or str(uuid.UUID(run_id)) != run_id:
        raise ValueError("Invalid managed run")
    cancel = root / "reports" / "control" / (run_id + ".cancel")
    unit.append("managed")
password = sys.stdin.readline().rstrip("\r\n")
with paramiko.SSHClient() as client:
    client.load_host_keys(str(Path.home() / ".ssh/known_hosts"))
    client.connect(sys.argv[1], username=sys.argv[2], password=password,
                   allow_agent=False, look_for_keys=False, timeout=6)
    stdin, stdout, stderr = client.exec_command(
        shlex.join(["sudo", "-S", "-p", "", "--", *unit]), timeout=75)
    stdin.write(password + "\n")
    stdin.flush()
    done = threading.Event()
    if run_id:
        def watch():
            while not done.wait(.1):
                if cancel.exists():
                    stdin.channel.shutdown_write()
                    return
        threading.Thread(target=watch, daemon=True).start()
    else:
        stdin.channel.shutdown_write()
    lines = []
    try:
        for line in stdout:
            lines.append(line)
            print(line, end="", flush=True)
    finally:
        done.set()
    output = "".join(lines)
    errors = stderr.read().decode()
    status = stdout.channel.recv_exit_status()
    if run_id:
        if status == 0 and "PASS private gateway cleanup" in output:
            print(json.dumps({"cleanup": True}), flush=True)
            sys.exit(0)
        sys.exit(1)
    def save_report():
        folder = root / "reports" / name
        folder.mkdir(parents=True)
        samples = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
        report = {"mode": "linux-isolated", "id": name, "case": case,
                  "finished": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  "samples": samples, "status": "passed"}
        (folder / "run.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        print(f"Report: reports/{name}/run.json")

    if case not in ("crash", "expiry"):
        print(errors, file=sys.stderr, end="")
        if status == 0 and "PASS private gateway cleanup" in output:
            save_report()
        sys.exit(status)
    if not status or "fault-armed" not in output or (case == "crash" and status != 71):
        raise RuntimeError(f"Incorrect failure status: {status} {errors}")
    if case == "expiry" and "timeout" not in errors.lower():
        raise RuntimeError(f"Missing watchdog timeout: {status} {errors}")
    _, state, _ = client.exec_command("systemctl show -p ActiveState --value " + name + ".service")
    if state.read().decode().strip() != "inactive":
        raise RuntimeError("Fixture still active")
    print(f"PASS {case}: disposable service inactive")
    save_report()
