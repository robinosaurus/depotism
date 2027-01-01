"""The HTML of every page."""
import collections, datetime as dt, hashlib, json, os, pathlib, re
from html import escape as e
from urllib.parse import urlencode

import data

PUBLIC = os.environ.get("DEPOTISM_PUBLIC") == "1"  # until then, search engines are told to stay away
STP = {"P": "Regular", "O": "Changed on these dates", "N": "Extra train", "C": "Cancelled"}
LIVE = "https://www.nationalrail.co.uk/live-trains/"


def static(name):
    """The address of a static file, which changes when the file does, so browsers can keep it."""
    return f"/static/{name}?v={VERSIONS[name]}"


VERSIONS = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()[:8] for f in (pathlib.Path(__file__).parent / "static").iterdir()}


def number(n):
    return f"{n:,}"


def long_date(day):
    return f"{day:%A} {day.day} {day:%B %Y}"


def short_date(text):
    day = dt.date.fromisoformat(text)
    return f"{day.day} {day:%b %Y}"


def layout(title, body, here="", wide=True):
    links = "".join(f'<a href="{url}"{" aria-current=page" if url == here else ""}>{name}</a>'
                    for url, name in (("/app", "App"), ("/methods", "Methods")))
    robots = "" if PUBLIC else '<meta name="robots" content="noindex, nofollow">'
    return f"""<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
{robots}
<link rel="icon" href="{static('icon.svg')}" type="image/svg+xml">
<link rel="stylesheet" href="{static('site.css')}">
<script src="{static('site.js')}" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top band"><a class="brand" href="/"><img src="{static('icon.svg')}" alt="" width="32" height="32">Depotism</a><nav aria-label="Main">{links}</nav></header>
<main id="main">{body}</main>
<footer class="band"><nav aria-label="Footer"><a href="/">Departures</a><a href="/app">App</a><a href="/methods">Methods</a><a href="/privacy">Privacy</a><a href="/thanks">Thanks</a></nav>
<p>Powered by <a href="https://www.nationalrail.co.uk/">National Rail Enquiries</a>. Timetable from Network Rail. <a href="/thanks">Full credits</a></p></footer>
</body>
</html>"""


def search_form(day, time, start="", to="", now=True, first=None, last=None):
    def station(field, label, value, required):
        return f"""<div class="field station"><label for="{field}">{label}</label>
<input id="{field}" name="{field}" value="{e(value)}" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Name or code" {required}></div>"""
    limits = f'min="{first}" max="{last}"' if first else ""
    return f"""<form class="search" action="/departures">
{station("from", "Departing from", start, "required")}
{station("to", "Calling at (optional)", to, "")}
<label class="now" for="now"><input type="checkbox" id="now" name="now" value="1"{" checked" if now else ""}> Now</label>
<div class="when"><div class="field"><label for="date">Date</label><input type="date" id="date" name="date" value="{day}" {limits} required></div>
<div class="field"><label for="time">Time</label><input type="time" id="time" name="time" value="{time}" required></div></div>
<button>Show trains</button></form>"""


