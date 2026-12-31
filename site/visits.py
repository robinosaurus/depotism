"""An anonymous log of page views, searches and errors: one JSON line for each request, in one file a day, kept 90 days.

It must never hold an internet address, the full browser description or anything else that identifies a visitor,
because the privacy page says so. It is off unless LOGS_DIRECTORY is set, which the systemd service does.
"""
import datetime as dt, json, os, pathlib, re, sqlite3, threading

import data

FOLDER = os.environ.get("LOGS_DIRECTORY")
KEEP_DAYS = 90
SKIP = re.compile(r"/static/.*|/stations\.json|/healthz|/robots\.txt|/downloads/.*")  # not pages; suggestions would log every keystroke
BOT = re.compile(r"bot|crawl|spider|slurp|preview|monitor|curl|wget|python|headless|http", re.I)  # real browsers never say "http"
_lock, _tidied = threading.Lock(), None


def visitor(agent):
    """The kind of visitor. This is all that's kept of the browser's description of itself."""
    return "bot" if not agent or BOT.search(agent) else "phone" if "Mobi" in agent else "computer"


def searched(query):
    """What was searched for. Never the words typed, in case they are personal: only the station they matched."""
    found = {k: query[k] for k, form in (("date", r"[\d-]{10}"), ("time", r"\d\d:\d\d"), ("now", "1")) if re.fullmatch(form, query.get(k, ""), re.A)}
    for k in ("from", "to"):
        if query.get(k, "").strip():
            try:
                found[k] = data.resolve(query[k].strip()[:80]) or "no single match"
            except (sqlite3.Error, OSError):
                found[k] = "not known"
    return found


def tidy(today):
    """Delete the files that are too old."""
    global _tidied
    if _tidied != today:
        for f in pathlib.Path(FOLDER).glob("????-??-??.jsonl"):
            if f.stem <= str(today - dt.timedelta(KEEP_DAYS)):
                f.unlink()
        _tidied = today


def record(now, path, query, status, seconds, agent, error=None):
    """Add one request. Returns whether it was logged. A full disk must not stop the page."""
    if not FOLDER or SKIP.fullmatch(path) and not error:
        return False
    if path.startswith("/downloads/"):
        path = "/downloads"  # an error
    line = {"at": f"{now:%Y-%m-%d %H:%M:%S}", "page": path if re.fullmatch(r"[\w./-]{1,60}", path, re.A) else "unusual address", **searched(query),
            "status": int(status[:3]), "ms": round(seconds * 1000), "visitor": visitor(agent)}
    if error:
        line["error"] = error
    try:
        with _lock:
            tidy(now.date())
            with open(pathlib.Path(FOLDER) / f"{now:%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False
