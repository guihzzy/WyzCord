# SPDX-License-Identifier: GPL-3.0-or-later
# Made by Monari, together with parts based on Vencord's MusicRichPresence, GPL-3.0-or-later: index.tsx,
# Copyright (c) 2022 Sofia Lima, and lastfm.ts and listenbrainz.ts, Copyright (c) 2026 Vendicated and contributors.
# Changed for wyzcord, December 2026.
"""Adds an activity for the song that is playing. A music app on this computer has it (core/music_apps.py), or the site
that keeps count of what you play: Last.fm or ListenBrainz. Only the account on the screen gets it, and nothing is added
or looked up while that one is invisible or Discord's own activity setting is off.

Discord only takes pictures that have a public address and an application to belong to. So a cover needs an application
ID, and one that is just a file on this computer needs "Look up covers"."""

import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse

import clock
import logins
import music_apps
import wyzcord_api
import settings_store
from logs import log, what
from music_apps import OTHER_APPS, SITES, host_of, known_app, tell_log, tidy
from wyzcord_api import (
    CUSTOM,
    LISTENING,
    PLAYING,
    WATCHING,
    Recent,
    api,
    config,
    connection_data,
    define_settings,
    download,
    in_front,
    presence_of,
    resend_presence,
    save_config,
)

NAME = "MusicRichPresence"
DESCRIPTION = "Shows the music you play or scrobble as your activity"
AUTHOR = "Monari"
LABEL = "Music Activity"
CATEGORY = "Profiles"
RESTART_NEEDED = False
EVENTS = ("READY", "SESSIONS_REPLACE")

# the file name of Last.fm's grey star, its picture for tracks without artwork
LASTFM_NO_ART = "2a96cbd8b46e442fc41c2b86b821562f"
INTERVAL = 16  # seconds, like the three below
NOT_NOW = 5  # while nobody may see it
TIMEOUT = 10
MAX_ANSWER = 4 * 1024 * 1024  # bytes; a longer one is cut off, so it isn't JSON any more
CACHE_TTL = 15 * 60
GONE = 6 * 3600  # before a picture that isn't there or was refused is asked for again
NO_ANSWER = 5 * 60  # the same when there was no answer
FAILURES = (OSError, ValueError)  # no answer, or not the JSON it should be


YT_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
    "youtu.be",
    "www.youtu.be",
}


def youtube_id(link):
    """watch?v=, youtu.be/, embed/, live/, v/"""
    if not link:
        return None
    try:
        u = urllib.parse.urlsplit(link if "//" in link else "//" + link)
    except ValueError:
        return None
    if (u.hostname or "") not in YT_HOSTS:
        return None
    parts = [p for p in u.path.split("/") if p]
    if u.hostname.endswith("youtu.be"):
        vid = parts[0] if parts else None
    elif parts and parts[0] in ("embed", "live", "v", "shorts") and len(parts) > 1:
        vid = parts[1]
    else:
        vid = (urllib.parse.parse_qs(u.query).get("v") or [None])[0]
    ok = vid and all(c.isalnum() or c in "_-" for c in vid)
    return vid if ok else None


