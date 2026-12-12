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


if __name__ == "__main__":
    with topology(), echo_server():
        baseline()
    print("PASS private gateway cleanup", flush=True)
