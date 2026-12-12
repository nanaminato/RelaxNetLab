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


async def main(profile, scenario):
    target = "127.0.0.1" if profile == "probe" else SERVER
    tcp, ports = PROFILES[profile]
    if scenario not in ("N01", "N11", "CHECK"):
        raise ValueError("Unsupported loss model")
    loop = aio.get_running_loop()
    stats = Counter()
    sessions = set()
    echo_peers = set()
    sockets = []
    servers = []
    stopped = aio.Event()
    loop.add_reader(0, stopped.set)
    blocked = False

    async def accept(reader, writer):
        upstream = None
        current = aio.current_task()
        tasks = []
        try:
            if writer.get_extra_info("peername")[0] != CLIENT or len(sessions) >= 32:
                stats["rejected"] += 1
                return
            sessions.add(current)
            remote, upstream = await aio.wait_for(aio.open_connection(target, tcp), 4)
            stats["tcpConnected"] += 1
            if scenario == "CHECK":
                stopped.set()
                return
            tasks = [aio.create_task(copy_stream(reader, upstream, stats, "tcpUpBytes")),
                     aio.create_task(copy_stream(remote, writer, stats, "tcpDownBytes"))]
            await aio.gather(*tasks)
        except (OSError, aio.TimeoutError):
            stats["tcpErrors"] += 1
        finally:
            for task in tasks:
                task.cancel()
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
                deliver(peer, back.recv(65535))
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
                    back.setblocking(False)
                    back.connect((target, port))
                    sockets.append(back)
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
                              udpBlocked=blocked, counts=dict(stats))), flush=True)

    start = time.monotonic()
    try:
        if profile == "probe":
            servers.append(await aio.start_server(echo, target, tcp))
            for port in ports:
                echo_udp(port)
        servers.append(await aio.start_server(accept, ENTRY, tcp, reuse_address=True))
        if scenario != "CHECK":
            for port in ports:
                bind_udp(port)
        start = time.monotonic()
        for deadline, blocked in [(12, False), (15, scenario == "N11"), (35, False)]:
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
        for server in servers:
            server.close()
        for sock in sockets:
            loop.remove_reader(sock)
            sock.close()
        for task in sessions:
            task.cancel()
        await aio.gather(*sessions, return_exceptions=True)
        event("cleanup")


if __name__ == "__main__":
    if os.geteuid() == 0:
        raise PermissionError("Use an unprivileged SSH account")
    aio.run(main(*sys.argv[1:]))
