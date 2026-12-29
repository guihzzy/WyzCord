# SPDX-License-Identifier: GPL-3.0-or-later
"""MusicRichPresence with this computer's players -> one activity in the sent presence. No network and no real player."""

import pathlib
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from parity_common import P, dispatch, notes, set_setting, turn_on  # noqa: E402

import wyzcord  # noqa: E402
import wyzcord_api

N = "MusicRichPresence"
APP = "222333444555666777"
m = P[N]
real_ensure = m.ensure_thread
m.ensure_thread = lambda: None  # the tests bring the players themselves
# connected, with nothing known about it
m.logins = SimpleNamespace(open_connections=lambda: [None], from_connection=m.logins.from_connection)
resent, asked, fetched, logged = [], [], [], []
m.music_apps.log = SimpleNamespace(info=lambda text, *args: logged.append(text % args))
wyzcord_api.hooks["resend_presence"] = lambda: resent.append(1)


def fake_api(method, path, body=None):
    asked.append((method, path, body))
    return 200, [{"external_asset_path": "external/" + body["urls"][0].rsplit("/", 1)[-1]}]


def fake_fetch(url):
    fetched.append(url)
    return {"results": RESULTS}


RESULTS = [
    {"trackName": "Song", "artistName": "Somebody Else", "artworkUrl100": "https://a.example/wrong/100x100bb.jpg"},
    {
        "trackName": "Song (Live)",
        "artistName": "Band",
        "collectionName": "Hits",
        "artworkUrl100": "https://a.example/h",
    },
    {
        "trackName": "Sóng",
        "artistName": "Band",
        "collectionName": "LP",
        "artworkUrl100": "https://a.example/lp/100x100bb.jpg",
    },
]
m.api, m.fetch = fake_api, fake_fetch


def player(**changes):
    p = {
        "id": "spotify",
        "name": "",
        "playing": True,
        "title": "Song",
        "artist": "Band",
        "album": "LP",
        "position": 30_000,
        "duration": 200_000,
        "updated": None,
        "cover": "https://i.scdn.co/image/abc",
        "url": "https://open.spotify.com/track/1",
    }
    return dict(p, **changes)


class Reader:
    PAUSE = 2
    players = []
    closed = 0

    def read(self):
        return self.players

    def close(self):
        Reader.closed += 1


m.music_apps.open_reader = Reader


def look(*players):
    Reader.players = list(players)
    return m.tick()


def play(*players):
    """Two looks at the same players, as it takes to show them."""
    look(*players)
    look(*players)
    return m.state["activity"]


def fresh(**settings):
    turn_on(N)
    wyzcord_api.save_config(N, {"source": "computer"})
    sent_with()
    play()
    for key, value in settings.items():
        set_setting(N, key, value)
    m._failed.clear()
    m._covers.clear()
    m.music_apps._said.clear()
    for calls in (resent, asked, fetched):
        calls.clear()


def sent_with(*own):
    pres = {"status": "online", "activities": list(own)}
    wyzcord.apply_send(3, pres)
    return pres["activities"]


def test_activity():
    fresh(applicationId=APP)
    look(player())
    assert m.state["activity"] is None and not resent and not asked, "one read isn't enough"
    look(player())
    a = m.state["activity"]
    assert (a["type"], a["name"], a["details"], a["state"]) == (2, "Spotify", "Song", "Band")
    assert a["application_id"] == APP and a["status_display_type"] == 1
    assert a["assets"] == {"large_image": "mp:external/abc", "large_text": "LP"}
    assert a["details_url"] == "https://open.spotify.com/track/1"
    assert a["timestamps"]["end"] - a["timestamps"]["start"] == 200_000
    assert abs(a["timestamps"]["start"] - (time.time() * 1000 - 30_000)) < 1000
    for _ in range(3):
        look(player(position=30_100))
    assert len(resent) == 1 and len(asked) == 1, "the same song is sent and its cover asked for once"
    custom = {"type": 4, "name": "Custom Status"}
    assert sent_with(custom) == [custom, a]
    look()
    assert m.state["activity"] == a, "a moment without a song, as between two"
    look()
    assert m.state["activity"] is None and sent_with(custom) == [custom]


