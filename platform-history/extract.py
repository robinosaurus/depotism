#!/usr/bin/env python3
"""Turn the downloaded hourly files into one row per train per station per service date.

Two steps, both spread over the processor cores and both skipped where already done:
  1. DATA/raw/DATE/HH.pport.gz -> DATA/hours/DATE-HH.json.gz  (only the fields we use)
  2. DATA/hours                -> DATA/runs/DATE.csv.gz       (one file per service date)
"""
import argparse, collections, concurrent.futures as cf, csv, datetime as dt, gzip, json, os, pathlib, sys
import xml.etree.ElementTree as ET

from common import add_window_args, days, hours_needed, window
from download import raw_path

PP = "{http://www.thalesgroup.com/rtti/PushPort/v18}"
FC = "{http://www.thalesgroup.com/rtti/PushPort/Forecasts/v4}"
FM = "{http://www.thalesgroup.com/rtti/PushPort/Formations/v2}"
FORMAT = 2  # raise this when read_hour keeps something new, so files read by an older version are read again
NOT_TRAINS = {"B", "5", "S", "4"}  # Darwin status codes for buses and ships

COLUMNS = ["uid", "rid", "headcode", "toc", "origin", "dest", "tpl", "arr", "dep",
           "first_plat", "first_src",    # first platform Darwin gave; P planned, A detected, M entered by staff
           "last_plat", "last_src", "confirmed",
           "shown_mins",                 # minutes before departure the platform was first made public
           "changed_after_shown",
           # ran: an actual time was recorded here. assumed: none here and no cancellation, but the
           # train ran elsewhere (some small stations never report times). unknown: no record at all,
           # or the archive has no file for that hour.
           "outcome",                    # or cancelled
           "length"]                     # carriages: the last number Darwin gave for this station, empty if none


def read_hour(source, target):
    """Condense one hourly file. Schedules keep the first and last version seen;
    platforms keep every change, in order. Lengths keep the last one given."""
    schedules, trains, formations, bad = {}, {}, {}, 0
    with gzip.open(source, "rt", encoding="utf-8") as lines:
        for line in lines:
            if "<TS " not in line and "<schedule " not in line and "<scheduleFormations " not in line:
                continue
            try:
                root = ET.fromstring(line)
            except ET.ParseError:
                bad += 1
                continue
            sent = root.get("ts")[:19]  # UK local time, the same clock as the timetable
            for s in root.iter(PP + "schedule"):
                calls = [[c.get("tpl"), c.get("wta"), c.get("wtd"), c.get("pta"), c.get("ptd"), c.get("can") == "true"]
                         for c in s if c.get("pta") or c.get("ptd")]
                version = {"uid": s.get("uid"), "ssd": s.get("ssd"), "headcode": s.get("trainId"), "toc": s.get("toc"),
                           "train": s.get("isPassengerSvc") != "false" and s.get("status") not in NOT_TRAINS,
                           "deleted": s.get("deleted") == "true", "calls": calls}
                schedules.setdefault(s.get("rid"), [version, version])[1] = version
            for s in root.iter(PP + "scheduleFormations"):
                # With more than one formation the train changes on the way, so its length isn't one number.
                found = s.findall(FM + "formation")
                formations[s.get("rid")] = sum(1 for _ in found[0].iter(FM + "coach")) if len(found) == 1 else 0
            for t in root.iter(PP + "TS"):
                for loc in t.iter(FC + "Location"):
                    if not (loc.get("pta") or loc.get("ptd")):
                        continue
                    train = trains.setdefault(t.get("rid"), {"ssd": t.get("ssd"), "calls": {}})
                    key = f"{loc.get('tpl')}|{loc.get('wta')}|{loc.get('wtd')}"
                    call = train["calls"].setdefault(key, {"plats": [], "ran": False})
                    plat = loc.find(FC + "plat")
                    if plat is not None and plat.text:
                        now = [plat.text.strip(), plat.get("platsrc", "P"), plat.get("platsup") == "true", plat.get("conf") == "true"]
                        if not call["plats"] or call["plats"][-1][1:] != now:
                            call["plats"].append([sent] + now)
                    length = loc.findtext(FC + "length", "").strip()
                    if length.isdigit() and int(length):  # Darwin uses 0 for not known
                        call["length"] = int(length)
                    for kind in ("arr", "dep"):
                        event = loc.find(FC + kind)
                        if event is not None and event.get("at"):
                            call["ran"] = True
    write(target, lambda f: json.dump({"format": FORMAT, "schedules": schedules, "trains": trains, "formations": formations}, f, separators=(",", ":")))
    return bad


def is_current(path):
    """Whether this hour has been read, by this version of read_hour."""
    if not path.exists():
        return False
    start = f'{{"format":{FORMAT},'
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return f.read(len(start)) == start