COMPUTER = "computer"
SETTINGS = define_settings(
    NAME,
    {
        "source": {
            "type": "select",
            "label": "Where the song comes from",
            "description": "The app or site that knows what you're playing",
            "default": COMPUTER,
            "options": [
                (COMPUTER, "This computer"),
                ("lastfm", "Last.fm"),
                ("listenbrainz", "ListenBrainz"),
                ("listenbrainz-compatible", "A server like ListenBrainz (your own address)"),
            ],
            "on_change": lambda _value: _wake.set(),
        },
        "applicationId": {
            "type": "string",
            "label": "Discord application ID",
            "description": "The ID from discord.com/developers, needed for covers, Last.fm and ListenBrainz",
            "default": "",
            "on_change": lambda value: refuse_token(value),
        },
        "extraPlayers": {
            "type": "string",
            "label": "Also show",
            "description": "More music apps, by name, separated by commas, but never browsers, VLC or mpv",
            "default": "",
        },
        "hiddenPlayers": {
            "type": "string",
            "label": "Never show",
            "description": "Apps on this computer that are never shown, by name, separated by commas",
            "default": "",
        },
        "lookUpCovers": {
            "type": "bool",
            "label": "Look up covers",
            "description": "Sends song and artist to Apple's iTunes search when the player has no cover link",
            "default": False,
        },
        "username": {
            "type": "string",
            "label": "Username",
            "description": "Your name on Last.fm or ListenBrainz",
            "default": "",
        },
        "apiKey": {
            "type": "string",
            "label": "Last.fm API key",
            "description": "Your own Last.fm key from last.fm/api/account/create",
            "default": "",
        },
        "instanceBaseURL": {
            "type": "string",
            "label": "Own server",
            "description": "The address of the ListenBrainz site you use",
            "default": "",
        },
        "instanceAPIBaseUrl": {
            "type": "string",
            "label": "Own server's API",
            "description": "The address of that site's API",
            "default": "",
        },
        "activityType": {
            "type": "select",
            "label": "Activity type",
            "description": "The word in front of the name",
            "default": LISTENING,
            "options": [
                (LISTENING, "Listening to"),
                (WATCHING, "Watching"),
                (PLAYING, "Playing"),
            ],
        },
        "nameFormat": {
            "type": "select",
            "label": "Name format",
            "description": "What the activity is called",
            "default": "service-name",
            "options": [
                ("service-name", "The app's or service's name"),
                ("status-name", "Your own name"),
                ("artist-first", "artist - song"),
                ("song-first", "song - artist"),
                ("artist", "Just the artist"),
                ("song", "Just the song"),
                ("album", "Just the album"),
            ],
        },
        "statusName": {
            "type": "string",
            "label": "Own name",
            "description": "A name of your own, where {artist}, {album} and {title} are filled in",
            "default": "some music",
        },
        "statusDisplayType": {
            "type": "select",
            "label": "Member list",
            "description": "What the member list shows below your name",
            "default": "artist",
            "options": [
                ("off", "The activity's name"),
                ("artist", "The artist"),
                ("track", "The song"),
            ],
        },
        "textStyle": {
            "type": "select",
            "label": "Text style",
            "description": "How the song, artist and album are written",
            "default": "normal",
            "options": [
                ("normal", "As they are"),
                ("lower", "all lowercase"),
                ("upper", "ALL UPPERCASE"),
            ],
        },
        "showArtist": {
            "type": "bool",
            "label": "Artist",
            "description": "Shows who the song is by",
            "default": True,
        },
        "showAlbum": {
            "type": "bool",
            "label": "Album",
            "description": "Shows the album when someone points at the cover",
            "default": True,
        },
        "showAlbumCover": {
            "type": "bool",
            "label": "Album cover",
            "description": "Shows the album's cover",
            "default": True,
        },
        "missingArt": {
            "type": "select",
            "label": "Without a cover",
            "description": "What shows when a song has no cover",
            "default": "logo",
            "options": [
                ("logo", "The logo of Last.fm or ListenBrainz"),
                ("placeholder", "A neutral picture"),
            ],
        },
        "showLogo": {
            "type": "bool",
            "label": "Service logo",
            "description": "Shows the logo of Last.fm or ListenBrainz in the corner of the cover",
            "default": True,
        },
        "showProgress": {
            "type": "bool",
            "label": "Progress bar",
            "description": "Shows how far the song is, if the app says so",
            "default": True,
        },
        "clickableLinks": {
            "type": "bool",
            "label": "Links",
            "description": "Links the song, artist and album, if there are pages for them",
            "default": True,
        },
        "shareUsername": {
            "type": "bool",
            "label": "Link to my profile",
            "description": "Adds a button that opens your scrobbles",
            "default": False,
        },
        "showPaused": {
            "type": "bool",
            "label": "Paused songs",
            "description": "Keeps a song you paused on your profile",
            "default": False,
        },
        "pausedMinutes": {
            "type": "number",
            "label": "Paused songs stay for",
            "description": "How many minutes a paused song stays, or 0 for as long as it's paused",
            "default": 10,
        },
        "hideWithSpotify": {
            "type": "bool",
            "label": "Hide while Spotify shows",
            "description": "Hides the music while Discord shows your Spotify",
            "default": True,
        },
        "hideWithActivity": {
            "type": "bool",
            "label": "Hide with other activities",
            "description": "Hides the music while another activity shows",
            "default": False,
        },
    },
)

# What this plugin saved before v0.2.8, when it only knew Last.fm and ListenBrainz. The first two are only read here now.
OLD_KEYS = {"scrobblerBackend", "useListeningStatus", "username", "apiKey"}


