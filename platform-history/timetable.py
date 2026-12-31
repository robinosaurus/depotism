#!/usr/bin/env python3
"""Load Network Rail's full timetable into DATA/timetable.sqlite.

By default it downloads the newest full extract from ilovetrains.co.uk. Give
--file to use one from elsewhere. To add another source, such as the Rail Data
Marketplace's JSON file, write a reader that yields what read_cif yields and add
it to READERS; nothing else needs to change.
"""
import argparse, datetime as dt, gzip, pathlib, re, sqlite3, urllib.request

from common import all_changes, date, timetable_start
from download import HEADERS, fetch_gzip

INDEX_URL = "https://ilovetrains.co.uk/cif-timetable/"
FILE_URL = "https://ilovetrains.co.uk/api/download-cif-timetable?fileName="
MODES = {"P": "train", "1": "train", "B": "bus", "5": "bus", "S": "ship", "4": "ship"}  # freight and others are dropped

LAYOUT = "3"  # raise this when the tables or the reader change, so an old file is rebuilt
SCHEMA = """
CREATE TABLE locations (tpl TEXT PRIMARY KEY, crs TEXT, name TEXT);  -- as the timetable gives them; stations.py makes the station list
CREATE TABLE schedules (
  id INTEGER PRIMARY KEY, uid TEXT,
  stp TEXT,                        -- P permanent, O overlay, N new, C cancelled; on any date the lowest letter wins
  start_date TEXT, end_date TEXT,
  days TEXT,                       -- seven digits, Monday first, 1 where it runs
  timetable TEXT,                  -- the date that timetable began
  status TEXT,                     -- current, next or previous timetable, on the day this was built
  mode TEXT, headcode TEXT, toc TEXT, origin TEXT, dest TEXT
);
CREATE TABLE calls (
  schedule_id INTEGER, seq INTEGER, tpl TEXT, arr TEXT, dep TEXT, booked_plat TEXT,
  prediction_id INTEGER,           -- set by match.py
  PRIMARY KEY (schedule_id, seq)
) WITHOUT ROWID;
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""


def read_cif(path):
    """Yield ('location', (tpl, crs, name)) and ('schedule', {...}) from a CIF file.
    Only stops open to passengers are kept, meaning those with a public time.

    A dated version (O or N) that runs empty, or has no public stops, comes out as a
    cancellation. Otherwise the regular version would seem to run on those dates."""
    def time(text):
        return "" if text in ("0000", "    ") else f"{text[:2]}:{text[2:]}"

    def day(text):
        return f"20{text[:2]}-{text[2:4]}-{text[4:]}"

    def cancelled(schedule):
        return {**schedule, "stp": "C", "mode": "", "headcode": "", "toc": "", "calls": []}

    schedule, complete = None, False
    with gzip.open(path, "rt", encoding="latin-1") as lines:
        for line in lines:
            kind = line[:2]
            if kind == "LI":
                if schedule and (line[25:29] != "0000" or line[29:33] != "0000"):
                    schedule["calls"].append((line[2:9].strip(), time(line[25:29]), time(line[29:33]), line[33:36].strip()))
            elif kind == "BS":
                passengers = line[29] in MODES and line[30] != "E"  # categories starting E are empty trains
                schedule = {"uid": line[3:9], "stp": line[79], "start": day(line[9:15]), "end": day(line[15:21]), "days": line[21:28],
                            "mode": MODES.get(line[29], ""), "headcode": line[32:36].strip(), "toc": "", "calls": []}
                if line[79] == "C" or not passengers:
                    if line[79] != "P":
                        yield "schedule", cancelled(schedule)
                    schedule = None
            elif kind == "BX" and schedule:
                schedule["toc"] = line[11:13]
            elif kind == "LO" and schedule:
                if line[15:19] != "0000":
                    schedule["calls"].append((line[2:9].strip(), "", time(line[15:19]), line[19:22].strip()))
            elif kind == "LT" and schedule:
                if line[15:19] != "0000":
                    schedule["calls"].append((line[2:9].strip(), time(line[15:19]), "", line[19:22].strip()))
                if schedule["calls"]:
                    yield "schedule", schedule
                elif schedule["stp"] != "P":
                    yield "schedule", cancelled(schedule)
                schedule = None
            elif kind == "TI" and line[53:56].strip():
                yield "location", (line[2:9].strip(), line[53:56], line[18:44].strip().title())
            elif kind == "ZZ":
                complete = True
    if not complete:
        raise SystemExit(f"{path} is cut off: it has no end record")


READERS = {".cif.gz": read_cif}


def latest(data):
    """Download the newest full extract, if it isn't here already, and return its path."""
    names = []
    for year in (dt.date.today().year, dt.date.today().year - 1):
        with urllib.request.urlopen(urllib.request.Request(f"{INDEX_URL}{year}", headers=HEADERS), timeout=60) as page:
            names = re.findall(r"timetable-\d{8}-full(?:-\d+)?\.cif\.gz", page.read().decode())
        if names:
            break
    if not names:
        raise SystemExit("no full timetable is listed on ilovetrains.co.uk")
    # A later file for the same date has a suffix such as -2
    name = max(names, key=lambda n: [int(x) for x in re.findall(r"\d+", n)])
    path = data / "timetable" / name
    if fetch_gzip(FILE_URL + name, path) == "missing":
        raise SystemExit(f"{name} is listed but can't be downloaded")
    return path


