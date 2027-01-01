"""Tests against a real database: DEPOTISM_DB=/path/to/depotism.sqlite python3 test_site.py"""
import collections, datetime as dt, json, os, pathlib, random, re, sqlite3, tempfile, unittest, unittest.mock, wsgiref.util
from urllib.parse import urlencode

import app, data, downloads, pages, visits

DAY = max(data.info().first, dt.date.fromisoformat(data.info().meta["built"])) + dt.timedelta(1)


def get(path, query=None, method="GET"):
    out = {}
    body = b"".join(app.application({"PATH_INFO": path, "QUERY_STRING": urlencode(query or {}), "REQUEST_METHOD": method},
                                    lambda status, headers: out.update(status=int(status[:3]), headers=dict(headers))))
    return out["status"], out["headers"], body.decode()


class Search(unittest.TestCase):
    def test_finds_the_right_station(self):
        for text, crs in {"kings cross": "KGX", "King's Cross": "KGX", "myb": "MYB", "marylebone": "MYB", "clapham j": "CLJ", "leeds": "LDS", "marylebon": "MYB",
                          "marlyebone": "MYB", "st pancras": "STP", "Leeds (LDS)": "LDS", "euston": "EUS", "york": "YRK", "highbury and islington": "HHY"}.items():
            self.assertEqual(data.search(text)[0][0], crs, text)

    def test_nonsense(self):
        for text in ("", "  ", "zzzzqqqq", "%", "'", "(((", "(ZZZ)", "é" * 80):
            self.assertIsNone(data.resolve(text))

    def test_every_station_resolves_to_itself(self):
        for crs, name in data.info().names.items():
            self.assertEqual(data.resolve(f"{name} ({crs})"), crs)
            self.assertEqual(data.resolve(crs), crs)


class Departures(unittest.TestCase):
    def slow_way(self, crs, day):
        """The same answer worked out with simple queries and plain Python."""
        db, i, found = data.connect(), data.info(), []
        for code in i.codes[crs]:
            uids = {u for u, in db.execute("SELECT DISTINCT s.uid FROM calls c JOIN schedules s ON s.id = c.schedule_id WHERE c.tpl = ?", (code,))}
            for uid in uids:
                versions = db.execute("SELECT id, stp, start_date, end_date, days FROM schedules WHERE uid = ?", (uid,)).fetchall()
                for started, late in ((day, False), (day - dt.timedelta(1), True)):
                    valid = [v for v in versions if v["start_date"] <= str(started) <= v["end_date"] and v["days"][started.weekday()] == "1"]
                    lowest = min((v["stp"] for v in valid), default=None)
                    for v in valid:
                        if v["stp"] != lowest or lowest == "C":
                            continue
                        calls = db.execute("SELECT tpl, arr, dep FROM calls WHERE schedule_id = ? ORDER BY seq", (v["id"],)).fetchall()
                        begins = calls[0]["dep"] or calls[0]["arr"]
                        found += [(c["dep"], uid, str(started)) for c in calls if c["tpl"] == code and c["dep"] and (c["dep"] < begins) == late]
        return sorted(found)

    def test_against_the_slow_way(self):
        trains = 0
        for crs, day in (("MYB", DAY), ("MYB", DAY + dt.timedelta(3)), ("OXF", DAY + dt.timedelta(4)), ("ABD", DAY), ("STP", DAY + dt.timedelta(30))):
            quick = sorted((r["dep"], r["uid"], str(r["started"])) for r in data.departures(crs, day))
            self.assertEqual(quick, self.slow_way(crs, day), (crs, day))
            trains += len(quick)
        self.assertTrue(trains)  # in total, because a station can have none on a day such as 1 January

    def test_no_train_twice(self):
        for crs in ("CLJ", "BHM", "PAD", "LST"):
            seen = collections.Counter((r["uid"], r["started"], r["dep"]) for r in data.departures(crs, DAY + dt.timedelta(5)))
            self.assertEqual([k for k, n in seen.items() if n > 1], [], crs)

    def test_calling_at(self):
        every = data.departures("MYB", DAY + dt.timedelta(5))
        some = data.departures("MYB", DAY + dt.timedelta(5), "OXF")
        oxford = set(data.info().codes["OXF"])
        expected = [r["uid"] for r in every if oxford & {c["tpl"] for c in data.train(r["uid"], r["started"])[1][1:]}]
        self.assertEqual([r["uid"] for r in some], expected)
        self.assertTrue(some)


