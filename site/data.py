"""Everything the site reads from depotism.sqlite.

The monthly job replaces the database file in one step. Each query checks
whether the file has changed and reopens it if so, so the site needs no restart.
"""
import collections, datetime as dt, difflib, os, re, sqlite3, threading, unicodedata

PATH = os.environ.get("DEPOTISM_DB", "/srv/depotism/data/depotism.sqlite")

OPERATORS = {
    "AW": "Transport for Wales", "CC": "c2c", "CH": "Chiltern Railways", "CS": "Caledonian Sleeper",
    "EM": "East Midlands Railway", "ES": "Eurostar", "GC": "Grand Central", "GN": "Great Northern",
    "GR": "LNER", "GW": "Great Western Railway", "GX": "Gatwick Express", "HT": "Hull Trains",
    "HX": "Heathrow Express", "IL": "Island Line", "LD": "Lumo", "LE": "Greater Anglia",
    "LF": "Grand Union Trains", "LM": "West Midlands Trains", "LO": "London Overground",
    "LS": "Locomotive Services", "LT": "London Underground", "ME": "Merseyrail", "NT": "Northern",
    "NY": "North Yorkshire Moors Railway", "SE": "Southeastern", "SJ": "South Yorkshire Supertram",
    "SN": "Southern", "SP": "Swanage Railway", "SR": "ScotRail", "SW": "South Western Railway",
    "TL": "Thameslink", "TP": "TransPennine Express", "TW": "Tyne and Wear Metro", "TY": "Vintage Trains",
    "VT": "Avanti West Coast", "WR": "West Coast Railways", "XC": "CrossCountry", "XR": "Elizabeth line",
}

# A schedule that runs on a date. The parameters are the date twice, then the weekday, 1 for Monday.
VALID = "{0}.start_date <= ? AND {0}.end_date >= ? AND substr({0}.days, ?, 1) = '1'"
# Of all the versions of a train valid on a date, the lowest letter wins: C, N, O, then P.
WINS = f"{VALID.format('s')} AND NOT EXISTS (SELECT 1 FROM schedules o WHERE o.uid = s.uid AND o.stp < s.stp AND {VALID.format('o')})"
PREDICTION = "p.used, p.lengths"

# A station that usually makes platforms public less than this many minutes ahead counts as hiding them.
# Many stations release them exactly an hour ahead, so this sits below that.
HIDES = 45

_local = threading.local()
_lock = threading.Lock()
_info = None


def _version():
    s = os.stat(PATH)
    return s.st_ino, s.st_mtime_ns, s.st_size


def connect():
    """This thread's connection, reopened if the database file has been replaced."""
    version = _version()
    if getattr(_local, "version", None) != version:
        if getattr(_local, "db", None):
            _local.db.close()
        _local.db = sqlite3.connect(f"file:{PATH}?mode=ro", uri=True)
        _local.db.row_factory = sqlite3.Row
        _local.db.execute("PRAGMA mmap_size = 1000000000")
        _local.version = version
    return _local.db


def on(day):
    return str(day), str(day), day.isoweekday()


def plain(text):
    """Text reduced to what matters in a search: King's Cross and kings cross are the same."""
    text = unicodedata.normalize("NFKD", text.lower().replace("&", " and "))
    text = re.sub(r"[^a-z0-9 ]", "", re.sub(r"[-/().,]", " ", text))
    return " ".join("st" if word == "saint" else word for word in text.split())


class Info:
    """What stays the same until the next rebuild, read once."""

    def __init__(self, db):
        self.names = dict(db.execute("SELECT crs, name FROM stations").fetchall())
        self.station_of = dict(db.execute("SELECT tpl, crs FROM station_codes").fetchall())
        self.codes = collections.defaultdict(list)
        for tpl, crs in self.station_of.items():
            self.codes[crs].append(tpl)
        self.size = collections.Counter()
        for tpl, calls in db.execute("SELECT tpl, count(*) FROM calls GROUP BY tpl"):
            if tpl in self.station_of:
                self.size[self.station_of[tpl]] += calls
        self.plain = {crs: plain(name) for crs, name in self.names.items()}
        self.meta = dict(db.execute("SELECT key, value FROM meta").fetchall())
        found = re.search(r"(\d{4})(\d\d)(\d\d)", self.meta.get("source", ""))
        # A timetable extract drops trains that have already finished, so earlier dates are incomplete.
        self.first = dt.date(*map(int, found.groups())) if found else dt.date.fromisoformat(self.meta["built"])
        self.last = dt.date.fromisoformat(db.execute("SELECT max(end_date) FROM schedules WHERE stp != 'C'").fetchone()[0])
        self.predictions = db.execute("SELECT count(usual_plat) FROM predictions").fetchone()[0]
        self.next_from = db.execute("SELECT min(timetable) FROM schedules WHERE status = 'next'").fetchone()[0]
        self.hidden = self.hiding(db)
        self.unmatched = db.execute("SELECT * FROM unmatched_codes ORDER BY tpl").fetchall()

    def hiding(self, db):
        """Stations where Darwin usually keeps platforms hidden until shortly before departure, or never shows them.
        The normal timetabled platform isn't shown at these, only predictions and changes for a particular date."""
        times = collections.defaultdict(collections.Counter)
        for tpl, shown, calls in db.execute(
                """SELECT c.tpl, p.shown_mins, count(*) FROM schedules s CROSS JOIN calls c ON c.schedule_id = s.id
                   JOIN predictions p ON p.id = c.prediction_id WHERE s.status = 'current' AND s.stp = 'P' AND p.runs > 0 GROUP BY 1, 2"""):
            if tpl in self.station_of:
                times[self.station_of[tpl]][shown is not None and shown >= HIDES] += calls
        return {crs for crs, n in times.items() if n[False] > n[True]}

    def name(self, tpl):
        return self.names.get(self.station_of.get(tpl), tpl)


