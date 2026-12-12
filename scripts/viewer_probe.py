"""Dedicated WPF Viewer probe. Only frame metadata crosses the process boundary."""
import re
import subprocess
import time


def launch(viewer, path, stack):
    log = path.with_suffix(".viewer.log")
    output = stack.enter_context(log.open("xb"))
    process = subprocess.Popen(["dotnet", viewer, "--gateway-probe", "192.168.1.3", "48200",
                                "192.168.1.4", "auto"], stdin=subprocess.PIPE,
                               stdout=output, stderr=subprocess.STDOUT)

    def close():
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdin.close()
    stack.callback(close)
    deadline = time.monotonic() + 8
    with log.open("rb") as stream:
        while time.monotonic() < deadline and process.poll() is None:
            line = stream.readline()
            if not line:
                time.sleep(.025)
                continue
            match = re.fullmatch(rb"gateway_quic port=(\d+)\s*", line)
            if match:
                return process, int(match[1])
    raise RuntimeError("No negotiated QUIC port; check saved Host, pin and active controller")


def summarize(process, path, scenario, restored_ms):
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
    print(f"PASS {scenario} frames={len(frames)} max_receive_gap_ms={gap} "
          f"first_after_stage_ms={after[0][0]-restored_ms} transport={after[0][1]}")
