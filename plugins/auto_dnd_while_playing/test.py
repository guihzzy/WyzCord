# SPDX-License-Identifier: GPL-3.0-or-later
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from mitmproxy.test import tflow

from parity_common import ME, P, dispatch, sent, set_setting, turn_on

import account
import gateway
import logins
import wyzcord
import wyzcord_api
import plugin_commands
import plugin_switch
import presence

N = "AutoDndWhilePlaying"


def phoenix(status, *names, kind=0):
    """The status others see when Phoenix sends this."""
    d = {"status": status, "since": 0, "afk": False, "activities": [{"name": n, "type": kind} for n in names]}
    wyzcord.apply_send(3, d)
    return d["status"]


def rows():
    return {
        r[4]: r for r in plugin_commands.plugin_setting_rows() if r[0] == N and (r[1] == "seen" or r[1][:4] == "app:")
    }


def test_parity_auto_dnd_while_playing():
    pl = P[N]
    turn_on(N)

    d = pl.SETTINGS.defs["statusToSet"]
    assert d["type"] == "select" and d["default"] == "dnd" and d["description"] == "Your status while a game runs"
    assert d["options"] == [
        ("online", "Online"),
        ("idle", "Idle"),
        ("dnd", "DND (no notifications)"),
        ("invisible", "Invisible"),
    ]
    assert pl.SETTINGS.store.statusToSet == "dnd"

    GAME = {"name": "Minecraft", "type": 0}
    SONG = {"name": "Spotify", "type": 2}

    def phoenix(status, acts=(GAME,), op=3):
        p = {"status": status, "since": 0, "afk": False, "activities": list(acts)}
        d = {"token": "x", "presence": p} if op == 2 else p
        wyzcord.apply_send(op, d)
        return p["status"]

    assert phoenix("online") == "dnd"
    assert phoenix("idle") == "dnd"
    assert phoenix("dnd") == "dnd"
    assert phoenix("invisible") == "invisible"
    assert phoenix("online", op=2) == "dnd", "identify's first presence too"
    assert phoenix("online", acts=[SONG]) == "online"
    assert phoenix("idle", acts=[]) == "idle"

    set_setting(N, "statusToSet", "Idle")
    assert pl.SETTINGS.store.statusToSet == "idle"
    assert phoenix("online") == "idle" and phoenix("dnd") == "idle" and phoenix("invisible") == "invisible"
    set_setting(N, "statusToSet", "invisible")
    assert phoenix("online") == "invisible" and phoenix("dnd") == "invisible"
    set_setting(N, "statusToSet", "online")
    assert phoenix("dnd") == "online" and phoenix("idle") == "online" and phoenix("invisible") == "invisible"

    turn_on()
    assert phoenix("online") == "online", "off: unchanged"
    print("AutoDndWhilePlaying parity ok")


def test_only_these():
    turn_on(N)
    assert phoenix("online", "Minecraft") == "dnd", "empty: every game"
    set_setting(N, "games", " minecraft ,Rainbow Six Siege, cs2.exe,, Warhammer 40,000: Space Marine 2")
    for name in (
        "Minecraft", "MINECRAFT", "Rainbow Six\u00ae  Siege", "CS2", "cs2.exe", "Warhammer 40,000: Space Marine 2",
    ):  # fmt: skip
        assert phoenix("online", name) == "dnd", name
    for name in ("Celeste", "Minecraft 2", "Mine", "Space Marine 2", "", ","):
        assert phoenix("online", name) == "online", name

    set_setting(N, "games", " , ")
    assert phoenix("online", "Celeste") == "dnd", "only commas: empty"
    set_setting(N, "games", "")
    assert phoenix("online", "Spotify", kind=2) == "online", "music is no game"
    set_setting(N, "games", "spotify")
    assert phoenix("online", "Spotify", kind=2) == "dnd", "unless you chose it"
    assert phoenix("online", "Spotify", kind=4) == "online", "a custom status is no app"