def settle(had_it=False):
    """Someone who had this plugin before keeps what they had, and for everyone else it's this computer. Written down,
    so it's decided once."""

    def change(data):
        cfg = data.setdefault("config", {}).setdefault(NAME, {})
        if "source" in cfg:
            return
        if had_it or OLD_KEYS & set(cfg):
            cfg["source"] = cfg.get("scrobblerBackend", "lastfm")
            cfg["activityType"] = LISTENING if cfg.get("useListeningStatus") else PLAYING
            cfg.setdefault("nameFormat", "status-name")
        else:
            cfg["source"] = COMPUTER

    if "source" not in config(NAME):
        settings_store.edit_settings(change)


def settle_at_start():
    had_it = enabled()
    if had_it or OLD_KEYS & set(config(NAME)):
        try:
            settle(had_it)
        except OSError as e:
            log.warning("Music Activity can't save its settings: %s", what(e))


state = {"activity": None, "thread": None, "reader": None}
_assets = Recent(500)  # (application id, URL or name) -> asset id
_failed = Recent(500)  # the same, "caa:<id>" for a cover, or a song looked up -> when it may be asked for again
_covers = Recent(500)  # (artist, title, album) -> a link to its cover, or ""
_shown = Recent(20)  # signature() of what was shown
_cache = {}  # key -> (time, value)
_told = {"why": None}  # the reason last shown, so it's said once
_lock = threading.Lock()
_wake = threading.Event()


def fetch(url):  # tests swap this
    return json.loads(download(url, timeout=TIMEOUT, agent="wyzcord (MusicRichPresence)", limit=MAX_ANSWER))


def enabled():
    return bool(wyzcord_api.hooks["settings"]().get("plugins", {}).get(NAME))


def cached(key, fn):
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL:
        return hit[1]
    value = fn()
    _cache[key] = (time.monotonic(), value)
    return value


def failed(key):
    """A while ago, so it isn't asked for yet."""
    return time.monotonic() < _failed.get(key, 0)


def answered(status):
    """It isn't there, or was refused. Anything else may be over soon."""
    return 200 <= status < 500 and status != 429


def note_failure(key, for_good=True):
    _failed[key] = time.monotonic() + (GONE if for_good else NO_ANSWER)


class KeyRefused(Exception):
    pass


def lastfm_url(path):
    return "https://www.last.fm" + path


def lastfm_track():
    """The track playing now, or None. KeyRefused when the API key is turned down."""
    s = SETTINGS.store
    q = urllib.parse.urlencode(
        {
            "method": "user.getrecenttracks",
            "api_key": s.apiKey.strip(),
            "user": s.username,
            "limit": "1",
            "format": "json",
        }
    )
    try:
        data = fetch("https://ws.audioscrobbler.com/2.0/?" + q)
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read(MAX_ANSWER))
        except FAILURES:
            body = {}
        if e.code == 403 and body.get("error") in (10, 26):  # invalid / suspended key
            raise KeyRefused(body.get("message") or "invalid API key") from e
        return None
    except FAILURES:
        return None
    if data.get("error") in (10, 26):
        raise KeyRefused(data.get("message") or "invalid API key")
    if data.get("error"):
        return None
    tracks = (data.get("recenttracks") or {}).get("track") or []
    t = tracks[0] if isinstance(tracks, list) and tracks else None
    if not t or not (t.get("@attr") or {}).get("nowplaying"):
        return None
    artist = (t.get("artist") or {}).get("#text") or ""
    album = (t.get("album") or {}).get("#text") or ""
    return {
        "name": t.get("name") or "Unknown",
        "album": album,
        "artist": artist or "Unknown",
        "trackURL": t.get("url"),
        "artistURL": lastfm_url("/music/" + urllib.parse.quote(artist, safe="")) if artist else None,
        "albumURL": lastfm_url(
            "/music/{}/{}".format(urllib.parse.quote(artist, safe=""), urllib.parse.quote(album, safe=""))
        ),
        "imageURL": next((i.get("#text") for i in t.get("image") or [] if i.get("size") == "large"), None),
    }


def lb_url(path):
    custom = SETTINGS.store.source == "listenbrainz-compatible"
    return (SETTINGS.store.instanceBaseURL.rstrip("/") if custom else "https://listenbrainz.org") + path


def lb_api(path):
    custom = SETTINGS.store.source == "listenbrainz-compatible"
    return (SETTINGS.store.instanceAPIBaseUrl.rstrip("/") if custom else "https://api.listenbrainz.org") + path


def youtube_thumb(origin):
    vid = youtube_id(origin)
    return f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg" if vid else None