TRAIN = """<svg class="scene" viewBox="0 0 620 440" preserveAspectRatio="xMidYMax slice" role="img" aria-label="A blue train with a yellow front standing at platform 4">
<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#8fc6dd"/><stop offset="1" stop-color="#e3f0ee"/></linearGradient>
<linearGradient id="glass" x2=".4" y2="1"><stop stop-color="#35505e"/><stop offset="1" stop-color="#12242e"/></linearGradient></defs>
<path fill="url(#sky)" d="M0 0h620v440H0z"/>
<path fill="#b9d6d8" d="M0 268q90-40 190-22t210-16 220 12v90H0z"/><path fill="#8db7b8" d="M0 296q120-34 260-14t360-20v70H0z"/>
<path fill="#00324a" d="M356 0h264v46H336z"/><path fill="#0a5878" d="M336 46h284v12H330z"/>
<path fill="#00324a" d="M540 58h18v270h-18z"/><path fill="#0a5878" d="M540 58h6v270h-6z"/>
<path fill="#5c6970" d="M0 372h620v68H0z"/><path fill="#46525a" d="M60 440 150 372h16L96 440zM330 440l-34-68h16l44 68z"/>
<path fill="#b9b4a8" d="M430 328h190v112H480z"/><path fill="#ffd200" d="M438 336h182v9H443z"/><path fill="#89857b" d="M430 328 480 440h-16l-40-100z"/>
<path fill="#24343d" d="M110 366h256v24H110z"/>
<path fill="#00415e" d="M96 158q4-62 56-74h172q52 12 56 74l8 186q0 22-22 22H110q-22 0-22-22z"/>
<path fill="#0a5878" d="M96 158q4-62 56-74h30q-44 14-48 76l-6 206h-18q-22 0-22-22z"/>
<path fill="#ffd200" d="M112 226h252l5 104q0 16-16 16H123q-16 0-16-16z"/><path fill="#e2b400" d="M107 322l1-14h260l1 22q0 16-16 16H123q-16 0-16-24z"/>
<path fill="url(#glass)" d="M124 126q2-14 16-14h84v96H118zM252 112h84q14 0 16 14l6 82H252z"/>
<path fill="#fff" opacity=".16" d="M150 112h34l-30 96h-32zM282 112h20l-30 96h-20z"/>
<path fill="#00324a" d="M176 90h124v16H176z"/><path fill="#fff" d="M190 95h96v6h-96z"/>
<g fill="#24343d"><rect x="122" y="250" width="56" height="28" rx="8"/><rect x="298" y="250" width="56" height="28" rx="8"/><path d="M214 296h48v36h-48z"/></g>
<g fill="#fffbe0"><circle cx="138" cy="264" r="9"/><circle cx="338" cy="264" r="9"/></g><g fill="#d6402b"><circle cx="162" cy="264" r="7"/><circle cx="314" cy="264" r="7"/></g>
<g transform="translate(-26)"><path fill="#00324a" d="M452 58h8v28h-8zM500 58h8v28h-8z"/><rect x="428" y="84" width="104" height="104" rx="8" fill="#fff"/><path fill="#cfdadd" d="M428 172h104v8q0 8-8 8h-88q-8 0-8-8z"/>
<text x="480" y="164" text-anchor="middle" font-size="86" font-weight="700" fill="#00324a">4</text></g></svg>"""


def home(form):
    return layout("Depotism: which platform will my train use?", f"""
<section class="hero"><div class="band words"><h1>Which platform will your train use?</h1>
<p>Look up any station in Great Britain to see the platform each train usually uses, and how often.</p>{form}</div>{TRAIN}</section>
<section class="band split"><div><h2>Data driven platform and train length predictions</h2>
<p>Many trains use the same platform most days, and you can know it long before it goes up on the board.</p>
<p>Depotism counts what happened over about 30 days, so you can get ahead of the crowd like a seasoned commuter.</p></div>
<div class="key"><div><div class="sign"><span class="plat">4</span><small>Predicted</small></div><p>Worked out from past journeys, such as “usually leaves from platform 4 (90% of the time, 18 of 20 past journeys)”.</p></div></div></section>
<section class="blue band split"><div><h2>An app that shows timetables and predicted platforms even when you don’t have any signal.</h2></div>
<div><p>An Android app is planned. You’ll be able to look up train times or check the predicted platform for your connection. So you can run to the right place without waiting for the departure boards.</p><a class="button" href="/app">About the app</a></div></section>""")


def known(plat):
    """The platform as a passenger would see it: a number, with a letter if it has one, or a single letter.
    The feeds also hold codes for tracks (DFL), directions (TRU for Truro) and missing data (TBC), which become ''."""
    plat = (plat or "").upper()
    return plat if re.fullmatch(r"(0|[1-9]\d?)[A-Z]?|[A-Z]", plat) else ""