class Pages(unittest.TestCase):
    def ok(self, path, query=None, status=200):
        got, headers, body = get(path, query)
        self.assertEqual(got, status, (path, query))
        self.assertEqual(int(headers["Content-Length"]), len(body.encode()))
        return body

    def test_plain_pages(self):
        for path in ("/", "/app", "/methods", "/privacy", "/thanks", "/healthz", "/robots.txt", "/static/site.css", "/static/site.js"):
            self.ok(path)

    def test_every_time_of_day_is_reachable(self):
        """Following Later trains from midnight shows every departure."""
        day, time, seen = DAY + dt.timedelta(5), "00:00", set()
        want = {(r["uid"], str(r["started"])) for r in data.departures("LDS", day)}
        for _ in range(100):
            body = self.ok("/station/LDS", {"date": day, "time": time})
            seen |= {tuple(x.split('"')[0].split("/")) for x in body.split('href="/train/')[1:]}
            if "Later trains" not in body:
                break
            time = body.split('">Later trains')[0][-7:].replace("%3A", ":")[-5:]
        self.assertEqual(seen, want)

    def test_sample_of_stations_and_trains(self):
        chosen = random.Random(1).sample(sorted(data.info().names), 60)
        for crs in chosen:
            self.ok(f"/station/{crs}", {"date": DAY + dt.timedelta(5), "time": "09:00"})
            for r in data.departures(crs, DAY + dt.timedelta(5))[:3]:
                body = self.ok(f"/train/{r['uid']}/{r['started']}")
                self.assertIn(r["dep"], body)

    def test_live_link(self):
        """Trains running now link to their own live times, through an address the app uses too. Others don't."""
        day, late = next((day, r) for day in (DAY + dt.timedelta(n) for n in range(7)) for crs in ("MYB", "CLJ", "LST")
                         for r in data.departures(crs, day + dt.timedelta(1)) if str(r["started"]) == str(day))  # leaves after midnight
        early = next(r for r in data.departures("MYB", day) if str(r["started"]) == str(day))  # the day's first train
        real = app.now
        try:
            for train, days, linked in ((early, 0, True), (early, 1, False), (early, -1, False), (late, 0, True), (late, 1, True), (late, 2, False)):
                app.now = lambda: dt.datetime.combine(day + dt.timedelta(days), dt.time(0, 30))
                path = f"{train['uid']}/{day}"
                self.assertEqual(f'href="/live/{path}"' in self.ok(f"/train/{path}"), linked, (path, days))
        finally:
            app.now = real
        status, headers, _ = get("/live/Y00266/2027-01-01")
        self.assertEqual((status, headers["Location"]), (303, "https://www.realtimetrains.co.uk/service/gb-nr:Y00266/2027-01-01/detailed"))

    def test_bad_addresses(self):
        for path in ("/nope", "/station/ZZZ", "/station/MYBX", "/train/NOPE/2026-12-31", "/train/C12345/2026-99-99", "/live/C12345/2026-99-99", "/static/../app.py", "/static/app.py"):
            self.ok(path, status=404)
        self.assertEqual(get("/", method="POST")[0], 405)

    def test_odd_input(self):
        for query in ({"date": "x", "time": "99:99"}, {"date": "0001-01-01"}, {"date": "9999-12-31"}, {"date": DAY, "time": "23:59"}, {"to": "MYB"}):
            self.ok("/station/MYB", query)
        for text in ("<script>alert(1)</script>", '"><img src=x>', "\x00", "'; DROP TABLE calls"):
            body = self.ok("/departures", {"from": text})
            self.assertNotIn("<script>alert", body)
            self.assertNotIn("<img src=x", body)

    def test_search_form(self):
        status, headers, _ = get("/departures", {"from": "Marylebone (MYB)", "to": "oxford", "date": DAY, "time": "17:00"})
        self.assertEqual((status, headers["Location"]), (303, f"/station/MYB?to=OXF&date={DAY}&time=17%3A00"))
        self.assertEqual(get("/departures", {"from": "MYB", "to": "oxford", "date": DAY, "time": "17:00", "now": "1"})[1]["Location"], "/station/MYB?to=OXF")
        self.assertIn("Which station did you mean", self.ok("/departures", {"from": "london", "date": DAY, "time": "17:00"}))

    def test_wording(self):
        """Every agreed scenario."""
        def row(booked, **used):
            return dict(booked_plat=booked, used=json.dumps({k.strip("_"): n for k, n in used.items()}) if used else None)
        usually = "Usually leaves from platform 1 (70% of the time, 7 of 10 past journeys)"
        equally = "Leaves equally often from platforms 3 and 10 (30% of the time each, 3 of 10 past journeys)"
        second = "Next most often: platform 2 (20% of the time, 2 of 10 past journeys)."
        ran, tie = dict(_1=7, _2=2, _5=1), dict(_10=3, _3=3, _4=2, _5=2)
        for args, expected, line in [
            ((row("1", **ran), False), ("Predicted", "1", usually + ", which is also its timetabled platform."), second),
            ((row("3", **ran), False), ("Predicted", "1", usually + ", although it’s timetabled at platform 3."), second),
            ((row("", **ran), False), ("Predicted", "1", usually + "."), second),
            ((row("3", **ran), True), ("Predicted", "1", usually + "."), second),
            ((row("2", **ran), False, "1"), ("Predicted", "2", usually + ", but its platform has been changed to 2 for this date, which is more likely to be right."), ""),
            ((row("2", **ran), True, "1"), ("Predicted", "2", usually + ", but its platform has been changed to 2 for this date, which is more likely to be right."), ""),
            ((row("1", **ran), False, "4"), ("Predicted", "1", usually + ", and its platform has been changed to 1 for this date."), ""),
            ((row("2"), False), ("Timetabled", "2", "Timetabled at platform 2, no data on past journeys."), ""),
            ((row("2"), False, "1"), ("Timetabled", "2", "Platform changed to 2 for this date, no data on past journeys."), ""),
            ((row("2"), True, "1"), ("Timetabled", "2", "Platform changed to 2 for this date, no data on past journeys."), ""),
            ((row("2"), True), ("", "", "No data on past journeys. This station doesn’t show platforms until shortly before departure."), ""),
            ((row(""), False), ("", "", "No platform information."), ""),
            ((row("DPL"), False), ("", "", "No platform information."), ""),
            ((row("0A"), False), ("Timetabled", "0A", "Timetabled at platform 0A, no data on past journeys."), ""),
            ((row("", _1=3, _2=2, _3=2, _4=2), False), ("Predicted", "1", "Most often leaves from platform 1 (33% of the time, 3 of 9 past journeys)."), "Otherwise it varies."),
            ((row("", _1=6, _10=2, _3=2), False), ("Predicted", "1", "Usually leaves from platform 1 (60% of the time, 6 of 10 past journeys)."),
             "Next most often: platforms 3 and 10 (20% of the time each, 2 of 10 past journeys)."),
            ((row("", _1=9, _2=1), False), ("Predicted", "1", "Usually leaves from platform 1 (90% of the time, 9 of 10 past journeys)."), ""),
            ((row("", _1=1), False), ("Predicted", "1", "Left from platform 1 on its only past journey."), ""),
            ((row("", _1=1), False, None, True), ("Predicted", "1", "Arrived at platform 1 on its only past journey."), ""),
            ((row("", _1=399, _2=1), False, None, True), ("Predicted", "1", "Usually arrives at platform 1 (99% of the time, 399 of 400 past journeys)."), ""),
            # ties for first place
            ((row("", **tie), False), ("Predicted", "3/10", equally + "."), ""),
            ((row("3", **tie), False), ("Predicted", "3/10", equally + ", and it’s timetabled at platform 3."), ""),
            ((row("5", **tie), False), ("Predicted", "3/10", equally + ", although it’s timetabled at platform 5."), ""),
            ((row("5", **tie), True), ("Predicted", "3/10", equally + "."), ""),
            ((row("5", **tie), True, "3"), ("Predicted", "5", equally + ", but its platform has been changed to 5 for this date, which is more likely to be right."), ""),
            ((row("5", _1=1, _2=1, _3=1), False), ("Timetabled", "5", "Timetabled at platform 5, no usual platform from past journeys."), ""),
            ((row("5", _1=1, _2=1, _3=1), True), ("", "", "No usual platform from past journeys."), ""),
            # unknown platforms
            ((row("", TRU=9), False), ("", "", "Platform unknown."), ""),
            ((row("6", _6=2, TBC=1), True), ("Predicted", "6", "Usually leaves from platform 6 (67% of the time, 2 of 3 past journeys). Unknown for 1 past journey."), ""),
            ((row("6", _6=1, TBC=2), False), ("Timetabled", "6", "Timetabled at platform 6, unknown for most past journeys."), ""),
            ((row("6", _6=1, TBC=2), True), ("", "", "Platform unknown for most past journeys."), ""),
            ((row("4", TBC=2), True, "6"), ("Timetabled", "4", "Platform changed to 4 for this date, unknown for past journeys."), ""),
        ]:
            self.assertEqual(pages.verdict(*args), expected, args)
            self.assertEqual(pages.runner_up(args[0], args[2] if len(args) > 2 else None), line, args)

    def test_length(self):
        for lengths, expected in [
            (None, None), ("{}", None), ('{"": 3}', None), ('{"": 3, "4": 2}', None),
            ('{"4": 1}', ("4", "This train had 4 carriages on its only past journey.", "")),
            ('{"1": 1}', ("1", "This train had 1 carriage on its only past journey.", "")),
            ('{"4": 8, "8": 2}', ("4", "80% of the time this train has 4 carriages (8 of 10 past journeys).", "Next most often: 8 carriages (20% of the time, 2 of 10 past journeys).")),
            ('{"4": 9, "8": 1}', ("4", "90% of the time this train has 4 carriages (9 of 10 past journeys).", "")),
            ('{"4": 6, "12": 2, "8": 2}', ("4", "60% of the time this train has 4 carriages (6 of 10 past journeys).", "Next most often: 8 or 12 carriages (20% of the time each, 2 of 10 past journeys).")),
            ('{"4": 4, "5": 2, "8": 2, "9": 2}', ("4", "40% of the time this train has 4 carriages (4 of 10 past journeys).", "Otherwise it varies.")),
            ('{"10": 5, "8": 5}', ("8/10", "This train has 8 or 10 carriages equally often (50% of the time each, 5 of 10 past journeys).", "")),
            ('{"4": 1, "5": 1, "8": 1}', ("varies", "No usual length from past journeys.", "")),
            ('{"4": 3, "": 1}', ("4", "75% of the time this train has 4 carriages (3 of 4 past journeys). Unknown for 1 past journey.", "")),
        ]:
            self.assertEqual(pages.length(dict(lengths=lengths)), expected, lengths)

    def test_length_drawing(self):
        for label, solid, faint in [("1", 1, 0), ("4", 4, 0), ("12", 12, 0), ("8/10", 8, 2), ("varies", 0, 1)]:
            svg = pages.drawing(label)
            self.assertEqual((svg.count("<path") - svg.count("opacity"), svg.count("opacity")), (solid, faint), label)

    def test_log(self):
        phone = "Mozilla/5.0 (Linux; Android 16; SecretPhone) AppleWebKit/537.36 Chrome/140 Mobile Safari/537.36"
        environ = {"REQUEST_METHOD": "GET", "HTTP_USER_AGENT": phone, "REMOTE_ADDR": "203.0.113.9", "HTTP_CF_CONNECTING_IP": "203.0.113.9",
                   "HTTP_X_FORWARDED_FOR": "203.0.113.9", "HTTP_REFERER": "https://secret.example/"}
        visit = lambda path, query="": b"".join(app.application({**environ, "PATH_INFO": path, "QUERY_STRING": query}, lambda *a: None))
        with tempfile.TemporaryDirectory() as folder:
            files = pathlib.Path(folder)
            today = app.now().date()
            old, kept = (files / f"{today - dt.timedelta(n)}.jsonl" for n in (90, 89))
            old.touch(), kept.touch()
            visits.FOLDER, visits._tidied = folder, None
            real = data.departures
            try:
                visit("/station/MYB", f"date={DAY}&time=17:00&other=secret")
                visit("/departures", "from=marylebon&to=secret@example.com&date=secret")
                visit("/secret@example.com")
                visit("/static/site.css"), visit("/stations.json", "q=ley"), visit("/healthz")
                data.departures = lambda *a: 1 / 0
                self.assertIn(b"has been recorded", visit("/station/LDS"))
                data.departures = real
                visits.FOLDER = folder + "/missing"
                self.assertIn(b"Privacy", visit("/privacy"))
            finally:
                visits.FOLDER, data.departures = None, real
            text = (files / f"{today}.jsonl").read_text()
            self.assertEqual((old.exists(), kept.exists()), (False, True))
        self.assertNotRegex(text, r"203\.|ecret|Mozilla|Android")
        first, search, odd, second = map(json.loads, text.splitlines())
        self.assertEqual((search["from"], search["to"], "date" in search, odd["page"]), ("MYB", "no single match", False, "unusual address"))
        self.assertEqual((first["page"], first["date"], first["at"][:10], first["status"], first["visitor"]), ("/station/MYB", str(DAY), str(today), 200, "phone"))
        self.assertEqual(second["status"], 500)
        self.assertIn("ZeroDivisionError", second["error"])

    def test_www(self):
        environ = {"REQUEST_METHOD": "GET", "PATH_INFO": "/station/MYB", "QUERY_STRING": "date=2027-01-11", "HTTP_HOST": "www.depotism.com"}
        status, _, _, headers = app.respond(environ)
        self.assertEqual((status[:3], dict(headers)["Location"]), ("301", "https://depotism.com/station/MYB?date=2027-01-11"))
        self.assertEqual(app.respond({**environ, "HTTP_HOST": "depotism.com"})[0][:3], "200")

    def test_static_versions(self):
        for name in re.findall(r"/static/([\w.-]+)\?v=\w{8}", pages.layout("", "")):
            self.assertEqual(app.respond({"REQUEST_METHOD": "GET", "PATH_INFO": "/static/" + name})[0], "200 OK")
        self.assertNotIn("static('", pages.layout("", ""))

    def test_hidden_platforms(self):
        """At a station that hides platforms, the normal timetabled platform never appears, only a change to it."""
        def show(booked, used, normally):
            row = dict(booked_plat=booked, used=used and json.dumps(used))
            return " ".join(pages.verdict(row, True, normally)) + pages.runner_up(row, normally)
        for used in (None, {"1": 7, "2": 3}, {"1": 1, "2": 1}, {"1": 1, "2": 1, "3": 1}, {"TBC": 2, "1": 1}, {"TBC": 1}):
            for normally in (None, "77"):  # no change
                self.assertEqual(show("77", used, normally), show("88", used, normally and "88"))
                self.assertNotIn("77", show("77", used, normally))
            self.assertNotIn("88", show("77", used, "88"))  # a change
            self.assertIn("77", show("77", used, "88"))

    def test_next_hour(self):
        real = app.now
        try:
            for hour, minute in ((8, 0), (23, 40), (3, 0)):
                moment = dt.datetime.combine(DAY + dt.timedelta(5), dt.time(hour, minute))
                app.now = lambda: moment
                end = moment + dt.timedelta(hours=1)
                want = [(str(r["started"]), r["uid"]) for day in sorted({moment.date(), end.date()}) for r in data.departures("LDS", day)
                        if moment <= dt.datetime.combine(day, dt.time.fromisoformat(r["dep"])) <= end]
                body = self.ok("/station/LDS")
                got = [tuple(reversed(x.split('"')[0].split("/"))) for x in body.split('href="/train/')[1:]]
                self.assertEqual(got, want, moment)
                self.assertIn('value="1" checked', body)
        finally:
            app.now = real
        self.assertNotIn('value="1" checked', self.ok("/station/LDS", {"date": DAY, "time": "09:00"}))