def cover_art(release, group, origin):
    for mbid, path in ((release, "/release/"), (group, "/release-group/")):
        if not mbid or failed("caa:" + mbid):
            continue
        try:
            url = cached(
                "caa:" + mbid,
                lambda url="https://coverartarchive.org" + path + mbid: fetch(url)["images"][0]["thumbnails"]["large"],
            )
            if url:
                return url
        except (*FAILURES, LookupError, TypeError) as e:  # mostly a 404: no cover there
            code = e.code if isinstance(e, urllib.error.HTTPError) else 0 if isinstance(e, OSError) else 200
            note_failure("caa:" + mbid, answered(code))
            continue
        note_failure("caa:" + mbid)
    return youtube_thumb(origin)


def lb_urls(info, track, artist, release_name):
    info = info or {}
    if info.get("recording_mbid"):
        rel, grp = info.get("release_mbid"), info.get("release_group_mbid")
        return {
            "imageURL": cover_art(rel, grp, info.get("origin_url")),
            "trackURL": lb_url("/track/" + info["recording_mbid"]),
            "albumURL": lb_url("/release/" + rel) if rel else lb_url("/release-group/" + grp) if grp else None,
            "artistURL": lb_url("/artist/" + info["artist_mbids"][0]) if info.get("artist_mbids") else None,
        }
    terms = [f'recording:"{track}"', f'artist:"{artist}"']
    if release_name:
        terms.append(f'release:"{release_name}"')
    q = " AND ".join(terms)  # MusicBrainz search (Lucene syntax)
    queries = (["isrc:" + info["isrc"]] if info.get("isrc") else []) + [q]
    for query in queries:

        def lookup(query=query):
            data = fetch("https://musicbrainz.org/ws/2/recording/?fmt=json&limit=1&query=" + urllib.parse.quote(query))
            return (data.get("recordings") or [None])[0]

        try:
            meta = cached("mb:" + query, lookup)
        except FAILURES:
            meta = None
        if not meta:
            continue
        credit = (meta.get("artist-credit") or [{}])[0].get("artist") or {}
        releases = meta.get("releases") or []
        rel = next((r for r in releases if r.get("title") == release_name), releases[0] if releases else {})
        grp = (rel.get("release-group") or {}).get("id")
        return {
            "imageURL": cover_art(rel.get("id"), grp, info.get("origin_url")),
            "trackURL": lb_url("/track/{}/".format(meta.get("id"))),
            "albumURL": lb_url("/release/{}/".format(rel["id"]))
            if rel.get("id")
            else lb_url(f"/release-group/{grp}/")
            if grp
            else None,
            "artistURL": lb_url("/artist/{}/".format(credit["id"])) if credit.get("id") else None,
            "album": info.get("release_name") or rel.get("title") or "Unknown",
        }
    return {"imageURL": youtube_thumb(info.get("origin_url"))} if info.get("origin_url") else {}


def listenbrainz_track():
    s = SETTINGS.store
    try:
        data = fetch(lb_api(f"/1/user/{urllib.parse.quote(s.username)}/playing-now"))
    except FAILURES:
        return None
    listens = (data.get("payload") or {}).get("listens") or []
    d = listens[0] if listens else None
    if not d or not d.get("playing_now") or not d.get("track_metadata"):
        return None
    m = d["track_metadata"]
    info = m.get("additional_info") or {}
    out = {
        "name": m.get("track_name") or "Unknown",
        "artist": m.get("artist_name"),
        "album": m.get("release_name") or "Unknown",
        "serviceName": info.get("music_service_name") or info.get("submission_client"),
    }
    out.update(lb_urls(info, m.get("track_name"), m.get("artist_name"), m.get("release_name")))
    return out


def bare(text):
    """A title or name to compare: no accents, signs, brackets or guests."""
    text = unicodedata.normalize("NFKD", text).casefold()
    short = re.sub(r"[(\[].*?[)\]]|\b(feat|ft)\b.*", " ", text)
    return re.sub(r"[\W_]+", "", short) or re.sub(r"\s+", "", text)


def found_cover(results, p):
    """The cover of this very song, "" if it isn't there: no cover is better than a wrong one."""
    title, artist, album = bare(p["title"]), bare(p["artist"]), bare(p["album"])
    same = []
    for r in results:
        by = bare(str(r.get("artistName") or ""))
        if r.get("artworkUrl100") and bare(str(r.get("trackName") or "")) == title and by:
            if by in artist or artist in by:
                same.append(r)
    same.sort(key=lambda r: not album or bare(str(r.get("collectionName") or "")) != album)
    return re.sub(r"/100x100bb\.", "/512x512bb.", same[0]["artworkUrl100"]) if same else ""