def test_without_an_application():
    fresh(lookUpCovers=True)
    a = play(player())
    assert a["application_id"] == "0" and "assets" not in a and not asked and not fetched
    set_setting(N, "applicationId", "my app")
    play(player())
    assert not asked


def test_settings():
    fresh(statusDisplayType="track", nameFormat="artist", activityType=3, textStyle="upper", showProgress=False)
    a = play(player())
    assert (a["name"], a["details"], a["type"], a["status_display_type"]) == ("BAND", "SONG", 3, 2)
    assert "timestamps" not in a
    fresh(showArtist=False, clickableLinks=False)
    a = play(player())
    assert "state" not in a and "details_url" not in a and a["status_display_type"] == 2
    fresh(applicationId=APP)
    a = play(player(album="song", url="http://192.168.0.2/private"))
    assert "details_url" not in a and "large_text" not in a["assets"]
    assert len(play(player(title="y" * 300))["details"]) == 128


def test_which_app():
    fresh()
    film = player(id="vlc", url="")
    assert play(film) is None and play(player(id="chrome.exe", url="https://www.youtube.com/watch?v=1")) is None
    assert play(player(id="firefox.instance1", url="https://music.youtube.com/watch?v=1"))["name"] == "YouTube Music"
    set_setting(N, "extraPlayers", "mpv, vlc, chrome, new")
    assert play(film) is None and play(player(id="chrome.exe", url="")) is None, "never, also when named"
    new = player(id="new.exe", url="")
    assert play(new)["name"] == "new"
    set_setting(N, "hiddenPlayers", "New, spotify")
    assert play(new) is None and play(player()) is None
    # the one shown stays while it plays
    fresh()
    tidal = player(id="tidal", url="")
    play(tidal)
    assert play(player(), tidal)["name"] == "TIDAL"
    assert play(player(), dict(tidal, playing=False))["name"] == "Spotify"


def test_says_why_nothing_shows():
    fresh()
    logged.clear()
    film = player(id="OperaSoftware.OperaGXWebBrowser.1", url="", title="Private Film")
    new = player(id="My.Player.exe", url="")
    n = len(notes)
    play(film)
    assert len(notes) == n, "browsers are left alone"
    for _ in range(3):
        play(film, new)
    assert len(notes) == n + 1 and "write My Player under Also show" in notes[-1], "told once"
    assert any("OperaGX" in line and "not shown" in line for line in logged), logged
    play(player(), film)
    sent_with()
    assert "in your status" in logged[-1] and not any("Film" in x or "Song" in x for x in logged), "no songs"


def test_a_bot_token_is_refused():
    fresh()
    n = len(notes)
    token = "x" * 26 + "." + "y" * 6 + "." + "z" * 38
    m.SETTINGS.set("applicationId", token)
    assert m.SETTINGS.store.applicationId == "" and len(notes) == n + 1 and "bot token" in notes[-1]
    assert token not in str(wyzcord_api.config(N))


def test_what_apps_get_wrong():
    fresh()
    assert play(player(title="Advertisement")) is None and play(player(title=" ")) is None
    assert play(player(title="Spotify", artist="")) is None
    play(player(id="AppleMusicWin", artist="Band — Song - Single", album="", url=""))
    p = m.now_playing["player"]
    assert (p["artist"], p["album"]) == ("Band", "Song")


