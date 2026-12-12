"""Short-lived Linux adapter. Run only in a disposable systemd network and mount namespace."""
import contextlib
import json
import os
import socket
import subprocess
import sys
import time


def execute(*args, data=None):
    process = subprocess.run(args, input=data, capture_output=True, text=True, timeout=6)
    if process.returncode:
        raise RuntimeError(f"{args[0]} failed: {process.stderr.strip()}")
    return process.stdout.strip()


def guard():
    if os.readlink("/proc/self/ns/net") == os.readlink("/proc/1/ns/net"):
        raise RuntimeError("Refusing host network")
    if set(os.listdir("/sys/class/net")) != {"lo"}:
        raise RuntimeError("Expected empty private network")
    if execute("findmnt", "-n", "-o", "FSTYPE", "-M", "/run/netns") != "tmpfs":
        raise RuntimeError("Private netns mount required")
    if os.listdir("/run/netns"):
        raise RuntimeError("Unexpected namespace entries")


def peer(ns, *args):
    return ["ip", "netns", "exec", ns, *args]


def link(ns, port, subnet):
    execute("ip", "link", "add", port, "type", "veth", "peer", "name", "eth0", "netns", ns)
    execute("ip", "addr", "add", subnet + ".1/30", "dev", port)
    execute("ip", "link", "set", port, "up")
    execute("ip", "-n", ns, "addr", "add", subnet + ".2/30", "dev", "eth0")
    execute("ip", "-n", ns, "link", "set", "lo", "up")
    execute("ip", "-n", ns, "link", "set", "eth0", "up")


@contextlib.contextmanager
def topology():
    guard()
    created = []
    try:
        for ns, port, subnet in [("client", "front", "192.0.2"), ("server", "back", "198.51.100")]:
            execute("ip", "netns", "add", ns)
            created.append(ns)
            link(ns, port, subnet)
        execute("sysctl", "-q", "-w", "net.ipv4.ip_forward=1")
        execute("nft", "-f", "-", data="""
table ip lab {
  chain incoming {
    type nat hook prerouting priority dstnat; policy accept;
    iifname "front" ip daddr 192.0.2.1 tcp dport 48100 counter dnat to 198.51.100.2
    iifname "front" ip daddr 192.0.2.1 udp dport 48100 counter dnat to 198.51.100.2
  }
  chain outgoing {
    type nat hook postrouting priority srcnat; policy accept;
    oifname "back" ip daddr 198.51.100.2 counter snat to 198.51.100.1
  }
}
""")
        yield
    finally:
        for ns in reversed(created):
            execute("ip", "netns", "del", ns)
    if os.listdir("/run/netns"):
        raise RuntimeError("Namespace cleanup incomplete")


ECHO = """
import socket, selectors
loop = selectors.DefaultSelector()
for typ in [socket.SOCK_STREAM, socket.SOCK_DGRAM]:
    s = socket.socket(type=typ)
    s.bind(('198.51.100.2', 48100))
    if typ == socket.SOCK_STREAM: s.listen()
    loop.register(s, selectors.EVENT_READ)
print('ready', flush=True)
while True:
    for key, _ in loop.select():
        s = key.fileobj
        if s.type == socket.SOCK_STREAM:
            conn, addr = s.accept()
            with conn:
                conn.settimeout(2)
                try: conn.sendall(conn.recv(256))
                except OSError: pass
        else:
            body, addr = s.recvfrom(256)
            s.sendto(body, addr)
"""

PROBE = """
import json, socket, time
results = {}
for name, typ in [('tcp',socket.SOCK_STREAM), ('udp',socket.SOCK_DGRAM)]:
    with socket.socket(type=typ) as s:
        s.settimeout(.4)
        start = time.monotonic()
        try:
            s.connect(('192.0.2.1',48100))
            s.sendall(b'x')
            if s.recv(1) != b'x': raise RuntimeError('Invalid echo')
            results[name] = round((time.monotonic()-start)*1000, 2)
        except TimeoutError:
            results[name] = None
print(json.dumps(results))
"""


@contextlib.contextmanager
def echo_server():
    with subprocess.Popen(peer("server", "python3", "-I", "-c", ECHO),
                          stdout=subprocess.PIPE, text=True) as p:
        try:
            if p.stdout.readline().strip() != "ready":
                raise RuntimeError("Echo server unavailable")
            yield
        finally:
            p.terminate()
            p.wait(timeout=3)


def probe():
    return json.loads(execute(*peer("client", "python3", "-I", "-c", PROBE)))


def baseline():
    result = probe()
    if None in result.values():
        raise RuntimeError("Missing TCP/UDP echo")
    print(json.dumps({"baseline_ms": result}), flush=True)


