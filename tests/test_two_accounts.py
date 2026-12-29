# SPDX-License-Identifier: GPL-3.0-or-later
"""Two Discords with an account each, on one proxy: nothing of one goes out as the other, and both are yours."""

import copy
import json
import os
import socket
import sys
import threading
import time
from types import SimpleNamespace

from compression import zstd
from helpers import presence, wait_for
from mitmproxy import websocket
from mitmproxy.test import tflow, tutils
from wsproto.frame_protocol import Opcode

from parity_common import P, answer, menu, notes, turn_on  # its own wyzcord goes first

import account
import discord_api
import gateway
import injector
import logins
import looks
import menus
import wyzcord
import wyzcord_api
import wyzcord_native
import presence as presence_of_core
import whose_socket

A, B, OTHER = "100000000000000001", "100000000000000002", "100000000000000009"
LOGIN = {A: "login-a", B: "login-b"}
out = []  # what goes to Discord on a gateway, or back to Phoenix: (flow, to Phoenix, message)
asked = []  # wyzcord's own requests: (method, path, login)


def fake_send(method, path, data, headers, timeout, host=None):
    asked.append((method, path.removeprefix("/api/v9"), headers["authorization"]))
    return 200, {}, b"{}"


class Discord:
    """One Phoenix's connection."""

    def __init__(self, uid, session=None, port=None):
        self.uid, self.session = uid, session or f"session-{uid}"
        self.connect(port)

    def connect(self, port=None):
        self.flow = tflow.twebsocketflow()
        self.flow.metadata["wyzcord_gw"] = wyzcord.GatewayStream("zstd-stream")
        if port:
            self.flow.client_conn.peername, self.flow.client_conn.sockname = ("127.0.0.1", port[0]), port[1]
        self.server, self.client = zstd.ZstdCompressor(), zstd.ZstdDecompressor()
        self.seq = 0
        self.gets({"op": 10, "d": {}})

    def gets(self, payload):
        raw = self.server.compress(json.dumps(payload).encode(), mode=zstd.ZstdCompressor.FLUSH_BLOCK)
        m = websocket.WebSocketMessage(Opcode.BINARY, False, raw)
        self.flow.websocket.messages.append(m)
        wyzcord.websocket_message(self.flow)
        return None if m.dropped else json.loads(self.client.decompress(m.content))

    def event(self, name, data):
        self.seq += 1
        return self.gets({"op": 0, "t": name, "s": self.seq, "d": data})["d"]

    def sends(self, op, d):
        """What Discord gets, or None."""
        m = websocket.WebSocketMessage(Opcode.TEXT, True, json.dumps({"op": op, "d": d}).encode())
        self.flow.websocket.messages.append(m)
        wyzcord.websocket_message(self.flow)
        return None if m.dropped else json.loads(m.content)["d"]

    def signs_in(self, status="online", **ready):
        self.sends(2, {"token": LOGIN[self.uid], "presence": presence(status)})
        return self.ready(**ready)

    def ready(self, **more):
        return self.event("READY", {"user": person(self.uid), "session_id": self.session, "guilds": [], **more})

    def asks(self, path="/users/@me", method="GET", body=None):
        f = tflow.tflow()
        f.request = tutils.treq(method=method.encode(), path=f"/api/v9{path}".encode(), host="discord.com", port=443)
        f.request.headers.update({"host": "discord.com", "authorization": LOGIN[self.uid]})
        f.request.content = b""
        if body is not None:
            f.request.headers["content-type"] = "application/json"
            f.request.content = json.dumps(body).encode()
        wyzcord.request(f)
        return f

    def ends(self):
        wyzcord.websocket_end(self.flow)


def person(uid):
    return {"id": uid, "username": f"user{uid[-1]}", **copy.deepcopy(LOOKS)}


LOOKS = {
    "avatar_decoration_data": {"asset": "a"},
    "primary_guild": {"tag": "ABC", "identity_guild_id": "3", "identity_enabled": True, "badge": "b"},
    "display_name_styles": {"font_id": 3, "effect_id": 2, "colors": [1]},
    "collectibles": {"nameplate": {"sku_id": "5"}},
}
MEMBER = {"nick": None, "roles": [], **LOOKS}
HIDE = ("NoAvatarDecorations", "NoServerTags", "NoDisplayNameStyles", "NoNameplates")


