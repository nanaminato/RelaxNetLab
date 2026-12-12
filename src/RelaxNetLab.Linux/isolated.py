"""Short-lived Linux adapter. Run only in a disposable systemd network and mount namespace."""
import contextlib
import json
import os
import select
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
            if s.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
                conn, addr = s.accept()
                conn.settimeout(2)
                loop.register(conn, selectors.EVENT_READ)
            else:
                try:
                    data = s.recv(256)
                    if data:
                        s.sendall(data)
                        continue
                except OSError:
                    pass
                loop.unregister(s)
                s.close()
        else:
            body, addr = s.recvfrom(1200)
            s.sendto(body, addr)
"""

PROBE = """
import json, socket, time, sys
results = {}
for name, typ in [('tcp',socket.SOCK_STREAM), ('udp',socket.SOCK_DGRAM)]:
    if name == 'udp' and sys.argv[1] == 'tcp':
        continue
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


def probe(tcp_only=False):
    return json.loads(execute(*peer("client", "python3", "-I", "-c", PROBE,
                                   "tcp" if tcp_only else "both")))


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


BURST_SEND = """
import socket, time
with socket.socket(type=socket.SOCK_DGRAM) as s:
    s.connect(("192.0.2.1", 48100))
    s.settimeout(2)
    for index in range(200):
        s.send(index.to_bytes(2, "big") + bytes(998))
"""
BURST = BURST_SEND + """
    # Measure delivery at the receiver, excluding child startup and the first packet.
    marks = []
    for index in range(200):
        try: body = s.recv(256)
        except TimeoutError: break
        marks.append(time.monotonic())
    if len(marks) < 100: raise RuntimeError("Insufficient echoes")
    print((len(marks)-1)*1028*8/(marks[-1]-marks[0])/1e6)
"""


PERSISTENT = """
import json, socket, sys, time


def retransmissions():
    with open('/proc/net/snmp') as stream:
        keys, values = [line.split() for line in stream if line.startswith('Tcp:')]
    return int(values[keys.index('RetransSegs')])


with socket.create_connection(('192.0.2.1', 48100), timeout=20) as stream:
    for byte in (b'a', b'b', b'c'):
        if byte == b'b':
            print('ready', flush=True)
            if not sys.stdin.readline():
                sys.exit(1)
            before = retransmissions()
            sent = time.monotonic_ns()
        stream.sendall(byte)
        if byte == b'b':
            with socket.socket(type=socket.SOCK_DGRAM) as udp:
                udp.settimeout(.4)
                udp.connect(('192.0.2.1', 48100))
                udp.send(b'u')
                if udp.recv(1) != b'u':
                    raise RuntimeError('UDP control failed')
                udp_received = time.monotonic_ns()
        if stream.recv(1) != byte:
            raise RuntimeError('Connection lost or stale payload')
        if byte == b'b':
            received = time.monotonic_ns()
            retries = retransmissions()-before
    print(json.dumps(dict(sent=sent, received=received, udp_received=udp_received, retransmissions=retries)))
"""


