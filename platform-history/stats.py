#!/usr/bin/env python3
"""Count which platform each service used at each station, and how many carriages it had, from DATA/runs.

A service at a station is one service code, operator, origin, destination and
planned time (a minute's retime counts as the same service). Runs from before and
after a timetable change are counted separately. match.py uses only the ones from the
timetable a train is in.

Writes DATA/platforms.sqlite
"""
import argparse, collections, csv, datetime as dt, gzip, heapq, itertools, json, pathlib, sqlite3

from common import add_window_args, all_changes, date, days, timetable_start, window

SCHEMA = """
-- One row per service, station and type of day, in each timetable.
CREATE TABLE service_runs (
  uid TEXT, timetable TEXT,  -- the date that timetable began
  toc TEXT, origin TEXT, dest TEXT, headcode TEXT, tpl TEXT,
  time TEXT,                 -- departure time, or arrival time where the train ends
  day_type TEXT,             -- W weekday, A Saturday, U Sunday
  planned_plat TEXT,         -- usual planned platform; empty if Darwin never gave one
  used TEXT,                 -- JSON: runs by platform, such as {"5": 18, "6": 2}
  observed INTEGER,          -- runs where the platform was detected, entered or confirmed, not just planned
  changed INTEGER,           -- runs where the platform changed after being made public
  shown TEXT,                -- JSON: minutes before departure the platform was made public, one per run
  last_run TEXT,
  lengths TEXT               -- JSON: runs by number of carriages, such as {"8": 5, "": 2}; "" is a run with no length given
);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""


def day_type(day):
    return "WWWWWAU"[day.weekday()]


def minutes(time):
    return int(time[:2]) * 60 + int(time[3:])


def read_day(path, day, period):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["outcome"] in ("ran", "assumed") and (r["last_plat"] or r["length"]):
                yield r["uid"], day, period, r


class Tally:
    """Platform and length counts for one service at one station."""

    def __init__(self):
        self.used, self.observed, self.changed, self.shown = collections.Counter(), 0, 0, []
        self.lengths = collections.Counter()

    def add(self, r):
        self.lengths[r["length"]] += 1
        if not r["last_plat"]:
            return
        self.used[r["last_plat"]] += 1
        self.observed += r["last_src"] != "P" or r["confirmed"] == "1"
        if r["shown_mins"]:
            self.shown.append(int(r["shown_mins"]))
            self.changed += r["changed_after_shown"] == "1"

    def merge(self, used, observed, changed, shown, lengths):
        """Add counts read back from the database."""
        self.used.update(json.loads(used))
        self.observed += observed
        self.changed += changed
        self.shown += json.loads(shown)
        self.lengths.update(json.loads(lengths))

    def columns(self):
        return json.dumps(self.used), self.observed, self.changed, json.dumps(self.shown)


def services(rows):
    """Split one service code's runs into services at stations.
    Yields (details, runs), where a run is (day, row). Runs with a length but no
    platform are kept apart, so they can't affect the platform figures."""
    groups = collections.defaultdict(list)
    for _, day, _, r in rows:
        groups[r["toc"], r["origin"], r["dest"], r["tpl"], bool(r["last_plat"])].append((day, r))
    for (toc, origin, dest, tpl, _), runs in groups.items():
        while runs:
            times = collections.Counter(r["dep"] or r["arr"] for _, r in runs)
            time = max(times, key=lambda t: (times[t], t))
            near = [abs(minutes(r["dep"] or r["arr"]) - minutes(time)) % 1439 <= 1 for _, r in runs]
            same = [x for x, n in zip(runs, near) if n]
            runs = [x for x, n in zip(runs, near) if not n]
            yield (toc, origin, dest, tpl, time), same


def planned_platform(runs):
    plans = collections.Counter(r["first_plat"] for _, r in runs if r["first_src"] == "P" and r["first_plat"])
    return plans.most_common(1)[0][0] if plans else ""


def stats(data, start, end, changes=None, output=None):
    data = pathlib.Path(data)
    changes = all_changes(changes)
    # Planned platforms are unsettled on the first weekday of a new timetable, so leave it out.
    skipped = {c + dt.timedelta(1) for c in changes} & set(days(start, end))

    streams, used_days, missing = [], [], []
    for day in days(start, end):
        path = data / "runs" / f"{day}.csv.gz"
        if day in skipped:
            continue
        if not path.exists():
            missing.append(day)
            continue
        used_days.append(day)
        streams.append(read_day(path, day, str(timetable_start(day, changes))))
    if not streams:
        raise SystemExit(f"no runs found in {data / 'runs'} for {start} to {end}")
    timetables = sorted({str(timetable_start(d, changes)) for d in used_days})
    print(f"stats: {len(used_days)} service dates from {start} to {end}, in the timetables that began {' and '.join(timetables)}, "
          f"left out {', '.join(map(str, skipped)) or 'none'}", flush=True)
    if missing:
        print(f"  no data for {', '.join(map(str, missing))}")

    def rows():
        merged = heapq.merge(*streams, key=lambda x: x[0])
        for uid, runs_of_uid in itertools.groupby(merged, key=lambda x: x[0]):
            runs_of_uid = list(runs_of_uid)
            for timetable in timetables:
                for (toc, origin, dest, tpl, time), runs in services([x for x in runs_of_uid if x[2] == timetable]):
                    planned, tallies, last = planned_platform(runs), collections.defaultdict(Tally), {}
                    for day, r in runs:
                        tallies[day_type(day)].add(r)
                        last[day_type(day)] = max(day, last.get(day_type(day), day))
                    for kind, tally in tallies.items():
                        yield (uid, timetable, toc, origin, dest, runs[0][1]["headcode"], tpl, time, kind, planned, *tally.columns(), str(last[kind]), json.dumps(tally.lengths))

    output = pathlib.Path(output or data / "platforms.sqlite")
    part = output.with_suffix(".part")
    part.unlink(missing_ok=True)
    db = sqlite3.connect(part)
    db.executescript(SCHEMA)
    db.executemany(f"INSERT INTO service_runs VALUES ({','.join('?' * 16)})", rows())
    db.execute("CREATE INDEX service ON service_runs (uid)")
    for timetable, count in db.execute("SELECT timetable, count(*) FROM service_runs GROUP BY 1"):
        print(f"  timetable from {timetable}: {count} services at stations, by type of day")
    db.executemany("INSERT INTO meta VALUES (?, ?)", [
        ("first_date", str(used_days[0])), ("last_date", str(used_days[-1])), ("dates_used", str(len(used_days))),
        ("dates_missing", " ".join(map(str, missing))), ("timetables", " ".join(timetables)),
        ("built", dt.datetime.now().isoformat(timespec="seconds"))])
    db.commit()
    db.close()
    part.replace(output)
    print(f"  wrote {output} ({output.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=pathlib.Path, default="data", help="data folder (default ./data)")
    parser.add_argument("--change", type=date, action="append", help="timetable change date, if not the usual one")
    parser.add_argument("--output", type=pathlib.Path, help="default DATA/platforms.sqlite")
    add_window_args(parser)
    args = parser.parse_args()
    stats(args.data, *window(args), args.change, args.output)