def fresh():
    for part in (injector.GATEWAYS, logins.sessions, logins.seen, looks.emptied, account.yours, notes, out, asked):
        part.clear()
    discord_api.API_HEADERS.clear()
    discord_api._told["at"] = -1e9
    discord_api._limiter = discord_api.Limiter(sleep=lambda s: None)
    discord_api._send = fake_send
    account.me["id"] = "0"
    injector.inject = lambda flow, to_phoenix, raw, text: out.append((flow, to_phoenix, raw))
    turn_on()


def both(**ports):
    fresh()
    a, b = Discord(A, port=ports.get("a")), Discord(B, port=ports.get("b"))
    a.signs_in("dnd")
    b.signs_in("online")
    a.asks()
    b.asks()
    return a, b


def went_out():
    got = [(flow, json.loads(raw)["d"]) for flow, to_phoenix, raw in out if not to_phoenix]
    out.clear()
    return got


def waited():
    assert wait_for(lambda: bool(out))
    return went_out()


# The status


def test_each_keeps_its_own_status():
    a, b = both()
    kept, presence_of_core.PRESENCE_GAP = presence_of_core.PRESENCE_GAP, 0.3
    try:
        a.sends(3, presence("dnd", [{"type": 4, "name": "Custom Status", "state": "only on A"}]))
        b.sends(3, presence("online", [{"type": 0, "name": "Celeste"}]))
        turn_on("IgnoreActivities")
        P["IgnoreActivities"].SETTINGS.set("namesList", "celeste")
        wyzcord.resend_presence()
        ((flow, d),) = waited()
        assert flow is b.flow and d == presence("online"), "A's has nothing new, and stays with A"
        a.sends(3, presence("idle"))
        logins.of(a.flow)["presence"]["status"] = "invisible"
        logins.of(b.flow)["presence"]["status"] = "dnd"
        time.sleep(0.15)
        b.sends(1, 5)
        logins.of(b.flow)["sent_at"] = -1e9
        wyzcord.resend_presence()
        ((flow, d),) = went_out()
        assert flow is b.flow and d["status"] == "dnd", "A still has to wait, B doesn't"
        ((flow, d),) = waited()
        assert flow is a.flow and d["status"] == "invisible"
    finally:
        presence_of_core.PRESENCE_GAP = kept


def test_nothing_before_it_has_signed_in():
    a, b = both()
    b.ends()
    b.connect()
    logins.of(a.flow).update(sent=None, sent_at=-1e9)
    wyzcord.resend_presence()
    assert [flow for flow, _d in went_out()] == [a.flow]
    b.sends(2, {"token": LOGIN[B], "presence": presence("dnd")})
    logins.of(b.flow).update(sent=None, sent_at=-1e9)
    wyzcord.resend_presence()
    assert not went_out(), "asked to sign in, but no answer yet"
    b.ready()
    wyzcord.resend_presence()
    assert [(flow, d["status"]) for flow, d in went_out()] == [(b.flow, "dnd")]


def test_a_resumed_connection_goes_on():
    """The status, its 15 seconds and what CustomIdle keeps, as with one connection."""
    a, _b = both()
    a.sends(3, presence("dnd"))
    before = logins.of(a.flow)
    a.ends()
    a.connect()
    assert a.sends(6, {"token": LOGIN[A], "session_id": a.session, "seq": 1}) and not out
    assert logins.of(a.flow) is before and before["presence"]["status"] == "dnd" and before["flow"] is a.flow
    a.ends()
    a.connect()
    a.signs_in("online")
    assert logins.of(a.flow) is before, "also with a new session"


def test_custom_idle():
    a, b = both()
    turn_on("CustomIdle")
    away = {"afk": True, "since": 123}
    P["CustomIdle"].SETTINGS.set("idleTimeout", 0)
    a.sends(3, presence("dnd"))
    b.sends(3, presence("online"))
    assert b.sends(3, presence("idle", **away))["status"] == "online", "not A's"
    assert a.sends(3, presence("idle", **away))["status"] == "dnd"
    P["CustomIdle"].SETTINGS.set("idleTimeout", 10)
    a.sends(3, presence("dnd"))
    a.sends(3, presence("idle", **away))
    b.sends(3, presence("dnd"))
    assert a.sends(3, presence("dnd"))["status"] == "idle", "A is kept idle"
    assert b.sends(3, presence("dnd"))["status"] == "dnd", "B isn't"
    when = menus._menu["user", "CustomIdle", "exit"]["when"]
    assert when(A) and not when(B)
    menu("user", "CustomIdle", "exit", A)
    assert not when(A) and a.sends(3, presence("dnd"))["status"] == "dnd"


