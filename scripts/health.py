"""Authenticated, read-only check of the configured LAN test machine."""
import json
from pathlib import Path
import sys
import time

import paramiko

host = "192.168.1.4"
with paramiko.SSHClient() as client:
    client.load_host_keys(str(Path.home() / ".ssh/known_hosts"))
    start = time.monotonic()
    client.connect(host, username=sys.argv[1], password=sys.stdin.readline().rstrip("\r\n"),
                   allow_agent=False, look_for_keys=False, timeout=4, auth_timeout=4, banner_timeout=4)
    login = round((time.monotonic()-start)*1000)
    command = "uname -sr; cut -d. -f1 /proc/uptime; cut -d' ' -f1 /proc/loadavg; " \
              "for tool in ip tc nft systemd-run; do PATH=/usr/sbin:/usr/bin:/sbin:/bin command -v $tool || echo missing; done"
    _, output, _ = client.exec_command(command, timeout=4)
    lines = output.read(2048).decode().splitlines()
    if len(lines) != 7 or output.channel.recv_exit_status():
        raise RuntimeError("Unexpected health response")
    print(json.dumps(dict(host=host, kernel=lines[0], uptimeSeconds=int(lines[1]),
                          load1=float(lines[2]), loginMs=login,
                          missing=[k for k,v in zip(["ip","tc","nft","systemd-run"],lines[3:]) if v=="missing"])))
