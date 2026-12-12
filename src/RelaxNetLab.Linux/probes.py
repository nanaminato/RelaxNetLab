import socket
import uuid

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


def verify_path(counts, scenario, port=None):
    if not all(counts.get(key) for key in ("tcpUpBytes", "tcpDownBytes")):
        raise RuntimeError("Missing bidirectional TCP evidence")
    ports = [port] if port else [3389, 48201, 48202]
    if not any(counts.get(f"udp{port}Up") and counts.get(f"udp{port}Down") for port in ports):
        raise RuntimeError("Missing bidirectional UDP evidence, check fallback or bypass")
    if scenario == "N11" and not any(counts.get(k) for k in ("udpUpDropped", "udpDownDropped")):
        raise RuntimeError("No UDP traffic observed during interruption")