# Requests


def test_one_account_is_as_before():
    fresh()
    a = Discord(A)
    a.signs_in()
    a.asks()
    with discord_api.user_context():
        assert wyzcord_api.api("POST", "/channels/1/messages", {})[0] == 200
    assert wyzcord_api.api("GET", "/channels/1")[0] == 200
    assert asked == [("POST", "/channels/1/messages", "login-a"), ("GET", "/channels/1", "login-a")] and not notes
    LOGIN[A] = "login-a2"  # signed in again: still the same account
    try:
        a.ends()
        a.connect()
        a.signs_in()
        a.asks()
        with discord_api.user_context():
            assert wyzcord_api.api("POST", "/channels/1/messages", {})[0] == 200
        assert asked[-1][2] == "login-a2"
    finally:
        LOGIN[A] = "login-a"


def test_a_click_goes_out_as_where_it_was_made():
    server = socket.create_server(("127.0.0.1", 0))
    mine = socket.create_connection(server.getsockname())
    accepted, _ = server.accept()
    port = (mine.getsockname()[1], server.getsockname())
    try:
        a, b = both(a=port, b=(1, server.getsockname()))  # B's isn't a connection of this process
        done = threading.Event()

        def handler(channel, _message):
            wyzcord_api.api("POST", f"/channels/{channel}/messages", {"content": "x"})
            done.set()

        wyzcord_api.message_menu("CustomIdle", "test", "Test", handler)
        turn_on("CustomIdle")
        wyzcord_api.hooks["plugin_enabled"], enabled = lambda name: True, wyzcord_api.hooks["plugin_enabled"]
        line = "?CustomIdle\ttest\t5\t6\n"

        def click(text):
            done.clear()
            asked.clear()
            wyzcord_native.REQUESTS.parent.mkdir(parents=True, exist_ok=True)
            wyzcord_native.REQUESTS.write_text(text)
            wyzcord_native.apply_requests()
            assert done.wait(5)
            return [login for _method, _path, login in asked]

        if sys.platform == "linux":
            assert click(f"&{os.getpid()}\n{line}") == ["login-a"], "though B made the last request"
        assert not notes
        assert click(line) == [] and notes == [discord_api.UNSURE], "an older native part doesn't say where"
        assert click(f"&4194305\n{line}") == [], "that one has none of the connections"
        assert click(f"&{os.getpid()}\n&1\n{line}") == [], "two wrote at once"
        kept, whose_socket.owned = whose_socket.owned, lambda pid, pairs: set(pairs)
        assert click(f"&{os.getpid()}\n{line}") == [], "it has both"
        whose_socket.owned = lambda pid, pairs: {pair for pair in pairs if pair[0] == 1}
        assert click(f"&77\n{line}") == ["login-b"]
        whose_socket.owned = kept
        b.ends()
        assert click(f"&77\n{line}") == [], "B may only have lost its connection for a moment"
        wyzcord_api.hooks["plugin_enabled"] = enabled
        assert a
    finally:
        menus._menu.pop(("message", "CustomIdle", "test"), None)
        for s in (mine, accepted, server):
            s.close()


def test_what_an_event_or_a_request_starts():
    a, b = both()
    seen = []
    plugin = SimpleNamespace(
        NAME="Test",
        on_request=lambda req: seen.append(wyzcord_api.api("GET", f"/from/request/{len(seen)}"))
        if "go" in req.path
        else None,
        on_dispatch=lambda event, d: seen.append(wyzcord_api.api("GET", f"/from/event/{len(seen)}")),
    )
    real, gateway.plugin_loader.active = (
        gateway.plugin_loader.active,
        lambda: SimpleNamespace(
            with_hook=lambda hook: [plugin] if hasattr(plugin, hook) else [], for_event=lambda event: [plugin]
        ),
    )
    try:
        a.asks("/go")
        b.asks("/go")
        a.event("TYPING_START", {})
        b.event("TYPING_START", {})
    finally:
        gateway.plugin_loader.active = real
    assert [login for _m, _p, login in asked] == ["login-a", "login-b"] * 2
    # a plugin's own thread doesn't say
    assert wyzcord_api.api("GET", "/channels/1") == (0, None) and len(asked) == 4 and not notes
    for change in (lambda: b.ends(), lambda: logins.seen["login-b"].update(at=-1e9)):
        assert wyzcord_api.api("GET", "/channels/1") == (0, None)
        change()
    logins.sessions[b.session]["closed"] = -1e9
    assert wyzcord_api.api("GET", "/channels/1")[0] == 200 and asked[-1][2] == "login-a", "B is gone"
    with discord_api.user_context():
        assert wyzcord_api.api("POST", "/channels/1/messages", {}) == (0, None), "a change needs to be certain"
    f = b.asks("/auth/logout", "POST", {})
    f.response = tutils.tresp(status_code=204, content=b"")
    wyzcord.response(f)
    with discord_api.user_context():
        assert wyzcord_api.api("POST", "/channels/1/messages", {})[0] == 200 and asked[-1][2] == "login-a"


