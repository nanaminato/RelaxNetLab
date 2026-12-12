"""Private, bounded kernel hop for the LAN relay. Loaded alongside lan.py."""
import asyncio as aio
from collections import Counter
import json
import os
import socket
import subprocess


def command(*args):
    return subprocess.run(args, check=True, text=True, capture_output=True, timeout=3).stdout


def socket_pairs():
    # Endpoints stay in this namespace after passing descriptors to the relay.
    pairs = []
    with socket.socket() as listener:
        listener.bind(("127.0.0.3", 48100))
        listener.listen()
        for _ in range(32):
            a = socket.socket()
            a.bind(("127.0.0.2", 0))
            a.connect(listener.getsockname())
            b, _ = listener.accept()
            pairs.extend([a, b])
    for _ in range(64):
        a, b = (socket.socket(type=socket.SOCK_DGRAM) for _ in range(2))
        a.bind(("127.0.0.2", 0))
        b.bind(("127.0.0.3", 0))
        a.connect(b.getsockname())
        b.connect(a.getsockname())
        pairs.extend([a, b])
    return pairs


def install(stage, protocol):
    if (os.readlink("/proc/self/ns/net")==os.readlink("/proc/1/ns/net") or
            [link["ifname"] for link in json.loads(command("ip","-j","link"))] != ["lo"]):
        raise RuntimeError("Expected loopback-only network")
    command("tc","qdisc","add","dev","lo","root","handle","1:","prio",
            "bands","3","priomap", *(["0"]*16))
    for band, src in [(2,"127.0.0.2"),(3,"127.0.0.3")]:
        args = ["limit", str(stage.get("queuePackets") or 256)]
        if stage.get("delayMs"):
            args.extend(["delay",f"{stage['delayMs']}ms"])
            if stage.get("jitterMs"):
                args.append(f"{stage['jitterMs']}ms")
        if stage.get("rateMbps"):
            args.extend(["rate",f"{stage['rateMbps']}mbit"])
        args.extend(["loss",str(stage["lossPercent"])+"%"])
        command("tc","qdisc","add","dev","lo","parent",f"1:{band}",
                "handle",f"{band}0:","netem",*args)
        match = [] if protocol=="all" else ["ip_proto",protocol]
        command("tc","filter","add","dev","lo","protocol","ip","parent","1:",
                "flower","src_ip",src,*match,"classid",f"1:{band}")


def collect(total):
    queues = json.loads(command("tc","-j","-s","qdisc","show","dev","lo"))
    for handle, direction in [("20:","Up"),("30:","Down")]:
        q = next(item for item in queues if item["handle"]==handle)
        for field in ("packets","drops","qlen"):
            total["hop"+direction+field.title()] += q[field]
    command("tc","qdisc","del","dev","lo","root")


class Hop:
    def __init__(self, channel, plan):
        self.channel = channel
        self.plan = plan
        _, fds, _, _ = socket.recv_fds(channel, 1, 192)
        if len(fds) != 192:
            raise RuntimeError("Private link unavailable")
        ends = [socket.socket(fileno=fd) for fd in fds]
        for end in ends:
            end.setblocking(False)
        pairs = list(zip(ends[::2], ends[1::2]))
        self.tcp, self.udp = pairs[:32], pairs[32:]

    def advance(self, done=False):
        self.channel.sendall(b"D" if done else b"N")
        return json.loads(self.channel.recv(4096))


def run_packet(profile, plan, main):
    if plan["protocol"] not in ("all","tcp","udp") or len(plan["stages"]) != 3:
        raise ValueError("Invalid plan")
    limits = dict(durationMs=40000, lossPercent=100, delayMs=60, jitterMs=30,
                  rateMbps=100, queuePackets=256, burstPackets=0)
    for s in plan["stages"]:
        if (any(type(s.get(k,0)) is not int or not 0 <= s.get(k,0) <= v for k,v in limits.items())
                or s["durationMs"] < 2000 or s.get("jitterMs",0)>s.get("delayMs",0)):
            raise ValueError("Invalid packet parameters")
    if sum(s["durationMs"] for s in plan["stages"]) > 40000:
        raise ValueError("Plan too long")
    admin, worker = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    pid = os.fork()
    if not pid:
        admin.close()
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
        with worker:
            aio.run(main(profile, "N90", Hop(worker, plan)))
        os._exit(0)
    worker.close()
    try:
        original = os.readlink("/proc/self/ns/net")
        os.unshare(os.CLONE_NEWNET)
        if original == os.readlink("/proc/self/ns/net"):
            raise RuntimeError("Missing private network")
        command("ip","link","set","lo","up")
        pairs = socket_pairs()
        socket.send_fds(admin,[b"S"],[s.fileno() for s in pairs])
        for sock in pairs:
            sock.close()
        total = Counter()
        index = 0
        while True:
            message = admin.recv(1)
            if not message:
                raise RuntimeError("Relay disconnected")
            if index:
                collect(total)
            if message == b"D":
                admin.send(json.dumps(total).encode())
                break
            if message != b"N" or index>=3:
                raise RuntimeError("Invalid stage")
            install(plan["stages"][index], plan["protocol"])
            index += 1
            admin.send(json.dumps(total).encode())
    finally:
        admin.close()
        _, status = os.waitpid(pid,0)
    if status:
        raise RuntimeError("Relay failed")
    print(json.dumps({"packetCleanup":True}),flush=True)
