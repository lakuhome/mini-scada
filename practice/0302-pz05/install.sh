#!/bin/sh
set -eu
cd "$(dirname "$0")"
for user in scada-svc scada-ops; do
    id "$user" >/dev/null 2>&1 || useradd -U -M -s /usr/sbin/nologin "$user"
done
install -d -o scada-svc -g scada-svc -m 0700 /var/lib/mini-poll
if [ ! -e /etc/mini-poll.json ]; then
    install -o scada-ops -g scada-svc -m 0640 defaults.json /etc/mini-poll.json
fi
install -o root -g root -m 0755 mini-poll.pyz /usr/local/bin/mini-poll
/usr/local/bin/mini-poll --version
stat -c '%a %U:%G %n' /etc/mini-poll.json /var/lib/mini-poll