def both(platforms):
    """Platforms in number order, such as 3 and 10."""
    return sorted(platforms, key=lambda p: (int(re.match(r"\d*", p)[0] or 999), p))


class Past:
    """One train's past journeys at one stop."""

    def __init__(self, row):
        self.counts, self.unknown = collections.Counter(), 0
        for plat, n in json.loads(row["used"] or "{}").items():
            if known(plat):
                self.counts[known(plat)] += n
            else:
                self.unknown += n
        self.total = self.counts.total() + self.unknown
        self.top = max(self.counts.values(), default=0)
        self.first = self.at(self.top)  # more than one platform if they tie

    def at(self, n):
        return both(p for p, used in self.counts.items() if used == n)

    def often(self, n, each=""):
        """Never rounded up to 100%, or down to 0%, when it isn't."""
        percent = 100 if n == self.total else min(99, max(1, round(n / self.total * 100)))
        return f"({percent}% of the time{each}, {n} of {self.total} past journeys)"

    def sentence(self, last):
        if len(self.first) == 2:
            return f"{'Arrives' if last else 'Leaves'} equally often {'at' if last else 'from'} platforms {' and '.join(self.first)} {self.often(self.top, ' each')}"
        if self.total == 1:
            return f"{'Arrived at' if last else 'Left from'} platform {self.first[0]} on its only past journey"
        return (f"{'Most often' if self.top * 2 < self.total else 'Usually'} {'arrives at' if last else 'leaves from'} "
                f"platform {self.first[0]} {self.often(self.top)}")


def verdict(row, hidden, normally=None, last=False):
    """(label, platform, sentence) for one stop.

    hidden: the station keeps platforms hidden, so its normal timetabled platform must not be shown.
    normally: the platform it is timetabled at on other dates, if this date's version was changed.
    A change made for this date is shown at every station, as it has proved a much better guide than past journeys."""
    booked, normally, past = known(row["booked_plat"]), known(normally), Past(row)
    changed = bool(normally and booked and normally != booked)
    if not past.total:
        if changed:
            return "Timetabled", booked, f"Platform changed to {booked} for this date, no data on past journeys."
        if hidden:
            return "", "", "No data on past journeys. This station doesn’t show platforms until shortly before departure."
        if booked:
            return "Timetabled", booked, f"Timetabled at platform {booked}, no data on past journeys."
        return "", "", "No platform information."
    if past.unknown > past.top:
        most = "past journeys" if not past.top else "most past journeys" if past.unknown * 2 > past.total else f"{past.unknown} of {past.total} past journeys"
        if changed:
            return "Timetabled", booked, f"Platform changed to {booked} for this date, unknown for {most}."
        if booked and not hidden:
            return "Timetabled", booked, f"Timetabled at platform {booked}, unknown for {most}."
        return "", "", f"Platform unknown for {most}." if past.top else "Platform unknown."
    if len(past.first) > 2:
        if changed:
            return "Timetabled", booked, f"Platform changed to {booked} for this date, no usual platform from past journeys."
        if booked and not hidden:
            return "Timetabled", booked, f"Timetabled at platform {booked}, no usual platform from past journeys."
        return "", "", "No usual platform from past journeys."
    sign, record = "/".join(past.first), past.sentence(last)
    unknown = f" Unknown for {past.unknown} past {'journey' if past.unknown == 1 else 'journeys'}." if past.unknown else ""
    if changed and booked in past.first:
        return "Predicted", booked, f"{record}, and its platform has been changed to {booked} for this date.{unknown}"
    if changed:
        return "Predicted", booked, f"{record}, but its platform has been changed to {booked} for this date, which is more likely to be right.{unknown}"
    if hidden or not booked:
        return "Predicted", sign, f"{record}.{unknown}"
    if booked in past.first:
        agrees = "which is also its timetabled platform" if len(past.first) == 1 else f"and it’s timetabled at platform {booked}"
        return "Predicted", sign, f"{record}, {agrees}.{unknown}"
    return "Predicted", sign, f"{record}, although it’s timetabled at platform {booked}.{unknown}"


