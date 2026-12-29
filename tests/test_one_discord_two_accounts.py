# SPDX-License-Identifier: GPL-3.0-or-later
"""One Discord with several accounts in its switcher. It keeps all of them connected, and only one is on the screen:
each question and each click goes out as the account it is about."""

import itertools
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import test_two_accounts as two
from helpers import presence, wait_for
from mitmproxy.test import tutils
from test_two_accounts import LOGIN, A, B, Discord, asked, person

from parity_common import P, notes, turn_on  # its own wyzcord goes first

import account
import discord_api
import injector
import logins
import wyzcord
import wyzcord_api
import wyzcord_guilds
import wyzcord_native
import whose_socket

C = "100000000000000003"
LOGIN[C] = "login-c"
ONLY_A, ONLY_B, SHARED = "11", "12", "13"  # servers
SERVERS = {A: (ONLY_A, SHARED), B: (ONLY_B, SHARED), C: (SHARED,)}
PORT = {A: 1, B: 2, C: 3}
DM = "701"  # A's
count = itertools.count()


def server(gid):
    channels = [{"id": gid + "00", "type": 0, "name": "general"}]
    return {"id": gid, "properties": {"name": f"Server {gid}", "owner_id": "5"}, "channels": channels}


class Account(Discord):
    def __init__(self, uid, launch="launch-1"):
        super().__init__(uid, port=(PORT[uid], ("127.0.0.1", 1)))
        self.launch = launch

    def signs_in(self, **ready):
        about = {"client_launch_id": self.launch} if self.launch else {}
        self.sends(2, {"token": LOGIN[self.uid], "presence": presence("online"), "properties": about})
        self.ready(guilds=[server(g) for g in SERVERS[self.uid]], **ready)
        self.asks()

    def says(self, active):
        self.sends(40, {"seq": 1, "qos": {"active": active, "ver": 32, "reasons": ["foregrounded"] if active else []}})

    def comes_on_screen(self):
        self.says(False)
        self.says(True)


def one_discord(*uids, front=0):
    """All signed in, as Phoenix does it: the last one to answer isn't the one on the screen."""
    two.fresh()
    logins.opened.clear()
    everyone = [Account(uid) for uid in uids or (A, B)]
    for i, one in enumerate(everyone):
        one.signs_in(private_channels=[{"id": DM, "type": 1, "recipients": []}] if one.uid == A else [])
        if i == front:
            one.says(True)
        else:
            one.sends(40, {"seq": 0, "qos": None})
    asked.clear()
    return everyone


def by_itself(path):
    """The login a plugin's own thread asks with, or None."""
    asked.clear()
    status, _ = wyzcord_api.api("GET", f"{path}?never={next(count)}")  # not an answer that is kept
    return asked[-1][2] if status == 200 else None


def click(method="POST", path="/channels/1100/messages", owned=lambda pid, pairs: set(pairs)):
    """The login that a click in this Discord goes out with, or None."""
    asked.clear()
    kept, whose_socket.owned = whose_socket.owned, owned
    try:
        with logins.clicked_in(77), discord_api.user_context():
            wyzcord_api.api(method, path, {} if method == "POST" else None)
    finally:
        whose_socket.owned = kept
    return asked[-1][2] if asked else None


def test_a_question_goes_to_the_account_that_has_it():
    a, b = one_discord()
    assert by_itself(f"/channels/{ONLY_A}00/messages/5/reactions/x") == LOGIN[A]
    assert by_itself(f"/channels/{ONLY_B}00/messages/5/reactions/x") == LOGIN[B]
    assert by_itself(f"/guilds/{ONLY_B}") == LOGIN[B]
    assert by_itself(f"/channels/{DM}/messages") == LOGIN[A]
    assert by_itself(f"/guilds/{SHARED}") == by_itself("/users/5/profile") == LOGIN[A], "both could: A is on the screen"
    b.comes_on_screen()
    assert by_itself(f"/guilds/{SHARED}") == by_itself("/users/5/profile") == LOGIN[B]
    assert by_itself(f"/channels/{ONLY_A}00/messages/5/reactions/x") == LOGIN[A], "still only A's"
    b.event("GUILD_CREATE", server("14"))
    a.comes_on_screen()
    assert by_itself("/guilds/14") == LOGIN[B], "joined since"
    b.event("GUILD_DELETE", {"id": SHARED})
    b.comes_on_screen()
    assert by_itself(f"/guilds/{SHARED}") == LOGIN[A], "B left"
    assert wyzcord_guilds.guild_name(SHARED) and wyzcord_guilds.guild_name(ONLY_A), "A is still in them"
    assert not notes


