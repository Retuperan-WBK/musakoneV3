"""Mopidy backend for dåka.nu, an h5ai index of mp3 files.

Browse mirrors the directory tree, search runs over a cached listing of TRACKS/,
playback hands GStreamer the plain https file.
"""

import html
import logging
import re
import threading
import time
from urllib.parse import unquote

import pykka
import requests
from mopidy import backend, ext
from mopidy.models import Artist, Ref, SearchResult, Track

logger = logging.getLogger(__name__)

HOST = "https://xn--dka-ula.nu"
SCHEME = "daka:"
ROOT = "daka:/files/"
# Every song once, as "<letter>/Title [Artist].mp3". Elsewhere it is "Artist - Title.mp3".
# ponytail: search sees only TRACKS/, so files the site owner has not yet sorted in there
# (and PLAYLISTS/, SPEX/, RADIODIODI/) are browse-only. Crawl the whole tree (about 1800
# listings) and dedupe if that gap matters.
INDEX = "daka:/files/TRACKS/"
INDEX_TTL = 24 * 3600
INDEX_RETRY = 300
AUDIO = (".mp3", ".flac", ".ogg", ".opus", ".m4a", ".wav")
SEARCH_LIMIT = 100


class Extension(ext.Extension):
    dist_name = "Mopidy-Daka"
    ext_name = "daka"
    version = "0.1.0"

    def get_default_config(self):
        return "[daka]\nenabled = true\n"

    def setup(self, registry):
        registry.add("backend", DakaBackend)


def to_track(uri):
    """Tags come from the file name; the files are never opened."""
    # ponytail: no length (would cost a remote scan per lookup). Scan on lookup with
    # mopidy.audio.scan.Scanner and cache it if the missing duration bothers anyone.
    stem = unquote(uri.rsplit("/", 1)[-1]).rsplit(".", 1)[0]
    if uri.startswith(INDEX):
        m = re.fullmatch(r"(?P<name>.+) \[(?P<artist>[^\]]+)\]", stem)
    else:
        m = re.fullmatch(r"(?P<artist>.+?) - (?P<name>.+)", stem)
    if not m:
        return Track(uri=uri, name=stem)
    return Track(uri=uri, name=m["name"], artists=[Artist(name=m["artist"])])


def parse_listing(uri, page):
    """Refs for the children of `uri` in an h5ai fallback (no-JS) listing."""
    path = uri[len(SCHEME) :]
    refs = []
    for href in re.findall(r'<td class="fb-n"><a href="([^"]+)"', page):
        href = html.unescape(href)
        if not href.startswith(path) or href == path:
            continue
        name = unquote(href.rstrip("/").rsplit("/", 1)[-1])
        if href.endswith("/"):
            refs.append(Ref.directory(uri=SCHEME + href, name=name))
        elif href.lower().endswith(AUDIO):
            refs.append(Ref.track(uri=SCHEME + href, name=name.rsplit(".", 1)[0]))
    return refs


def matches(track, query, exact):
    """Mopidy search query ({field: [values]}) against the name-derived tags."""
    name = track.name.lower()
    artist = ", ".join(a.name for a in track.artists).lower()
    fields = {"track_name": [name], "artist": [artist], "any": [name, artist]}
    for field, values in query.items():
        # No album/date/genre tags here: a query on those finds nothing.
        hay = fields.get(field, [])
        for q in values:
            q = str(q).lower()
            if exact:
                if q not in hay:
                    return False
            elif not all(word in " ".join(hay) for word in q.split()):
                return False
    return True


class DakaLibrary(backend.LibraryProvider):
    root_directory = Ref.directory(uri=ROOT, name="dåka.nu")

    def __init__(self, backend):
        super().__init__(backend)
        self._index = []
        self._index_expires = 0.0
        self._lock = threading.Lock()

    def browse(self, uri):
        if not uri.startswith(ROOT):
            return []
        r = requests.get(HOST + uri[len(SCHEME) :], timeout=10)
        r.raise_for_status()
        return parse_listing(uri, r.text)

    def lookup(self, uri):
        if not uri.startswith(ROOT):
            return []
        if uri.endswith("/"):
            return [to_track(r.uri) for r in self.browse(uri) if r.type == Ref.TRACK]
        return [to_track(uri)]

    def search(self, query=None, uris=None, exact=False):
        if uris and not any(u.startswith(SCHEME) for u in uris):
            return None
        hits = [t for t in self.index() if matches(t, query or {}, exact)]
        return SearchResult(uri="daka:search", tracks=hits[:SEARCH_LIMIT])

    def index(self):
        """Every track under TRACKS/ (about 30 requests), refreshed once a day."""
        with self._lock:
            if time.time() < self._index_expires:
                return self._index
            try:
                self._index = [
                    to_track(f.uri)
                    for d in self.browse(INDEX)
                    if d.type == Ref.DIRECTORY
                    for f in self.browse(d.uri)
                    if f.type == Ref.TRACK
                ]
                self._index_expires = time.time() + INDEX_TTL
                logger.info("dåka.nu: indexed %d tracks", len(self._index))
            except requests.RequestException as e:
                # Keep the stale index and back off, so a dead host does not stall
                # every search behind a timeout.
                self._index_expires = time.time() + INDEX_RETRY
                logger.warning("dåka.nu: indexing failed: %s", e)
            return self._index


class DakaPlayback(backend.PlaybackProvider):
    def translate_uri(self, uri):
        return HOST + uri[len(SCHEME) :] if uri.startswith(ROOT) else None


class DakaBackend(pykka.ThreadingActor, backend.Backend):
    uri_schemes = ["daka"]

    def __init__(self, config, audio):
        super().__init__()
        self.library = DakaLibrary(backend=self)
        self.playback = DakaPlayback(audio=audio, backend=self)

    def on_start(self):
        # Warm the search index off the actor thread.
        threading.Thread(target=self.library.index, daemon=True).start()


if __name__ == "__main__":
    t = to_track("daka:/files/ARTISTS/Aikakone/Aikakone%20-%20Nti%20Groove.mp3")
    assert (t.name, [a.name for a in t.artists]) == ("Nti Groove", ["Aikakone"])
    t = to_track("daka:/files/TRACKS/A/A%20Fair%20Judgement%20%5BOpeth%5D.mp3")
    assert (t.name, [a.name for a in t.artists]) == ("A Fair Judgement", ["Opeth"])
    assert to_track("daka:/files/sillisbiisi.mp3").name == "sillisbiisi"
    assert matches(t, {"any": ["opeth fair"]}, False)
    assert matches(t, {"artist": ["Opeth"]}, True)
    assert not matches(t, {"artist": ["Ope"]}, True)
    assert not matches(t, {"album": ["Deliverance"]}, False)
    page = (
        '<td class="fb-n"><a href="..">Parent Directory</a></td>'
        '<td class="fb-n"><a href="/files/X/Sub%20Dir/">Sub Dir</a></td>'
        '<td class="fb-n"><a href="/files/X/A%20-%20B.mp3">A - B.mp3</a></td>'
        '<td class="fb-n"><a href="/files/X/mv.py">mv.py</a></td>'
    )
    assert parse_listing("daka:/files/X/", page) == [
        Ref.directory(uri="daka:/files/X/Sub%20Dir/", name="Sub Dir"),
        Ref.track(uri="daka:/files/X/A%20-%20B.mp3", name="A - B"),
    ]
    print("ok")
