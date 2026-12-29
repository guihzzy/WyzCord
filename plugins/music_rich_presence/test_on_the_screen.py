# SPDX-License-Identifier: GPL-3.0-or-later
"""MusicRichPresence with two accounts in one Discord: only the one on the screen has the song."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
import test_two_accounts as two  # noqa: E402
from helpers import presence  # noqa: E402
from test_one_discord_two_accounts import Account  # noqa: E402
from test_two_accounts import LOGIN, A, B, went_out  # noqa: E402

from parity_common import P, turn_on  # noqa: E402

import logins  # noqa: E402
import wyzcord_api  # noqa: E402

N = "MusicRichPresence"
SONG = {"name": "Song", "artist": "Band", "serviceName": "Spotify"}
m = P[N]
m.ensure_thread = lambda: None
m.computer_song = lambda: (SONG, 2)


def signs_in(account):
    account.sends(
        2,
        {
            "token": LOGIN[account.uid],
            "presence": presence("online"),
            "properties": {"client_launch_id": account.launch},
        },
    )
    account.ready(sessions=[])
    account.asks()


def told():
    """{account: names of its activities} that wyzcord sent by itself since, all of them long after the last ones."""
    out = {logins.of(flow)["account"]: [a["name"] for a in d["activities"]] for flow, d in went_out()}
    for c in logins.open_connections():
        c["sent_at"] = -1e9
    return out


def started():
    two.fresh()
    m.clock._accounts.clear()
    m.state["activity"] = None
    turn_on(N)
    wyzcord_api.save_config(N, {"source": "computer"})
    a, b = Account(A), Account(B)
    signs_in(a)
    signs_in(b)
    told()
    return a, b


def test_only_on_the_screen():
    a, b = started()
    m.tick()
    assert m.state["activity"] is None and not told(), "it isn't known yet who is on the screen"
    a.says(True)
    b.says(False)
    m.tick()
    assert told() == {A: ["Spotify"]}
    assert b.sends(3, presence("online"))["activities"] == []
    assert not told()
    b.comes_on_screen()
    assert told() == {A: [], B: ["Spotify"]}, "it goes along"


def test_each_has_its_own_status():
    a, b = started()
    a.says(True)
    b.says(False)
    b.sends(3, presence("invisible"))
    m.tick()
    told()
    b.comes_on_screen()
    assert told() == {A: []}, "B is invisible"
    m.tick()
    assert m.state["activity"] is None, "and nothing is looked up for it"
    a.comes_on_screen()
    m.tick()
    assert told()[A] == ["Spotify"]


def test_each_has_its_own_devices():
    a, b = started()
    a.says(True)
    b.says(False)
    b.event("SESSIONS_REPLACE", [{"activities": [{"type": 2, "name": "Spotify", "party": {"id": "spotify:1"}}]}])
    m.now_playing["player"] = {"name": "Spotify"}
    try:
        m.tick()
        assert told() == {A: ["Spotify"]}, "only B's phone shows it"
        b.comes_on_screen()
        assert told() == {A: []}
    finally:
        m.now_playing["player"] = None


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("MusicRichPresence, two accounts ok")