def info():
    global _info
    db = connect()
    with _lock:
        if _info is None or _info[0] != _local.version:
            _info = _local.version, Info(db)
        return _info[1]


def search(text, limit=8):
    """[(code, name)], best first. An exact code or name comes back alone."""
    i = info()
    code = re.search(r"\(([A-Za-z]{3})\)\s*$", text)  # what the search box fills in, such as "Leeds (LDS)"
    if code and code[1].upper() in i.names:
        return [(code[1].upper(), i.names[code[1].upper()])]
    wanted = plain(text)
    if not wanted:
        return []
    ranked = []
    for crs, name in i.plain.items():
        short = name.removeprefix("london ")  # the terminals are listed as London Marylebone, and so on
        rank = (0 if wanted == crs.lower() else 1 if wanted in (name, short) else 2 if name.startswith(wanted) or short.startswith(wanted) else
                3 if f" {wanted}" in name else 4 if len(wanted) > 2 and wanted in name else None)
        if rank is not None:
            ranked.append((rank, -i.size[crs], crs))
    if not ranked and len(wanted) > 3:  # nothing matches, so allow for a typo
        length = len(wanted.split())
        for crs, name in i.plain.items():
            words = name.split()  # compare with part of the name too: marlyebone is close to london marylebone
            parts = {name} | {" ".join(words[n:n + length]) for n in range(len(words) - length + 1)}
            score = max(difflib.SequenceMatcher(None, wanted, part).ratio() for part in parts)
            if score >= 0.75:
                ranked.append((1 - score, -i.size[crs], crs))
    return [(crs, i.names[crs]) for _, _, crs in sorted(ranked)[:limit]]


def resolve(text):
    """The one station this text means, or None."""
    found = search(text, 2)
    if len(found) == 1:
        return found[0][0]
    exact = [crs for crs, name in found if plain(text) in (crs.lower(), plain(name), plain(name).removeprefix("london "))]
    return exact[0] if exact else None


def departures(crs, day, to=None):
    """Every public departure from a station on a date, in time order, as dicts.
    Trains that set off the evening before are included after midnight."""
    db, i = connect(), info()
    here = i.codes[crs]
    marks = ",".join("?" * len(here))
    reach, reach_values = "", []
    if to:
        there = i.codes[to]
        reach = f"""AND EXISTS (SELECT 1 FROM calls t WHERE t.schedule_id = c.schedule_id AND t.seq > c.seq
                    AND t.arr != '' AND t.tpl IN ({','.join('?' * len(there))}))"""
        reach_values = there
    rows = []
    for started, overnight in ((day, 0), (day - dt.timedelta(1), 1)):
        rows += [{**r, "started": started} for r in db.execute(
            f"""SELECT s.id, s.uid, s.stp, s.status, s.mode, s.toc, s.origin, s.dest, c.seq, c.tpl, c.dep, c.booked_plat, {PREDICTION}
                FROM calls c CROSS JOIN schedules s ON s.id = c.schedule_id
                LEFT JOIN predictions p ON p.id = c.prediction_id
                WHERE c.tpl IN ({marks}) AND c.dep != '' AND {WINS}
                AND (c.dep < (SELECT coalesce(nullif(f.dep, ''), f.arr) FROM calls f WHERE f.schedule_id = s.id AND f.seq = 0)) = ? {reach}""",
            (*here, *on(started), *on(started), overnight, *reach_values))]
    return sorted(rows, key=lambda r: (r["dep"], i.name(r["dest"]), r["uid"]))


def usual_booking(uid, day, tpl):
    """The platform a train is booked on at a stop before any dated change, or None."""
    row = connect().execute(
        f"""SELECT c.booked_plat FROM schedules s JOIN calls c ON c.schedule_id = s.id
            WHERE s.uid = ? AND s.stp = 'P' AND c.tpl = ? AND {VALID.format('s')}""", (uid, tpl, *on(day))).fetchone()
    return row and row[0]


def arrival(schedule, seq, crs):
    """When a train gets to a later station."""
    codes = info().codes[crs]
    row = connect().execute(f"""SELECT arr FROM calls WHERE schedule_id = ? AND seq > ? AND arr != '' AND tpl IN ({','.join('?' * len(codes))})
                                ORDER BY seq LIMIT 1""", (schedule, seq, *codes)).fetchone()
    return row and row[0]


def train(uid, day):
    """(the version that runs on this date or None, its calls, every version of the train)"""
    db = connect()
    versions = db.execute("SELECT * FROM schedules WHERE uid = ? ORDER BY start_date, stp DESC, id", (uid,)).fetchall()
    running = db.execute(f"SELECT s.* FROM schedules s WHERE s.uid = ? AND {WINS} ORDER BY s.id DESC", (uid, *on(day), *on(day))).fetchone()
    calls = [] if running is None else db.execute(
        f"""SELECT c.seq, c.tpl, c.arr, c.dep, c.booked_plat, {PREDICTION} FROM calls c
            LEFT JOIN predictions p ON p.id = c.prediction_id WHERE c.schedule_id = ? ORDER BY c.seq""", (running["id"],)).fetchall()
    return running, calls, versions
