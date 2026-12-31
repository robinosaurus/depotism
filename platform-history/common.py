"""Shared settings and helpers for the platform history scripts."""
import datetime as dt

ARCHIVE_URL = "https://ilovetrains.co.uk/api/download-darwin-dump?fileName="

# The archive files calendar days, but a service date spills over both ends:
# trains due just after midnight are announced from about 02:00 the day before, and sleepers
# arrive the next morning. So each service date also needs the previous day from
# HEAD_FROM onwards, and the first TAIL_HOURS hours of the next day.
HEAD_FROM = 2
TAIL_HOURS = 12


def date(text):
    return dt.date.fromisoformat(text)


def days(start, end):
    """Every date from start to end, both included."""
    return [start + dt.timedelta(n) for n in range((end - start).days + 1)]


def window(args):
    """Service dates to cover: --start/--end, or the last --days complete days."""
    end = args.end or dt.date.today() - dt.timedelta(1)
    start = args.start or end - dt.timedelta(args.days - 1)
    if start > end:
        raise SystemExit(f"start {start} is after end {end}")
    return start, end


def add_window_args(parser):
    parser.add_argument("--days", type=int, default=30, help="service dates to cover, ending yesterday (default 30)")
    parser.add_argument("--start", type=date, help="first service date, YYYY-MM-DD (overrides --days)")
    parser.add_argument("--end", type=date, help="last service date, YYYY-MM-DD (default yesterday)")


def hours_needed(start, end):
    """(date, hour) of every archive file that service dates start..end need."""
    head = [(start - dt.timedelta(1), h) for h in range(HEAD_FROM, 24)]
    full = [(d, h) for d in days(start, end) for h in range(24)]
    return head + full + [(end + dt.timedelta(1), h) for h in range(TAIL_HOURS)]


def _sunday(year, month, nth):
    first = dt.date(year, month, 1)
    return first + dt.timedelta((6 - first.weekday()) % 7 + 7 * (nth - 1))


def timetable_changes(year):
    """Usual GB timetable change dates: the third Sunday in May, and the Sunday
    after the second Saturday in December. Override with --change if a year differs."""
    second_saturday = _sunday(year, 12, 1) - dt.timedelta(1)
    if second_saturday.month != 12:
        second_saturday += dt.timedelta(7)
    second_saturday += dt.timedelta(7)
    return [_sunday(year, 5, 3), second_saturday + dt.timedelta(1)]


def timetable_start(day, changes):
    """The change date that began the timetable in force on this day."""
    return max((c for c in changes if c <= day), default=dt.date.min)


def all_changes(extra=None):
    """Usual change dates around now. An --change date replaces the usual one within 60 days of it."""
    year = dt.date.today().year
    usual = [c for y in range(year - 2, year + 3) for c in timetable_changes(y)]
    extra = extra or []
    return sorted(extra + [c for c in usual if all(abs((c - e).days) > 60 for e in extra)])
