"""Windows SSH test launcher. Password arrives only through stdin."""
import base64
import json
from pathlib import Path
import shlex
import sys
import zlib

import paramiko

root = Path(__file__).resolve().parents[1]
source = (root / "src/RelaxNetLab.Linux/isolated.py").read_bytes()
blob = base64.b64encode(zlib.compress(source)).decode("ascii")
loader = f"import zlib,base64;exec(zlib.decompress(base64.b64decode('{blob}')))"
unit = ["systemd-run", "--quiet", "--pipe", "--collect", "--wait",
        "-p", "PrivateNetwork=yes", "-p", "TemporaryFileSystem=/run/netns",
        "-p", "RuntimeMaxSec=60", "-p", "TimeoutStopSec=3", "-p", "KillMode=control-group",
        "-p", "ProtectHome=yes", "-p", "PrivateTmp=yes", "-p", "NoNewPrivileges=yes",
        "/usr/bin/python3", "-I", "-c", loader]
if len(sys.argv) != 4:
    raise ValueError("Expected host, user and scenario")
if sys.argv[3] == "calibrate":
    unit.append("calibrate")
elif sys.argv[3] != "baseline":
    scenario = sys.argv[3]
    if scenario not in ("N01", "N10", "N11"):
        raise ValueError("Unsupported scenario")
    plan = json.loads((root / "scenarios" / (scenario + ".json")).read_text(encoding="utf8"))
    unit.append(json.dumps(plan))
password = sys.stdin.readline().rstrip("\r\n")
with paramiko.SSHClient() as client:
    client.load_host_keys(str(Path.home() / ".ssh/known_hosts"))
    client.connect(sys.argv[1], username=sys.argv[2], password=password,
                   allow_agent=False, look_for_keys=False, timeout=6)
    stdin, stdout, stderr = client.exec_command(
        shlex.join(["sudo", "-S", "-p", "", "--", *unit]), timeout=75)
    stdin.write(password + "\n")
    stdin.flush()
    stdin.channel.shutdown_write()
    print(stdout.read().decode(), end="")
    print(stderr.read().decode(), file=sys.stderr, end="")
    sys.exit(stdout.channel.recv_exit_status())