def test_the_window_can_be_hidden():
    a, b = one_discord()
    a.says(False)
    b.says(False)
    assert click() == LOGIN[A] and account.my_id() == A


def test_a_click():
    a, b = one_discord()
    assert click() == LOGIN[A] and click(path="/users/5/profile", method="GET") == LOGIN[A]
    assert click(path=f"/guilds/{SHARED}/members/5") == LOGIN[A]
    assert not notes
    assert click(path=f"/channels/{ONLY_B}00/messages") is None, "A isn't in there"
    assert notes == [discord_api.UNSURE_WHICH]
    b.comes_on_screen()
    discord_api._told["at"] = -1e9
    assert click() is None and len(notes) == 2, "nor is B in A's"
    assert click(path=f"/channels/{ONLY_B}00/messages") == click(path=f"/guilds/{SHARED}/members/5") == LOGIN[B]
    a.comes_on_screen()
    assert click() == LOGIN[A]


def test_the_native_side_clicks():
    """The same through its file."""
    if sys.platform != "linux":
        return
    _a, b = one_discord()
    kept = whose_socket.owned, wyzcord_api.hooks["plugin_enabled"]
    whose_socket.owned = lambda pid, pairs: set(pairs)
    done, got = threading.Event(), []

    def handler(_channel, _message):
        got.append(account.my_id())
        wyzcord_api.api("PUT", f"/guilds/{SHARED}/x")
        done.set()

    wyzcord_api.message_menu("CustomIdle", "test", "Test", handler)
    turn_on("CustomIdle")
    wyzcord_api.hooks["plugin_enabled"] = lambda name: True
    try:
        for uid in (A, B):
            done.clear()
            wyzcord_native.REQUESTS.parent.mkdir(parents=True, exist_ok=True)
            wyzcord_native.REQUESTS.write_text(f"&{os.getpid()}\n?CustomIdle\ttest\t5\t6\n")
            wyzcord_native.apply_requests()
            assert done.wait(5) and got[-1] == uid and asked[-1][2] == LOGIN[uid]
            b.comes_on_screen()
    finally:
        whose_socket.owned, wyzcord_api.hooks["plugin_enabled"] = kept
        two.menus._menu.pop(("message", "CustomIdle", "test"), None)


def test_a_write_is_never_a_guess():
    a, b = one_discord()
    with discord_api.user_context():
        assert wyzcord_api.api("POST", f"/channels/{ONLY_A}00/messages", {}) == (0, None), "not known where it's from"
    assert wyzcord_api.api("PUT", f"/guilds/{ONLY_A}/x") == (0, None) and not asked
    for one in (a, b):
        logins.of(one.flow)["front"] = 0
    assert click() is None, "it isn't known who is on the screen"
    assert notes and set(notes) == {discord_api.UNSURE_WHICH} and "close" not in notes[0]


def test_two_discords_with_two_accounts():
    """Each has its own account on the screen, and what is about nothing certain isn't asked."""
    two.fresh()
    a, b = Account(A), Account(B, "launch-2")
    for one in (a, b):
        one.signs_in()
        one.says(True)
    assert click(owned=lambda pid, pairs: {p for p in pairs if p[0] == PORT[A]}) == LOGIN[A], "B came last"
    assert by_itself("/users/5/profile") is None and by_itself(f"/guilds/{SHARED}") is None
    assert by_itself(f"/guilds/{ONLY_A}") == LOGIN[A] and by_itself(f"/guilds/{ONLY_B}") == LOGIN[B]
    assert click() is None and notes == [discord_api.UNSURE]


def test_three_accounts():
    _a, b, c = one_discord(A, B, C, front=2)
    assert click(path=f"/channels/{SHARED}00/messages") == LOGIN[C]
    assert by_itself(f"/guilds/{SHARED}") == LOGIN[C]
    assert by_itself(f"/guilds/{ONLY_A}") == LOGIN[A] and by_itself(f"/guilds/{ONLY_B}") == LOGIN[B]
    b.comes_on_screen()
    c.says(False)
    assert click(path=f"/channels/{SHARED}00/messages") == LOGIN[B] and account.my_id() == B