def look_up(p):
    """A link to the song's cover from Apple's search, or ""."""
    key = (p["artist"], p["title"], p["album"])
    if key in _covers or failed(key):
        return _covers.get(key, "")
    query = urllib.parse.urlencode({"term": f"{p['artist']} {p['title']}", "entity": "song", "limit": 25})
    try:
        answer = fetch("https://itunes.apple.com/search?" + query)
        results = [r for r in answer.get("results") or [] if isinstance(r, dict)]
    except (OSError, ValueError, AttributeError) as e:
        log.info("Music Activity: no answer from the cover search (%s)", what(e))
        _failed[key] = time.monotonic() + NO_ANSWER
        return ""
    _covers[key] = found_cover(results, p)
    return _covers[key]


# Where the music sites keep their covers
COVER_HOSTS = (
    "scdn.co",
    "spotifycdn.com",
    "mzstatic.com",
    "googleusercontent.com",
    "ytimg.com",
    "tidal.com",
    "dzcdn.net",
    "qobuz.com",
    "sndcdn.com",
    "media-amazon.com",
)


def public_picture(link):
    """The link if it's a music site's. Discord doesn't get any other, which could be a server at home, nor one with a
    query, which may hold a login."""
    if not ("." + host_of(link)).endswith(tuple("." + h for h in COVER_HOSTS)):
        return ""
    u = urllib.parse.urlsplit(link)
    return "" if u.query or u.username or u.password else link


def cover_link(p):
    link = public_picture(p.get("cover"))
    if not link and app_id() and SETTINGS.store.showAlbumCover and SETTINGS.store.lookUpCovers and p["artist"]:
        return look_up(p)
    return link


# This computer


def listed(player, setting):
    """Is this app in a setting with names?"""
    key = known_app(player["id"])
    for name in filter(None, (n.strip() for n in setting.split(","))):
        if bare(name) in (bare(player["name"]), bare(player["id"])) or (key and known_app(name) == key):
            return True
    return False


def allowed(player):
    s = SETTINGS.store
    if listed(player, s.hiddenPlayers):
        return False
    return player["music"] or (known_app(player["id"]) not in OTHER_APPS and listed(player, s.extraPlayers))


JUMP = 2500  # ms the start may move before it counts as a jump in the song
STUCK = 10_000  # ms; see started()
NEAR_END = 3000  # ms; a song "paused" there is over

now_playing = {"player": None, "start": None, "paused": None}
_last = {"key": None}


def now_ms():
    return int(time.time() * 1000)


def key_of(p):
    return p and (p["id"], p["title"], p["artist"], p["album"])


def position_of(p):
    """Where the song is now, or None."""
    if p["position"] is None:
        return None
    late = now_ms() - p["updated"] if p["playing"] and p.get("updated") else 0
    return p["position"] + max(0, late)


def started(p, before, start):
    """When the song started, in ms. It stays as it was unless the song jumped: every change is sent to Discord."""
    at = position_of(p)
    if at is None or (p["duration"] and at > p["duration"] + JUMP):
        return None
    new = now_ms() - at
    if start is None or key_of(p) != key_of(before) or not before["playing"]:
        return new
    if abs(new - start) < JUMP:
        return start
    if p["position"] == before["position"]:
        # Some apps always say 0. A song that starts over also says 0 again, but long after the last time.
        if not p.get("updated") or not before.get("updated") or p["updated"] - before["updated"] < STUCK:
            return start
    return new


def report(named):
    """Say which apps were found, and tell the user once about each unknown one that plays."""
    lines = [
        f"{p['id']} {'plays' if p['playing'] else 'is paused'}{'' if allowed(p) else ', not shown by your settings'}"
        for p in named
    ]
    tell_log("apps", "%s", "; ".join(sorted(lines)) or "no app plays anything")
    if any(allowed(p) for p in named):
        return
    unknown = (p for p in named if p["playing"] and known_app(p["id"]) not in OTHER_APPS)
    left_out = next((p for p in unknown if not listed(p, SETTINGS.store.hiddenPlayers)), None)
    told = config(NAME).get("told") or []
    if left_out and left_out["name"] not in told:
        save_config(NAME, {**config(NAME), "told": [*told, left_out["name"]]})
        wyzcord_api.notify(
            f"{LABEL} doesn't know {left_out['name']}. If it is a music app, write {left_out['name']} under "
            "Also show in its settings."
        )


