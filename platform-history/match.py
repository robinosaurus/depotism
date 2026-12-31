#!/usr/bin/env python3
"""Attach platform and train length predictions to the timetable.

Each timetabled call takes the runs, in the same timetable, of the same service
code, operator and origin at that station, up to MAX_GAP minutes away, so a dated
version that is retimed keeps its history. Where a train calls twice at a station,
each run goes to the nearer call. Runs from earlier timetables are not used.
It also adds the station list.

Reads DATA/timetable.sqlite and DATA/platforms.sqlite, writes DATA/depotism.sqlite
"""
import argparse, collections, itertools, json, pathlib, shutil, sqlite3

from stations import add_stations
from stats import Tally, minutes

MAX_GAP = 30       # minutes; one service code is sometimes used for quite different trains

SCHEMA = """
CREATE TABLE predictions (
  id INTEGER PRIMARY KEY,
  history TEXT,                -- always "same": every run is from the call's own timetable
  runs INTEGER,                -- runs with a known platform; 0 if only lengths are known
  usual_plat TEXT, usual_runs INTEGER,
  next_plat TEXT, next_runs INTEGER,
  observed_runs INTEGER,       -- runs where the platform was detected, entered or confirmed, not just planned
  changed_after_shown INTEGER, -- runs where the platform changed after being made public
  shown_mins INTEGER,          -- median minutes before departure the platform was made public
  carried_runs INTEGER,        -- always 0: runs from earlier timetables are not used
  last_run TEXT,
  next_plats TEXT,             -- JSON: every platform tied for second, next_plat first, such as ["2", "3"]; [] if only one was used
  used TEXT,                   -- JSON: runs by platform or code, most used first, such as {"6": 2, "TBC": 1}
  lengths TEXT                 -- JSON: runs by number of carriages, most common first, such as {"8": 5, "": 2}; "" is a run with no length
);
"""
Run = collections.namedtuple("Run", "uid timetable toc origin dest headcode tpl time day_type planned used observed changed shown last lengths")


def gap(a, b):
    """Minutes between two times of day, whichever side of midnight they are."""
    apart = abs(minutes(a) - minutes(b))
    return min(apart, 1440 - apart)


def count(run):
    return sum(json.loads(run.used).values())


def summary(tally, planned):
    top = sorted(tally.used.items(), key=lambda x: (-x[1], x[0] != planned, x[0]))
    first = top[0] if top else (None, 0)
    second = top[1] if len(top) > 1 else (None, 0)
    tied = [plat for plat, runs in top[1:] if runs == second[1]]
    shown = sorted(tally.shown)
    return (sum(tally.used.values()), *first, *second, tally.observed, tally.changed, shown[len(shown) // 2] if shown else None), json.dumps(tied), json.dumps(dict(top))


def by_length(tally):
    """Runs by number of carriages, most common first, then shortest. Unknown comes after a number it ties with."""
    return json.dumps(dict(sorted(tally.lengths.items(), key=lambda x: (-x[1], x[0] == "", int(x[0] or 0)))))


def match(data):
    source, output = data / "timetable.sqlite", data / "depotism.sqlite"
    part = output.with_suffix(".part")
    shutil.copyfile(source, part)
    db = sqlite3.connect(part)
    db.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;" + SCHEMA)
    db.execute("ATTACH ? AS history", (str(data / "platforms.sqlite"),))

    runs = map(Run._make, db.cursor().execute("SELECT * FROM history.service_runs ORDER BY uid"))
    by_service = itertools.groupby(runs, key=lambda r: r.uid)
    timetable = itertools.groupby(db.cursor().execute(
        """SELECT s.uid, s.timetable, s.toc, s.origin, c.schedule_id, c.seq, c.tpl, coalesce(nullif(c.dep, ''), c.arr), c.booked_plat
           FROM schedules s JOIN calls c ON c.schedule_id = s.id WHERE s.mode = 'train' ORDER BY s.uid"""), key=lambda r: r[0])
    in_timetable = {t for t, in db.execute("SELECT DISTINCT timetable FROM schedules")}

    predictions, links, counts = [], [], collections.Counter()
    ran = next(by_service, None)

    def runs_of(uid):
        """This service code's runs. Both sides are in service code order, so step through them together."""
        nonlocal ran
        found = collections.defaultdict(list)
        while ran and (uid is None or ran[0] <= uid):
            for r in ran[1]:
                if r.timetable in in_timetable:
                    counts["run"] += count(r)
                if ran[0] == uid:
                    found[r.timetable, r.toc, r.origin, r.tpl].append(r)
            ran = next(by_service, None)
        return found

    for uid, rows in timetable:
        own_runs, used = runs_of(uid), set()
        # Many dated versions of a service share the same call, so predict each once.
        rows, times = list(rows), collections.defaultdict(set)
        for _, _, _, _, schedule, _, tpl, time, _ in rows:
            times[schedule, tpl].add(time)
        same = collections.defaultdict(list)
        for _, began, toc, origin, schedule, seq, tpl, time, booked in rows:
            here = tuple(sorted(times[schedule, tpl]))  # more than one if the train calls here twice
            same[began, toc, origin, tpl, time, booked, here].append((schedule, seq))
        for (began, toc, origin, tpl, time, booked, here), places in same.items():
            tally, last, last_length = Tally(), "", ""
            for r in own_runs[began, toc, origin, tpl]:
                if gap(r.time, time) <= MAX_GAP and time == min(here, key=lambda t: gap(r.time, t)):
                    tally.merge(r.used, r.observed, r.changed, r.shown, r.lengths)
                    if r.used == "{}":  # a length but no platform
                        last_length = max(last_length, r.last)
                    else:
                        last = max(last, r.last)
                    used.add(r)
            total = sum(tally.used.values())
            counts["calls"] += 1
            counts["predicted" if total else "booked only" if booked else "nothing"] += 1
            counts["length"] += any(tally.lengths.keys() - {""})
            if tally.lengths:
                figures, tied, by_plat = summary(tally, booked)
                predictions.append((len(predictions) + 1, "same", *figures, 0, last or last_length, tied, by_plat, by_length(tally)))
                links += [(len(predictions), *p) for p in places]
        counts["run matched"] += sum(map(count, used))
    runs_of(None)

    db.executemany(f"INSERT INTO predictions VALUES ({','.join('?' * 15)})", predictions)
    db.executemany("UPDATE calls SET prediction_id = ? WHERE schedule_id = ? AND seq = ?", links)
    db.execute("INSERT OR REPLACE INTO meta SELECT 'history_' || key, value FROM history.meta")
    add_stations(db, data)
    db.execute("CREATE INDEX call_station ON calls (tpl)")
    db.commit()
    statuses = db.execute("SELECT status, count(*) FROM schedules WHERE stp != 'C' GROUP BY 1").fetchall()
    db.execute("DETACH history")
    db.close()
    part.replace(output)
    print(f"match: {counts['run matched']} of {counts['run']} runs matched the timetable they ran in")
    print(f"  schedules by timetable: {', '.join(f'{n} {s}' for s, n in statuses)}")
    print(f"  {counts['calls']} different calls: {counts['predicted']} with a prediction, "
          f"{counts['booked only']} with a booked platform only, {counts['nothing']} with no platform; {counts['length']} have a train length")
    print(f"  wrote {output} ({output.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=pathlib.Path, default="data", help="data folder (default ./data)")
    match(parser.parse_args().data)
