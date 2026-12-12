#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(id -u)" = 0
test -f api/RelaxNetLab.Api
test -f cli/RelaxNetLab.Cli
test -f agent/agent.py
if ! id relaxnetlab >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /var/lib/relaxnetlab --shell /usr/sbin/nologin relaxnetlab
fi
install -d -m 0700 /etc/relaxnetlab
for role in operator reader; do
  if ! test -s "/etc/relaxnetlab/$role"; then
    (umask 077; openssl rand -hex 32 > "/etc/relaxnetlab/$role")
  fi
done
tailscale status --json | python3 -Ic '
import json,sys
d=json.load(sys.stdin)
name=d["Self"]["DNSName"].rstrip(".")
owner=d["User"][str(d["Self"]["UserID"])]["LoginName"]
assert name in d["CertDomains"] and owner and not any(c.isspace() for c in owner)
print("RELAXNETLAB_OWNER="+owner)
print("RELAXNETLAB_HTTPS_HOST="+name+":8443")
' > /etc/relaxnetlab/site
install -d -m 0755 /opt/relaxnetlab
for part in api cli agent; do
  install -d -m 0755 "/opt/relaxnetlab/$part"
  cp -R "$part/." "/opt/relaxnetlab/$part/"
done
chmod 755 /opt/relaxnetlab/api/RelaxNetLab.Api /opt/relaxnetlab/cli/RelaxNetLab.Cli
install -m 0644 relaxnetlab.service relaxnetlab-agent.socket relaxnetlab-agent@.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now relaxnetlab-agent.socket relaxnetlab.service
systemctl restart relaxnetlab.service
sleep 2
systemctl is-active relaxnetlab.service relaxnetlab-agent.socket
curl -fsS http://127.0.0.1:5188/api/v1/features
tailscale serve --bg --https=8443 http://127.0.0.1:5188
