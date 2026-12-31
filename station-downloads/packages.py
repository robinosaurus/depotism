#!/usr/bin/env python3
"""Cut depotism.sqlite into one small download per station for the offline app.

    python3 packages.py --db /path/to/data/depotism.sqlite --output /path/to/packages

Each package is a gzipped SQLite file that stands alone: every train calling at that
station, with all its stops, platforms and past journeys. The README describes the tables.

Everything is built in a new state before index.json is replaced, so a failed or
stopped run leaves the last release working. Only reads the database.
"""
import argparse, collections, concurrent.futures as cf, datetime as dt, gc, gzip, hashlib, json, multiprocessing, os, pathlib, re, sqlite3, time

FORMAT = 1   # raise this when the tables change in a way an older app can't read
HIDES = 45   # as in the website's data.py: stations releasing platforms later than this hide them

# Columns of predictions copied into guesses if the database has them.
OPTIONAL = ("lengths",)  # runs by number of carriages, such as {"8": 5, "4": 2}

PACKAGE = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE places (id INTEGER PRIMARY KEY, tpl TEXT, crs TEXT, name TEXT, hides INTEGER);
CREATE TABLE guesses (id INTEGER PRIMARY KEY, used TEXT{extra});
CREATE TABLE trains (uid TEXT, id INTEGER, type TEXT, first INTEGER, last INTEGER, days INTEGER,
                     mode TEXT, operator TEXT, pattern INTEGER, PRIMARY KEY (uid, id)) WITHOUT ROWID;
CREATE TABLE calls (pattern INTEGER, seq INTEGER, place INTEGER, arr INTEGER, dep INTEGER, booked TEXT, guess INTEGER,
                    PRIMARY KEY (pattern, seq)) WITHOUT ROWID;
