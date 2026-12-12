"""Short-lived, unprivileged IPv4 relay for explicitly selected lab clients."""
import asyncio as aio
from collections import Counter
import json
import os
import socket
import sys
import time

ENTRY = "192.168.1.4"
CLIENT = "192.168.1.2"
SERVER = "192.168.1.3"
PROFILES = {"probe": (48290, [48291, 48292]), "desk": (48200, [48201, 48202]),
            "rdp": (3389, [3389])}


async def copy_stream(reader, writer, stats, key):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
        stats[key] += len(data)
    writer.write_eof()


async def main(profile, scenario, hop=None, *, negotiated=False):
    target = "127.0.0.1" if profile == "probe" else SERVER
    tcp, ports = PROFILES[profile]
    if scenario not in ("N01", "N11", "CHECK", "N90"):
        raise ValueError("Unsupported loss model")
    loop = aio.get_running_loop()
    stats = Counter()
    sessions = set()
    echo_peers = set()
    sockets = []
    servers = []
    stopped = aio.Event()
    if negotiated and (profile != "desk" or scenario not in ("N01", "N11") or hop):
        raise ValueError("Negotiated ports require a dedicated desk test")
    negotiated_ports = set()
    command = bytearray()

    def on_control():
        chunk = os.read(0, 8)
        if not chunk or len(command) + len(chunk) > 6 or b"\n" in command:
            stopped.set()
            return
        command.extend(chunk)
        if b"\n" not in command:
            return
        if not command.endswith(b"\n") or not command[:-1].isdigit() or not stats["tcpConnected"]:
            stopped.set()
            return
        port = int(command[:-1])
        command.clear()
        if port in negotiated_ports or len(negotiated_ports) >= 2 or (not 49152 <= port <= 65535 and port not in ports):
            stopped.set()
            return
        try:
            bind_udp(port)
            negotiated_ports.add(port)
        except OSError:
            stopped.set()
            return
        print(json.dumps({"readyPort": port}), flush=True)

    loop.add_reader(0, on_control if negotiated else stopped.set)
    blocked = False

    async def accept(reader, writer):
        upstream = None
        internal = []
        current = aio.current_task()
        tasks = []
        try:
            if writer.get_extra_info("peername")[0] != CLIENT or len(sessions) >= 32:
                stats["rejected"] += 1
                return
            sessions.add(current)
            if hop and not hop.tcp:
                stats["rejected"] += 1
                return
            remote, upstream = await aio.wait_for(aio.open_connection(target, tcp), 4)
            stats["tcpConnected"] += 1
            if scenario == "CHECK":
                stopped.set()
                return
            if hop:
                left, right = hop.tcp.pop()
                incoming, send_up = await aio.open_connection(sock=left)
                outgoing, send_down = await aio.open_connection(sock=right)
                internal.extend([send_up,send_down])
                tasks.extend([aio.create_task(copy_stream(reader,send_up,stats,"tcpOfferedUp")),
                              aio.create_task(copy_stream(remote,send_down,stats,"tcpOfferedDown"))])
                reader, remote = outgoing, incoming
            tasks.extend([aio.create_task(copy_stream(reader, upstream, stats, "tcpUpBytes")),
                          aio.create_task(copy_stream(remote, writer, stats, "tcpDownBytes"))])
            await aio.gather(*tasks)
        except (OSError, aio.TimeoutError):
            stats["tcpErrors"] += 1
        finally:
            for task in tasks:
                task.cancel()
            for endpoint in internal:
                endpoint.close()
            sessions.discard(current)
            writer.close()
            if upstream:
                upstream.close()

    async def echo(reader, writer):
        try:
            await copy_stream(reader, writer, stats, "echoBytes")
        finally:
            writer.close()

    def echo_udp(port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sockets.append(sock)
        sock.setblocking(False)
        sock.bind((target, port))

        def reply():
            data, peer = sock.recvfrom(65535)
            echo_peers.add((sock, peer))
            sock.sendto(data, peer)

        loop.add_reader(sock, reply)

    def bind_udp(port):
        front = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sockets.append(front)
        front.setblocking(False)
        front.bind((ENTRY, port))
        peers = {}

        def deliver(peer, data):
            if blocked:
                stats["udpDownDropped"] += 1
                return
            front.sendto(data, peer)
            stats[f"udp{port}Down"] += 1

        def receive(back, peer):
            try:
                # Drain bursts in bounded batches without starving phase timers.
                for _ in range(64 if negotiated else 1):
                    deliver(peer, back.recv(65535))
            except BlockingIOError:
                return
            except OSError:
                stats["udpErrors"] += 1

        def transfer(source, destination):
            try:
                destination.send(source.recv(65535))
            except OSError:
                stats["udpErrors"] += 1

        def forward():
            try:
                data, peer = front.recvfrom(65535)
                if peer[0] != CLIENT:
                    stats["rejected"] += 1
                    return
                if blocked:
                    stats["udpUpDropped"] += 1
                    return
                if peer not in peers:
                    if len(peers) >= 32:
                        stats["rejected"] += 1
                        return
                    back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    if negotiated:
                        back.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
                        stats["receiveBuffer"] = back.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)
                    back.setblocking(False)
                    back.connect((target, port))
                    sockets.append(back)
                    if hop:
                        left, right = hop.udp.pop()
                        sockets.extend([left,right])
                        peers[peer] = left
                        loop.add_reader(right, transfer, right, back)
                        loop.add_reader(back, transfer, back, right)
                        loop.add_reader(left, receive, left, peer)
                    else:
                        peers[peer] = back
                        loop.add_reader(back, receive, back, peer)
                peers[peer].send(data)
                stats[f"udp{port}Up"] += 1
            except OSError:
                stats["udpErrors"] += 1

        loop.add_reader(front, forward)

    def event(kind):
        print(json.dumps(dict(kind=kind, profile=profile, scenario=scenario,
                              ms=round((time.monotonic()-start)*1000),
                              udpBlocked=blocked or bool(hop and loss==100 and hop.plan["protocol"]!="tcp"),
                              counts=dict(stats), lossPercent=loss)), flush=True)

    loss = 0
    start = time.monotonic()
    try:
        if profile == "probe":
            servers.append(await aio.start_server(echo, target, tcp))
            for port in ports:
                echo_udp(port)
        servers.append(await aio.start_server(accept, ENTRY, tcp, reuse_address=True))
        if scenario != "CHECK" and not negotiated:
            for port in ports:
                bind_udp(port)
        start = time.monotonic()
        durations = [s["durationMs"]/1000 for s in hop.plan["stages"]] if hop else ([12,3,33] if negotiated else [12,3,20])
        deadline = 0
        for index,duration in enumerate(durations):
            deadline += duration
            blocked = index==1 and scenario=="N11"
            if hop:
                for key, value in hop.advance().items():
                    stats[key] = value
                loss = hop.plan["stages"][index]["lossPercent"]
                if not index:
                    start = time.monotonic()
            else:
                loss = 100 if blocked else 0
            if blocked:
                for sock, peer in echo_peers:
                    sock.sendto(b"reverse-check", peer)
            event("stage")
            try:
                await aio.wait_for(stopped.wait(), max(0, start+deadline-time.monotonic()))
                break
            except aio.TimeoutError:
                pass
    finally:
        blocked = False
        loss = 0
        for server in servers:
            server.close()
        for sock in sockets:
            loop.remove_reader(sock)
            sock.close()
        for task in sessions:
            task.cancel()
        await aio.gather(*sessions, return_exceptions=True)
        if hop:
            for key, value in hop.advance(True).items():
                stats[key] = value
        event("cleanup")


if __name__ == "__main__":
    if sys.argv[2] == "N90":
        run_packet(sys.argv[1], json.loads(sys.argv[3]), main)
    elif os.geteuid() == 0:
        raise PermissionError("Use an unprivileged SSH account")
    else:
        aio.run(main(*sys.argv[1:3], negotiated=sys.argv[3:]==["negotiated"]))