def test_one_signs_out():
    a, b = one_discord()
    f = a.asks("/auth/logout", "POST", {})
    f.response = tutils.tresp(status_code=204, content=b"")
    wyzcord.response(f)
    assert click(path=f"/guilds/{SHARED}/members/5") is None, "not before B is on the screen"
    a.ends()
    b.comes_on_screen()
    assert click(path=f"/guilds/{SHARED}/members/5") == LOGIN[B] and by_itself(f"/guilds/{SHARED}") == LOGIN[B]
    assert by_itself(f"/guilds/{ONLY_A}") != LOGIN[A], "it can't ask any more"


def test_each_has_its_own_lists():
    a, b = one_discord()
    turn_on("RelationshipNotifier", "ReadAllNotifications", "PinDMs", "PermissionsViewer")
    pins, reads = P["PinDMs"], P["ReadAllNotifications"]
    a.event("GUILD_MEMBER_UPDATE", {"guild_id": SHARED, "user": person(A), "roles": ["31"]})
    b.event("GUILD_MEMBER_UPDATE", {"guild_id": SHARED, "user": person(B), "roles": ["32"]})
    assert wyzcord_guilds.member_roles(SHARED) == {"31"}
    a.event("MESSAGE_ACK", {"channel_id": SHARED + "00", "message_id": "9"})
    assert reads.marks().read == {SHARED + "00": "9"}
    wyzcord_api.save_config(
        "PinDMs", {"groups": {"One": {}}, "members": {A: {"5": ["One", "701"]}, B: {"6": ["One", "702"]}}}
    )
    a.comes_on_screen()
    b.comes_on_screen()
    assert wyzcord_guilds.member_roles(SHARED) == {"32"} and not reads.marks().read
    assert set(pins.members()) == {"6"}
    b.event("GUILD_DELETE", {"id": SHARED})
    assert [n for n in notes if "Server 13" in n], "B is out, though A isn't"
    notes.clear()
    a.event("GUILD_DELETE", {"id": SHARED})
    assert [n for n in notes if "Server 13" in n]


def test_an_event_of_wyzcords_own():
    """What was read as one account isn't read as the other."""
    a, _b = one_discord()
    with logins.from_connection(logins.of(a.flow)):
        injector.send_event("MESSAGE_ACK", {"channel_id": "1", "message_id": "2"})
        injector.send_event("MESSAGE_UPDATE", {"id": "2"})
    assert wait_for(lambda: len(two.out) == 3)
    assert [flow for flow, _p, raw in two.out if b"MESSAGE_ACK" in bytes(raw)] == [a.flow]


def test_who_reacted():
    one_discord()
    plugin = P["WhoReacted"]
    kept = plugin.FILE, plugin.START_GAP, plugin.api, discord_api._send
    plugin.FILE, plugin.START_GAP = Path(tempfile.mkdtemp()) / "native-reactors.txt", 0
    plugin.budget.most = 1000

    def send(method, path, data, headers, timeout, host=None):
        if "/reactions/" not in path:
            return 200, {}, b"{}"
        asked.append((method, path.removeprefix("/api/v9"), headers["authorization"]))
        name = {LOGIN[A]: "ann", LOGIN[B]: "bob"}[headers["authorization"]]
        return 200, {}, f'[{{"id": "{900 + len(name + path)}", "username": "{name}", "avatar": null}}]'.encode()

    discord_api._send = send
    turn_on("WhoReacted")
    try:
        lines = ""
        for mid, gid, login, name in (("21", ONLY_A, "login-a", "ann"), ("22", ONLY_B, "login-b", "bob")):
            lines += f"{mid}\tx\t{gid}00\t.\n"
            path = plugin.FILE.parent / plugin.REQUESTS_NAME
            path.write_text(lines, encoding="utf-8")
            t = time.time_ns()
            os.utime(path, ns=(t, t))
            assert wait_for(lambda name=name: plugin.FILE.exists() and name in plugin.FILE.read_text("utf-8")), name
            assert {who for _m, p, who in asked if f"/messages/{mid}/" in p} == {login}
    finally:
        turn_on()
        plugin.FILE, plugin.START_GAP, plugin.api, discord_api._send = kept


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("one Discord with two accounts ok")