def runner_up(row, normally=None):
    """The next most used platform. Only shown when the platform wasn't changed for this date, one platform
    comes first, and it was used on less than 90% of past journeys."""
    past, booked, normally = Past(row), known(row["booked_plat"]), known(normally)
    if len(past.first) != 1 or past.unknown > past.top or past.top * 10 >= past.total * 9 or normally and booked and normally != booked:
        return ""
    second = max((n for n in past.counts.values() if n < past.top), default=0)
    if not second:
        return ""
    tied = past.at(second)
    if len(tied) > 2:
        return "Otherwise it varies."
    each = len(tied) == 2
    return f"Next most often: {'platforms' if each else 'platform'} {' and '.join(tied)} {past.often(second, ' each' if each else '')}."


def drawing(label):
    """A train with one carriage for each in its usual length. If two lengths tie, the extra carriages of the longer
    one are faint. If the length varies, there is one faint carriage."""
    sizes = [int(n) for n in label.split("/")] if label != "varies" else [0, 1]
    longest = max(sizes)
    parts = ""
    for n in range(longest):
        x, front = n * 16, n == longest - 1
        shell = "h7c4 0 6 4 6 7q0 2-2 2h-11q-2 0-2-2v-5q0-2 2-2z" if front else "h10q2 0 2 2v5q0 2-2 2h-10q-2 0-2-2v-5q0-2 2-2z"
        faint = ' opacity=".35"' if n < longest - min(sizes) else ""
        parts += f'<path{faint} d="M{x + 2} 1{shell}M{x + 3} 3.500v3h3v-3zM{x + 8} 3.500v3h{2 if front else 3}v-3zM{x + 2.5} 11h3v1.500h-3zM{x + 8.5} 11h3v1.500h-3z"/>'
    return f'<svg viewBox="0 0 {longest * 16} 13" width="{longest * 16}" fill="currentColor" fill-rule="evenodd" aria-hidden="true">{parts}</svg>'


def carriages(lengths):
    return f"{' or '.join(lengths)} {'carriage' if lengths == ['1'] else 'carriages'}"


def length(row):
    """(short label, sentence, second line) for how many carriages a train had on past journeys, or None.
    Follows the rules for platforms: ties are shown, unknown lengths are counted, and nothing is shown if most are unknown."""
    counts = {n: runs for n, runs in json.loads(row["lengths"] or "{}").items() if n.isdigit() and int(n)}
    total = sum(json.loads(row["lengths"] or "{}").values())
    top, unknown = max(counts.values(), default=0), total - sum(counts.values())
    if not top or unknown > top:
        return None

    def at(runs):
        return sorted((n for n in counts if counts[n] == runs), key=int)

    def often(runs, each=""):
        percent = 100 if runs == total else min(99, max(1, round(runs / total * 100)))
        return f"{percent}% of the time{each}", f"{runs} of {total} past journeys"
    first = at(top)
    also = f" Unknown for {unknown} past {'journey' if unknown == 1 else 'journeys'}." if unknown else ""
    if len(first) > 2:
        return "varies", f"No usual length from past journeys.{also}", ""
    percent, record = often(top)
    if len(first) == 2:
        return "/".join(first), f"This train has {carriages(first)} equally often ({percent} each, {record}).{also}", ""
    if total == 1:
        return first[0], f"This train had {carriages(first)} on its only past journey.", ""
    second = max((runs for runs in counts.values() if runs < top), default=0)
    line = ""
    if second and top * 10 < total * 9:
        tied = at(second)
        line = "Otherwise it varies." if len(tied) > 2 else f"Next most often: {carriages(tied)} ({', '.join(often(second, ' each' if len(tied) == 2 else ''))})."
    return first[0], f"{percent} this train has {carriages(first)} ({record}).{also}", line


