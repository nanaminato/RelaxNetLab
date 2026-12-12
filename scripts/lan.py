"""Send a bounded relay over authenticated SSH. Keep credentials off argv."""
import base64
import json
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


def check_stage(stack, streams, blocked):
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
    data = bytearray()
    while len(data) < len(token):
        chunk = tcp.recv(len(token)-len(data))
        if not chunk:
            raise EOFError("TCP closed")
        data.extend(chunk)
    if data != token:
        raise ValueError("TCP mismatch")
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


def run(user, profile, scenario):
    if profile not in ("probe", "desk", "rdp") or scenario not in ("N01", "N11"):
        raise ValueError("Unknown LAN case")
    source = (ROOT / "src/RelaxNetLab.Linux/lan.py").read_bytes()
    blob = base64.b64encode(zlib.compress(source)).decode("ascii")
    loader = f"import zlib,base64;exec(zlib.decompress(base64.b64decode('{blob}')))"
    command = shlex.join(["timeout", "-k", "2", "42", "python3", "-I", "-c",
                          loader, profile, scenario])
    folder = ROOT / "reports" / "lan"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (uuid.uuid4().hex + ".jsonl")
    print(path, flush=True)
    with ExitStack() as stack:
        client = stack.enter_context(paramiko.SSHClient())
        client.load_host_keys(str(Path.home() / ".ssh/known_hosts"))
        client.connect(ENTRY, username=user, password=sys.stdin.readline().rstrip("\r\n"),
                       allow_agent=False, look_for_keys=False, timeout=6)
        report = stack.enter_context(path.open("x", encoding="utf8"))
        control, out, err = client.exec_command(command, timeout=48)
        streams = []
        stages = []
        last = {}
        try:
            for line in out:
                last = json.loads(line)
                print(line, end="", flush=True)
                report.write(line)
                report.flush()
                if last["kind"] == "stage":
                    stages.append(last["udpBlocked"])
                    if profile == "probe":
                        check_stage(stack, streams, stages[-1])
        finally:
            control.channel.shutdown_write()
        errors = err.read().decode()
        if out.channel.recv_exit_status() or errors:
            raise RuntimeError(errors or "Relay failed")
        if stages != [False, scenario == "N11", False] or last.get("kind") != "cleanup":
            raise RuntimeError("Incomplete run")
        if profile == "probe":
            print("PASS persistent TCP and two UDP mappings")


if __name__ == "__main__":
    run(*sys.argv[1:])