CREATE TABLE here (pattern INTEGER, seq INTEGER, PRIMARY KEY (pattern, seq)) WITHOUT ROWID;
"""
STATIONS = "CREATE TABLE stations (crs TEXT PRIMARY KEY, name TEXT, hides INTEGER, calls INTEGER) WITHOUT ROWID;"


def minutes(text):
    return int(text[:2]) * 60 + int(text[3:]) if text else None


def number(day):
    return int(day.replace("-", ""))


def weekdays(digits):
    """Monday is 1, Tuesday 2, Wednesday 4 and so on, added together."""
    return sum(1 << n for n, d in enumerate(digits) if d == "1")


class Source:
    """The whole database in memory, with identical lists of stops held once."""

    def __init__(self, path):
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.meta = dict(db.execute("SELECT key, value FROM meta"))
        found = re.search(r"(\d{4})(\d\d)(\d\d)", self.meta.get("source", ""))
        self.first = "-".join(found.groups()) if found else self.meta["built"]
        self.names = dict(db.execute("SELECT crs, name FROM stations"))
        self.station_of = dict(db.execute("SELECT tpl, crs FROM station_codes"))
        columns = {r[1] for r in db.execute("PRAGMA table_info(predictions)")}
        self.extra = [c for c in OPTIONAL if c in columns]

        # A train that set off the evening before the first date is still running after midnight.
        oldest = str(dt.date.fromisoformat(self.first) - dt.timedelta(1))
        self.trains = collections.defaultdict(list)  # uid: [(id, type, first, last, days, mode, operator, pattern)]
        self.stops = []                              # pattern: ((tpl, arr, dep, booked, guess), ...)
        self.uids = collections.defaultdict(set)     # crs: trains with a version calling there
        guesses, shown = {}, {}
        self.guesses = []
        for id_, runs, mins, *values in db.execute(f"SELECT id, runs, shown_mins, {', '.join(['used', *self.extra])} FROM predictions"):
            key = tuple(values)
            if key not in guesses:
                guesses[key] = len(self.guesses)
                self.guesses.append(key)
            # A prediction with no runs has only lengths, so it says nothing about hiding platforms.
            shown[id_] = guesses[key], (mins is not None and mins >= HIDES) if runs else None

        kept = {r[0]: r for r in db.execute(
            "SELECT id, uid, stp, start_date, end_date, days, mode, toc, status FROM schedules WHERE end_date >= ?", (oldest,))}
        self.last = max(r[4] for r in kept.values() if r[2] != "C")
        self.next_from = db.execute("SELECT min(timetable) FROM schedules WHERE status = 'next'").fetchone()[0]
        self.size = collections.Counter()
        released = collections.defaultdict(collections.Counter)
        patterns, pattern_of, same = {}, {}, {}

        def finish(schedule, stops):
            if schedule in kept:
                stops = tuple(stops)
                if stops not in patterns:
                    patterns[stops] = len(self.stops)
                    self.stops.append(stops)
                pattern_of[schedule] = patterns[stops]
                self.uids_of(kept[schedule][1], stops)

        current, stops = None, []
        for schedule, tpl, arr, dep, booked, prediction in db.execute(
                "SELECT schedule_id, tpl, arr, dep, booked_plat, prediction_id FROM calls ORDER BY schedule_id, seq"):
            if schedule != current:
                finish(current, stops)
                current, stops = schedule, []
                row = kept.get(schedule)
                regular = row is not None and row[2] == "P" and row[8] == "current"
            guess, early = shown.get(prediction, (None, None))
            stop = (tpl, minutes(arr), minutes(dep), booked or None, guess)
            stops.append(same.setdefault(stop, stop))
            if tpl in self.station_of:
                self.size[self.station_of[tpl]] += 1
                if regular and early is not None:
                    released[self.station_of[tpl]][early] += 1
        finish(current, stops)
        self.hidden = {crs for crs, n in released.items() if n[False] > n[True]}
        for id_, uid, stp, start, end, days, mode, toc, _ in sorted(kept.values()):
            self.trains[uid].append((id_, stp, number(start), number(end), weekdays(days), mode, toc, pattern_of.get(id_)))
        db.close()

    def uids_of(self, uid, stops):
        for stop in stops:
            crs = self.station_of.get(stop[0])
            if crs:
                self.uids[crs].add(uid)


def pack(db, folder, name):
    """Save a database under a name made from its contents. Returns [hash, download bytes, bytes on the phone]."""
    db.commit()
    content = db.serialize()
    db.close()
    digest = hashlib.sha256(content).hexdigest()[:12]
    path = folder / f"{name}-{digest}.sqlite.gz"
    if not path.exists():
        part = path.with_suffix(f".{os.getpid()}.part")
        part.write_bytes(gzip.compress(content, 6, mtime=0))
        part.replace(path)
    return [digest, path.stat().st_size, len(content)]


def build(source, crs, folder):
    """One station's package. Numbers inside it are its own, so changes elsewhere don't alter it."""
    codes = {tpl for tpl, station in source.station_of.items() if station == crs}
    trains, patterns = [], {}
    for uid in sorted(source.uids[crs]):
        for _, stp, first, last, days, mode, toc, pattern in source.trains[uid]:
            # Keep every version, because one that doesn't call here can replace one that does on some dates.
            # It needs no stops, except the regular version, whose booked platforms show what a dated one changed.
            if pattern is not None and stp != "P" and not any(s[0] in codes for s in source.stops[pattern]):
                pattern = None
            if pattern is not None:
                pattern = patterns.setdefault(pattern, len(patterns) + 1)
            trains.append((uid, len(trains) + 1, stp, first, last, days, mode or None, toc or None, pattern))

    used = [source.stops[p] for p in patterns]
    places = {tpl: n for n, tpl in enumerate(sorted({s[0] for stops in used for s in stops}), 1)}
    guesses = {g: n for n, g in enumerate(sorted({s[4] for stops in used for s in stops if s[4] is not None}, key=lambda g: tuple(map(str, source.guesses[g]))), 1)}

    db = sqlite3.connect(":memory:")
    db.executescript(PACKAGE.format(extra="".join(f", {c} TEXT" for c in source.extra)))
    ends = [t[4] for t in trains if t[2] != "C"]
    db.executemany("INSERT INTO meta VALUES (?, ?)", [("format", str(FORMAT)), ("station", crs), ("last", str(max(ends)))])
    db.executemany("INSERT INTO places VALUES (?, ?, ?, ?, ?)", (
        (n, tpl, station, source.names.get(station, tpl), int(station in source.hidden))
        for tpl, n in places.items() for station in [source.station_of.get(tpl)]))
    db.executemany(f"INSERT INTO guesses VALUES (?, ?{', ?' * len(source.extra)})", ((n, *source.guesses[g]) for g, n in guesses.items()))
    db.executemany("INSERT INTO trains VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", trains)
    db.executemany("INSERT INTO calls VALUES (?, ?, ?, ?, ?, ?, ?)", (
        (n, seq, places[tpl], arr, dep, booked, guesses.get(guess))
        for n, stops in enumerate(used, 1) for seq, (tpl, arr, dep, booked, guess) in enumerate(stops)))
    db.executemany("INSERT INTO here VALUES (?, ?)", (
        (n, seq) for n, stops in enumerate(used, 1) for seq, s in enumerate(stops) if s[0] in codes))
    return pack(db, folder, crs)


def build_stations(source, folder):
    db = sqlite3.connect(":memory:")
    db.executescript(STATIONS)
    db.executemany("INSERT INTO stations VALUES (?, ?, ?, ?)", (
        (crs, name, int(crs in source.hidden), source.size[crs]) for crs, name in sorted(source.names.items())))
    return pack(db, folder, "stations")


_source = None  # shared with the workers, which are forked so it isn't copied


def _job(args):
    return args[0], build(_source, *args)


def tidy(folder, *indexes):
    """Delete packages in neither release. The last release stays, for phones part way through an update."""
    wanted = {f"{name}-{entry[0]}.sqlite.gz" for index in indexes if index
              for name, entry in [("stations", index["stations"]), *index["packages"].items()]}
    old = [f for f in folder.glob("*-????????????.sqlite.gz") if f.name not in wanted]
    for f in old:
        f.unlink()
    return len(old)


def packages(path, output, workers, only=None):
    global _source
    began = time.time()
    files, index_path = output / "files", output / "index.json"
    files.mkdir(parents=True, exist_ok=True)
    previous = json.loads(index_path.read_text()) if index_path.exists() else None
    if only and previous and len(previous["packages"]) > len(only):
        raise SystemExit(f"{output} holds a fuller release, so give --only another folder")
    _source = source = Source(path)
    gc.freeze()  # keeps the shared memory shared
    print(f"packages: read {path} in {time.time() - began:.0f} seconds, {len(source.stops)} different lists of stops", flush=True)
    wanted = sorted(only or source.uids)
    if previous and not only and len(wanted) < 0.9 * len(previous["packages"]):
        raise SystemExit(f"only {len(wanted)} stations, against {len(previous['packages'])} last time, so nothing was published")

    # Largest first, so no worker is left with a big one at the end.
    jobs = sorted(((crs, files) for crs in wanted), key=lambda j: -len(source.uids[j[0]]))
    with cf.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as pool:
        made = dict(sorted(pool.map(_job, jobs, chunksize=4)))
    meta = source.meta
    index = {"format": FORMAT, "built": meta["built"], "first": source.first, "last": source.last,
             "current_timetable": meta.get("current_timetable"), "next_timetable": source.next_from,
             "history": {"first": meta.get("history_first_date"), "last": meta.get("history_last_date"), "days": int(meta.get("history_dates_used", 0))},
             "stations": build_stations(source, files), "packages": made}
    part = index_path.with_suffix(".part")
    part.write_text(json.dumps(index, separators=(",", ":")))
    part.replace(index_path)
    deleted = 0 if only else tidy(files, index, previous)

    changed = sum(1 for crs, entry in made.items() if not previous or previous["packages"].get(crs) != entry)
    sizes = sorted(e[1] for e in made.values())
    print(f"  {len(made)} packages, {sum(sizes) / 1e6:.0f} MB in all, {changed} new or changed; {deleted} old files deleted")
    print(f"  download size: half are under {sizes[len(sizes) // 2] / 1e3:.0f} kB, the largest is {sizes[-1] / 1e6:.1f} MB")
    print(f"  finished in {time.time() - began:.0f} seconds")
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=pathlib.Path, required=True, help="the finished depotism.sqlite")
    parser.add_argument("--output", type=pathlib.Path, required=True, help="folder for index.json and files/")
    parser.add_argument("--workers", type=int, default=os.cpu_count(), help="processes (default one per core)")
    parser.add_argument("--only", nargs="+", metavar="CRS", help="build just these stations, to try it out in another folder")
    args = parser.parse_args()
    packages(args.db, args.output, args.workers, args.only)
