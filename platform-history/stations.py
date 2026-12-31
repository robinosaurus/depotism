"""The station list: names and three-letter codes from NaPTAN, the Department for
Transport's list of public transport stops (Open Government Licence, needs a credit).

NaPTAN ties each timetable location code to a station, which puts back together
stations the timetable splits into several codes. station_fixes.csv corrects it.
A code in neither gets its name from the timetable and is logged, so a run never stops for one.
match.py calls add_stations; there is nothing to run here.
"""
import collections, csv, pathlib, re
import xml.etree.ElementTree as ET

from download import fetch_page

URL = "https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=xml&atcoAreaCodes=910"  # 910 is national rail
FIXES = pathlib.Path(__file__).with_name("station_fixes.csv")
OTHER_NETWORKS = ("LT", "TW", "SJ")  # Tube, Tyne and Wear Metro, Sheffield tram
NAPTAN = "{http://www.naptan.org.uk/}"

SCHEMA = """
CREATE TABLE stations (crs TEXT PRIMARY KEY, name TEXT);
CREATE TABLE station_codes (tpl TEXT PRIMARY KEY, crs TEXT);  -- every timetable code of each station
CREATE TABLE unmatched_codes (tpl TEXT PRIMARY KEY, timetable_crs TEXT, timetable_name TEXT, calls INTEGER);
"""


def read_naptan(content):
    """{location code: (three-letter code, name, active)}"""
    codes = {}
    for stop in ET.fromstring(content).iter(NAPTAN + "StopPoint"):
        field = lambda tag: (stop.findtext(f".//{NAPTAN}{tag}") or "").strip()
        if field("TiplocRef") and field("CrsRef"):
            name = re.sub(r"\s*\(?\b(Rail|Railway) Station\)?$|\s+Station$", "", field("StationName") or field("CommonName"))
            codes[field("TiplocRef")] = field("CrsRef"), name, stop.get("Status") == "active"
    if len(codes) < 2000:
        raise ValueError(f"only {len(codes)} stations in it")
    return codes


def fetch_naptan(data):
    """Download NaPTAN's rail stations. If that fails, use the copy from last time."""
    path = data / "naptan-rail.xml"
    try:
        content = fetch_page(URL)
        codes = read_naptan(content)
        part = path.with_suffix(".part")
        part.write_bytes(content)
        part.replace(path)
        return codes
    except (OSError, RuntimeError, ValueError, ET.ParseError) as error:
        problem = error
    if not path.exists():
        raise SystemExit(f"the station list could not be downloaded: {problem!r}")
    print(f"  the station list could not be downloaded, so using the last copy: {problem!r}")
    return read_naptan(path.read_bytes())


def read_fixes():
    fixes = collections.defaultdict(dict)
    with open(FIXES, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(line for line in f if not line.startswith("#")):
            fixes[r["action"]][r["code"]] = r
    return fixes


def add_stations(db, data):
    """Fill the station tables of a database that has the timetable in it."""
    naptan, fixes = fetch_naptan(data), read_fixes()
    db.executescript(SCHEMA)
    merged = {code: r["crs"] for code, r in fixes["merge"].items()}
    names = collections.defaultdict(list)  # crs: [(from a merged code, inactive, -calls, name)]
    codes, unmatched, junctions = [], [], 0
    marks = ",".join("?" * len(OTHER_NETWORKS))
    for tpl, crs, name, calls, rail in db.execute(
            f"""SELECT c.tpl, l.crs, l.name, count(*), sum(s.mode = 'train' AND s.toc NOT IN ({marks}))
                FROM calls c JOIN schedules s ON s.id = c.schedule_id LEFT JOIN locations l ON l.tpl = c.tpl GROUP BY c.tpl""",
            OTHER_NETWORKS).fetchall():
        if tpl in fixes["skip"]:
            continue
        if tpl in fixes["add"]:
            station = fixes["add"][tpl]["crs"]
        elif tpl in naptan:
            found, label, active = naptan[tpl]
            station = merged.get(found, found)
            names[station].append((found != station, not active, -calls, label))
        else:
            junctions += bool(rail and not crs)
            if not (rail and crs):
                continue
            # A new station, or a new code for an old one: use the timetable's own code and name for now.
            unmatched.append((tpl, crs, name, calls))
            station = crs
            names[station].append((True, True, -calls, name))
        codes.append((tpl, station))
    by_crs = collections.defaultdict(list)
    for crs, label, active in naptan.values():
        by_crs[crs].append((not active, label))

    def name_of(crs):
        if crs in fixes["name"]:
            return fixes["name"][crs]["name"]
        if names[crs]:
            return min(names[crs])[-1]
        if crs in by_crs:
            return min(by_crs[crs])[-1]
        given = [r["name"] for r in fixes["add"].values() if r["crs"] == crs and r["name"]]
        return given[0] if given else crs

    stations = sorted({crs for _, crs in codes})
    db.executemany("INSERT INTO station_codes VALUES (?, ?)", codes)
    db.executemany("INSERT INTO stations VALUES (?, ?)", ((crs, name_of(crs)) for crs in stations))
    db.executemany("INSERT INTO unmatched_codes VALUES (?, ?, ?, ?)", unmatched)
    db.execute("DROP TABLE locations")
    print(f"stations: {len(stations)} stations from {len(codes)} location codes; "
          f"{junctions} junctions and sidings left out")
    for tpl, crs, name, calls in unmatched:
        print(f"  not in NaPTAN or station_fixes.csv, so named from the timetable: {tpl} ({crs}, {name}), {calls} calls")