def test_position():
    now = m.now_ms()
    p = m.music_apps.name_app(player())
    start = m.started(p, None, None)
    assert abs(start - (now - 30_000)) < 500
    assert m.started(dict(p, position=31_000), p, start) == start, "about where it should be"
    assert m.started(dict(p, position=90_000), p, start) < start - 50_000, "a jump"
    assert m.started(dict(p, position=30_000), p, start - 60_000) == start - 60_000, "stuck"
    assert m.started(dict(p, position=None), p, start) is None
    # Windows says when the position was right
    old = dict(p, position=0, updated=now - 40_000)
    assert abs(m.position_of(old) - 40_000) < 500
    assert abs(m.position_of(dict(old, playing=False))) == 0
    again = dict(p, position=0, updated=now)
    assert m.started(again, old, now - 40_000) >= now - 500, "the song started over"
    assert m.started(again, dict(old, updated=now - 2000), now - 40_000) == now - 40_000, "an app that always says 0"


def test_paused():
    quiet = player(playing=False)
    fresh()
    play(player())
    assert play(quiet) is None, "off by default"
    fresh(showPaused=True)
    assert play(quiet) is None, "it never played"
    play(player())
    a = play(quiet)
    assert a["state"] == "Band (paused)" and "timestamps" not in a
    m.now_playing["paused"] -= 11 * 60
    assert play(quiet) is None, "after pausedMinutes"
    play(player())
    assert play(player(playing=False, position=199_000)) is None, "over, not paused"


def test_other_plugins_activity_stays():
    """CustomRPC's has the application "0" too when it has none of its own."""
    fresh()
    theirs = {"application_id": "0", "name": "Mine", "type": 0}
    assert not m.ours(theirs)
    a = play(player())
    assert m.ours(a) and not m.ours(theirs)


def test_not_connected():
    fresh()
    connected, m.logins.open_connections = m.logins.open_connections, list
    try:
        assert play(player()) is None, "nobody could see it"
    finally:
        m.logins.open_connections = connected


def test_covers():
    fresh(applicationId=APP)
    for link in ("file:///tmp/a.png", "http://a.example/x", "https://192.168.1.2/x", "https://nas.local/x"):
        assert not m.public_picture(link), link
    for link in ("https://music.myname.example/1.jpg", "https://notscdn.co/1.jpg", "https://i.scdn.co/image/1?token=1"):
        assert not m.public_picture(link), link
    assert m.public_picture("https://i.scdn.co/image/1") == "https://i.scdn.co/image/1"
    assert "assets" not in play(player(cover="file:///tmp/a.png")) and not fetched, "nothing is looked up unasked"
    set_setting(N, "lookUpCovers", True)
    a = play(player(cover="file:///tmp/a.png"))
    assert asked[-1][2] == {"urls": ["https://a.example/lp/512x512bb.jpg"]} and "assets" in a, "the right album"
    play()
    play(player(cover=""))
    assert len(fetched) == 1, "looked up once"
    assert "assets" not in play(player(title="Unknown", cover=""))
    # no answer: not again right away, and the song shows without its cover
    m.fetch = lambda url: fetched.append(url) or (_ for _ in ()).throw(OSError("offline"))
    try:
        n = len(fetched)
        play(player(title="Other", cover=""))
        look(player(title="Other", cover=""))
        assert len(fetched) == n + 1 and m.state["activity"]["details"] == "Other"
    finally:
        m.fetch = fake_fetch
    m.api = lambda *a: asked.append(a) or (429, {"retry_after": 5})
    try:
        n = len(asked)
        play(player(title="Third", cover="https://i.scdn.co/image/new"))
        look(player(title="Third", cover="https://i.scdn.co/image/new"))
        assert len(asked) == n + 1
    finally:
        m.api = fake_api


def test_other_activities():
    fresh()
    a = play(player())
    spotify = {"type": 2, "name": "Spotify", "details": "Song", "party": {"id": "spotify:42"}}
    assert sent_with(spotify) == [spotify], "Discord shows Spotify itself"
    dispatch("SESSIONS_REPLACE", [{"activities": [dict(a)]}])
    assert sent_with() == [a], "our own activity, back from Discord"
    dispatch("SESSIONS_REPLACE", [{"activities": [spotify]}])
    assert sent_with() == []
    set_setting(N, "hideWithSpotify", False)
    assert sent_with() == [a]
    dispatch("SESSIONS_REPLACE", [])
    game = {"type": 0, "name": "Game"}
    assert sent_with(game) == [game, a]
    set_setting(N, "hideWithActivity", True)
    assert sent_with(game) == [game]