def test_two_games_and_their_end():
    turn_on(N)
    set_setting(N, "games", "Minecraft")
    assert phoenix("online", "Celeste") == "online"
    assert phoenix("online", "Celeste", "Minecraft") == phoenix("online", "Minecraft", "Celeste") == "dnd"
    assert phoenix("online", "Celeste") == "online", "the listed one closed, the other still runs"
    assert phoenix("online", "Minecraft") == "dnd"
    assert phoenix("online") == "online"


def test_status_changed_by_hand():
    """Phoenix always sends the status you picked, so there is nothing to put back wrongly."""
    turn_on(N)
    set_setting(N, "games", "Minecraft")
    assert phoenix("online", "Minecraft") == "dnd"
    assert phoenix("idle", "Minecraft") == "dnd", "picked during the game"
    assert phoenix("idle") == "idle", "and there after it"
    assert phoenix("invisible", "Minecraft") == "invisible" and phoenix("invisible") == "invisible"
    assert phoenix("dnd", "Minecraft") == "dnd" and phoenix("dnd") == "dnd", "your own Do Not Disturb stays"
    assert phoenix("idle", "Celeste") == "idle"


def test_seen_lately():
    resends = []
    before, wyzcord_api.hooks["resend_presence"] = wyzcord_api.hooks["resend_presence"], lambda: resends.append(1)
    pl = P[N]
    try:
        turn_on(N)
        assert list(rows()) == ["Games and apps seen lately"]
        assert rows()["Games and apps seen lately"][5].startswith("Play something")
        phoenix("invisible", "Celeste")
        phoenix("online", "Warhammer 40,000: Space Marine 2", "Celeste")
        assert list(rows())[1:] == ["Warhammer 40,000: Space Marine 2", "Celeste"]
        assert all(r[2:4] == ("bool", False) for r in list(rows().values())[1:]), "none on: every game"

        def switch(name, on):
            plugin_commands.set_plugin_setting(N, f"app:{name}", "1" if on else "0")

        switch("Warhammer 40,000: Space Marine 2", True)
        assert len(resends) == 1, "it applies at once"
        assert pl.SETTINGS.store.games == "Warhammer 40,000: Space Marine 2"
        assert phoenix("online", "Celeste") == "online"
        assert phoenix("online", "Warhammer 40,000: Space Marine 2") == "dnd"
        set_setting(N, "games", "Tetris, celeste, " + pl.SETTINGS.store.games)
        assert rows()["Celeste"][3] is True, "typed names show as switched on"
        switch("Warhammer 40,000: Space Marine 2", False)
        assert pl.SETTINGS.store.games == "Tetris, celeste"
        switch("Celeste", False)
        switch("Celeste", False)
        assert pl.SETTINGS.store.games == "Tetris" and rows()["Celeste"][3] is False
        switch("Celeste", True)
        switch("Celeste", True)
        assert pl.SETTINGS.store.games == "Tetris, Celeste"

        for n in range(40):
            phoenix("online", f"Game {n}")
        assert len(wyzcord_api.config(N)["seen"]) == 15 and "Game 39" in rows() and "Celeste" not in rows()
        assert phoenix("online", "Celeste") == "dnd", "still chosen"
    finally:
        wyzcord_api.hooks["resend_presence"] = before


def test_settings_cant_be_saved():
    turn_on(N)
    pl = P[N]
    save = pl.save_config

    def busy(*_args):
        raise PermissionError(13, "in use")

    pl.save_config = busy
    try:
        assert phoenix("online", "Celeste") == "dnd"
    finally:
        pl.save_config = save


SILENT = 1 << 12
_ids = iter(range(1000, 10**6))


def message(cid="50", author="7", **more):
    """The flags Phoenix gets with it, and the message."""
    m = {"id": str(next(_ids)), "channel_id": cid, "author": {"id": author, "username": "bob"}, "content": "hi"}
    m |= {"flags": 0, "mentions": [], "mention_roles": [], "attachments": [], **more}
    dispatch("MESSAGE_CREATE", m)
    return m["flags"], m