def clear():
    for port in ("front", "back"):
        if "netem" in execute("tc", "qdisc", "show", "dev", port):
            execute("tc", "qdisc", "del", "dev", port, "root")


def prepare(protocol):
    for port in ("front", "back"):
        if protocol == "all":
            parent = ["root"]
        else:
            execute("tc", "qdisc", "add", "dev", port, "root", "handle", "1:", "prio",
                    "bands", "2", "priomap", *(["0"] * 16))
            parent = ["parent", "1:2"]
        execute("tc", "qdisc", "add", "dev", port, *parent, "handle", "10:", "netem", "loss", "0%")
        if protocol != "all":
            execute("tc", "filter", "add", "dev", port, "protocol", "ip", "parent", "1:",
                    "flower", "ip_proto", protocol, "classid", "1:2")


def set_loss(protocol, loss):
    parent = "root" if protocol == "all" else "parent 1:2"
    commands = [f"qdisc change dev {port} {parent} handle 10: netem loss {loss}%"
                for port in ("front", "back")]
    execute("tc", "-batch", "-", data=chr(10).join(commands) + chr(10))


BURST = """
import socket, time
with socket.socket(type=socket.SOCK_DGRAM) as s:
    s.connect(("192.0.2.1", 48100))
    s.settimeout(2)
    for index in range(200):
        s.send(index.to_bytes(2, "big") + bytes(998))
    # Measure delivery at the receiver, excluding child startup and the first packet.
    marks = []
    for index in range(200):
        try: body = s.recv(256)
        except TimeoutError: break
        marks.append(time.monotonic())
    if len(marks) < 100: raise RuntimeError("Insufficient echoes")
    print((len(marks)-1)*1028*8/(marks[-1]-marks[0])/1e6)
"""


def calibrate():
    try:
        for port, delay in [("front", 20), ("back", 30)]:
            execute("tc", "qdisc", "add", "dev", port, "root", "netem", "delay", f"{delay}ms")
        sample = probe()
        print(json.dumps({"added_rtt_ms": 50, "echo_ms": sample}), flush=True)
        if not (45 <= sample["udp"] <= 100 and 90 <= sample["tcp"] <= 180):
            raise RuntimeError("Unexpected delay including TCP handshake")
        clear()
        execute("tc", "qdisc", "add", "dev", "back", "root", "netem", "rate", "2mbit", "limit", "300")
        rate = float(execute(*peer("client", "python3", "-I", "-c", BURST)))
        stats = json.loads(execute("tc", "-j", "-s", "qdisc", "show", "dev", "back"))[0]
        print(json.dumps({"mbit_s": round(rate, 3), "packets": stats["packets"], "drops": stats["drops"]}))
        if not 1.75 <= rate <= 2.25 or stats["packets"] < 200:
            raise RuntimeError("Rate outside tolerance")
    finally:
        clear()
        baseline()


def replay(plan):
    stages = plan["stages"]
    protocol = plan["protocol"]
    if (plan["version"] != 1 or plan["target"] != "lab-01" or
            protocol not in ("all", "udp", "tcp") or not 1 <= len(stages) <= 10 or
            any(type(s["durationMs"]) is not int or not 1500 <= s["durationMs"] <= 40000 or
                s["lossPercent"] not in (0, 100) for s in stages) or
            sum(s["durationMs"] for s in stages) > 40000):
        raise ValueError("Unsupported isolated probe plan")
    elapsed = 0
    try:
        prepare(protocol)
        start = time.monotonic()
        for index, stage in enumerate(stages):
            loss = stage["lossPercent"]
            set_loss(protocol, loss)
            actual = round(1000 * (time.monotonic() - start))
            result = probe()
            print(json.dumps(dict(scenario=plan["id"], sequence=index + 1,
                                  planned_ms=elapsed, applied_ms=actual, echo_ms=result)), flush=True)
            for name, value in result.items():
                if (value is None) != (loss == 100 and protocol in ("all", name)):
                    raise RuntimeError(f"Unexpected {name} delivery")
            elapsed += stage["durationMs"]
            remaining = start + elapsed / 1000 - time.monotonic()
            if remaining < 0:
                raise RuntimeError("Missed stage deadline")
            time.sleep(remaining)
    finally:
        clear()
        baseline()


if __name__ == "__main__":
    with topology(), echo_server():
        baseline()
        if sys.argv[1:] == ["calibrate"]:
            calibrate()
        elif len(sys.argv) > 1:
            replay(json.loads(sys.argv[1]))
    print("PASS private gateway cleanup", flush=True)
