"""The app's station downloads, made by station-downloads/packages.py:

    /downloads/index.json             what there is; checked by the app, so never cached without asking
    /downloads/files/MYB-….sqlite.gz  one station; its name changes with its contents, so it can be cached for ever

Downloads are not in the usage log, because the stations fetched together could describe one person's phone.
"""
import hashlib, os, pathlib, re, threading

FOLDER = os.environ.get("DEPOTISM_PACKAGES", "")
NAME = re.compile(r"/downloads/files/((?:[A-Z]{3}|stations)-[0-9a-f]{12}\.sqlite\.gz)")
AT_ONCE = 12  # each download holds a thread, so this must stay well below --threads in the service file
_slots = threading.BoundedSemaphore(AT_ONCE)


class Download:
    """An open file that gives back its slot when the server closes it. It never sends more than was asked for.

    It has no fileno(), because gunicorn would then use sendfile(), which ignores where a resumed download starts."""

    def __init__(self, file, left):
        self.file, self.left, self.closed = file, left, False

    def read(self, size=-1):
        data = self.file.read(self.left if size < 0 else min(size, self.left))
        self.left -= len(data)
        return data

    def close(self):
        if not self.closed:
            self.closed = True
            self.file.close()
            _slots.release()


def byte_range(header, size):
    """(first, last) for a request to resume a download, None to send it all, or False if it can't be met."""
    found = re.fullmatch(r"bytes=(\d{0,12})-(\d{0,12})", header.strip(), re.A)
    if not found or found[0] == "bytes=-":
        return None
    first, last = found.groups()
    if not first:
        first, last = max(0, size - int(last)), size - 1 if int(last) else -1
    else:
        first, last = int(first), min(int(last or size), size - 1)
        if found[2] and int(found[2]) < first:
            return None
    return (first, last) if first <= last else False


def respond(path, environ):
    """(status, content type, body or Download, extra headers), or None if there's nothing at this address."""
    if not FOLDER:
        return None
    if path == "/downloads/index.json":
        try:
            body = (pathlib.Path(FOLDER) / "index.json").read_bytes()
        except FileNotFoundError:
            return None
        tag = f'"{hashlib.sha256(body).hexdigest()[:16]}"'
        extra = [("ETag", tag), ("Cache-Control", "no-cache")]
        if tag in environ.get("HTTP_IF_NONE_MATCH", ""):  # Cloudflare can turn "tag" into W/"tag"
            return "304 Not Modified", None, b"", extra
        return "200 OK", "application/json", body, extra
    if not (found := NAME.fullmatch(path)):
        return None
    if found[1].split("-")[1][:12] in environ.get("HTTP_IF_NONE_MATCH", ""):
        return "304 Not Modified", None, b"", []
    if not _slots.acquire(blocking=False):
        return "503 Service Unavailable", "text/plain", b"Too many downloads at once. Try again shortly.", [("Retry-After", "10"), ("Cache-Control", "no-store")]
    file = None
    try:
        file = open(pathlib.Path(FOLDER) / "files" / found[1], "rb", buffering=0)
        size = os.fstat(file.fileno()).st_size
        tag = f'"{found[1].split("-")[1][:12]}"'
        extra = [("Accept-Ranges", "bytes"), ("ETag", tag), ("Cache-Control", "public, max-age=31536000, immutable")]
        # If-Range asks for the whole file when it isn't the one that was started. A name's contents never change, so only our own tag matches.
        asked = environ.get("HTTP_RANGE", "") if environ.get("HTTP_IF_RANGE", tag) == tag else ""
        part = byte_range(asked, size)
        if part is False:
            file.close()
            _slots.release()
            return "416 Range Not Satisfiable", "text/plain", b"", [("Content-Range", f"bytes */{size}")]
        first, last = part or (0, size - 1)
        file.seek(first)
        if part:
            extra.append(("Content-Range", f"bytes {first}-{last}/{size}"))
        return "206 Partial Content" if part else "200 OK", "application/gzip", Download(file, last - first + 1), extra
    except FileNotFoundError:
        _slots.release()
        return None
    except BaseException:
        if file:
            file.close()
        _slots.release()
        raise