def load(data, file=None, changes=None):
    path = pathlib.Path(file) if file else latest(data)
    output = data / "timetable.sqlite"
    if output.exists():
        old = sqlite3.connect(output)
        made = dict(old.execute("SELECT key, value FROM meta"))
        same = made.get("source") == path.name and made.get("built") == str(dt.date.today()) and made.get("layout") == LAYOUT
        old.close()
        if same:
            print(f"timetable: {path.name} is already loaded")
            return output
    reader = next((r for ending, r in READERS.items() if path.name.endswith(ending)), None)
    if not reader:
        raise SystemExit(f"no reader for {path.name}; known endings are {', '.join(READERS)}")
    print(f"timetable: reading {path.name}", flush=True)
    part = output.with_suffix(".part")
    part.unlink(missing_ok=True)
    db = sqlite3.connect(part)
    db.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;" + SCHEMA)  # the .part file is thrown away on failure
    changes = all_changes(changes)
    now = timetable_start(dt.date.today(), changes)
    number = calls = 0
    for kind, item in reader(path):
        if kind == "location":
            db.execute("INSERT OR REPLACE INTO locations VALUES (?, ?, ?)", item)
            continue
        number += 1
        stops = item["calls"]
        began = timetable_start(date(item["start"]), changes)
        status = "current" if began == now else "next" if began > now else "previous"
        db.execute("INSERT INTO schedules VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (number, item["uid"], item["stp"], item["start"], item["end"], item["days"], str(began), status, item["mode"], item["headcode"], item["toc"],
                    stops[0][0] if stops else "", stops[-1][0] if stops else ""))
        db.executemany("INSERT INTO calls VALUES (?,?,?,?,?,?,NULL)", ((number, n, *stop) for n, stop in enumerate(stops)))
        calls += len(stops)
    db.execute("CREATE INDEX schedule_uid ON schedules (uid)")
    # Only cancellations of trains we kept matter.
    db.execute("DELETE FROM schedules WHERE stp = 'C' AND uid NOT IN (SELECT uid FROM schedules WHERE stp != 'C')")
    db.executemany("INSERT INTO meta VALUES (?, ?)", [("source", path.name), ("built", str(dt.date.today())), ("current_timetable", str(now)), ("layout", LAYOUT)])
    db.commit()
    db.close()
    part.replace(output)
    print(f"  {number} schedules and cancellations read, {calls} station calls")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=pathlib.Path, default="data", help="data folder (default ./data)")
    parser.add_argument("--file", type=pathlib.Path, help="a full extract you already have")
    parser.add_argument("--change", type=date, action="append", help="timetable change date, if not the usual one")
    args = parser.parse_args()
    load(args.data, args.file, args.change)