def test_a_cached_answer_is_only_for_its_account():
    both()
    for login in ("login-a", "login-b", "login-a"):
        with logins.using(login):
            wyzcord_api.api("GET", "/users/@me/guilds")
    assert [login for _m, _p, login in asked] == ["login-a", "login-b"]


def test_whose_socket():
    row = whose_socket.ROW.pack
    swap = whose_socket._swapped
    table = b"\x02\0\0\0" + row(5, b"\x7f\0\0\1", swap(50000), b"\x7f\0\0\1", swap(47443), 7)
    table += row(5, b"\x7f\0\0\1", swap(50001), b"\x7f\0\0\1", swap(47443), 8)
    assert len(table) == 4 + 2 * 24
    assert whose_socket._table_pairs(table, 7) == {(50000, 47443)}
    text = "p7\nf12\nn127.0.0.1:50000->127.0.0.1:47443\nf13\nn*:80\n"
    assert whose_socket._lsof_pairs(text) == {(50000, 47443)}
    assert whose_socket.owned(1 << 22, {(1, 2)}) == set() == whose_socket.owned(7, {})


# Resuming


def test_a_session_nobody_knows():
    """The proxy started again: A signs in anew, and then B resumes."""
    fresh()
    a = Discord(A)
    a.signs_in()
    b = Discord(B)
    assert b.sends(6, {"token": LOGIN[B], "session_id": b.session, "seq": 3}) is None
    ((flow, to_phoenix, raw),) = out
    assert flow is b.flow and to_phoenix and json.loads(raw[len(injector.INJECT_MARK) :]) == {"op": 9, "d": False}
    out.clear()
    b.signs_in()
    assert account.yours == {A, B}
    for c in (a, b):
        c.ends()
        c.connect()
        assert c.sends(6, {"token": LOGIN[c.uid], "session_id": c.session, "seq": 3}) and not out


def test_after_an_update_of_an_older_wyzcord():
    """It knew who you are, but no sessions: a login names its account."""
    fresh()
    account.me["id"] = A
    named = logins.base64.b64encode(A.encode()).decode().rstrip("=")
    assert Discord(A).sends(6, {"token": named + ".x.y", "session_id": "old", "seq": 3}) and not out
    other = logins.base64.b64encode(B.encode()).decode().rstrip("=")
    assert Discord(B).sends(6, {"token": other + ".x.y", "session_id": "old2", "seq": 3}) is None
    assert logins.account_in("login-a") is None is logins.account_in(None)


def test_an_update_keeps_your_status():
    """Discord won't say it again."""
    import clock
    import wyzcord

    fresh()
    account.me["id"] = A
    clock._accounts.clear()
    try:
        wyzcord._take_over({"clock": SimpleNamespace(_now={"cycle": 2, "sharing": False})})  # v0.2.7
        assert not clock.sharing_activity(A) and clock.saved_status(A) is None and "sharing" not in clock._now
        kept = {A: {"sharing": True, "status": "dnd"}, B: {"sharing": True, "status": "idle"}}
        wyzcord._take_over({"clock": SimpleNamespace(_now={}, _accounts=kept)})
        assert (clock.saved_status(A), clock.saved_status(B)) == ("dnd", "idle")
    finally:
        clock._accounts.clear()
        clock._now["cycle"] = clock.AUTO


# How you look


