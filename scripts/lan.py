"""Send a bounded relay over authenticated SSH. Keep credentials off argv."""
import base64
import json
import os
import threading
import time
from pathlib import Path
import shlex
import socket
import sys
import uuid
import zlib
from contextlib import ExitStack

import paramiko

ROOT = Path(__file__).resolve().parents[1]
ENTRY = "192.168.1.4"


sys.path.insert(0, str(ROOT / "src/RelaxNetLab.Linux"))
from probes import check_stage, verify_path


def run(user, profile, scenario, viewer=None, viewer_mode="auto"):
    if viewer and (profile != "desk" or scenario not in ("N01", "N11")):
        raise ValueError("Viewer requires desk N01 or N11")
    if profile not in ("probe", "desk", "rdp") or scenario not in ("N01", "N11", "CHECK", "N90"):
        raise ValueError("Unknown LAN case")
    if scenario == "CHECK" and profile == "probe":
        raise ValueError("Select desk or rdp for route checks")
    source = (ROOT / "src/RelaxNetLab.Linux/lan.py").read_bytes()
    packet = scenario == "N90"
    if packet:
        plan = json.loads(os.environ["RELAXNETLAB_PLAN"])
        source = (ROOT / "src/RelaxNetLab.Linux/packet.py").read_bytes()+b"\n"+source
    blob = base64.b64encode(zlib.compress(source)).decode("ascii")
    loader = f"import zlib,base64;exec(zlib.decompress(base64.b64decode('{blob}')))"
    command = shlex.join(["timeout", "-k", "2", "55" if viewer else "42", "python3", "-I", "-c",
                          loader, profile, scenario] + (["negotiated"] if viewer else []))
    if packet:
        command = shlex.join(["sudo","-S","-p","","--","systemd-run","--quiet","--pipe","--collect","--wait",
                              "-p","RuntimeMaxSec=55","-p","TimeoutStopSec=2","-p","KillMode=control-group",
                              "-p","ProtectHome=yes","-p","PrivateTmp=yes","-p","NoNewPrivileges=yes",
                              "/usr/bin/python3","-I","-c",loader,profile,scenario,json.dumps(plan)])
    folder = ROOT / "reports" / "lan"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (uuid.uuid4().hex + ".jsonl")
    print(path, flush=True)
    with ExitStack() as stack:
        client = stack.enter_context(paramiko.SSHClient())
        client.load_host_keys(str(Path.home() / ".ssh/known_hosts"))
        password = sys.stdin.readline().rstrip("\r\n")
        client.connect(ENTRY, username=user, password=password,
                       allow_agent=False, look_for_keys=False, timeout=6)
        report = stack.enter_context(path.open("x", encoding="utf8"))
        control, out, err = client.exec_command(command, timeout=48)
        confirmed = False
        if packet:
            control.write(password+"\n")
            control.flush()
        done = threading.Event()
        run_id = os.getenv("RELAXNETLAB_RUN_ID")
        if run_id:
            flag = ROOT / "reports/control" / (str(uuid.UUID(run_id)) + ".cancel")

            def watch():
                while not done.wait(.1):
                    if flag.exists():
                        control.channel.shutdown_write()
                        return

            threading.Thread(target=watch, daemon=True).start()
        process = None
        port = None
        requested = []
        streams = []
        pending = []
        stages = []
        last = {}
        try:
            for line in out:
                message = json.loads(line)
                if viewer and "readyPort" in message:
                    if not process or not requested or message["readyPort"] != requested.pop(0):
                        raise RuntimeError("Unexpected port response")
                    print(json.dumps(message), flush=True)
                    process.stdin.write(b"ready\n")
                    process.stdin.flush()
                    continue
                if message.get("packetCleanup"):
                    confirmed = True
                    continue
                last = message
                if not packet or last["kind"] != "cleanup":
                    print(line, end="", flush=True)
                if viewer:
                    last["observedLocalMs"] = time.time_ns() // 1_000_000
                    line = json.dumps(last) + "\n"
                report.write(line)
                report.flush()
                if last["kind"] == "stage":
                    stages.append(last["udpBlocked"])
                    if viewer and len(stages) == 3:
                        restored_ms = last["observedLocalMs"]
                    if viewer and len(stages) == 1:
                        from viewer_probe import launch
                        def request_port(value):
                            requested.append(value)
                            control.write(str(value)+"\n")
                            control.flush()
                        process, port = launch(viewer, path, stack, viewer_mode, request_port)
                    if scenario == "CHECK":
                        port = 48200 if profile == "desk" else 3389
                        with socket.create_connection((ENTRY, port), 6) as conn:
                            conn.recv(1)
                        control.channel.shutdown_write()
                    elif profile == "probe":
                        started = time.monotonic()
                        denied = packet and last["lossPercent"]==100
                        # A concurrent cancellation may close the echo sockets first.
                        # Keep draining SSH until the supervisor confirms cleanup.
                        try:
                            check_stage(stack, streams, stages[-1] or (denied and plan["protocol"]!="tcp"),
                                        denied and plan["protocol"]!="udp", pending)
                        except (OSError, EOFError, RuntimeError, ValueError):
                            if not run_id or not flag.exists():
                                raise
                            continue
                        if packet:
                            print("Probe elapsed ms",round((time.monotonic()-started)*1000,1),flush=True)
        finally:
            done.set()
            control.channel.shutdown_write()
        errors = err.read().decode().strip()
        if out.channel.recv_exit_status() or errors:
            raise RuntimeError(errors or "Relay failed")
        if packet:
            if not confirmed or last.get("kind")!="cleanup":
                raise RuntimeError("Private hop cleanup unconfirmed")
            print(json.dumps(last),flush=True)
        if run_id and flag.exists() and last.get("kind") == "cleanup":
            print(json.dumps({"cancelled": True}), flush=True)
            return
        if scenario == "CHECK":
            if last.get("kind") != "cleanup" or last["counts"].get("tcpConnected") != 1:
                raise RuntimeError("Upstream TCP connection unconfirmed")
            print("PASS upstream TCP connect only")
            return
        expected_stages = ([stage["lossPercent"] == 100 and plan["protocol"] != "tcp"
                            for stage in plan["stages"]] if packet else [False, scenario == "N11", False])
        if stages != expected_stages or last.get("kind") != "cleanup":
            raise RuntimeError("Incomplete run")
        if packet:
            counts=last["counts"]
            if not all(counts.get("hop"+d+"Packets",0)+counts.get("hop"+d+"Drops",0) for d in ("Up","Down")):
                raise RuntimeError("Missing packet path evidence")
            if profile!="probe":
                if plan["protocol"] == "tcp":
                    if not all(counts.get(k) for k in ("tcpUpBytes","tcpDownBytes")):
                        raise RuntimeError("Missing TCP exchange")
                else:
                    verify_path(counts, scenario)
            elif pending or counts.get("tcpConnected") != 1:
                raise RuntimeError("Persistent TCP stream unconfirmed")
        elif profile == "probe":
            counts = last["counts"]
            expected = 2 if scenario == "N11" else 0
            for key in ("udpUpDropped", "udpDownDropped"):
                if counts.get(key, 0) != expected:
                    raise RuntimeError(f"Unexpected {key}")
            print("PASS persistent TCP, two UDP mappings and bidirectional counters")
        else:
            verify_path(last["counts"], scenario, port)
            if process:
                from viewer_probe import summarize
                summarize(process, path, scenario, restored_ms, viewer_mode)


if __name__ == "__main__":
    run(*sys.argv[1:])