def write(target, fill):
    """Write a gzip text file under a temporary name first, so a half-written one is never used."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    with gzip.open(part, "wt", encoding="utf-8", compresslevel=3, newline="") as f:
        fill(f)
    part.replace(target)


def minutes(time):
    return int(time[:2]) * 60 + int(time[3:5])


def find_call(plan, tpl, wta, wtd):
    """Position in the plan of the stop these working times belong to, or None.
    Working times can change on the day, for example when a train starts part way
    along its route, so they only decide between two calls at the same station."""
    same = [n for n, c in enumerate(plan["calls"]) if c[0] == tpl]
    if len(same) < 2:
        return same[0] if same else None
    time = minutes(wtd or wta)

    def gap(n):
        g = abs(minutes(plan["calls"][n][2] or plan["calls"][n][1]) - time)
        return min(g, 1440 - g)
    return min(same, key=gap)


def build_day(day, hour_files, missing, target):
    """Join one service date's schedules and platform changes into rows.
    missing holds the (date, hour) of files the archive doesn't have."""
    first, last, changes, formations = {}, {}, collections.defaultdict(list), {}
    for path in hour_files:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            hour = json.load(f)
        for rid, (a, b) in hour["schedules"].items():
            if a["ssd"] == str(day):
                first.setdefault(rid, a)
                last[rid] = b
        for rid, train in hour["trains"].items():
            if train["ssd"] == str(day):
                changes[rid].append(train["calls"])
        formations.update(hour.get("formations", {}))
        hour = train = a = b = None  # free this file before opening the next; they are large

    rows, outcomes = [], collections.Counter()
    for rid, plan in first.items():
        final = last[rid]
        if not plan["train"] or not final["train"] or not plan["calls"]:
            continue
        # The first version is the plan as it stood that morning. The last says what was
        # cancelled. A stop missing from the last version was dropped by a change.
        kept = set() if final["deleted"] else {find_call(plan, *c[:3]) for c in final["calls"] if not c[5]}
        histories, ran, lengths = collections.defaultdict(list), set(), {}
        for calls in changes.get(rid, []):
            for key, call in calls.items():
                n = find_call(plan, *(None if x == "None" else x for x in key.split("|")))
                histories[n] += call["plats"]
                if call["ran"]:
                    ran.add(n)
                if "length" in call:
                    lengths[n] = call["length"]
        # Some operators send no lengths, but do list the train's carriages.
        whole_train = "" if lengths else formations.get(rid) or ""
        origin, dest = plan["calls"][0][0], plan["calls"][-1][0]
        clock, previous = dt.datetime.combine(day, dt.time()), None
        for n, (tpl, _, _, pta, ptd, _) in enumerate(plan["calls"]):
            due = dt.time.fromisoformat(ptd or pta)
            if previous and previous.hour - due.hour > 12:
                clock += dt.timedelta(1)  # the train has run past midnight
            previous = due
            due_at = clock.replace(hour=due.hour, minute=due.minute)
            history = sorted(histories[n], key=lambda p: p[0])
            if n in ran:
                outcome = "ran"
            elif n not in kept:
                outcome = "cancelled"
            elif not ran or (due_at.date(), due_at.hour) in missing:
                outcome = "unknown"  # with that hour's file missing, a platform change could have gone unseen
            else:
                outcome = "assumed"
            outcomes[outcome] += 1
            shown = next((i for i, p in enumerate(history) if not p[3]), None)
            mins = changed = ""
            if shown is not None:
                mins = round((due_at - dt.datetime.fromisoformat(history[shown][0])).total_seconds() / 60)
                changed = int(any(p[1] != history[shown][1] for p in history[shown:]))
            start, end = (history[0], history[-1]) if history else (["", "", "", 0, 0],) * 2
            rows.append([plan["uid"], rid, plan["headcode"], plan["toc"], origin, dest, tpl, pta or "", ptd or "",
                         start[1], start[2], end[1], end[2], int(end[4]), mins, changed, outcome, lengths.get(n, whole_train)])
    rows.sort(key=lambda r: r[0])  # stats.py merges the days in service code order

    def fill(f):
        out = csv.writer(f)
        out.writerow(COLUMNS)
        out.writerows(rows)
    write(target, fill)
    return len(rows), outcomes, len(changes.keys() - first.keys())


def extract(data, start, end, workers):
    data = pathlib.Path(data)
    hour_file = lambda d, h: data / "hours" / f"{d}-{h:02d}.json.gz"
    present = [w for w in hours_needed(start, end) if raw_path(data, *w).exists()]
    todo = [w for w in present if not is_current(hour_file(*w))]
    print(f"extract: {len(present)} hourly files here, {len(todo)} still to read", flush=True)
    with cf.ProcessPoolExecutor(workers) as pool:
        jobs = {pool.submit(read_hour, raw_path(data, *w), hour_file(*w)): w for w in todo}
        for n, job in enumerate(cf.as_completed(jobs), 1):
            if job.result():
                print(f"  {jobs[job][0]} {jobs[job][1]:02d}:00 had {job.result()} unreadable messages, skipped")
            if n % 24 == 0 or n == len(todo):
                print(f"  {n} of {len(todo)} hourly files read", flush=True)

        jobs = {}
        for day in days(start, end):
            wanted = hours_needed(day, day)
            missing = {w for w in wanted if not hour_file(*w).exists()}
            files = [hour_file(*w) for w in wanted if w not in missing]
            target = data / "runs" / f"{day}.csv.gz"
            if missing:
                print(f"  {day}: {len(missing)} of {len(wanted)} hourly files missing", flush=True)
            if not files:
                continue
            if target.exists() and target.stat().st_mtime >= max(f.stat().st_mtime for f in files):
                continue
            jobs[pool.submit(build_day, day, files, missing, target)] = day
        for job in cf.as_completed(jobs):
            calls, outcomes, no_schedule = job.result()
            print(f"  {jobs[job]}: {calls} station calls, {outcomes['ran']} ran, {outcomes['assumed']} assumed, {outcomes['cancelled']} cancelled, "
                  f"{outcomes['unknown']} with no record, {no_schedule} trains without a schedule", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=pathlib.Path, default="data", help="data folder (default ./data)")
    parser.add_argument("--workers", type=int, default=os.cpu_count(), help="processes (default one per core)")
    add_window_args(parser)
    args = parser.parse_args()
    extract(args.data, *window(args), args.workers)