def pick(players):
    """The player to show: the one shown before while it plays, else the first that plays, else the paused one."""
    s, before = SETTINGS.store, now_playing["player"]
    named = [music_apps.name_app(p) for p in players]
    report(named)
    good = [p for p in map(tidy, filter(allowed, named)) if p]
    good.sort(key=lambda p: not (before and p["id"] == before["id"]))
    playing = next((p for p in good if p["playing"]), None)
    if playing:
        return playing
    if not s.showPaused or not before:  # an app that opens with an old song hasn't played it
        return None
    paused = next((p for p in good if key_of(p) == key_of(before)), None)
    if not paused or (paused["duration"] and (paused["position"] or 0) > paused["duration"] - NEAR_END):
        return None
    since = now_playing["paused"]
    if since is not None and s.pausedMinutes > 0 and time.monotonic() - since > s.pausedMinutes * 60:
        return None
    return paused


def take_in(players):
    """The song that is playing, in the same words as one from a site, or None. It counts once it was read twice, so
    skipping through a list asks for nothing."""
    p = pick(players)
    key, was = key_of(p), _last["key"]
    _last["key"] = key
    before = now_playing["player"]
    # Some apps change the title first and the artist later, or stop for a moment between two songs, and Discord takes
    # only one update every 15 s.
    if key == key_of(before) or key == was:
        if p is None:
            forget_player()
        else:
            start = started(p, before, now_playing["start"]) if p["playing"] else None
            paused = None if p["playing"] else now_playing["paused"] or time.monotonic()
            now_playing.update(player=p, start=start, paused=paused)
    p, start = now_playing["player"], now_playing["start"]
    if p is None:
        return None
    song = {
        "name": p["title"],
        "artist": p["artist"],
        "album": p["album"] if bare(p["album"]) != bare(p["title"]) else "",
        "serviceName": p["name"],
        "imageURL": cover_link(p),
        "trackURL": p.get("url") if host_of(p.get("url")) in SITES else None,
        "paused": not p["playing"],
    }
    if start is not None:
        song["timestamps"] = {"start": start} | ({"end": start + p["duration"]} if p["duration"] else {})
    return song


def forget_player():
    now_playing.update(player=None, start=None, paused=None)


RETRY = 30  # seconds before the players are opened again after an error


def computer_song():
    """(the song, seconds until the next look)"""
    try:
        reader = state["reader"] = state["reader"] or music_apps.open_reader()
        return take_in(reader.read()), reader.PAUSE
    except OSError as e:
        why = what(e) if e.strerror else str(e) or type(e).__name__  # ours have no private data
        log.warning("Music Activity can't read the players: %s", why)
    close_reader()
    return None, RETRY


def close_reader():
    reader, state["reader"] = state["reader"], None
    if reader:
        reader.close()
    _last["key"] = None
    forget_player()


def app_id():
    text = SETTINGS.store.applicationId.strip()
    return text if re.fullmatch(r"\d{17,20}", text, re.A) else ""


def activity_app():
    return app_id() or "0"  # a song from this computer shows without an application too


TOKEN = re.compile(r"[\w-]{20,}\.[\w-]{4,}\.[\w-]{20,}")  # a bot's password


def refuse_token(value):
    """Whoever has a bot token controls the bot."""
    if TOKEN.search(value):
        SETTINGS.set("applicationId", "")
        wyzcord_api.notify(
            f"That was a bot token, so it wasn't saved. {LABEL} needs the Application ID, a number under "
            "General Information at discord.com/developers."
        )


def asset(key):
    """Blocks: poll thread only."""
    app = app_id()
    k = (app, key)
    if k in _assets or failed(k):
        return _assets.get(k)
    value = None
    if re.match(r"^https?://", key):
        status, data = api("POST", f"/applications/{app}/external-assets", {"urls": [key]})
        if status == 200 and isinstance(data, list) and data and data[0].get("external_asset_path"):
            value = "mp:" + data[0]["external_asset_path"]
    else:
        status, data = api("GET", f"/oauth2/applications/{app}/assets")
        if status == 200 and isinstance(data, list):
            value = next((str(a["id"]) for a in data if isinstance(a, dict) and a.get("name") == key), None)
    if value:
        _assets[k] = value
    else:
        note_failure(k, answered(status))
        tell_log("cover", "Discord didn't take a picture (%s)", status or "no answer")
    return value


# the others use the statusName setting
NAME_FORMATS = {
    "service-name": "{service}",
    "artist-first": "{artist} - {title}",
    "song-first": "{title} - {artist}",
    "artist": "{artist}",
    "song": "{title}",
    "album": "{album}",
}
MEMBER_LIST = {"off": 0, "artist": 1, "track": 2}  # Discord's status_display_type
PAUSED = " (paused)"
TEXT_MAX = 128  # Discord's limit for an activity's texts


