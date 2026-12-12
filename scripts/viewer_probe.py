"""Dedicated WPF Viewer probe. Only frame metadata crosses the process boundary."""
import re
import subprocess
import time
import json
import threading


def launch(viewer, path, stack, mode, request_port):
    log = path.with_suffix(".viewer.log")
    output = stack.enter_context(log.open("xb"))
    process = subprocess.Popen(["dotnet", viewer, "--gateway-probe", "192.168.1.3", "48200",
                                "192.168.1.4", mode], stdin=subprocess.PIPE,
                               stdout=output, stderr=subprocess.STDOUT)

    def close():
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdin.close()
    stack.callback(close)
    deadline = time.monotonic() + 8
    def recovery_port():
        with log.open("rb") as stream:
            # Ignore the first request which was already forwarded by launch().
            initial = True
            while process.poll() is None:
                line = stream.readline()
                if not line:
                    time.sleep(.025)
                    continue
                match = re.fullmatch(rb"gateway_quic port=(\d+)\s*", line)
                if not match:
                    continue
                if initial:
                    initial = False
                    continue
                if int(match[1]) == first:
                    process.stdin.write(b"ready\n")
                    process.stdin.flush()
                else:
                    request_port(int(match[1]))
                return

    with log.open("rb") as stream:
        while time.monotonic() < deadline and process.poll() is None:
            line = stream.readline()
            if not line:
                time.sleep(.025)
                continue
            match = re.fullmatch(rb"gateway_quic port=(\d+)\s*", line)
            if match:
                first = int(match[1])
                request_port(first)
                threading.Thread(target=recovery_port, daemon=True).start()
                return process, first
    raise RuntimeError("No negotiated QUIC port; check saved Host, pin and active controller")


def summarize(process, path, scenario, restored_ms, mode="auto"):
    status = process.wait(timeout=8)
    data = path.with_suffix(".viewer.log").read_bytes()
    frames = [(int(t), mode.decode()) for t,mode in re.findall(
        rb"gateway_frame utc_ms=(\d+) transport=(UDP|TCP/TLS)", data)]
    if status or b"PASS WPF" not in data or not any(mode == "UDP" and t < restored_ms for t, mode in frames):
        raise RuntimeError("Viewer did not complete a session with UDP video")
    after = [(t, mode) for t, mode in frames if t >= restored_ms]
    if not after or len(frames) < 2:
        raise RuntimeError("Missing video after restoration")
    presented = [int(t) for t in re.findall(rb"gateway_present utc_ms=(\d+)", data)]
    if len(presented) < 2 or not presented[0] < restored_ms < presented[-1]:
        raise RuntimeError("Missing presentation across restoration")
    first_present = next(t for t in presented if t >= restored_ms)
    print(f"max_present_gap_ms={max(b-a for a,b in zip(presented, presented[1:]))} "
          f"first_present_after_stage_ms={first_present-restored_ms}")
    gap = max(b[0]-a[0] for a,b in zip(frames, frames[1:]))
    tcp = next((t for t, transport in frames if transport == "TCP/TLS"), None)
    returned = next((t for t, transport in frames if tcp and t > tcp and transport == "UDP"), None)
    if mode == "udp" and tcp:
        raise RuntimeError("Unexpected TCP video in UDP-only mode")
    metrics = dict(reconnects=data.count(b"gateway_reconnect"), frames=len(frames), presentGap=max(b-a for a,b in zip(presented, presented[1:])),
                   receiveGap=gap, afterRestore=first_present-restored_ms, fallback=int(tcp is not None),
                   returned=int(returned is not None), returnMs=returned-tcp if returned else 0)
    print(json.dumps({"viewer":metrics}), flush=True)
    print(f"PASS {scenario} frames={len(frames)} max_receive_gap_ms={gap} "
          f"first_after_stage_ms={after[0][0]-restored_ms} transport={after[0][1]}")
    return metrics
