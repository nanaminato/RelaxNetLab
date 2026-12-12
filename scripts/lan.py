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


def check_stage(stack, streams, blocked, tcp_block=False, pending=None):
    if not streams:
        streams.append(stack.enter_context(socket.create_connection((ENTRY, 48290), 2)))
        for port in (48291, 48292):
            udp = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            udp.settimeout(.35)
            udp.connect((ENTRY, port))
            streams.append(udp)
    token = uuid.uuid4().bytes
    tcp = streams[0]
    tcp.sendall(token)
    if tcp_block:
        tcp.settimeout(.35)
        try:
            tcp.recv(1)
        except socket.timeout:
            pending.append(token)
        else:
            raise RuntimeError("Unexpected TCP delivery")
    else:
        tcp.settimeout(6 if pending else 2)
        expected = b"".join(pending or []) + token
        receive_tcp(tcp, expected)
        if pending:
            pending.clear()
    for udp in streams[1:]:
        udp.send(token)
        try:
            reply = udp.recv(128)
        except socket.timeout:
            if blocked:
                continue
            raise
        if blocked or reply != token:
            raise ValueError("Unexpected UDP response")


def receive_tcp(tcp, token):
    data = bytearray()
    while len(data) < len(token):
        chunk = tcp.recv(len(token)-len(data))
        if not chunk:
            raise EOFError("TCP closed")
        data.extend(chunk)
    if data != token:
        raise ValueError("TCP mismatch")


def verify_path(counts, scenario):
    if not all(counts.get(key) for key in ("tcpUpBytes", "tcpDownBytes")):
        raise RuntimeError("Missing bidirectional TCP evidence")
    ports = [3389, 48201, 48202]
    if not any(counts.get(f"udp{port}Up") and counts.get(f"udp{port}Down") for port in ports):
        raise RuntimeError("Missing bidirectional UDP evidence, check fallback or bypass")
    if scenario == "N11" and not any(counts.get(k) for k in ("udpUpDropped", "udpDownDropped")):
        raise RuntimeError("No UDP traffic observed during interruption")


def run(user, profile, scenario):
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
    command = shlex.join(["timeout", "-k", "2", "42", "python3", "-I", "-c",
                          loader, profile, scenario])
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
        streams = []
        pending = []
        stages = []
        last = {}
        try:
            for line in out:
                message = json.loads(line)
                if message.get("packetCleanup"):
                    confirmed = True
                    continue
                last = message
                if not packet or last["kind"] != "cleanup":
                    print(line, end="", flush=True)
                report.write(line)
                report.flush()
                if last["kind"] == "stage":
                    stages.append(last["udpBlocked"])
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
            verify_path(last["counts"], scenario)


if __name__ == "__main__":
    run(*sys.argv[1:])