def train_length(row):
    """A small drawing of the train at its usual length. The details appear on mouse-over, tap or keyboard focus."""
    found = length(row)
    if not found:
        return ""
    label, text, second = found
    unit = "" if label == "varies" else " carriage" if label == "1" else " carriages"
    return (f'<div class="cars"><button type="button">{drawing(label)}<span class="sr">Usual length: </span>{label}<span class="sr">{unit}</span></button>'
            f'<div class="tip"><p>{text}</p>{f"<p>{second}</p>" if second else ""}</div></div>')


def platform(row, hidden, normally=None, last=False, cars=True):
    label, plat, text = verdict(row, hidden, normally, last)
    size = ' class="plat long"' if len(plat) > 3 else ' class="plat"'
    sign = f'<div class="sign"><span{size}>{e(plat)}</span><small>{label}</small></div>' if plat else '<div class="sign"></div>'
    second = runner_up(row, normally)
    return f'{sign}<div class="odds"><p>{e(text)}</p>{f"""<p class="small">{e(second)}</p>""" if second else ""}{train_length(row) if cars else ""}</div>'


def not_live(address=LIVE, text="Check live trains at National Rail"):
    return f'<p class="notlive">Planned and past platforms, not live. <a href="{address}">{text}</a></p>'


def board(crs, name, to, to_name, day, rows, shown, earlier, later, form, hidden, note="", now=None, following=None):
    """now is the time if this is the next hour's trains; following is when the next train after that leaves."""
    def link(day, time):
        return f"/station/{crs}?" + e(urlencode({**({"to": to} if to else {}), "date": day, "time": time}))
    items = "".join(f"""<li class="dep"><span class="time">{r['dep']}</span>
<div class="where"><a href="/train/{e(r['uid'])}/{r['started']}">{e(r['dest_name'])}</a><p>{e(r['operator'])}{f", arrives {r['arrives']}" if r['arrives'] else ""}{", " + r['mode'] if r['mode'] != 'train' else ""}</p></div>
{platform(r, hidden, r['normally'])}</li>""" for r in shown)
    heading = f"{name} to {to_name}" if to else f"Departures from {name}"
    if note:
        content = f'<p class="empty">{note}</p>'
    elif shown:
        content = f'<ol class="board">{items}</ol>'
    elif now and following:
        content = f'<p class="empty">No trains in the next hour. The next one is at {following}.</p>'
    elif not rows:
        content = f'<p class="empty">No trains{" calling at " + e(to_name) if to else ""} are in the timetable on this date.</p>'
    else:
        content = '<p class="empty">No more trains on this date.</p>'
    before = f'<a href="{link(*earlier)}">Earlier trains</a>' if earlier else "<span></span>"
    after = f'<a href="{link(*later[:2])}">{later[2]}</a>' if later else ""
    pages = f'<nav class="pages" aria-label="Times">{before}{after}</nav>'
    return layout(f"{heading}, {day.day} {day:%b}: Depotism", f"""
<section class="blue band finder">{form}</section>
<section class="band"><h1>{e(heading)}</h1><p class="lead">{f"The next hour, from {now} on {long_date(day)}" if now else long_date(day)}</p>{not_live()}{pages if shown else ""}{content}{pages}</section>""")


def choose(text, which, options, link):
    if options:
        body = f'<h1>Which station did you mean?</h1><p class="lead">These match “{e(text)}”.</p><ul class="choices">' + "".join(
            f'<li><a href="{e(link(crs))}">{e(name)} <span>{crs}</span></a></li>' for crs, name in options) + "</ul>"
    else:
        body = f'<h1>No station found</h1><p class="lead">Nothing matches “{e(text)}”. Check the spelling, or use the three-letter code.</p><p><a class="button" href="/">Search again</a></p>'
    return layout("Choose a station: Depotism", f'<section class="band">{body}</section>')


def days_of(digits):
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    common = {"1111111": "Every day", "1111100": "Mon to Fri", "1111110": "Mon to Sat"}
    return common.get(digits) or ", ".join(n for n, d in zip(names, digits) if d == "1")


