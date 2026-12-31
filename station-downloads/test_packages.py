#!/usr/bin/env python3
"""Check the packages against the website, reading each as the app would.

    python3 test_packages.py --db depotism.sqlite --packages /path/to/packages --site /path/to/depotism-site

Compares departures, arrivals and whole trains on a sample of stations and dates (--sample, --seed).
"""
import argparse, collections, datetime as dt, gzip, hashlib, json, os, pathlib, random, sqlite3, sys, tempfile

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--db", type=pathlib.Path, required=True)
parser.add_argument("--packages", type=pathlib.Path, required=True)
parser.add_argument("--site", type=pathlib.Path, required=True)
parser.add_argument("--sample", type=int, default=60, help="stations to check besides the fixed ones")
parser.add_argument("--no-fixed", action="store_true", help="skip the fixed stations")
parser.add_argument("--seed", type=int, default=1)
args = parser.parse_args()
os.environ["DEPOTISM_DB"] = str(args.db)
sys.path.insert(0, str(args.site))
import data

index = json.loads((args.packages / "index.json").read_text())
temp = tempfile.TemporaryDirectory()

# These are the app's queries, also in the README. The version that runs on a date is the one with the lowest letter.
VALID = "{0}.first <= :day AND {0}.last >= :day AND {0}.days & :weekday"
WINS = f"{VALID.format('t')} AND NOT EXISTS (SELECT 1 FROM trains o WHERE o.uid = t.uid AND o.type < t.type AND {VALID.format('o')})"
# Trains that set off the evening before have to be looked up with the day before's date.
TIMES = f"""SELECT t.uid, t.type, t.operator, t.mode, c.{{0}} AS time, p.tpl, c.booked, g.used, c.pattern, c.seq,
              (SELECT p2.tpl FROM calls e JOIN places p2 ON p2.id = e.place WHERE e.pattern = t.pattern ORDER BY e.seq DESC LIMIT 1) AS dest
            FROM trains t JOIN here h ON h.pattern = t.pattern JOIN calls c ON c.pattern = h.pattern AND c.seq = h.seq
            JOIN places p ON p.id = c.place LEFT JOIN guesses g ON g.id = c.guess
            WHERE {WINS} AND c.{{0}} IS NOT NULL
            AND (c.{{0}} < (SELECT coalesce(f.dep, f.arr) FROM calls f WHERE f.pattern = t.pattern AND f.seq = 0)) = :overnight"""


def on(day):
    return {"day": int(day.strftime("%Y%m%d")), "weekday": 1 << day.weekday()}


def clock(mins):
    return "" if mins is None else f"{mins // 60:02d}:{mins % 60:02d}"


def open_package(name, entry):
    digest, small, large = entry
    packed = (args.packages / "files" / f"{name}-{digest}.sqlite.gz").read_bytes()
    content = gzip.decompress(packed)
    assert (len(packed), len(content)) == (small, large) and hashlib.sha256(content).hexdigest()[:12] == digest, name
    path = pathlib.Path(temp.name) / f"{name}.sqlite"
    path.write_bytes(content)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def times(db, day, column):
    return [(r["uid"], started, r["time"], r) for started, overnight in ((day, 0), (day - dt.timedelta(1), 1))
            for r in db.execute(TIMES.format(column), {**on(started), "overnight": overnight})]


def site_arrivals(crs, day):
    """The website has no arrivals page, so this asks the full database directly."""
    codes = data.info().codes[crs]
    out = []
    for started, overnight in ((day, 0), (day - dt.timedelta(1), 1)):
        out += [(*r[:1], started, *r[1:]) for r in data.connect().execute(
            f"""SELECT s.uid, c.arr, c.tpl, c.booked_plat, p.used FROM calls c CROSS JOIN schedules s ON s.id = c.schedule_id
                LEFT JOIN predictions p ON p.id = c.prediction_id
                WHERE c.tpl IN ({','.join('?' * len(codes))}) AND c.arr != '' AND {data.WINS}
                AND (c.arr < (SELECT coalesce(nullif(f.dep, ''), f.arr) FROM calls f WHERE f.schedule_id = s.id AND f.seq = 0)) = ?""",
            (*codes, *data.on(started), *data.on(started), overnight))]
    return out


def normally(db, uid, day):
    """{location: booked platform} in the regular version, to tell whether a dated one changed it."""
    return {r["tpl"]: r["booked"] for r in db.execute(
        f"""SELECT p.tpl, c.booked FROM trains t JOIN calls c ON c.pattern = t.pattern JOIN places p ON p.id = c.place
            WHERE t.uid = :uid AND t.type = 'P' AND {VALID.format('t')} ORDER BY c.seq DESC""", {**on(day), "uid": uid})}


