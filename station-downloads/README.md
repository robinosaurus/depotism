# Offline station downloads

`packages.py` cuts `depotism.sqlite`, the database the platform history scripts build, into one
small download per station for the app. It only reads the database.
The website serves the result at `/downloads/`. It needs Python 3.11 or later on Linux, and nothing else.

    python3 packages.py --db /path/to/data/depotism.sqlite --output /path/to/packages

Run it after each monthly build. To try a few stations: `--only MYB OXF`, with another output folder.
To test: `python3 test_packages.py --db ... --packages ... --site ../site`,
which compares the packages with what the website reads from the full database.

It takes about a minute on four cores, about 1.3 GB of memory, and 500 MB of disk for each release.

## What it writes

- `index.json`: what the app fetches first. `packages` gives each station's `[hash, download bytes, bytes on the phone]`,
  and `stations` the same for the station list. It also has the first and last dates covered, when the
  current and next timetables begin, and the dates of the platform history.
- `files/MYB-<hash>.sqlite.gz`: a station's package. The hash is made from its contents, so the app
  downloads a file only when its hash differs from the one it has. A file never changes once written.
- `files/stations-<hash>.sqlite.gz`: every station, for searching. `calls` ranks busy stations first.

`index.json` is replaced last, once every package is written. The previous release's files are kept
until the next run, for phones that are part way through an update. If a run finds
less than 90% of last time's stations, it stops and leaves the last release in place.

The website serves it straight from the folder. To use another web host, copy `files/` first and `index.json` last.

## Inside a package

It stands alone: every train that calls at the station, with all its stops.
Dates are numbers such as 20270113. Times are minutes after midnight.

- `trains`: one row per version of a train. `type` is C cancelled, N new, O dated change, P regular.
  `days` adds 1 for Monday, 2 for Tuesday, 4 for Wednesday, up to 64 for Sunday.
  Versions that don't call at the station have no `pattern`, but can replace one that does.
- `calls`: the stops of each `pattern`, which trains with the same stops share. `booked` is the
  timetabled platform.
- `here`: which calls are at the package's own station.
- `places`: each stop's station. `hides` is 1 where the timetabled platform mustn't be shown.
  `crs` is empty where the stop isn't in the station list.
- `guesses`: `used` has past journeys by platform, as in `depotism.sqlite`. If the database has train
  lengths, `lengths` is copied too. If not, the column is missing.
- `meta`: `format`, `station` and `last`, the last date any train in it runs.

`format` goes up when an older app couldn't read the files. A new column doesn't raise it.

## Reading one

Departures on a date, where `:day` is 20270113 and `:weekday` is 4 for a Wednesday:

    SELECT t.uid, t.type, t.operator, c.dep, c.booked, g.used, c.pattern, c.seq
    FROM trains t JOIN here h ON h.pattern = t.pattern
    JOIN calls c ON c.pattern = h.pattern AND c.seq = h.seq LEFT JOIN guesses g ON g.id = c.guess
    WHERE t.first <= :day AND t.last >= :day AND t.days & :weekday AND c.dep IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM trains o WHERE o.uid = t.uid AND o.type < t.type
                    AND o.first <= :day AND o.last >= :day AND o.days & :weekday)
    ORDER BY c.dep

The date is the one the train set off on. For trains after midnight that set off the evening before, run it
again with the day before, and keep calls whose time is earlier than the train's first. Leave
those calls out of the first query. `test_packages.py` has the full version.

Where `type` is O, compare `booked` with the regular version of the same `uid` on that date
to see whether the platform was changed.