class Downloads(unittest.TestCase):
    NAME = "/downloads/files/MYB-0123456789ab.sqlite.gz"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, downloads, "FOLDER", downloads.FOLDER)
        downloads.FOLDER = folder.name
        self.content = random.Random(1).randbytes(300_000)
        (pathlib.Path(folder.name) / "files").mkdir()
        (pathlib.Path(folder.name) / self.NAME.removeprefix("/downloads/")).write_bytes(self.content)
        (pathlib.Path(folder.name) / "index.json").write_text('{"format":1}')
        (pathlib.Path(folder.name) / "secret.txt").write_text("secret")

    def fetch(self, path, method="GET", close=True, **headers):
        out = {}
        environ = {"PATH_INFO": path, "QUERY_STRING": "", "REQUEST_METHOD": method, "wsgi.file_wrapper": wsgiref.util.FileWrapper, **headers}
        answer = app.application(environ, lambda status, headers: out.update(status=int(status[:3]), **dict(headers)))
        if not close:
            return out, answer
        body = b"".join(answer)
        getattr(answer, "close", lambda: None)()
        return out, body

    def test_index(self):
        out, body = self.fetch("/downloads/index.json")
        self.assertEqual((out["status"], out["Cache-Control"], json.loads(body)), (200, "no-cache", {"format": 1}))
        for tag in (out["ETag"], "W/" + out["ETag"]):
            self.assertEqual(self.fetch("/downloads/index.json", HTTP_IF_NONE_MATCH=tag)[0]["status"], 304)

    def test_file(self):
        out, body = self.fetch(self.NAME)
        self.assertEqual((out["status"], out["Content-Length"], out["Content-Type"], body == self.content), (200, "300000", "application/gzip", True))
        self.assertNotIn("Content-Encoding", out)
        self.assertIn("immutable", out["Cache-Control"])
        out, body = self.fetch(self.NAME, "HEAD")
        self.assertEqual((out["Content-Length"], body), ("300000", b""))

    def test_resume(self):
        for asked, first, last in (("bytes=0-0", 0, 0), ("bytes=100000-", 100000, 299999), ("bytes=5-9", 5, 9), ("bytes=-10", 299990, 299999),
                                   ("bytes=299999-999999", 299999, 299999)):
            out, body = self.fetch(self.NAME, HTTP_RANGE=asked)
            self.assertEqual((out["status"], out["Content-Range"], body == self.content[first:last + 1]), (206, f"bytes {first}-{last}/300000", True), asked)
            self.assertEqual(out["Content-Length"], str(len(body)))
        for asked in ("bytes=300000-", "bytes=-0"):
            self.assertEqual(self.fetch(self.NAME, HTTP_RANGE=asked)[0]["status"], 416, asked)
        for asked in ("bytes=-", "bytes=9-5", "bytes=1-2,4-5", "lines=1-2", "bytes=a-b"):
            self.assertEqual(self.fetch(self.NAME, HTTP_RANGE=asked)[0]["status"], 200, asked)
        self.assertEqual(self.fetch(self.NAME, HTTP_RANGE="bytes=5-9", HTTP_IF_RANGE='"other"')[0]["status"], 200)

    def test_nothing_else(self):
        for path in ("/downloads/", "/downloads/secret.txt", "/downloads/files/../secret.txt", "/downloads/files/../index.json", "/downloads/files/",
                     "/downloads/files/OXF-0123456789ab.sqlite.gz", self.NAME + "\n"):
            self.assertEqual(self.fetch(path)[0]["status"], 404, path)
        downloads.FOLDER = ""
        self.assertEqual(self.fetch("/downloads/index.json")[0]["status"], 404)

    def test_busy(self):
        """Every way a download can end gives back its slot, and too many at once are turned away."""
        for _ in range(downloads.AT_ONCE * 2):
            for path, method, headers in ((self.NAME, "GET", {}), (self.NAME, "HEAD", {}), (self.NAME, "GET", {"HTTP_RANGE": "bytes=300000-"}),
                                          (self.NAME.replace("MYB", "OXF"), "GET", {})):
                self.assertNotEqual(self.fetch(path, method, **headers)[0]["status"], 503)
        waiting = [self.fetch(self.NAME, close=False) for _ in range(downloads.AT_ONCE)]
        self.assertEqual({out["status"] for out, _ in waiting}, {200})
        out, _ = self.fetch(self.NAME)
        self.assertEqual((out["status"], out["Retry-After"]), (503, "10"))
        self.assertEqual(get("/privacy")[0], 200)
        for _, answer in waiting:
            answer.close()
            answer.close()
        self.assertEqual(self.fetch(self.NAME)[0]["status"], 200)

    def test_not_logged(self):
        with tempfile.TemporaryDirectory() as folder:
            self.addCleanup(setattr, visits, "FOLDER", None)
            visits.FOLDER = folder
            self.fetch(self.NAME), self.fetch("/downloads/index.json"), self.fetch("/downloads/files/OXF-0123456789ab.sqlite.gz")
            self.assertFalse(list(pathlib.Path(folder).iterdir()))
            with unittest.mock.patch("builtins.open", side_effect=PermissionError(self.NAME)):
                self.assertEqual(self.fetch(self.NAME)[0]["status"], 503)
            self.assertEqual(self.fetch(self.NAME)[0]["status"], 200)