info = data.info()
rng = random.Random(args.seed)
fixed = ["MYB", "OXF", "CLJ", "EUS", "VIC", "PRW", "HDM", "STP", "PAD", "INV", "LDS"]
stations = [s for s in ([] if args.no_fixed else fixed) + rng.sample(sorted(index["packages"]), min(args.sample, len(index["packages"]))) if s in index["packages"]]
first, last = info.first, info.last
assert (index["first"], index["last"]) == (str(first), str(last))
span = (last - first).days
dates = [first, first + dt.timedelta(1), dt.date(first.year + 1, 1, 1)] + [first + dt.timedelta(rng.randrange(span)) for _ in range(3)] + [last]
count = collections.Counter()

called = {info.station_of[t] for t, in data.connect().execute(
    "SELECT DISTINCT c.tpl FROM calls c JOIN schedules s ON s.id = c.schedule_id WHERE s.end_date >= ?", (str(first - dt.timedelta(1)),)) if t in info.station_of}
assert index["packages"].keys() <= called
print(f"{len(index['packages'])} packages; stations with trains but no package: {len(called - index['packages'].keys())}")
db = open_package("stations", index["stations"])
assert {r["crs"]: (r["name"], bool(r["hides"])) for r in db.execute("SELECT * FROM stations")} == {c: (n, c in info.hidden) for c, n in info.names.items()}

for crs in stations:
    db = open_package(crs, index["packages"][crs])
    assert not db.execute("SELECT 1 FROM places WHERE hides != (crs IS NOT NULL AND crs IN (%s))" % ",".join(f"'{c}'" for c in info.hidden)).fetchone()
    for day in dates:
        app = times(db, day, "dep")
        got = sorted((uid, str(s), clock(t), r["tpl"], r["booked"] or "", r["used"] or "", r["dest"], r["operator"] or "", r["mode"], r["type"]) for uid, s, t, r in app)
        want = sorted((r["uid"], str(r["started"]), r["dep"], r["tpl"], r["booked_plat"] or "", r["used"] or "", r["dest"], r["toc"] or "", r["mode"], r["stp"]) for r in data.departures(crs, day))
        assert got == want, (crs, day, [x for x in got if x not in want][:3], [x for x in want if x not in got][:3])
        count["departures"] += len(got)
        got = sorted((uid, str(s), clock(t), r["tpl"], r["booked"] or "", r["used"] or "") for uid, s, t, r in times(db, day, "arr"))
        want = sorted((r[0], str(r[1]), r[2], r[3], r[4] or "", r[5] or "") for r in site_arrivals(crs, day))
        assert got == want, (crs, day, "arrivals")
        count["arrivals"] += len(got)
        dated = [x for x in app if x[3]["type"] == "O"]
        for uid, started, _, r in rng.sample(app, min(3, len(app))) + rng.sample(dated, min(3, len(dated))):
            running, calls, _ = data.train(uid, started)
            mine = [(p, clock(a), clock(d), b or "", u or "") for p, a, d, b, u in db.execute(
                """SELECT p.tpl, c.arr, c.dep, c.booked, g.used FROM calls c JOIN places p ON p.id = c.place
                   LEFT JOIN guesses g ON g.id = c.guess WHERE c.pattern = ? ORDER BY c.seq""", (r["pattern"],))]
            assert mine == [(c["tpl"], c["arr"], c["dep"], c["booked_plat"] or "", c["used"] or "") for c in calls], (crs, uid, started)
            if r["type"] == "O":
                usual = normally(db, uid, started)
                assert all((usual.get(c["tpl"]) or "") == (data.usual_booking(uid, started, c["tpl"]) or "") for c in calls), (crs, uid, started, "usual booking")
                count["dated trains"] += 1
            count["trains"] += 1
    # Dated trains calling here when the regular version doesn't: its booked platforms must still be there.
    codes = info.codes[crs]
    odd = data.connect().execute(
        f"""SELECT DISTINCT o.uid, o.start_date FROM calls c CROSS JOIN schedules o ON o.id = c.schedule_id JOIN schedules r ON r.uid = o.uid AND r.stp = 'P'
            AND r.start_date <= o.start_date AND r.end_date >= o.start_date WHERE c.tpl IN ({','.join('?' * len(codes))}) AND o.stp = 'O' AND o.start_date >= ?
            AND NOT EXISTS (SELECT 1 FROM calls x WHERE x.schedule_id = r.id AND x.tpl IN ({','.join('?' * len(codes))}))
            ORDER BY 1, 2""", (*codes, str(first), *codes)).fetchall()
    for uid, start in rng.sample(odd, min(20, len(odd))):
        day = dt.date.fromisoformat(start)
        running, calls, _ = data.train(uid, day)
        if running is not None and running["stp"] == "O":
            usual = normally(db, uid, day)
            assert all((usual.get(c["tpl"]) or "") == (data.usual_booking(uid, day, c["tpl"]) or "") for c in calls), (crs, uid, start, "usual booking")
            count["dated trains that only call on certain dates"] += 1
print(f"All matched at {len(stations)} stations on {len(dates)} dates: " + ", ".join(f"{n} {what}" for what, n in count.items()))