def flags_back():
    """[(message id, flags)] of the updates that go to Phoenix."""
    n = len(sent)
    P[N].flags_back()
    return [(d["id"], d["flags"]) for e, d in sent[n:] if e == "MESSAGE_UPDATE"]


def ready(**more):
    server = {"id": "9", "properties": {"name": "Nine", "default_message_notifications": 1}, "roles": []}
    server["channels"] = [{"id": str(i), "type": 0, "name": f"c{i}", "parent_id": "80"} for i in range(90, 95)]
    dispatch("READY", {"user": {"id": ME, "username": "me"}, "guilds": [server], **more})


def test_no_pings():
    turn_on(N)
    ready()
    phoenix("online")
    assert message()[0] == 0, "no game"
    assert phoenix("online", "Minecraft") == "dnd"
    dm, group = message(), message("60", guild_id=None)
    assert dm[0] == group[0] == SILENT and dm[1]["content"] == "hi"
    n = len(sent)
    P[N].flags_back()
    assert sent[n:] == [
        ("MESSAGE_UPDATE", {"id": m["id"], "channel_id": m["channel_id"], "flags": 0}) for _, m in (dm, group)
    ], "only the flags: an edit in between must stay"
    assert flags_back() == []

    assert message(flags=4)[0] == 4 | SILENT and flags_back()[0][1] == 4
    assert message(flags=SILENT)[0] == SILENT and flags_back() == [], "@silent keeps its bell"
    assert message(author=ME)[0] == 0 and flags_back() == [], "yours never pings"

    # Discord's own news wins
    _, m = message()
    dispatch("MESSAGE_UPDATE", {"id": m["id"], "channel_id": "50", "flags": 4})
    _, gone = message()
    dispatch("MESSAGE_DELETE", {"id": gone["id"], "channel_id": "50"})
    assert flags_back() == []

    for change in (
        lambda: phoenix("online"),
        lambda: phoenix("invisible", "Minecraft"),
        lambda: phoenix("dnd", "Minecraft"),  # your own: Phoenix keeps quiet itself
        lambda: (set_setting(N, "statusToSet", "idle"), phoenix("online", "Minecraft")),
        lambda: (set_setting(N, "games", "Celeste"), phoenix("online", "Minecraft")),
        lambda: P[N].on_switch(False),
    ):
        turn_on(N)
        assert phoenix("online", "Minecraft", "Celeste") == "dnd" and message()[0] == SILENT
        assert phoenix("idle", "Minecraft") == "dnd" and message()[0] == SILENT, "one of two games closed"
        change()
        assert message()[0] == 0
    P[N].flags_back()


def test_applies_at_once():
    """Also in the 15 seconds in which Discord may not be told yet."""
    turn_on(N)
    connected = gateway.injector.GATEWAYS
    before = wyzcord_api.hooks["resend_presence"]
    wyzcord_api.hooks["resend_presence"] = presence.resend_presence
    flow = tflow.twebsocketflow()
    flow.metadata["wyzcord_seq"] = 1
    gateway.injector.GATEWAYS = {flow}
    connection = logins.signs_in(flow, "login")

    def here():
        with logins.from_connection(connection):
            return message()[0]

    try:
        d = {"status": "online", "since": 0, "afk": False, "activities": [{"name": "Minecraft", "type": 0}]}
        presence.from_phoenix(connection, d)
        with logins.from_connection(connection):
            presence.apply_send(3, d)
        presence.sent(connection, d)
        assert here() == SILENT
        P[N].SETTINGS.set("games", "Celeste")
        assert here() == 0
        P[N].SETTINGS.set("games", "")
        assert here() == SILENT
        plugin_switch.set_plugin(N, False)
        assert here() == 0
        plugin_switch.set_plugin(N, True)
        assert here() == SILENT, "switched on during a game"
    finally:
        gateway.injector.GATEWAYS = connected
        wyzcord_api.hooks["resend_presence"] = before
        connection["timer"] and connection["timer"].cancel()
        connection.update(flow=None, timer=None)
        phoenix("online")
        P[N].flags_back()


