# SPDX-License-Identifier: GPL-3.0-or-later
"""wyzcord's own Discord requests: Phoenix's headers, rate limits, no automatic writes, nothing from plugins that are
off, and no made-up ids."""

import ast
import gzip
import json
import os
import re
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"
import wyzcord

wyzcord.CONFIG = Path(tempfile.mkdtemp()) / "settings.json"
from mitmproxy.test import tflow, tutils

import host
import logins
import wyzcord_api as A
import presence


def imports_of(tree):
    """{name here: (module, name there or None for the module itself)}"""
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            out.update({a.asname or a.name: (node.module, a.name) for a in node.names})
        elif isinstance(node, ast.Import):
            out.update({a.asname or a.name: (a.name, None) for a in node.names})
    return out


class Askers:
    """Which functions in core end up in api(), also through others. ask: those that do it only when told to."""

    def __init__(self):
        self.trees = {p.stem: ast.parse(p.read_text(encoding="utf-8")) for p in (ROOT / "core").glob("*.py")}
        self.imports = {name: imports_of(tree) for name, tree in self.trees.items()}
        self.always, self.ask = {("discord_api", "api")}, {}  # ask: function -> whether it asks by default
        found = -1
        while found != len(self.always) + len(self.ask):
            found = len(self.always) + len(self.ask)
            for module, tree in self.trees.items():
                for f in tree.body:
                    if isinstance(f, ast.FunctionDef) and self.asks(f, module, self.imports[module]):
                        self._add(module, f)

    def _add(self, module, f):
        args = f.args.args
        default = dict(zip(reversed([a.arg for a in args]), reversed(f.args.defaults), strict=False)).get("ask")
        if any(a.arg == "ask" for a in args):
            self.ask[module, f.name] = isinstance(default, ast.Constant) and default.value is True
        else:
            self.always.add((module, f.name))

    def _target(self, node, module, imports):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            there, inside = imports.get(node.value.id, (None, None))
            to = (there, node.attr) if inside is None else None
        elif isinstance(node, ast.Name):
            to = imports.get(node.id, (module, node.id))
        else:
            to = None
        while to and to[1] in self.imports.get(to[0], ()):  # wyzcord_api only passes them on
            to = self.imports[to[0]][to[1]]
        return to

    def asks(self, tree, module, imports):
        for node in ast.walk(tree):
            if isinstance(node, (ast.Name, ast.Attribute)) and self._target(node, module, imports) in self.always:
                return True
            if isinstance(node, ast.Call):
                to = self._target(node.func, module, imports)
                if to in self.ask:
                    told = next((k.value for k in node.keywords if k.arg == "ask"), ast.Constant(self.ask[to]))
                    if not (isinstance(told, ast.Constant) and told.value is False):
                        return True
        return False

    def asks_in(self, source):
        tree = ast.parse(source)
        return self.asks(tree, None, imports_of(tree))


def test_the_check_itself():
    find = Askers()
    for source in (
        "from wyzcord_api import api\napi('GET', '/x')",
        "import wyzcord_api\nwyzcord_api.api('GET', '/x')",
        "import wyzcord_guilds\nwyzcord_guilds.roles('1', ask=True)",
        "import wyzcord_guilds\ndef f(ask=False):\n    wyzcord_guilds.guild_name('1', ask=ask)",
        "from wyzcord_api import guild_names\nguild_names()",
        "from wyzcord_api import find_user\nfind_user('1')",
        "import role_info\nrole_info.copy_colour(None, '1')",
        "import role_info\nrole_menu('x', role_info.copy_colour)",
        "from wyzcord_api import fetch_message as get\nget('1', '2')",
    ):
        assert find.asks_in(source), source
    for source in (
        "import wyzcord_guilds\nwyzcord_guilds.roles('1')",
        "from wyzcord_api import guild_names, known_user\nguild_names(ask=False), known_user('1')",
        "'text'.find('t')",
    ):
        assert not find.asks_in(source), source


