"""depotism.com: a small WSGI site over depotism.sqlite. Needs only Python 3.12 or later.

    python3 app.py            a test server on http://127.0.0.1:8080
    gunicorn app:application  the real one
"""
import datetime as dt, hashlib, json, mimetypes, pathlib, re, sqlite3, sys, time, traceback
from urllib.parse import parse_qs, quote, urlencode
from zoneinfo import ZoneInfo

import data, downloads, pages, visits

PER_PAGE = 30
STATIC = {f.name: f.read_bytes() for f in (pathlib.Path(__file__).parent / "static").iterdir()}
HEADERS = [
    ("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self'; "
                                "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"),
    ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
] + ([] if pages.PUBLIC else [("X-Robots-Tag", "noindex, nofollow")])


class Redirect(Exception):
    pass


class NotFound(Exception):
    pass


def now():
    return dt.datetime.now(ZoneInfo("Europe/London"))


def read_date(text):
    try:
        return dt.date.fromisoformat(text) if re.fullmatch(r"\d{4}-\d\d-\d\d", text) else None
    except ValueError:
        return None


def read_time(text):
    return text if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text) else None


def when(query):
    """The date and time asked for. Without either, now."""
    current = now()
    day, time = read_date(query.get("date", "")), read_time(query.get("time", ""))
    return day or current.date(), time or ("00:00" if day and day != current.date() else f"{current:%H:%M}")


def form(day, time, start="", to="", now=True):
    i = data.info()
    label = lambda crs: f"{i.names[crs]} ({crs})" if crs else ""
    return pages.search_form(day, time, label(start), label(to), now, first=i.first, last=i.last)


def home(query):
    return pages.home(form(*when({})))


def find(query):
    """Turn what was typed into a station page, or ask which station was meant."""
    moment = {} if query.get("now") else dict(zip(("date", "time"), when(query)))  # without a date, the page shows the next hour
    chosen = {}
    for field in ("from", "to"):
        text = query.get(field, "").strip()[:80]
        if not text:
            if field == "from":
                raise Redirect("/")
            continue
        chosen[field] = data.resolve(text)
        if not chosen[field]:
            again = lambda crs: "/departures?" + urlencode({**query, field: crs})
            return pages.choose(text, field, data.search(text, 20), again)
    to = {"to": chosen["to"]} if "to" in chosen else {}
    raise Redirect(f"/station/{chosen['from']}?{urlencode({**to, **moment})}".rstrip("?"))


def station(query, crs):
    """The next hour's trains or, given a date, a page of trains from that time."""
    i, crs, to = data.info(), crs.upper(), query.get("to", "").upper()
    if crs not in i.names or to and to not in i.names:
        raise NotFound
    live = not read_date(query.get("date", "")) and not read_time(query.get("time", ""))
    day, time = when(query)
    note, rows, shown, earlier, later, following = "", [], [], None, None, None
    if to == crs:
        note = "Choose two different stations."
    elif not i.first <= day <= i.last:
        note = f"This data covers {pages.long_date(i.first)} to {pages.long_date(i.last)}. Choose a date in that range."
    else:
        tomorrow = day + dt.timedelta(1)
        rows = data.departures(crs, day, to)
        start = next((n for n, r in enumerate(rows) if r["dep"] >= time), len(rows))
        if start:
            earlier = day, rows[max(0, start - PER_PAGE)]["dep"]
        coming = [(day, r) for r in rows[start:]]
        if live:
            end = dt.datetime.combine(day, dt.time.fromisoformat(time)) + dt.timedelta(hours=1)
            if end.date() != day:
                coming += [(tomorrow, r) for r in data.departures(crs, tomorrow, to)]
            count = sum((str(d), r["dep"]) <= (str(end.date()), f"{end:%H:%M}") for d, r in coming)
        else:
            count = PER_PAGE
        shown = [dict(r) for _, r in coming[:count]]
        if count < len(coming):
            later = coming[count][0], coming[count][1]["dep"], "Later trains"
            following = coming[count][1]["dep"]
        elif day < i.last:
            later = tomorrow, "00:00", "Next day"
        for r in shown:
            r["dest_name"], r["operator"] = i.name(r["dest"]), data.OPERATORS.get(r["toc"], r["toc"])
            r["normally"] = data.usual_booking(r["uid"], r["started"], r["tpl"]) if r["stp"] == "O" else None
            r["arrives"] = data.arrival(r["id"], r["seq"], to) if to else None
    return pages.board(crs, i.names[crs], to, i.names.get(to), day, rows, shown, earlier, later, form(day, time, crs, to, live),
                       crs in i.hidden, note, time if live else None, following)


def train(query, uid, date):
    day = read_date(date)
    if not day:
        raise NotFound
    running, calls, versions = data.train(uid, day)
    if not versions:
        raise NotFound
    normally = {}
    if running is not None and running["stp"] == "O":
        normally = {c["tpl"]: data.usual_booking(uid, day, c["tpl"]) for c in calls}
    return pages.train(uid, day, running, calls, versions, data.info(), normally, now().date())


def live(query, uid, date):
    """On to the train's live times. The website and the app link here, so if Realtime Trains moves its pages only this has to change."""
    if not read_date(date):
        raise NotFound
    raise Redirect(f"https://www.realtimetrains.co.uk/service/gb-nr:{uid}/{date}/detailed")


