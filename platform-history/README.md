# Platform history scripts

These turn David Wheatley's Darwin Push Port archive (ilovetrains.co.uk, used with his
permission) into a count of which platform each train uses at each station, and how many
carriages it has, and attach that to Network Rail's timetable.
They need Python 3.9 or later and nothing else.

    python3 run.py --data /path/to/data --tidy

That covers the 30 service dates ending yesterday. Run it in the afternoon, because
yesterday's late trains need this morning's files. It is safe to stop and re-run: finished
files are kept. If `FORMAT` in `extract.py` has gone up, the downloads are read again without
being downloaded again. `--tidy` deletes downloads from before the 30 days. `--start` and `--end`
pick other dates. `python3 run.py --help` lists the rest.

Allow about 12 GB of disk, and about 1.5 GB of memory for each process (`--workers`, one per
core by default). A first run is roughly 10 to 15 minutes of downloading, then about two hours
of processor time shared between the cores. These are estimates from a five-day test.

| Script | Reads | Writes |
| --- | --- | --- |
| `download.py` | the archive | `raw/DATE/HH.pport.gz` |
| `extract.py` | `raw` | `hours/` (working files), then `runs/DATE.csv.gz`, one row per train per station |
| `stats.py` | `runs` | `platforms.sqlite`, one row per service, station and type of day |
| `timetable.py` | Network Rail's newest full timetable | `timetable.sqlite` |
| `match.py` | both of those, and the station list from NaPTAN through `stations.py` | `depotism.sqlite`, the finished database |

## The finished database

- `stations`: three-letter station code and name, for every station with a call in the timetable.
- `station_codes`: which station each timetable location code belongs to. Big stations have several.
- `unmatched_codes`: codes found in neither NaPTAN nor `station_fixes.csv`. They get their name from
  the timetable, so nothing waits on them. The run also prints them.
- `schedules`: one row per train service and range of dates. `status` says whether it is in the
  `current`, `next` or `previous` timetable, and `timetable` is the date that timetable began.
- `calls`: every public stop of every schedule, with its booked platform and a link to its prediction.
- `predictions`: the usual platform, how many runs used it, and the next most used.
  `next_plats` lists every platform tied for second place, such as `["2", "3"]`, or `[]` if only
  one was used. If two tie for first, the one not picked as usual is in it.
  `used` has the runs for every platform, such as `{"6": 2, "TBC": 1}`, adding up to `runs`. It
  includes codes that aren't platform numbers, just as Darwin gave them.
  `lengths` has the runs for every number of carriages, such as `{"8": 5, "": 2}`, where `""` is
  runs with no length given. It covers every run with a platform or a length, so it can add up to
  more than `runs`. A call with lengths but no platforms has `runs` 0 and no usual platform.
  `history` is
  always `same` and `carried_runs` always 0. They are left from when runs from an earlier
  timetable were carried over, and the website still reads them.

Trains that exist only in an earlier timetable are left out. Their runs are still in
`platforms.sqlite`, labelled with the date their timetable began.

Buses and ships are in the timetable, marked in `mode`, but have no predictions. A call without
a prediction still has its booked platform, if there is one.

## Rules

- The planned platform is the first one Darwin gives. The platform used is the last one.
- The length at each station is the last one Darwin gave for it. If a train has none at any station,
  the number of carriages in its formation message is used, as for the Elizabeth line. That is
  skipped if it has more than one formation. London Overground, West Midlands and CrossCountry
  trains mostly have no length.
- Cancelled trains and stops are left out. Buses, ships and empty trains are too.
- Where a station recorded no time for a train that ran elsewhere and wasn't cancelled there,
  the run counts and is marked `assumed`. Some small stations never record times.
  It doesn't count if the archive has no file for that hour, as a platform change could have
  gone unseen.
- Runs from before a timetable change aren't used for trains in the new one. Trains in the next
  timetable have no prediction until they start running.
- The Monday after a timetable change is left out, because planned platforms were unsettled on it.
- Within one timetable, runs match on service code, operator, origin and station, up to 30 minutes
  apart. If a train calls twice at a station, each run goes to the nearer call.
  A dated change to the booked platform doesn't alter the prediction, so compare the two.
- There is no minimum number of runs.
- One-off trains that aren't in the timetable drop out when it is matched.
- Timetable change dates are worked out from the usual pattern. Use `--change YYYY-MM-DD` if
  a year differs.
- The timetable is the newest full extract listed on ilovetrains.co.uk. To use another, give
  `--timetable FILE`. A different format needs a new reader in `timetable.py`.
- Station names come from NaPTAN, the Department for Transport's list, downloaded on every run.
  It is under the Open Government Licence, so the app must credit it. `station_fixes.csv` holds
  the hand-kept corrections. If the download fails, the last copy is used.
- The station list leaves out ferry ports, and Tube, Tyne and Wear Metro and Sheffield tram stops,
  unless NaPTAN lists them as rail stations.