def test_from_connecting():
    """Phoenix signs in with "unknown", and Discord takes the status you picked."""
    fresh()
    play(player())
    d = {"presence": {"status": "unknown", "activities": []}}
    for saved, shows in ((None, True), ("dnd", True), ("invisible", False)):
        m.clock._yours()["status"] = saved
        d["presence"]["activities"] = []
        wyzcord.apply_send(2, d)
        assert d["presence"]["status"] == "unknown" and bool(d["presence"]["activities"]) == shows, saved
    m.clock._yours()["status"] = None


def test_private():
    fresh()
    play(player())
    opened, m.state["reader"] = m.state["reader"], None
    p = {"status": "invisible", "activities": []}
    wyzcord.apply_send(3, p)
    m.music_apps.open_reader = None  # reading now fails
    try:
        assert look(player()) == m.NOT_NOW and p["activities"] == [] and m.state["activity"] is None
        p["status"] = "online"
        wyzcord.apply_send(3, p)
        m.clock._yours()["sharing"] = False
        look(player())
        assert sent_with() == [] and m.state["activity"] is None
    finally:
        m.music_apps.open_reader = Reader
        m.clock._yours()["sharing"] = True
    assert opened and play(player())


def test_what_was_saved_before():
    """Nobody who had this plugin has to do anything."""
    old = {"username": "sam", "apiKey": "k", "applicationId": APP}

    def after(cfg, on):
        turn_on(*[N] * on)
        wyzcord_api.save_config(N, dict(cfg))
        m.settle_at_start()
        if not on:
            m.on_switch(True)
        s = m.SETTINGS.store
        return s.source, s.activityType, s.nameFormat

    for on in (True, False):
        assert after(old, on) == ("lastfm", 0, "status-name"), on
        assert after(dict(old, scrobblerBackend="listenbrainz", useListeningStatus=True, nameFormat="song"), on) == (
            "listenbrainz",
            2,
            "song",
        )
    assert wyzcord_api.config(N)["username"] == "sam" and wyzcord_api.config(N)["scrobblerBackend"] == "listenbrainz"
    assert after({}, True)[0] == "lastfm", "it was on"
    assert after({}, False) == ("computer", 2, "service-name"), "new"
    m.settle_at_start()
    assert m.SETTINGS.store.source == "computer", "also after the next start"


def test_an_error():
    fresh()
    play(player())
    said = []
    m.log = SimpleNamespace(warning=lambda text, *args: said.append(text % args))
    Reader.read = lambda self: (_ for _ in ()).throw(OSError("The session bus is gone"))
    try:
        n = Reader.closed
        assert look() == m.RETRY and m.state["reader"] is None and Reader.closed == n + 1
        assert said == ["Music Activity can't read the players: The session bus is gone"]
    finally:
        Reader.read = lambda self: self.players
    assert play(player())


def test_thread():
    fresh()
    Reader.players = [player()]
    Reader.PAUSE = 0.01
    m.ensure_thread = real_ensure
    try:
        m.on_switch(True)
        until(lambda: m.state["activity"])
        turn_on()
        m.on_switch(False)
        until(lambda: m.state["thread"] is None and m.state["reader"] is None)
        assert m.state["activity"] is None and sent_with() == []
    finally:
        m.ensure_thread = lambda: None
        Reader.PAUSE = 2


def until(true):
    end = time.monotonic() + 5
    while not true():
        assert time.monotonic() < end
        time.sleep(0.01)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("MusicRichPresence, this computer ok")