def test_yours_are_never_emptied():
    a, b = both()
    turn_on(*HIDE)
    for uid in (A, B):
        for d in (
            {"user": person(uid), **MEMBER},  # GUILD_MEMBER_UPDATE
            {"user_id": uid, **MEMBER},  # READY's merged_members
            {"id": "1", "author": person(uid), "member": MEMBER, "channel_id": "5"},
            {"user_id": uid, "member": {"user": person(uid), **MEMBER}},
            {"mentions": [{**person(uid), "member": MEMBER}]},
            {"resolved": {"users": {uid: person(uid)}, "members": {uid: MEMBER}}},
        ):
            for c in (a, b):
                assert c.event("SOME_EVENT", {"x": [d]}) == {"x": [d]}, d
        own = {"user": person(uid), "guild_member": MEMBER, "mutual_friends": [person(OTHER)]}
        got = answer(f"/api/v9/users/{uid}/profile", own)
        assert got["guild_member"] == MEMBER and got["user"] == person(uid)
        assert got["mutual_friends"][0]["avatar_decoration_data"] is None
    ready = b.ready(merged_members=[[{"user_id": B, **MEMBER}, {"user_id": OTHER, **MEMBER}]], users=[person(A)])
    mine, theirs = ready["merged_members"][0]
    assert ready["user"] == person(B) and ready["users"] == [person(A)] and mine == {"user_id": B, **MEMBER}
    empty = {
        "avatar_decoration_data": None,
        "primary_guild": P["NoServerTags"].NO_TAG,
        "display_name_styles": P["NoDisplayNameStyles"].PLAIN,
        "collectibles": None,
    }
    assert {k: theirs[k] for k in LOOKS} == empty
    message = {"id": "1", "author": person(OTHER), "member": MEMBER, "mentions": [{**person(A), "member": MEMBER}]}
    got = a.event("MESSAGE_CREATE", dict(message, channel_id="5"))
    assert {k: got["member"][k] for k in LOOKS} == empty and got["mentions"] == message["mentions"]
    assert a.event("SOME_EVENT", {"loose": MEMBER}) == {"loose": MEMBER}, "nobody's: left as it is"
    account.yours.clear()
    account.me["id"] = "0"
    assert a.event("SOME_EVENT", person(OTHER)) == person(OTHER), "while wyzcord doesn't know who you are"


def test_emptied_looks_are_never_saved():
    fresh()
    turn_on(*HIDE, "NoProfileThemes")
    a = Discord(A)
    a.signs_in()
    a.asks()
    profile = {"theme_colors": [1, 2], "profile_effect": {"id": "3"}, "banner": "b", "emoji": None}
    answer(f"/api/v9/users/{B}/profile", {"user": person(B), "user_profile": profile, "guild_member": MEMBER})
    grey = [P["NoProfileThemes"].GREY] * 2
    b = Discord(B)  # what counted as someone else is yours after all
    b.signs_in()
    turn_on()  # and the plugins are off again

    def saved(c, path, body, method="PATCH"):
        f = c.asks(path, method, body)
        return json.loads(f.request.content) if f.response is None else f.response.status_code

    form = {"bio": "new", "theme_colors": grey, "profile_effect_id": None}
    assert saved(b, "/users/@me/profile", form) == {"bio": "new"}
    assert saved(b, "/guilds/7/profile/@me", dict(form, theme_colors=[5, 6])) == {"bio": "new", "theme_colors": [5, 6]}
    styles = {"display_name_font_id": 11, "display_name_effect_id": 1, "display_name_colors": []}
    form = {"global_name": "Bea", "avatar_decoration_data": None, "avatar_decoration_sku_id": None, **styles}
    assert saved(b, "/users/@me", form) == {"global_name": "Bea"}
    assert saved(b, "/guilds/7/members/@me", dict(form, nick="B")) == {"global_name": "Bea", "nick": "B"}
    assert saved(b, "/users/@me/clan", {"identity_guild_id": None, "identity_enabled": False}, "PUT") == 400
    tag = {"identity_guild_id": "3", "identity_enabled": True}
    assert saved(b, "/users/@me/clan", tag, "PUT") == tag, "what you pick yourself is saved"
    assert saved(a, "/users/@me", form) == form, "A was never emptied, so taking something off works"


def test_other_plugins():
    a, _b = both()
    turn_on("HideActivities", "StreamerModeOnStream", "EditUsers")
    game = [{"type": 0, "name": "Celeste"}]
    for uid in (A, B):
        assert a.event("PRESENCE_UPDATE", {"user": {"id": uid}, "activities": game})["activities"] == game
        a.event("STREAM_CREATE", {"stream_key": f"call:5:{uid}"})
        assert P["StreamerModeOnStream"].streams.pop()
        assert not P["EditUsers"].not_you(uid)
    assert not a.event("PRESENCE_UPDATE", {"user": {"id": OTHER}, "activities": game})["activities"]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("two accounts ok")