def test_core_safety():
    class Clock:
        def __init__(self):
            self.t = 1000.0
            self.slept = []

        def __call__(self):
            return self.t

        def sleep(self, s):
            self.slept.append(round(s, 3))
            self.t += s

    calls = []
    answers = []  # (status, headers, body) to give, in order; default 200 {}

    def fake_send(method, url_path, data, headers, timeout, host=None):
        calls.append({"method": method, "path": url_path, "data": data, "headers": dict(headers)})
        if answers:
            status, hdrs, body = answers.pop(0)
            if status == "boom":
                raise OSError("network down")
            return status, hdrs, json.dumps(body).encode() if body is not None else b""
        return 200, {}, b"{}"

    A._send = fake_send

    def fresh():
        clock = Clock()
        A._limiter = A.Limiter(clock=clock, sleep=clock.sleep)
        calls.clear()
        answers.clear()
        A._log_once.clear()
        return clock

    def phoenix_request(path="/api/v9/users/@me", method="GET", **extra):
        f = tflow.tflow()
        f.request = tutils.treq(method=method.encode(), path=path.encode(), host="discord.com", port=443)
        f.request.headers.clear()
        for k, v in [
            ("host", "discord.com"),
            ("authorization", "TOKEN-1"),
            ("user-agent", "Discord-Phoenix/2.0 (Windows)"),
            ("x-super-properties", "eyJvcyI6IldpbmRvd3MifQ=="),
            ("x-discord-locale", "en-US"),
            ("x-discord-timezone", "Europe/Athens"),
            ("accept-language", "en-US"),
            ("accept-encoding", "gzip, br"),
            ("cookie", "__dcfduid=a"),
            ("cookie", "__sdcfduid=b"),
            ("content-type", "application/json"),
            ("content-length", "2"),
            ("x-context-properties", "eyJsb2NhdGlvbiI6IngifQ=="),
        ] + list(extra.items()):
            f.request.headers.add(k, v)
        f.request.content = b"{}"
        return f

    A.API_HEADERS.clear()
    assert A.api("GET", "/users/@me") == (0, None) and not calls, "no login seen yet: nothing is sent"
    wyzcord.request(phoenix_request("/api/v10/channels/1/messages"))
    h = A.API_HEADERS
    assert h["authorization"] == "TOKEN-1" and h["user-agent"] == "Discord-Phoenix/2.0 (Windows)"
    assert h["x-super-properties"] == "eyJvcyI6IldpbmRvd3MifQ==" and h["x-discord-timezone"] == "Europe/Athens"
    assert h["x-discord-locale"] == "en-US" and h["accept-encoding"] == "gzip, br"
    assert h["cookie"] == "__dcfduid=a; __sdcfduid=b", h["cookie"]
    for per_request in ("content-type", "content-length", "x-context-properties", "host"):
        assert per_request not in h, per_request
    assert A.API_BASE == {"host": "discord.com", "path": "/api/v10"}

    fresh()
    with A.user_context():
        assert A.api("GET", "/users/@me")[0] == 200
        assert A.api("PATCH", "/users/@me/settings", {"a": 1})[0] == 200
    assert calls[0]["path"] == "/api/v10/users/@me" and calls[0]["headers"] == h and calls[0]["data"] is None
    assert calls[1]["headers"] == dict(h, **{"content-type": "application/json"}) and calls[1]["data"] == b'{"a":1}'
    with A.user_context():
        A.api("POST", "/guilds/1/stickers", A.WithFile({"name": "é"}, ("a.png", "image/png", b"\x00\r\n")))
    kind, edge = calls[2]["headers"]["content-type"].split("; boundary=")
    parts = calls[2]["data"].split(b"--" + edge.encode())
    assert kind == "multipart/form-data" and len(parts) == 4 and parts[3] == b"--\r\n"
    assert parts[1].endswith('name="name"\r\n\r\né\r\n'.encode())
    assert parts[2].endswith(b'filename="a.png"\r\ncontent-type: image/png\r\n\r\n\x00\r\n\r\n'), parts[2]
    assert A.api("GET", "//evil.example/x") == (0, None) and A.api("GET", "users") == (0, None)

    fresh()
    A._send = lambda *a: (200, {"content-encoding": "gzip"}, gzip.compress(b'{"ok":true}'))
    with A.user_context():
        assert A.api("GET", "/users/@me") == (200, {"ok": True})
    A._send = fake_send
    print("headers ok")

    clock = fresh()
    with A.user_context():
        for i in range(A.BURST):
            A.api("GET", f"/channels/{100000000000000000 + i}")
        assert clock.slept == [], "a short burst goes at once"
        A.api("GET", "/channels/200000000000000000")
        assert clock.slept == [round(1 / A.RATE, 3)], clock.slept
        clock.t += 100
        clock.slept.clear()
        A.api("GET", "/channels/300000000000000000/messages?limit=1")
        A.api("GET", "/channels/300000000000000000/messages?limit=2")
        assert clock.slept == [A.ROUTE_GAP], "same route: ROUTE_GAP apart"
    assert A.route_of("GET", "/users/123456789012345678/profile") == "GET /users/:id/profile"
    assert (
        A.route_of("GET", "/channels/123456789012345678/messages/123456789012345679")
        == "GET /channels/123456789012345678/messages/:id"
    )
    print("limiter ok")

    clock = fresh()
    answers.append((429, {}, {"retry_after": 5, "global": False}))
    with A.user_context():
        assert A.api("GET", "/channels/400000000000000000")[0] == 429
        assert len(calls) == 1, "a 429 is never retried by api()"
        clock.slept.clear()
        A.api("GET", "/channels/400000000000000000")
        assert clock.slept and clock.slept[0] >= 5, clock.slept
        clock.t += 100
        clock.slept.clear()
        answers.append((429, {"x-ratelimit-scope": "global"}, {"retry_after": 8, "global": True}))
        A.api("GET", "/users/@me")
        A.api("GET", "/channels/500000000000000000")  # the global block applies to every route
        assert clock.slept and clock.slept[0] >= 8, clock.slept
        clock.t += 100
        clock.slept.clear()
        answers.append((200, {"x-ratelimit-remaining": "0", "x-ratelimit-reset-after": "3.5"}, {}))
        A.api("GET", "/channels/600000000000000000")
        A.api("GET", "/channels/600000000000000000")
        assert clock.slept == [3.5], clock.slept
        clock.t += 100
        clock.slept.clear()
        answers.extend([("boom", None, None), (503, {}, None)])
        assert A.api("GET", "/channels/700000000000000000") == (0, None)
        A.api("GET", "/channels/700000000000000000")
        A.api("GET", "/channels/700000000000000000")
        assert clock.slept == [2.0, 4.0], "errors: a growing pause, " + str(clock.slept)
        answers.append((429, {}, {"retry_after": 600}))
        A.api("GET", "/channels/800000000000000000")
        n = len(calls)
        st, body = A.api("GET", "/channels/800000000000000000")
        assert st == 429 and body["wyzcord"] and body["retry_after"] > 500 and len(calls) == n
    print("429 / rate-limit headers / errors ok")

    fresh()
    answers.append((401, {}, {"message": "401: Unauthorized", "code": 0}))
    with A.user_context():
        assert A.api("GET", "/users/@me")[0] == 401
        assert A.api("GET", "/users/@me") == (0, None) and len(calls) == 1
        wyzcord.request(phoenix_request(authorization="TOKEN-2"))
        A.API_HEADERS["authorization"] = "TOKEN-2"
        A._limiter.auth_bad = "TOKEN-1"
        assert A.api("GET", "/users/@me")[0] == 200 and len(calls) == 2
    print("401 ok")

    clock = fresh()
    for method, path in [
        ("POST", "/channels/1/messages"),
        ("PATCH", "/channels/1/messages/2"),
        ("PUT", "/channels/1/messages/2/reactions/x/@me"),
        ("DELETE", "/channels/1/messages/2"),
        ("POST", "/read-states/ack-bulk"),
        ("PATCH", "/users/@me/guilds/1/settings"),
        ("POST", "/users/@me/relationships"),
        ("PUT", "/guilds/1/members/@me"),
    ]:
        assert A.api(method, path, {}) == (0, None), (method, path)
    assert not calls
    assert A.api("POST", "/applications/123/external-assets", {"urls": ["https://x"]})[0] == 200, (
        "an asset lookup is a read"
    )
    with A.user_context():
        assert A.api("POST", "/channels/1/messages", {"content": "hi"})[0] == 200, "yours: sent"
    done = []
    t = threading.Thread(target=A.user_action(lambda: done.append(A.api("PATCH", "/channels/1/messages/2", {}))))
    t.start()
    t.join()
    assert done == [(200, {})], "a thread your command started still counts as yours"

    clock = fresh()
    assert A.api("GET", "/channels/900000000000000000") == (200, {})
    assert A.api("GET", "/channels/900000000000000000") == (200, {}) and len(calls) == 1, "cached"
    clock.t += A.AUTO_CACHE + 1
    A.api("GET", "/channels/900000000000000000")
    assert len(calls) == 2, "asked again after AUTO_CACHE"

    fresh()
    gate = threading.Event()
    slow_calls = []

    def slow_send(*a):
        slow_calls.append(a)
        gate.wait(2)
        return 200, {}, b'{"id":"1"}'

    A._send = slow_send
    got = []
    ts = [threading.Thread(target=lambda: got.append(A.api("GET", "/users/111111111111111111"))) for _ in range(4)]
    for t in ts:
        t.start()
    time.sleep(0.2)
    gate.set()
    for t in ts:
        t.join()
    A._send = fake_send
    assert len(slow_calls) == 1 and got == [(200, {"id": "1"})] * 4, (len(slow_calls), got)

    clock = fresh()
    for i in range(A.AUTO_PER_MINUTE):
        assert A.api("GET", f"/users/{200000000000000000 + i}")[0] == 200
        clock.t += 1.5
    st, body = A.api("GET", "/users/299999999999999999")
    assert st == 429 and body["wyzcord"] and len(calls) == A.AUTO_PER_MINUTE, (st, len(calls))
    with A.user_context():
        assert A.api("GET", "/users/299999999999999999")[0] == 200, "yours aren't capped"
    clock.t += 61
    assert A.api("GET", "/users/288888888888888888")[0] == 200, "a minute later: room again"
    clock = fresh()
    for i in range(359):  # one every 10 seconds
        A.api("GET", f"/users/{300000000000000000 + i}")
        clock.t += 10
    assert len(calls) == A.AUTO_PER_HOUR, len(calls)
    with A.user_context():
        assert A.api("GET", "/users/399999999999999999")[0] == 200, "yours aren't capped"
    clock.t += 20
    assert A.api("GET", "/users/388888888888888888")[0] == 200, "an hour after the first: room again"
    print("automatic requests ok")

    fresh()
    mod = types.ModuleType("wyzcord_plugin_fake")
    mod.NAME = "FakePlugin"
    exec("from wyzcord_api import api\ndef ask():\n    return api('GET', '/users/123456789012345678')", mod.__dict__)
    real_hook = A.hooks["plugin_enabled"]
    A.hooks["plugin_enabled"] = lambda name: name != "FakePlugin"
    assert mod.ask() == (0, None) and not calls, "an automatic request from a plugin that's off"
    with A.user_context():
        assert mod.ask()[0] == 200, "a command for it still works"
    A.hooks["plugin_enabled"] = lambda name: True
    assert mod.ask()[0] == 200
    A.hooks["plugin_enabled"] = real_hook
    wyzcord.CONFIG.write_text(json.dumps({"plugins": {"WhoReacted": True}}))
    assert real_hook("WhoReacted") and not real_hook("ValidUser")
    print("plugins that are off ok")

    injected = []
    wyzcord.ctx = types.SimpleNamespace(
        master=types.SimpleNamespace(commands=types.SimpleNamespace(call=lambda *a: injected.append(a)))
    )
    wyzcord.LOOP = None
    flow = tflow.twebsocketflow()
    flow.metadata["wyzcord_seq"] = 1
    wyzcord.GATEWAYS.add(flow)
    REAL_PRESENCE_GAP = wyzcord.PRESENCE_GAP
    wyzcord.PRESENCE_GAP = 0.3
    wyzcord.CONFIG.write_text(json.dumps({"plugins": {}}))

    class Msg:
        def __init__(self, payload):
            self.content = json.dumps(payload).encode()

    p = {"status": "online", "since": 0, "afk": False, "activities": []}
    assert wyzcord.on_client_message(Msg({"op": 3, "d": p}), flow) is None
    wyzcord.resend_presence()
    assert injected == [], "Discord already has exactly this presence: not sent again"
    logins.of(flow)["presence"]["status"] = "dnd"
    wyzcord.resend_presence()
    wyzcord.resend_presence()
    assert injected == [], "within PRESENCE_GAP of Phoenix's own: waits"
    time.sleep(0.6)
    assert len(injected) == 1, injected
    assert injected[0][2] is False and json.loads(injected[0][3])["d"]["status"] == "dnd", "to Discord, once"
    wyzcord.resend_presence()
    time.sleep(0.4)
    assert len(injected) == 1, "the same presence again: nothing"
    wyzcord.GATEWAYS.discard(flow)
    wyzcord.PRESENCE_GAP = REAL_PRESENCE_GAP
    print("presence resends ok")

    assert wyzcord.on_client_message(Msg({"op": 13, "d": {"channel_id": host.OLD_CHAT_ID}})) is A.DROP
    assert wyzcord.on_client_message(Msg({"op": 13, "d": {"channel_id": "123"}})) is None

    def ack_bulk(states):
        f = tflow.tflow()
        f.request = tutils.treq(method=b"POST", path=b"/api/v9/read-states/ack-bulk", host="discord.com", port=443)
        f.request.headers["host"] = "discord.com"
        f.request.headers["content-type"] = "application/json"
        f.request.content = json.dumps({"read_states": states}).encode()
        wyzcord.request(f)
        return f

    f = ack_bulk([{"channel_id": host.OLD_CHAT_ID, "message_id": "5"}, {"channel_id": "77", "message_id": "6"}])
    assert f.response is None and json.loads(f.request.content)["read_states"] == [
        {"channel_id": "77", "message_id": "6"}
    ]
    f = ack_bulk([{"channel_id": host.OLD_CHAT_ID, "message_id": "5"}])
    assert f.response is not None and f.response.status_code == 204
    print("made-up ids ok")

    leaks = []
    for path in sorted((ROOT / "plugins").glob("*/plugin.py")):
        src = path.read_text(encoding="utf-8")
        auth = [line for line in src.splitlines() if re.search(r"""["']authorization["']\s*:""", line, re.I)]
        # spotify_controls sends Spotify's own token (from Discord) to Spotify
        auth = [line for line in auth if '"Bearer " + bearer' not in line]
        if "API_HEADERS" in src or auth:
            leaks.append(path.parent.name)
    assert not leaks, "plugins that could send Discord's login elsewhere: " + ", ".join(leaks)
    print("no token to third parties ok")

    DISCORD_API = re.compile(
        r"(?:discord(?:app)?\.com|discord\.gg)/api\b|\bwyzcord_api\s*\.\s*API_BASE\b|import[^\n]*\bAPI_BASE\b"
    )
    OWN_CLIENT = re.compile(
        r"^\s*(?:import|from)\s+(?:http\.client|requests|httpx|aiohttp|socket|ssl|websocket|websockets|urllib3)\b", re.M
    )
    INTERNALS = re.compile(
        r"\bwyzcord_api\s*\.\s*(?:_send|_conn|_limiter|Limiter|_refused)\b|"
        r"from\s+wyzcord_api\s+import[^\n]*\b(?:_send|_conn|_limiter|Limiter|_refused)\b"
    )
    # plugins allowed their own sockets, and why (never to Discord)
    LOCAL_SOCKETS = {"xs_overlay": 'HOST = "127.0.0.1"'}
    outside = []
    for path in sorted((ROOT / "plugins").glob("*/plugin.py")):
        src = path.read_text(encoding="utf-8")
        if path.parent.name in LOCAL_SOCKETS:
            assert LOCAL_SOCKETS[path.parent.name] in src, (
                path.parent.name + " talks to something other than this computer now"
            )
            src = OWN_CLIENT.sub("", src)
        for rx, what in (
            (DISCORD_API, "its own Discord API URL"),
            (OWN_CLIENT, "its own HTTP client"),
            (INTERNALS, "wyzcord_api internals"),
        ):
            if rx.search(src):
                outside.append(f"{path.parent.name}: {what}")
    # wyzcord.py only proxies Phoenix's traffic
    for path in sorted((ROOT / "core").glob("*.py")):
        if path.name != "wyzcord_api.py" and DISCORD_API.search(path.read_text(encoding="utf-8")):
            outside.append(f"core/{path.name}: its own Discord API URL")
    assert not outside, "calls Discord outside wyzcord_api.api(): " + "; ".join(outside)

    assert DISCORD_API.search('urlopen("https://discord.com/api/v10" + p)') and not DISCORD_API.search(
        '"https://discord.com/channels/1/2"'
    )
    print("no plugin calls Discord outside wyzcord_api ok")

    doc = (ROOT / "docs" / "discord-requests.md").read_text(encoding="utf-8")
    inventory = doc.split("## Inventory", 1)[1].split("### Core", 1)[0]
    rows = {}  # lower-case name -> its rows
    for line in inventory.splitlines():
        if line.startswith("| "):
            for n in line.split("|")[1].split(","):
                rows.setdefault(n.strip().lower(), []).append(line)
    find, undocumented, quiet = Askers(), [], []
    for path in sorted((ROOT / "plugins").glob("*/plugin.py")):
        src = path.read_text(encoding="utf-8")
        m = re.search(r"^NAME\s*=\s*[\"']([^\"']+)", src, re.M)
        if m and find.asks_in(src) and m.group(1).lower() not in rows:
            undocumented.append(m.group(1))
        elif m and not find.asks_in(src) and m.group(1).lower() in rows:
            quiet.append(m.group(1))
    assert not undocumented, "plugins asking Discord that docs/discord-requests.md doesn't list: " + ", ".join(
        undocumented
    )
    # listed for something else than a request through api()
    others = {
        "AccountPanelServerProfile", "AutoDndWhilePlaying", "CustomCommands", "CustomIdle", "GameActivityToggle",
        "IgnoreActivities", "MentionAvatars", "ReviewDB", "SpotifyShareCommands",
    }  # fmt: skip
    assert set(quiet) <= others, "docs/discord-requests.md lists plugins that ask nothing: " + ", ".join(quiet)
    names = {
        re.search(r"^NAME\s*=\s*[\"']([^\"']+)", p.read_text(encoding="utf-8"), re.M).group(1).lower()
        for p in (ROOT / "plugins").glob("*/plugin.py")
        if re.search(r"^NAME\s*=", p.read_text(encoding="utf-8"), re.M)
    }
    listed = set()
    for row in re.findall(r"^\| ([^|`]+?) (?:\(`[^)]*`\) )?\|", inventory, re.M):
        for n in row.split(","):
            n = n.strip()
            if n and n not in ("Rule", "Plugin", "What") and not set(n) <= set("- "):
                listed.add(n)
    gone = sorted(n for n in listed if n.lower() not in names)
    assert not gone, "docs/discord-requests.md lists plugins that don't exist: " + ", ".join(gone)
    for const, value in (
        ("BURST", A.BURST),
        ("RATE", A.RATE),
        ("ROUTE_GAP", A.ROUTE_GAP),
        ("AUTO_PER_MINUTE", A.AUTO_PER_MINUTE),
        ("AUTO_PER_HOUR", A.AUTO_PER_HOUR),
        ("AUTO_CACHE", A.AUTO_CACHE),
        ("PRESENCE_GAP", wyzcord.PRESENCE_GAP),
        ("SWITCH_GAP", presence.SWITCH_GAP),
    ):
        shown = re.search(r"`" + const + r"` = ([\d.]+)", doc)
        assert shown and float(shown.group(1)) == float(value), (
            f"docs say {const} = {shown and shown.group(1)}, code {value}"
        )
    assert f"{int(A.MAX_WAIT[True])} s (automatic)" in doc and f"{int(A.MAX_WAIT[False])} s (yours)" in doc
    bs = (ROOT / "plugins" / "better_sessions" / "plugin.py").read_text(encoding="utf-8")
    mi = re.search(r"^MIN_INTERVAL = (\d+)", bs, re.M).group(1)
    assert f"at most every {mi} min" in doc and f"never under {mi}" in doc
    for folder, name, const, words in (
        ("valid_reply", "ValidReply", "PER_MINUTE", "{} a minute"),
        ("who_reacted", "WhoReacted", "PER_HOUR", "{} an hour"),
        ("message_link_embeds", "MessageLinkEmbeds", "PER_HOUR", "{} an hour"),
        ("expression_manager", "ExpressionManager", "MAX_CLONES", "{} at most"),
    ):
        src = (ROOT / "plugins" / folder / "plugin.py").read_text(encoding="utf-8")
        shown = words.format(re.search(r"^" + const + r" = (\d+)", src, re.M).group(1))
        assert any(shown in line for line in rows[name.lower()]), (name, shown)
    mle = re.search(
        r"^GAP = ([\d.]+)", (ROOT / "plugins" / "message_link_embeds" / "plugin.py").read_text(encoding="utf-8"), re.M
    ).group(1)
    assert f"{mle} s apart" in next(line for line in doc.splitlines() if line.startswith("| MessageLinkEmbeds |"))
    print("docs/discord-requests.md matches the code ok")


if __name__ == "__main__":
    test_the_check_itself()
    test_core_safety()
