"""Unprivileged local adapter. No SSH credentials, sudo or shell parsing."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import sys
import threading
import time
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parent))
from probes import check_stage, verify_path


def run():
    case = sys.argv[1]
    profile = sys.argv[2] if len(sys.argv)>2 else None
    with ExitStack() as stack:
        channel=stack.enter_context(socket.socket(socket.AF_UNIX,socket.SOCK_STREAM))
        channel.settimeout(72)
        started=time.monotonic()
        channel.connect("/run/relaxnetlab-agent.sock")
        if case=="health":
            channel.sendall(b'{"case":"health"}\n')
            if not json.loads(channel.makefile().readline())["ready"]:
                raise RuntimeError("Agent unavailable")
            print(json.dumps(dict(local=True,host="192.168.1.4",kernel=platform.system()+" "+platform.release(),
                loginMs=round(1000*(time.monotonic()-started)),load1=os.getloadavg()[0],
                uptimeSeconds=int(float(Path("/proc/uptime").read_text().split()[0])),
                missing=[t for t in ("ip","tc","nft","systemd-run") if not shutil.which(t)])))
            return
        plan=json.loads(os.environ.get("RELAXNETLAB_PLAN","null"))
        flag=Path("reports/control")/(str(uuid.UUID(os.environ["RELAXNETLAB_RUN_ID"]))+".cancel")
        channel.sendall((json.dumps(dict(case=case,profile=profile,plan=plan))+"\n").encode())
        done=threading.Event()
        stack.callback(done.set)

        def cancel():
            while not done.wait(.1):
                if flag.exists():
                    channel.shutdown(socket.SHUT_WR)
                    return
        threading.Thread(target=cancel,daemon=True).start()
        streams,pending=[],[]
        cleaned=confirmed=packet_done=False
        final=None
        for line in channel.makefile():
            if line.startswith("PASS private gateway cleanup"):
                cleaned=True
            if not line.startswith("{"):
                continue
            msg=json.loads(line)
            if msg.get("agentComplete"):
                confirmed=True
                continue
            if msg.get("packetCleanup"):
                packet_done=True
                continue
            if msg.get("kind")=="cleanup":
                final=msg
                continue
            print(line,end="",flush=True)
            if profile=="probe" and msg.get("kind")=="stage":
                try:
                    block_tcp=bool(plan and plan["protocol"]!="udp" and msg["lossPercent"]==100)
                    check_stage(stack,streams,msg["udpBlocked"],block_tcp,pending)
                except (OSError, EOFError, RuntimeError, ValueError):
                    if not flag.exists():
                        raise
        if not confirmed:
            raise RuntimeError("Missing agent completion")
        if not profile:
            if not cleaned:
                raise RuntimeError("Missing cleanup")
            print('{"cleanup":true}',flush=True)
            return
        if not final or (plan and not packet_done):
            raise RuntimeError("Missing relay cleanup")
        print(json.dumps(final),flush=True)
        if flag.exists():
            print('{"cancelled":true}',flush=True)
            return
        counts=final["counts"]
        if plan and not all(counts.get("hop"+d+"Packets",0)+counts.get("hop"+d+"Drops",0) for d in ("Up","Down")):
            raise RuntimeError("Missing hop evidence")
        if profile=="probe":
            if pending or counts.get("tcpConnected")!=1:
                raise RuntimeError("Incomplete TCP exchange")
        elif plan and plan["protocol"]=="tcp":
            if not all(counts.get(k) for k in ("tcpUpBytes","tcpDownBytes")):
                raise RuntimeError("No TCP exchange")
        else:
            verify_path(counts,case)


if __name__=="__main__":
    run()