def test_two_accounts():
    """A game in one Discord leaves the other one alone."""
    turn_on(N)
    other = "43"
    connections = []
    for uid in (ME, other):
        connections.append(logins._new(f"login {uid}") | {"account": uid})
        logins.sessions[uid] = connections[-1]
        with logins.from_connection(connections[-1]):
            muted = [{"guild_id": "9", "message_notifications": 2 if uid == other else 0, "channel_overrides": []}]
            account.on_ready({"user": {"id": uid}})
            server = {"id": "9", "properties": {}, "roles": [], "channels": [{"id": "90", "type": 0}]}
            dispatch("READY", {"user": {"id": uid}, "guilds": [server], "user_guild_settings": {"entries": muted}})
    mine, others = connections
    # a Discord of yours that was closed during a game
    closed = logins._new("closed") | {"account": ME}
    with logins.from_connection(closed):
        phoenix("online", "Minecraft")

    def on(connection, do, *args, **more):
        with logins.from_connection(connection):
            return do(*args, **more)

    def call(connection, event="CALL_CREATE", ringing=(ME, other)):
        d = {"channel_id": "60", "ringing": list(ringing)}
        on(connection, dispatch, event, d)
        return d["ringing"]

    try:
        assert on(mine, phoenix, "online", "Minecraft") == "dnd" and on(others, phoenix, "online") == "online"
        assert on(mine, message)[0] == SILENT and on(others, message)[0] == 0
        assert on(mine, message, "90", guild_id="9")[0] == SILENT, "muted by the other account only"
        assert on(mine, message, author=ME)[0] == 0 and on(mine, message, author=other)[0] == SILENT
        assert call(mine) == [] and call(others) == [ME, other]
        n = len(sent)
        on(others, phoenix, "online", "Minecraft")
        on(mine, phoenix, "online")
        assert [d["ringing"] for _e, d in sent[n:]] == [[], [ME]], "the other one still plays"
        n = len(sent)
        P[N].on_switch(False)
        assert [d["ringing"] for _e, d in sent[n:]] == [[ME, other]] and on(others, message)[0] == 0
    finally:
        logins.sessions.clear()
        account.yours.clear()
        account.me["id"] = ME
        P[N].flags_back()


def test_servers():
    """A busy server costs nothing where it wouldn't ping anyway."""
    turn_on(N)
    end = {"end_time": "2099-01-01T00:00:00+00:00"}
    ready(
        user_guild_settings={
            "entries": [
                {
                    "guild_id": "9",
                    "message_notifications": 1,
                    "channel_overrides": [
                        {"channel_id": "91", "message_notifications": 0},
                        {"channel_id": "92", "message_notifications": 0, "muted": True},
                        {"channel_id": "93", "message_notifications": 0, "muted": True, "mute_config": end},
                    ],
                }
            ]
        }
    )
    phoenix("online", "Minecraft")

    def quiet(cid, **more):
        return message(cid, guild_id="9", **more)[0] == SILENT

    assert [quiet(str(c)) for c in range(90, 95)] == [False, True, False, True, False]
    assert quiet("90", mentions=[{"id": ME}]) and quiet("92", mentions=[{"id": ME}])
    assert not quiet("90", mentions=[{"id": "8"}])
    assert quiet("90", mention_everyone=True) and quiet("90", mention_roles=["5"])
    assert quiet("999"), "a channel nobody told us about"
    assert message("90", guild_id="10")[0] == SILENT, "a server too"
    dispatch("USER_GUILD_SETTINGS_UPDATE", {"guild_id": "9", "message_notifications": 0, "channel_overrides": []})
    assert quiet("90")
    category = [{"channel_id": "80", "message_notifications": 2}]
    dispatch("USER_GUILD_SETTINGS_UPDATE", {"guild_id": "9", "message_notifications": 0, "channel_overrides": category})
    assert not quiet("90")
    P[N].flags_back()