def train(uid, day, running, calls, versions, info, normally, today):
    """today is the date now. A train that starts today, or started yesterday and runs past midnight, has a link to its live times."""
    listing = "".join(f"""<tr{' class="on"' if running is not None and v['id'] == running['id'] else ""}><td>{STP.get(v['stp'], e(v['stp']))}</td><td>{short_date(v['start_date'])} to {short_date(v['end_date'])}</td>
<td>{days_of(v['days'])}</td><td>{v['status'].capitalize()}</td></tr>""" for v in versions[:60])
    more = f"<p>The first 60 of {len(versions)} versions are shown.</p>" if len(versions) > 60 else ""
    record = f"""<section class="band"><details><summary>When this train runs</summary><p>Network Rail’s number for this train is {e(uid)}. {"The highlighted line applies on this date." if running is not None else ""}</p>
<div class="scroll"><table><thead><tr><th>Type</th><th>Dates</th><th>Days</th><th>Timetable</th></tr></thead><tbody>{listing}</tbody></table></div>{more}</details></section>"""
    if running is None or running["stp"] == "C":
        reason = "cancelled in the timetable" if running is not None else "not in the timetable"
        return layout("Train not running: Depotism", f"""<section class="band"><h1>This train doesn’t run on this date</h1><p class="lead">Train {e(uid)} is {reason} on {long_date(day)}.</p></section>{record}""")
    first, last = calls[0], calls[-1]
    operator = data.OPERATORS.get(running["toc"], running["toc"])
    begins = first["dep"] or first["arr"]
    rows, shown = "", None  # the length is shown where the train starts, and wherever it changes
    for c in calls:
        cars = c["dep"] and length(c)
        changed = bool(cars) and cars[0] != shown
        shown = cars[0] if cars else shown
        tomorrow = (c["arr"] or c["dep"]) < begins
        crs = info.station_of.get(c["tpl"])
        time = c["dep"] or c["arr"]
        other = day + dt.timedelta(1) if tomorrow else day
        name = e(info.name(c["tpl"]))
        if crs and c["dep"]:
            name = f'<a href="/station/{crs}?{e(urlencode({"date": other, "time": time}))}">{name}</a>'
        times = f"Arrives {c['arr']}" if c["arr"] and c["arr"] != time else "Arrives" if not c["dep"] else ""
        rows += f"""<li class="dep"><span class="time">{time}</span><div class="where">{name}<p>{times}{" Next day" if tomorrow else ""}</p></div>
{platform(c, crs in info.hidden, normally.get(c['tpl']), not c["dep"], changed)}</li>"""
    runs_now = day == today or day == today - dt.timedelta(1) and (last["arr"] or last["dep"]) < begins
    live = not_live(f"/live/{e(uid)}/{day}", "Check this train live at Realtime Trains") if runs_now else not_live()
    head = f"{begins} {info.name(first['tpl'])} to {info.name(last['tpl'])}"
    return layout(f"{head}: Depotism", f"""<section class="band"><h1>{e(head)}</h1>
<p class="lead">{long_date(day)}, {e(operator)}{", " + running["mode"] if running["mode"] != "train" else ""}</p>{live}<ol class="board calls">{rows}</ol></section>{record}""")