def tcp_recovery(managed):
    # No other client TCP traffic during measurement: RetransSegs is namespace-wide.
    try:
        prepare("tcp")
        for duration in (1000, 3000, 5000):
            with subprocess.Popen(peer("client", "python3", "-I", "-c", PERSISTENT),
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
                try:
                    if proc.stdout.readline().strip() != "ready":
                        raise RuntimeError("Failed to establish persistent TCP stream")
                    set_loss("tcp", 100)
                    blocked = time.monotonic_ns()
                    proc.stdin.write("go\n")
                    proc.stdin.flush()
                    if select.select([0] if managed else [], [], [], duration / 1000)[0]:
                        print(json.dumps({"cancelled": True}), flush=True)
                        return
                    set_loss("tcp", 0)
                    restored = time.monotonic_ns()
                    ready = select.select([proc.stdout, 0] if managed else [proc.stdout], [], [], 15)[0]
                    if 0 in ready:
                        print(json.dumps({"cancelled": True}), flush=True)
                        return
                    out, _ = proc.communicate(timeout=1)
                    if proc.returncode:
                        raise RuntimeError("TCP stream did not recover")
                    sample = json.loads(out)
                    if not (blocked <= sample["sent"] <= sample["udp_received"] < restored <= sample["received"]
                            and sample["retransmissions"] > 0):
                        raise RuntimeError("Missing evidence of TCP interruption")
                    print(json.dumps(dict(planned_ms=duration,
                        udp_ms=round((sample["udp_received"]-sample["sent"])/1e6, 2),
                        blocked_ms=round((restored-blocked)/1e6, 2),
                        extra_wait_ms=round((sample["received"]-restored)/1e6, 2),
                        echo_ms=round((sample["received"]-sample["sent"])/1e6, 2),
                        retransmissions=sample["retransmissions"])), flush=True)
                finally:
                    if proc.poll() is None:
                        proc.kill()
    finally:
        clear()
        baseline()


def congestion():
    samples = []
    try:
        for limit in (12, 300):
            clear()
            execute("tc", "qdisc", "add", "dev", "back", "root", "netem",
                    "rate", "2mbit", "limit", str(limit))
            start = time.monotonic()
            execute(*peer("client", "python3", "-I", "-c", BURST_SEND))
            peak = 0
            while True:
                stats = json.loads(execute("tc", "-j", "-s", "qdisc", "show", "dev", "back"))[0]
                peak = max(peak, stats["qlen"])
                if stats["qlen"] == 0:
                    break
                if time.monotonic() - start > 4:
                    raise RuntimeError("Queue failed to drain")
                time.sleep(.025)
            samples.append(dict(limit=limit, peak_sampled=peak, drops=stats["drops"],
                                elapsed_ms=round((time.monotonic() - start) * 1000)))
        print(json.dumps({"queue_burst": samples}), flush=True)
        small, large = samples
        if small["drops"] <= large["drops"] or large["peak_sampled"] <= small["peak_sampled"]:
            raise RuntimeError("Missing expected loss/backlog tradeoff")
    finally:
        clear()
        baseline()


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


TRAIN = """
import json, socket, sys, time
burst = int(sys.argv[1])
count = burst or 64
times = {}
delays = []
arrivals = []
with socket.socket(type=socket.SOCK_DGRAM) as s:
    s.connect(('192.0.2.1',48100))
    s.setblocking(False)
    start = time.monotonic()
    while len(arrivals) < count:
        now = time.monotonic()
        if now-start >= 1.25:
            break
        while len(times) < count and (burst or now-start >= len(times)*.005):
            seq = len(times)
            times[seq] = time.monotonic()
            s.send(seq.to_bytes(2,'big') + bytes(998))
        try:
            seq = int.from_bytes(s.recv(1200)[:2],'big')
            received = time.monotonic()
            arrivals.append(received)
            delays.append((received-times[seq])*1000)
        except BlockingIOError:
            time.sleep(.0005)
    delays.sort()
    result = dict(sent=len(times), received=len(delays))
    if delays:
        result.update(p50Us=round(delays[(len(delays)-1)//2]*1000),
                      p95Us=round(delays[(95*len(delays)-1)//100]*1000))
    if burst and len(arrivals)>=8 and arrivals[-1]-arrivals[0]>.005:
        result['payloadKbps'] = round((len(arrivals)-1)*8/(arrivals[-1]-arrivals[0]))
    print(json.dumps(result))
"""


def impairment(stage):
    limits = dict(delayMs=60, jitterMs=30, rateMbps=100, burstPackets=96, queuePackets=256, lossPercent=100)
    for key, maximum in limits.items():
        value = stage.get(key, 0)
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError("Invalid impairment")
    if stage.get("jitterMs",0) > stage.get("delayMs",0):
        raise ValueError("Jitter exceeds delay")
    return any(stage.get(k,0) for k in limits if k != "lossPercent") or stage["lossPercent"] not in (0,100)


def configure(protocol, stage):
    # Recreate the private queue so no rate, delay or backlog leaks across stages.
    clear()
    prepare(protocol)
    parent = "root" if protocol == "all" else "parent 1:2"
    options = ["limit", str(stage.get("queuePackets") or 256)]
    if stage.get("delayMs"):
        options.extend(["delay", str(stage["delayMs"])+"ms"])
        if stage.get("jitterMs"):
            options.append(str(stage["jitterMs"])+"ms")
    options.extend(["loss", str(stage["lossPercent"])+"%"])
    if stage.get("rateMbps"):
        options.extend(["rate", str(stage["rateMbps"])+"mbit"])
    commands = [f"qdisc change dev {port} {parent} handle 10: netem " + " ".join(options)
                for port in ("front","back")]
    execute("tc", "-batch", "-", data=chr(10).join(commands)+chr(10))


def measure_impairment(stage):
    with subprocess.Popen(peer("client","python3","-I","-c",TRAIN,str(stage.get("burstPackets",0))),
                          stdout=subprocess.PIPE, text=True) as train:
        result = probe(tcp_only=True)
        output, _ = train.communicate(timeout=2)
        if train.returncode:
            raise RuntimeError("Missing UDP measurements")
    stats = json.loads(output)
    result["udp"] = stats["p50Us"]/1000 if stats["received"] else None
    for port in ("front","back"):
        queues = json.loads(execute("tc","-j","-s","qdisc","show","dev",port))
        queue = next(q for q in queues if q["kind"] == "netem")
        stats[port+"Drops"] = queue["drops"]
    return result, stats


class ControlLost(Exception):
    pass


def replay(plan, control, managed=False):
    stages = plan["stages"]
    protocol = plan["protocol"]
    if (plan["version"] != 1 or plan["target"] != "lab-01" or
            protocol not in ("all", "udp", "tcp") or not 1 <= len(stages) <= 10 or
            any(type(s["durationMs"]) is not int or not 1500 <= s["durationMs"] <= 40000 or
                (impairment(s) and (plan["id"] != "N90" or s["durationMs"] < 3000)) for s in stages) or
            sum(s["durationMs"] for s in stages) > 40000):
        raise ValueError("Unsupported isolated probe plan")
    elapsed = 0
    try:
        advanced = any(impairment(s) for s in stages)
        if not advanced:
            prepare(protocol)
        start = time.monotonic()
        for index, stage in enumerate(stages):
            loss = stage["lossPercent"]
            if advanced:
                configure(protocol, stage)
            else:
                set_loss(protocol, loss)
            actual = round(1000 * (time.monotonic() - start))
            measured = impairment(stage)
            result, stats = measure_impairment(stage) if measured else (probe(), None)
            print(json.dumps(dict(counts=stats, scenario=plan["id"], sequence=index + 1,
                                  planned_ms=elapsed, applied_ms=actual, loss_percent=loss, echo_ms=result)), flush=True)
            for name, value in result.items():
                if measured and protocol in ("all", name):
                    continue
                if (value is None) != (loss == 100 and protocol in ("all", name)):
                    raise RuntimeError(f"Unexpected {name} delivery")
            elapsed += stage["durationMs"]
            remaining = start + elapsed / 1000 - time.monotonic()
            if remaining < 0:
                raise RuntimeError("Missed stage deadline")
            control.send(json.dumps({"stage": index + 1}).encode())
            watched = [control, 0] if managed else [control]
            ready = select.select(watched, [], [], remaining)[0]
            if control in ready:
                raise ControlLost()
            if 0 in ready:
                print(json.dumps({"cancelled": True}), flush=True)
                return
    finally:
        clear()
        baseline()


# The controller only inherits a private AF_UNIX descriptor. There is no listening port.
CONTROLLER = """
import json, os, socket, sys
assert os.geteuid() != 0
with socket.socket(fileno=int(sys.argv[1])) as control:
    control.send(sys.argv[2].encode())
    while True:
        data = control.recv(512)
        if not data: raise RuntimeError('Agent stopped')
        event = json.loads(data)
        if event.get('finished'): break
        if sys.argv[3] == 'disconnect': break
"""


def controlled_run(plan, disconnect=False, managed=False):
    agent, client = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with agent, client, subprocess.Popen(
            ["python3", "-I", "-c", CONTROLLER, str(client.fileno()), json.dumps(plan),
             "disconnect" if disconnect else "run"],
            user="nobody", group="nogroup", extra_groups=[], pass_fds=(client.fileno(),),
            stdin=subprocess.DEVNULL) as controller:
        client.close()
        agent.settimeout(4)
        try:
            payload, _, flags, _ = agent.recvmsg(4096)
            if flags & socket.MSG_TRUNC:
                raise ValueError("Oversize request")
            replay(json.loads(payload), agent, managed)
            if disconnect:
                raise RuntimeError("Failed to detect controller exit")
            agent.send(b'{"finished":true}')
        except ControlLost:
            if not disconnect:
                raise
            print("PASS controller loss restored TCP and UDP")
        finally:
            agent.close()
        if controller.wait(timeout=3):
            raise RuntimeError("Controller failed")


if __name__ == "__main__":
    with topology(), echo_server():
        baseline()
        if sys.argv[1:] in (["crash"], ["expiry"]):
            prepare("all")
            set_loss("all", 100)
            if probe() != {"tcp": None, "udp": None}:
                raise RuntimeError("Fault was not armed")
            print("fault-armed", flush=True)
            if sys.argv[1] == "crash":
                os._exit(71)
            time.sleep(30)
            raise RuntimeError("Watchdog did not stop the fixture")
        elif sys.argv[1:2] == ["tcp-recovery"]:
            tcp_recovery(sys.argv[2:] == ["managed"])
        elif sys.argv[1:] == ["congestion"]:
            congestion()
        elif sys.argv[1:] == ["calibrate"]:
            calibrate()
        elif len(sys.argv) > 1:
            if sys.argv[1] == "disconnect":
                controlled_run({"version": 1, "id": "disconnect", "target": "lab-01", "protocol": "all",
                                "stages": [{"durationMs": 10000, "lossPercent": 100}]}, True)
            else:
                controlled_run(json.loads(sys.argv[1]), managed=sys.argv[2:] == ["managed"])
    print("PASS private gateway cleanup", flush=True)
