#!/usr/bin/env python3
"""Do the whole job: download the archive, extract the runs, count the platforms,
load the timetable and match the two.

    python3 run.py --data /path/to/data

By default it covers the 30 days ending yesterday. Re-running picks up where it
stopped, and a later run only downloads and reads the days it doesn't have yet.
"""
import argparse, os, pathlib, sys, time

from common import add_window_args, date, hours_needed, window
from download import download
from extract import extract
from match import match
from stats import stats
from timetable import load


def tidy(data, start, end):
    """Delete this project's downloaded and working files from before the window."""
    oldest = str(hours_needed(start, end)[0][0])
    old = [f for pattern in ("raw/????-??-??/??.pport.gz", "hours/????-??-??-??.json.gz", "runs/????-??-??.csv.gz")
           for f in data.glob(pattern)
           if (f.parent.name if pattern.startswith("raw") else f.name[:10]) < oldest]
    old += sorted(data.glob("timetable/timetable-????????-full*.cif.gz"), key=lambda f: f.stat().st_mtime)[:-1]
    for f in old:
        f.unlink()
    for folder in {f.parent for f in old}:
        if folder.parent.name == "raw" and not any(folder.iterdir()):
            folder.rmdir()
    print(f"tidy: deleted {len(old)} files from before {oldest} or replaced since")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=pathlib.Path, default="data", help="data folder (default ./data)")
    parser.add_argument("--workers", type=int, default=os.cpu_count(), help="processes for reading files (default one per core)")
    parser.add_argument("--change", type=date, action="append", help="timetable change date, if not the usual one")
    parser.add_argument("--tidy", action="store_true", help="afterwards, delete files from before the window (7 GB a month otherwise builds up)")
    parser.add_argument("--timetable", type=pathlib.Path, help="a full timetable extract to use instead of the newest from ilovetrains.co.uk")
    add_window_args(parser)
    args = parser.parse_args()
    start, end = window(args)
    began = time.time()
    if download(args.data, start, end):
        sys.exit("Some files could not be downloaded, so nothing was processed. Run this again to retry them.")
    extract(args.data, start, end, args.workers)
    stats(args.data, start, end, args.change)
    load(args.data, args.timetable, args.change)
    match(args.data)
    if args.tidy:
        tidy(args.data, start, end)
    print(f"finished in {(time.time() - began) / 60:.0f} minutes")