def app():
    return layout("The app: Depotism", f"""<section class="blue band split"><div><h1>Offline timetables and platform predictions</h1>
<p class="lead">Depotism for Android</p>
<p>Reception drops on trains and underground, just when you want to check a connection. The app will keep everything it needs on your phone, so you can check what time you’ll arrive, look at the time of your connecting train, and see which platform they are predicted to use, all offline.</p>
<p>iPhone coming soon.</p></div>
<div class="phone" role="img" aria-label="Sketch of the app: three example departures from Marylebone, each with its usual platform"><p>Marylebone</p>
<ul><li><b>17:03</b><span>83% (5 of 6)</span><i>2</i></li><li><b>17:10</b><span>100% (9 of 9)</span><i>5</i></li><li><b>17:15</b><span>70% (7 of 10)</span><i>3</i></li></ul><small>Example figures</small></div></section>
<section class="band"><h2>What it will do</h2><div class="three">
<div><h3>Find any station</h3><p>Every station in Great Britain is stored on the phone, so search works the moment the app is installed.</p></div>
<div><h3>Keep your timetables</h3><p>Tick the stations you use, and their trains, times and stops are saved for the whole timetable.</p></div>
<div><h3>Predict the platform</h3><p>Each train shows its usual platform and how often it was right, so you can judge whether to walk there early.</p></div></div></section>
<section class="band split tint"><div><h2>What it won’t do</h2></div><div><p>It won’t show live departures, delays or cancellations. You can click the link to see live times from other services (requires an internet connection).</p>
<p>Timetables are updated monthly to include some engineering work, but short notice changes won’t be shown.</p></div></section>""", "/app")


def methods(i):
    m = i.meta
    missing = m.get("history_dates_missing", "")
    unmatched = f"<p>{len(i.unmatched)} location codes aren’t in the station list, so they use the timetable’s name: {e(', '.join(r['tpl'] for r in i.unmatched))}.</p>" if i.unmatched else ""
    following = f" The next timetable starts on {short_date(i.next_from)}, and the trains published for it so far are included." if i.next_from else ""
    return layout("Methods: Depotism", f"""<section class="band prose"><h1>How the platforms are worked out</h1>
<p class="lead">Depotism counts which platform each train used over the last 30 days or so, then attaches the count to the timetable.</p>
<h2>Counting past journeys</h2>
<p>The history comes from Darwin, the system behind National Rail’s departure boards. The platform used is the last one Darwin gave for that train at that station. Cancelled trains and stops aren’t counted.</p>
<p>Some small stations never record when a train calls. If the train ran elsewhere and wasn’t cancelled there, the journey still counts.</p>
<p>“18 of 20 past journeys” means the train ran 20 times in that period, in the current timetable, and used this platform on 18 of them. There is no minimum, so treat “1 of 1” with care.</p>
<h2>Train length</h2>
<p>The small train has one carriage for each the train usually has when it calls at that station. It’s counted from the same past journeys, with the same rules: the most common length is shown, two are shown if they tie, with the extra carriages of the longer one faint, and journeys with no length recorded count as unknown. If most are unknown, no length is shown.</p>
<p>Darwin has few or no lengths for some operators, including London Overground, West Midlands Trains and CrossCountry.</p>
<h2>Matching a train from day to day</h2>
<p>Each train has an ID in Network Rail’s timetable. Past journeys are counted by that ID, with the same operator and starting station, even if the train’s time moves by up to 30 minutes on some dates.</p>
<h2>When the timetable changes</h2>
<p>A new timetable starts each May and December, and most trains get a new ID. Counting then starts again, so only journeys in the train’s current timetable are included. Until there are some, a train shows its timetabled platform, or nothing at a station that hides platforms.</p>
<p>The Monday after a change is left out, because planned platforms were unsettled that day.</p>
<h2>Predicted and timetabled</h2>
<p>“Timetabled” means the platform in Network Rail’s timetable, shown when there’s no data on past journeys. “Predicted” means there is some. The prediction is normally the platform the train used most. If that was on less than 90% of past journeys, the next most used platform is shown too. If two platforms tie for first, both are shown.</p>
<p>Some platforms are recorded as codes for a track or a direction, or not at all. Those journeys are still counted, with the platform shown as unknown.</p>
<p>If a short-notice exception is issued that moves a train to another platform for a particular journey, that platform is shown instead even if it’s different to the usual platform, because the exception is right more often (78% of the time the exception is right even if the timetabled platform is usually wrong).</p>
<h2>Stations that hide platforms</h2>
<p>Some stations keep platforms hidden until shortly before departure. In those cases we can show predictions based on past data, but we can’t show the timetabled platform if there is no prediction data.</p>
<p>We can’t show hidden platforms because that would be in violation of the terms of using National Rail data. We can show predictions, even if those match the hidden timetabled platform.</p>
<h2>What to watch for</h2>
<p>Nothing here is live. The data is rebuilt once a month, so later timetable changes appear after the next rebuild. Engineering plans are usually added up to about 12 weeks ahead, so dates beyond that may change.</p>
</section>
<section class="tint band"><h2>The data in use now</h2>
<div class="three figures"><div><strong>{number(len(i.names))}</strong><p>stations</p></div><div><strong>{number(i.predictions)}</strong><p>predictions, one for each different train and stop</p></div>
<div><strong>{e(m.get('history_dates_used', '?'))}</strong><p>days of platform history, {short_date(m['history_first_date'])} to {short_date(m['history_last_date'])}</p></div></div>
<div><h3>Timetable</h3><p>Network Rail’s full timetable of {i.first.day} {i.first:%B %Y}, loaded on {short_date(m['built'])}. The current timetable began on {short_date(m['current_timetable'])}.{following}</p>
<p>{"Days with no history file: " + e(", ".join(short_date(d) for d in missing.split())) + "." if missing else "Every day in the period has a history file, though some hours may be missing from the archive."}</p>{unmatched}</div></section>""", "/methods")


