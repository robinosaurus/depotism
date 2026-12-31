#!/bin/bash
# Install or update the Depotism site. Safe to run again. Run from anywhere: sudo bash deploy/install.sh
# To let a local network reach port 8080, set LAN=, such as LAN=192.168.1.0/24, in /etc/depotism-site.env.
# Without it, the firewall is left as it is.
set -euo pipefail
source=$(cd "$(dirname "$0")/.." && pwd)
target=/srv/depotism/site
db=/srv/depotism/data/depotism.sqlite

[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
[ "$source" != "$target" ] || { echo "Extract the site somewhere other than $target, then run this."; exit 1; }
runuser -u nobody -- test -r "$db" || {
    echo "The site's user can't read $db. Nothing has been changed. Permissions on the way to it:"
    namei -l "$db"; exit 1; }

command -v gunicorn >/dev/null || { apt-get update -q && apt-get install -y -q gunicorn; }

rm -rf "$target.new"
mkdir "$target.new"
cp -r "$source"/{app.py,data.py,downloads.py,pages.py,visits.py,README.md,static,deploy} "$target.new/"
chown -R root:root "$target.new"
chmod -R u=rwX,go=rX "$target.new"
rm -rf "$target.old"
[ ! -e "$target" ] || mv "$target" "$target.old"
mv "$target.new" "$target"

install -m 644 "$target/deploy/depotism-site.service" /etc/systemd/system/depotism-site.service
systemctl daemon-reload
systemctl enable -q depotism-site
systemctl restart depotism-site
lan=$(sed -n 's/^LAN=//p' /etc/depotism-site.env 2>/dev/null | tail -n 1 || true)
[ -z "$lan" ] || ufw allow from "$lan" to any port 8080 proto tcp comment "Depotism site" >/dev/null

for _ in $(seq 30); do
    if curl -fsS -m 30 http://127.0.0.1:8080/healthz 2>/dev/null; then
        echo; echo "The site is running at http://$(hostname -I | cut -d' ' -f1):8080"; exit 0
    fi
    sleep 1
done
echo "The site didn't start. Its log:"; journalctl -u depotism-site -n 40 --no-pager
exit 1