def test_calls():
    """As Phoenix does it in its own Do Not Disturb: no pop-up, and it comes up if that ends while it still rings."""
    turn_on(N)
    ready()
    phoenix("online")

    def call(event, *ringing):
        d = {"channel_id": "50", "message_id": "1", "region": "x", "ringing": list(ringing), "voice_states": []}
        dispatch(event, d)
        return d["ringing"]

    n = len(sent)
    phoenix("online", "Minecraft")
    assert call("CALL_CREATE", ME, "8") == ["8"] and len(sent) == n
    phoenix("online")
    phoenix("online", "Minecraft")
    assert [(e, d["ringing"]) for e, d in sent[n:]] == [("CALL_UPDATE", [ME, "8"]), ("CALL_UPDATE", ["8"])]
    n = len(sent)
    assert call("CALL_UPDATE", "8") == ["8"], "answered on the phone"
    phoenix("online")
    assert call("CALL_CREATE", ME) == [ME], "no game"
    dispatch("CALL_DELETE", {"channel_id": "50"})
    phoenix("online", "Minecraft")
    assert len(sent) == n
    phoenix("online")


def test_with_other_plugins():
    logger, words = P["MessageLogger"], P["KeywordNotify"]
    turn_on(N, "OnePingPerDM", "MessageLogger", "KeywordNotify")
    set_setting("KeywordNotify", "words", "cookies")
    told, words.notify = [], lambda text, *_: told.append(text)
    ready(
        private_channels=[{"id": c, "type": 1, "last_message_id": "10"} for c in ("50", "51", "52")],
        read_state={"entries": [{"id": c, "last_message_id": "10"} for c in ("50", "51", "52")]},
    )
    phoenix("online", "Minecraft")
    first, second = message(content="cookies?"), message()
    assert first[0] == second[0] == SILENT and len(told) == 1
    assert len(flags_back()) == 2, "no bell until the DM is read"

    def as_sent_to_phoenix(m, flags):
        d = {"id": m["id"], "channel_id": m["channel_id"], "flags": flags}
        logger.on_resend("MESSAGE_UPDATE", d)
        return d["flags"]

    # MessageLogger must not bring the bell back with a message that is deleted later
    assert logger.cache[first[1]["id"]]["flags"] == SILENT
    assert as_sent_to_phoenix(first[1], 0) == 0 and logger.cache[first[1]["id"]]["flags"] == 0
    n = len(sent)
    dispatch("MESSAGE_DELETE", {"id": first[1]["id"], "channel_id": "50"})
    assert [d["flags"] & SILENT for e, d in sent[n:] if e == "MESSAGE_UPDATE"] == [0]
    # deleted at once
    _, m = message()
    dispatch("MESSAGE_DELETE", {"id": m["id"], "channel_id": "50"})
    assert flags_back() == [(m["id"], 0)] and as_sent_to_phoenix(m, 0) & SILENT == 0

    phoenix("online")
    assert message()[0] == 0, "it hasn't pinged for this DM yet"
    assert message()[0] == SILENT and flags_back() == [], "now it has"
    assert message("51")[0] == 0
    phoenix("online", "Minecraft")
    assert message("51")[0] == SILENT and flags_back() == [], "OnePingPerDM's, until it's read"
    phoenix("online")
    assert message("52", flags=SILENT)[0] == SILENT and message("52")[0] == 0, "after an @silent one"


if __name__ == "__main__":
    test_parity_auto_dnd_while_playing()
    test_only_these()
    test_two_games_and_their_end()
    test_status_changed_by_hand()
    test_seen_lately()
    test_settings_cant_be_saved()
    test_no_pings()
    test_applies_at_once()
    test_two_accounts()
    test_servers()
    test_calls()
    test_with_other_plugins()
    print("AutoDndWhilePlaying games ok")
