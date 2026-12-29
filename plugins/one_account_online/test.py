# SPDX-License-Identifier: GPL-3.0-or-later
"""OneAccountOnline: the accounts that aren't on the screen are invisible for Discord, and nothing keeps that."""

import base64
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
import test_two_accounts as two  # noqa: E402
from helpers import presence  # noqa: E402
from test_one_discord_two_accounts import ONLY_A, Account, one_discord  # noqa: E402
from test_two_accounts import LOGIN, A, B, went_out  # noqa: E402

from parity_common import P, turn_on  # noqa: E402

import clock  # noqa: E402
import logins  # noqa: E402
import wyzcord  # noqa: E402
import wyzcord_guilds  # noqa: E402

N = "OneAccountOnline"
GAME = [{"type": 0, "name": "Celeste", "application_id": "5"}]
HIDDEN = {"status": "invisible", "activities": []}


def proto(status):
    """Discord's settings with only a status: field 11, in it field 1 with a text."""
    raw = status.encode()
    for number in (1, 1, 11):
        raw = bytes([number << 3 | 2, len(raw)]) + raw
    return base64.b64encode(raw).decode()


def told():
    """{account: (status, activities)} that wyzcord sent by itself since."""
    return {logins.of(flow)["account"]: (d["status"], d["activities"]) for flow, d in went_out()}


def rested():
    """The last update of each was a while ago."""
    for c in logins.open_connections():
        c["sent_at"] = -1e9


def signs_in(account, saved, status="unknown"):
    account.sends(
        2,
        {
            "token": LOGIN[account.uid],
            "presence": presence(status),
            "properties": {"client_launch_id": account.launch},
        },
    )
    account.ready(
        user_settings_proto=proto(saved),
        sessions=[{"session_id": account.session, "status": "invisible", "activities": []}],
    )
    account.asks()


def started(a_saved="dnd", b_saved="idle"):
    """As Phoenix does it: both sign in as "unknown", then A is on the screen."""
    two.fresh()
    clock._accounts.clear()
    wyzcord_guilds.voice.clear()
    turn_on(N)
    a, b = Account(A), Account(B)
    signs_in(a, a_saved)
    signs_in(b, b_saved)
    assert not told(), "it isn't known yet who is on the screen"
    a.says(True)
    b.says(False)
    return a, b


def test_only_the_one_on_the_screen():
    a, b = started()
    assert told() == {B: ("invisible", [])}, "A's stays as Phoenix sent it"
    rested()
    b.comes_on_screen()
    assert told() == {A: ("invisible", []), B: ("idle", [])}, "at once, with the status B picked"
    rested()
    b.sends(3, presence("dnd", GAME))
    rested()
    a.comes_on_screen()
    assert told() == {A: ("dnd", []), B: ("invisible", [])}
    rested()
    b.comes_on_screen()
    assert told() == {A: ("invisible", []), B: ("dnd", GAME)}


def test_what_phoenix_sends_meanwhile():
    a, b = started()
    went_out()
    away = {"afk": True}
    d = b.sends(3, presence("online"))
    assert d["status"] == "invisible" and not d["activities"]
    d = b.sends(3, presence("online", GAME, **away))
    assert d["status"] == "invisible" and not d["activities"] and d["afk"] is True, "for notifications on the phone"
    assert a.sends(3, presence("online", GAME, **away)) == presence("online", GAME, **away)
    assert not told()


def test_what_discord_says_back_is_not_kept():
    a, b = started()
    went_out()
    mine = {"session_id": b.session, "status": "invisible", "activities": []}
    for _ in range(2):
        b.event("SESSIONS_REPLACE", [mine, dict(mine, session_id="all")])
        a.event("PRESENCE_UPDATE", {"user": {"id": B}, "status": "offline", "activities": []})
    rested()
    b.comes_on_screen()
    assert told()[B] == ("idle", [])


def test_a_new_connection():
    a, b = started()
    went_out()
    b.ends()
    b.connect()
    about = {"client_launch_id": b.launch}
    d = b.sends(2, {"token": LOGIN[B], "presence": presence("unknown"), "properties": about})
    assert d["presence"]["status"] == "invisible", "not online for a moment"
    b.ready(user_settings_proto=proto("dnd"), sessions=[{"session_id": b.session, "status": "invisible"}])
    assert not told()
    rested()
    b.comes_on_screen()
    assert told()[B] == ("dnd", [])


def test_switched_off():
    started()
    went_out()
    rested()
    turn_on()
    wyzcord.resend_presence()
    assert told() == {B: ("idle", [])}
    wyzcord.resend_presence()
    assert not told()


def test_a_call():
    a, b = started()
    went_out()
    rested()
    voice = {"guild_id": ONLY_A, "user_id": B, "session_id": "x"}
    b.event("VOICE_STATE_UPDATE", dict(voice, channel_id="1100"))
    assert told() == {B: ("idle", [])}
    assert b.sends(3, presence("dnd", GAME)) == presence("dnd", GAME)
    rested()
    b.event("VOICE_STATE_UPDATE", dict(voice, channel_id=None))
    assert told() == {B: ("invisible", [])}


def test_not_known_or_only_one():
    a, b = one_discord()
    turn_on(N)
    for one in (a, b):
        logins.of(one.flow)["front"] = 0
    assert b.sends(3, presence("dnd", GAME)) == presence("dnd", GAME)
    two.fresh()
    turn_on(N)
    a = Account(A)
    signs_in(a, "dnd")
    a.says(True)
    assert a.sends(3, presence("dnd", GAME)) == presence("dnd", GAME) and not told()


def test_two_discords():
    two.fresh()
    turn_on(N)
    a, b = Account(A), Account(B, "launch-2")
    for one in (a, b):
        signs_in(one, "online")
        one.says(True)
        assert one.sends(3, presence("dnd", GAME)) == presence("dnd", GAME)
    a.says(False)
    assert b.sends(3, presence("idle")) == presence("idle") and a.sends(3, presence("idle")) == presence("idle")
    assert not told()


def test_beside_other_plugins():
    """They go by the status you picked, and what they add isn't sent for the others."""
    a, b = started()
    turn_on(N, "CustomIdle", "AutoDndWhilePlaying")
    went_out()
    P["CustomIdle"].SETTINGS.set("idleTimeout", 0)
    b.sends(3, presence("online"))
    rested()
    d = b.sends(3, presence("idle", GAME, afk=True, since=5))
    assert (d["status"], d["activities"]) == ("invisible", [])
    assert logins.of(b.flow)["plugins"][P["CustomIdle"].Idle].last_status == "online"
    rested()
    b.comes_on_screen()
    assert told()[B] == ("dnd", GAME), "a game runs"
    rested()
    a.comes_on_screen()
    assert told()[B] == ("invisible", [])
    b.sends(3, presence("online"))
    rested()
    b.comes_on_screen()
    assert told()[B] == ("online", []), "the game is over"


def test_nothing_is_saved():
    a, b = started()
    out = two.asked + [json.loads(raw) for _f, to_phoenix, raw in two.out if to_phoenix]
    assert not out, "no request, and nothing for Phoenix"


def test_right_after_an_update():
    """The rest waits a few seconds, so quick switches don't become many updates."""
    a, b = started()
    went_out()
    b.sends(3, presence("online", afk=True))
    b.comes_on_screen()
    assert B not in told()
    timer = logins.of(b.flow)["timer"]
    assert timer and timer.interval <= 5
    timer.cancel()
    logins.of(b.flow)["timer"] = None


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("OneAccountOnline ok")