def styled(text):
    style = SETTINGS.store.textStyle
    text = text or ""
    text = text.lower() if style == "lower" else text.upper() if style == "upper" else text
    return text if len(text) <= TEXT_MAX else text[: TEXT_MAX - 1].rstrip() + "\u2026"


def dressed(t):
    """The song with the texts as the settings want them."""
    s = SETTINGS.store
    return t | {
        "name": styled(t["name"]),
        "artist": styled(t.get("artist")) if s.showArtist else "",
        "album": styled(t.get("album")) if s.showAlbum else "",
    }


def words_of(t):
    """What the {words} of a name stand for."""
    keys = {"title": "name", "artist": "artist", "album": "album", "service": "serviceName"}
    return {word: t.get(key) or "" for word, key in keys.items()}


def status_name(t):
    s = SETTINGS.store
    words = words_of(t)

    def fill(template):
        return re.sub(r"\{(title|artist|album|service)\}", lambda m: words[m[1]], template)

    template = NAME_FORMATS.get(s.nameFormat)
    # a format with a part this track doesn't have would read " - Song"
    if template and all(words[w] for w in re.findall(r"\w+", template)):
        return fill(template)
    return fill(s.statusName).strip() or SETTINGS.defs["statusName"]["default"]


SITE_NAMES = {"lastfm": "Last.fm", "listenbrainz": "ListenBrainz", "listenbrainz-compatible": "ListenBrainz"}


def artwork(t):
    """ "<service>-large", "<service>-small" and "placeholder" are names of pictures the user uploads to their
    application."""
    s = SETTINGS.store
    title = SITE_NAMES.get(s.source)  # None: this computer, which has no logo
    logo = title and title.lower().replace(".", "")
    cover = t.get("imageURL")
    if not s.showAlbumCover or not cover or LASTFM_NO_ART in cover:
        cover = "placeholder" if s.missingArt == "placeholder" else logo and logo + "-large"
    if not cover or not app_id():
        return {}
    pics = {"large_image": asset(cover), "large_text": t.get("album")}
    if s.clickableLinks and t.get("album"):
        pics["large_url"] = t.get("albumURL")
    if s.showLogo and logo and cover != logo + "-large":
        pics |= {"small_image": asset(logo + "-small"), "small_text": title}
    return filled(pics)


def filled(d):
    """Without empty values (0 is a value)."""
    return {k: v for k, v in d.items() if v or v == 0}


def build_activity(t):
    s = SETTINGS.store
    t = dressed(t)
    second = t["artist"]
    if t.get("paused"):  # without it, a paused song looks like one that plays
        second = second[: TEXT_MAX - len(PAUSED)] + PAUSED if second else "Paused"
    shown = MEMBER_LIST[s.statusDisplayType]
    activity = {
        "type": s.activityType,
        "application_id": activity_app(),
        "flags": 1 << 0,
        "name": status_name(t)[:TEXT_MAX],
        "details": t["name"],
        "state": second,
        "status_display_type": MEMBER_LIST["track"] if shown == MEMBER_LIST["artist"] and not t["artist"] else shown,
        "assets": artwork(t),
    }
    if s.clickableLinks:
        activity |= {"details_url": t.get("trackURL"), "state_url": t.get("artistURL") if t["artist"] else None}
    if s.showProgress:
        activity["timestamps"] = t.get("timestamps")
    if s.shareUsername and s.source != COMPUTER:
        site = lastfm_url if s.source == "lastfm" else lb_url
        profile = site("/user/" + urllib.parse.quote(s.username, safe=""))
        activity |= {"buttons": [f"My scrobbles on {SITE_NAMES[s.source]}"], "metadata": {"button_urls": [profile]}}
    return filled(activity)


def missing():
    """Which setting a site still needs from the user, or None."""
    s = SETTINGS.store
    if not s.applicationId.strip():
        return "no Discord application ID in its settings yet, which also say how to get one"
    if not app_id():
        return "Discord application ID in its settings should be the number Discord shows as Application ID"
    if not s.username:
        return "no Username in its settings yet"
    if s.source == "lastfm" and not s.apiKey.strip():
        return "no Last.fm API key in its settings yet, which also say how to get one"
    if s.source == "listenbrainz-compatible" and not (s.instanceAPIBaseUrl and s.instanceBaseURL):
        return "Own server and Own server's API in its settings both need an address"
    return None