def stations(query):
    return json.dumps(data.search(query.get("q", "")[:80])), "application/json"


def health(query):
    """Fails if the database can't be read. Shows which data is loaded."""
    i = data.info()
    data.connect().execute(f"SELECT {data.PREDICTION} FROM predictions p LIMIT 1").fetchone()  # fails if the scripts are too old for this site
    return json.dumps({"ok": True, "stations": len(i.names), "predictions": i.predictions, **i.meta}), "application/json"


# There is a page for every train, station and minute, so search engines are kept to the main pages and each station's next hour.
ROBOTS = "Disallow: /departures\nDisallow: /downloads/\nDisallow: /train/\nDisallow: /live/\nDisallow: /stations.json\nDisallow: /healthz\nDisallow: /station/*?\n" if pages.PUBLIC else "Disallow: /\n"
ROUTES = [
    (r"/", home), (r"/departures", find), (r"/station/([A-Za-z]{3})", station), (r"/train/([A-Z0-9]{1,8})/([\d-]{10})", train),
    (r"/live/([A-Z0-9]{1,8})/([\d-]{10})", live),
    (r"/app", lambda q: pages.app()), (r"/methods", lambda q: pages.methods(data.info())), (r"/privacy", lambda q: pages.privacy()),
    (r"/thanks", lambda q: pages.thanks()), (r"/stations\.json", stations), (r"/healthz", health),
    (r"/robots\.txt", lambda q: ("User-agent: *\n" + ROBOTS, "text/plain; charset=utf-8")),
]


def respond(environ):
    """(status, content type, body, extra headers)"""
    path = environ.get("PATH_INFO", "/")
    if environ.get("HTTP_HOST", "").lower() == "www.depotism.com":
        search = environ.get("QUERY_STRING", "")
        return "301 Moved Permanently", "text/plain", b"", [("Location", "https://depotism.com" + quote(path, safe="/") + ("?" + search if search else ""))]
    if environ["REQUEST_METHOD"] not in ("GET", "HEAD"):
        return "405 Method Not Allowed", "text/plain", b"Only GET is allowed", [("Allow", "GET, HEAD")]
    if path.startswith("/static/"):
        body = STATIC.get(path[8:])
        if body is not None:
            tag = f'"{hashlib.sha256(body).hexdigest()[:16]}"'
            extra = [("ETag", tag), ("Cache-Control", "public, max-age=604800")]
            if environ.get("HTTP_IF_NONE_MATCH") == tag:
                return "304 Not Modified", None, b"", extra
            return "200 OK", mimetypes.guess_type(path)[0] or "text/plain", body, extra
    html = "text/html; charset=utf-8"
    query = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
    try:
        if path.startswith("/downloads/"):
            if found := downloads.respond(path, environ):
                return found
            raise NotFound
        for pattern, view in ROUTES:
            if found := re.fullmatch(pattern, path):
                result = view(query, *found.groups())
                body, kind = result if isinstance(result, tuple) else (result, html)
                keep = pages.PUBLIC and (query.get("date") or path.startswith("/train/"))  # these don't depend on the time now
                return "200 OK", kind, body.encode(), [("Cache-Control", "public, max-age=600" if keep else "no-cache")]
        raise NotFound
    except Redirect as to:
        return "303 See Other", html, b"", [("Location", str(to))]
    except NotFound:
        return "404 Not Found", html, pages.message("Page not found", "There’s no page, station or train at this address.").encode(), []
    except (sqlite3.Error, OSError):
        environ["depotism.error"] = traceback.format_exc()
        return "503 Service Unavailable", html, pages.message("The data isn’t available", "The timetable data can’t be read at the moment. Try again in a few minutes.").encode(), []
    except Exception:
        environ["depotism.error"] = traceback.format_exc()
        return "500 Internal Server Error", html, pages.message("Something went wrong", "This page couldn’t be made. The error has been recorded.").encode(), []


def application(environ, start_response):
    began = time.monotonic()
    status, kind, body, extra = respond(environ)
    query = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
    error = environ.get("depotism.error")
    logged = visits.record(now(), environ.get("PATH_INFO", "/"), query, status, time.monotonic() - began, environ.get("HTTP_USER_AGENT", ""), error)
    if error and not logged:
        print(error, file=sys.stderr, flush=True)
    size = body.left if isinstance(body, downloads.Download) else len(body)
    headers = HEADERS + extra + ([("Content-Type", kind)] if kind else []) + ([] if status[:3] == "304" else [("Content-Length", str(size))])
    try:
        start_response(status, headers)
        if isinstance(body, downloads.Download) and environ["REQUEST_METHOD"] != "HEAD":
            return environ["wsgi.file_wrapper"](body, 1 << 16)  # the server closes it
    except BaseException:
        if isinstance(body, downloads.Download):
            body.close()
        raise
    if isinstance(body, downloads.Download):
        body.close()
    return [] if environ["REQUEST_METHOD"] == "HEAD" else [body]


if __name__ == "__main__":
    from wsgiref.simple_server import make_server
    print("http://127.0.0.1:8080")
    make_server("127.0.0.1", 8080, application).serve_forever()