class Rebuild(unittest.TestCase):
    def test_new_database_is_picked_up_and_a_missing_one_is_reported(self):
        original = data.PATH
        with tempfile.TemporaryDirectory() as folder:
            data.PATH = str(pathlib.Path(folder, "d.sqlite"))
            try:
                self.assertEqual(get("/healthz")[0], 503)
                for name in ("First", "Second"):
                    part = data.PATH + ".part"
                    small = sqlite3.connect(part)
                    source = sqlite3.connect(f"file:{original}?mode=ro", uri=True)
                    for sql, in source.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type DESC"):
                        small.execute(sql)
                    small.executemany("INSERT INTO meta VALUES (?, ?)", source.execute("SELECT * FROM meta").fetchall())
                    small.execute("INSERT INTO stations VALUES ('AAA', ?)", (name,))
                    small.execute("INSERT INTO schedules VALUES (1, 'A1', 'P', '2026-01-01', '2027-01-01', '1111111', '2026-01-01', 'current', 'train', '', '', '', '')")
                    small.commit()
                    small.close()
                    os.replace(part, data.PATH)
                    self.assertEqual(json.loads(get("/stations.json", {"q": "AAA"})[2]), [["AAA", name]])
            finally:
                data.PATH = original
        self.assertEqual(get("/healthz")[0], 200)


if __name__ == "__main__":
    unittest.main()
