#!/usr/bin/env python3
"""Download hourly Darwin Push Port files from the ilovetrains.co.uk archive.

Safe to re-run: files already downloaded and complete are skipped.
Writes DATA/raw/YYYY-MM-DD/HH.pport.gz
"""
import argparse, concurrent.futures as cf, gzip, http.client, pathlib, sys, time, urllib.parse, urllib.request, zlib

from common import ARCHIVE_URL, add_window_args, hours_needed, window

ATTEMPTS = 5
HEADERS = {"User-Agent": "platform-history/1.0"}


def raw_path(data, day, hour):
    return data / "raw" / f"{day}" / f"{hour:02d}.pport.gz"


def connect(host):
    """An HTTPS connection, through the system's proxy if it has one."""
    proxy = urllib.request.getproxies().get("https")
    if not proxy:
        return http.client.HTTPSConnection(host, timeout=120)
    proxy = urllib.parse.urlsplit(proxy)
    connection = http.client.HTTPSConnection(proxy.hostname, proxy.port, timeout=120)
    connection.set_tunnel(host)
    return connection


def fetch_page(url):
    """Download something small enough to hold in memory. Raises if it can't be fetched.
    Avoids urllib.request for the reason given in fetch_gzip."""
    where = urllib.parse.urlsplit(url)
    for attempt in range(1, ATTEMPTS + 1):
        connection = connect(where.netloc)
        try:
            connection.request("GET", f"{where.path}?{where.query}", headers={**HEADERS, "Accept-Encoding": "gzip"})
            reply = connection.getresponse()
            if reply.status != 200:
                raise OSError(f"HTTP status {reply.status}")
            content = reply.read()  # all at once, because only this notices a reply that is cut off
            return gzip.decompress(content) if reply.headers.get("Content-Encoding") == "gzip" else content
        except (OSError, EOFError, zlib.error, http.client.HTTPException) as error:
            problem = error
        finally:
            connection.close()
        if attempt < ATTEMPTS:
            time.sleep(2 ** attempt)
    raise RuntimeError(f"{where.netloc} failed {ATTEMPTS} times: {problem!r}")


def fetch_gzip(url, path):
    """Download a gzip file. Returns 'have', 'got' or 'missing'; raises if it can't be fetched.

    This avoids urllib.request because it always sends "Connection: close", and the
    archive then cuts off files larger than about 10 MB."""
    if path.exists():
        return "have"
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    where = urllib.parse.urlsplit(url)
    for attempt in range(1, ATTEMPTS + 1):
        connection = connect(where.netloc)
        try:
            connection.request("GET", f"{where.path}?{where.query}", headers=HEADERS)
            reply = connection.getresponse()
            if reply.status == 404:
                return "missing"
            if reply.status != 200:
                raise OSError(f"HTTP status {reply.status}")
            with open(part, "wb") as out:
                while block := reply.read(1 << 20):
                    out.write(block)
            # Reading to the end checks the gzip checksum, which catches a cut-off download.
            with gzip.open(part) as check:
                while check.read(1 << 22):
                    pass
            part.replace(path)  # only a complete file ever gets the final name
            return "got"
        except (OSError, EOFError, zlib.error, http.client.HTTPException) as error:
            problem = error
        finally:
            connection.close()
        if attempt < ATTEMPTS:
            time.sleep(2 ** attempt)
    part.unlink(missing_ok=True)
    raise RuntimeError(f"{path.parent.name}/{path.name} failed {ATTEMPTS} times: {problem!r}")


def fetch(data, day, hour):
    name = urllib.parse.quote(f"{day:%Y/%m/%d}/{hour:02d}.pport.gz", safe="")
    return fetch_gzip(ARCHIVE_URL + name, raw_path(data, day, hour))


def download(data, start, end, workers=3):
    """Returns the number of files that failed. Missing files are only reported."""
    wanted = hours_needed(start, end)
    counts = {"have": 0, "got": 0, "missing": 0}
    failed = 0
    with cf.ThreadPoolExecutor(workers) as pool:
        jobs = {pool.submit(fetch, data, *w): w for w in wanted}
        for n, job in enumerate(cf.as_completed(jobs), 1):
            day, hour = jobs[job]
            try:
                result = job.result()
                counts[result] += 1
                if result == "missing":
                    print(f"  not in the archive: {day} {hour:02d}:00", flush=True)
            except RuntimeError as error:
                failed += 1
                print(f"  {error}", flush=True)
            if n % 24 == 0 or n == len(wanted):
                print(f"  {n} of {len(wanted)} files checked", flush=True)
    print(f"download: {counts['got']} new, {counts['have']} already here, "
          f"{counts['missing']} not in the archive, {failed} failed")
    return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=pathlib.Path, default="data", help="data folder (default ./data)")
    parser.add_argument("--workers", type=int, default=3, help="downloads at once; keep this low, it is one person's site")
    add_window_args(parser)
    args = parser.parse_args()
    sys.exit(1 if download(args.data, *window(args), args.workers) else 0)
