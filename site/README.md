# Depotism website

A small Python site over `depotism.sqlite`, the database the platform history scripts build.
It needs Python 3.12 or later and gunicorn, and nothing else. It only reads the database.

| File | What it does |
| --- | --- |
| `app.py` | addresses, form handling and errors |
| `data.py` | every database query, and station search |
| `pages.py` | the HTML and wording of every page |
| `downloads.py` | station downloads for the app |
| `visits.py` | the anonymous log |
| `static/` | styles, station suggestions, icon and font |
| `test_site.py` | tests, run against a real database (not installed on the VM) |
| `deploy/` | the installer and the systemd service |

## Try it

    DEPOTISM_DB=/path/to/depotism.sqlite python3 app.py

Then open http://127.0.0.1:8080. To test: `DEPOTISM_DB=... python3 test_site.py`

## Install or update it on the VM

    sudo bash deploy/install.sh

It installs gunicorn from Ubuntu, copies the site to `/srv/depotism/site`, starts the
`depotism-site` service and, if `LAN` is set, opens port 8080 to that network. The previous version is
kept in `/srv/depotism/site.old`. Log: `journalctl -u depotism-site`.

## Things to know

- The monthly job replaces the database file. The site notices on the next request, so it needs
  no restart. `/healthz` shows which data is loaded.
- `www.depotism.com` is redirected to `depotism.com` by the site.
- Settings go in `/etc/depotism-site.env`, one per line, and updates leave them alone. Restart the service
  after changing them. `LAN=192.168.1.0/24`, for example, makes the installer
  open port 8080 to that network. `DEPOTISM_PUBLIC=1` lets search engines in and lets browsers keep
  dated pages for ten minutes. Without it, search engines are told to stay away.
- `sudo ls /var/log/depotism-site` lists the anonymous log: a JSON line for each page view, with its search, result
  and any error, in one file a day, deleted after 90 days. `sudo grep '"error"' /var/log/depotism-site/*` finds failures.
- `/downloads/` serves the app's files from `/srv/depotism/packages`, which `../station-downloads/packages.py`
  writes. The site needs no restart after a new release. At most 12 downloads run at once, and the rest are asked to
  try again. They aren't in the usage log, because stations fetched together could describe one person's phone.
- The privacy page says the site has no cookies and the log is anonymous. In Cloudflare, keep Bot Fight Mode, Web Analytics
  and Email Address Obfuscation off.
- Stations that usually release platforms less than 45 minutes ahead (`HIDES` in `data.py`) don't show the
  normal timetabled platform, only predictions and changes made for a particular date.
- A train is addressed by its service code and the date it sets off. On any date the version with
  the lowest type letter wins: C cancelled, N new, O dated change, P regular.