def privacy():
    return layout("Privacy: Depotism", """<section class="band prose"><h1>Privacy</h1>
<h2>Who runs this site</h2>
<p>Depotism is a personal project run by Robin Lerner. For anything about privacy, write to <a href="mailto:robin@depotism.com">robin@depotism.com</a>.</p>
<h2>No accounts, cookies or tracking</h2>
<p>There is nothing to sign up for. The site itself sets no cookies and has no adverts. It keeps an anonymous log of page views, searches and errors for up to 90 days, to see how the site is used and to fix problems. The log doesn’t include your internet address or anything else that identifies you. Our hosting provider, Cloudflare, handles your internet address to deliver the page and keep the site secure. You can ask about your data at the address above, or complain to the <a href="https://ico.org.uk/make-a-complaint/">Information Commissioner’s Office</a>.</p></section>""", "/privacy")


def thanks():
    return layout("Thanks: Depotism", """<section class="band prose"><h1>Thanks and acknowledgements</h1>
<h2>David Wheatley</h2>
<p>David’s archives at <a href="https://ilovetrains.co.uk">ilovetrains.co.uk</a> supply both the record of which platforms trains used and the copy of Network Rail’s timetable used here. The platform archive is used with David’s kind permission, and Depotism couldn’t have been made this way without it.</p>
<h2>Data sources</h2>
<p><strong>Network Rail.</strong> The timetable and its platforms. Contains information of Network Rail Infrastructure Limited, used under its <a href="https://www.networkrail.co.uk/who-we-are/transparency-and-ethics/transparency/open-data-feeds/network-rail-infrastructure-limited-data-feeds-licence">data feeds licence</a>.</p>
<p><strong>National Rail.</strong> The platforms trains used, from <a href="https://www.nationalrail.co.uk/developers/darwin-data-feeds">Darwin</a>, National Rail’s train running system. Powered by <a href="https://www.nationalrail.co.uk/">National Rail Enquiries</a>.</p>
<p><strong>NaPTAN.</strong> Station names and codes, from the Department for Transport’s <a href="https://naptan.api.dft.gov.uk">list of public transport stops</a>. Contains public sector information licensed under the <a href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/">Open Government Licence v3.0</a>.</p>
<p>Depotism is independent. None of these organisations endorses it or is responsible for its predictions.</p>
<h2>Typeface</h2>
<p>The site is set in Hanken Grotesk by Alfredo Marco Pradil and the Hanken Grotesk project authors, under the <a href="/static/hanken-OFL.txt">SIL Open Font License</a>.</p></section>""")


def message(title, text):
    return layout(f"{title}: Depotism", f'<section class="band"><h1>{title}</h1><p class="lead">{text}</p><p><a class="button" href="/">Search departures</a></p></section>')