def tell(why):
    """Once; quiet again until it changes."""
    if why and why != _told["why"]:
        wyzcord_api.notify(f"{LABEL} is idle: {why}.")
    _told["why"] = why


def site_song():
    """The song a site says you're playing, or None."""
    why, song = missing(), None
    if not why:
        try:
            song = lastfm_track() if SETTINGS.store.source == "lastfm" else listenbrainz_track()
        except KeyRefused as e:
            why = f"Last.fm refused the API key ({e})"
    tell(why)
    return song


class Mine:
    """What one of your accounts does."""

    def __init__(self):
        self.status = None
        self.others = []  # activities on its other devices


def private():
    """You don't want anyone to see what you're doing."""
    status = connection_data(Mine).status
    if status == "unknown":  # Phoenix signs in with it
        status = clock.saved_status()
    return status == "invisible" or not clock.sharing_activity()


def may_show():
    """Only the account on the screen."""
    return in_front() is True and not private()


def anyone_may_show():
    for connection in logins.open_connections():
        with logins.from_connection(connection):
            if may_show():
                return True
    return False


def tick():
    """Sends the presence again only if the activity changed. Returns the seconds until the next look."""
    settle()
    song, pause = None, NOT_NOW
    on_computer, wanted = SETTINGS.store.source == COMPUTER, anyone_may_show()
    if not (on_computer and wanted):
        close_reader()
    if wanted:
        song, pause = computer_song() if on_computer else (site_song(), INTERVAL)
    activity = build_activity(song) if song else None
    if activity:
        _shown[signature(activity)] = True
    old, state["activity"] = state["activity"], activity
    if activity != old:
        resend_presence()
    return pause


def loop():
    said = False
    while True:
        _wake.clear()
        with _lock:
            if not enabled():
                state["thread"] = state["activity"] = None
                break
        try:
            pause, said = tick(), False
        except Exception:
            if not said:  # once, not each time
                log.exception("Music Activity couldn't update the activity")
            pause, said = RETRY, True
        _wake.wait(pause)
    close_reader()


def ensure_thread():
    with _lock:
        if state["thread"] is None:
            state["thread"] = threading.Thread(target=loop, daemon=True, name="wyzcord-music")
            state["thread"].start()


def signature(a):
    return a.get("name"), a.get("type"), a.get("details")


def ours(a):
    """Also when it comes back from Discord. Its own Spotify activity can read the same, but has a party."""
    app = app_id()  # without one it's "0", which CustomRPC sends too
    return (bool(app) and a.get("application_id") == app) or (not a.get("party") and signature(a) in _shown)


def hidden(own):
    """Does another activity of yours keep this one away?"""
    s = SETTINGS.store
    acts = [a for a in [*own, *connection_data(Mine).others] if isinstance(a, dict) and not ours(a)]
    if s.hideWithActivity and any(a.get("type") != CUSTOM for a in acts):
        return True
    if not s.hideWithSpotify:
        return False
    if s.source != COMPUTER:
        return any(a.get("type") == LISTENING for a in acts)
    player = now_playing["player"]
    spotify = any(str((a.get("party") or {}).get("id") or "").startswith("spotify:") for a in acts)
    return bool(player) and player["name"] == "Spotify" and spotify


def on_switch(on):
    _failed.clear()  # you may have just uploaded the missing picture
    if on:
        settle()
        ensure_thread()
    _wake.set()


def on_dispatch(event, data):
    if event not in EVENTS:
        return False
    ensure_thread()
    sessions = data.get("sessions") if event == "READY" else data
    here = connection_data(Mine)
    before, here.others = here.others, []
    for s in sessions if isinstance(sessions, list) else []:
        theirs = s.get("activities") if isinstance(s, dict) else None
        here.others += theirs if isinstance(theirs, list) else []
    if state["activity"] and here.others != before:
        resend_presence()  # hidden() may say something else now
    return False


def on_send(op, d):
    p = presence_of(op, d)
    if p is None:
        return False
    ensure_thread()
    connection_data(Mine).status = p.get("status")
    acts = p.get("activities")
    if not isinstance(acts, list):
        acts = p["activities"] = []
    others = [a for a in acts if not isinstance(a, dict) or not ours(a)]
    had = len(others) < len(acts)
    acts[:] = others
    a = state["activity"]
    if in_front() is not True:
        return had
    if a is None or private():
        tell_log("status", "nothing to show in your status")
        return had
    if hidden(acts):
        tell_log("status", "not in your status: another activity shows")
        return had
    tell_log("status", "in your status")
    acts.append(dict(a))
    return True


settle_at_start()
