# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared setup for plugins/*/test.py: wyzcord with its plugins, fed fake traffic. No network, settings in a temp
file."""

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"
os.environ.setdefault("WYZCORD_DATA_DIR", tempfile.mkdtemp(prefix="wyzcord-test-"))  # never your real log
os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="wyzcord-test-"))  # never your real native-*.txt
import wyzcord

wyzcord.CONFIG = Path(tempfile.mkdtemp()) / "settings.json"
from mitmproxy.test import tflow, tutils

import account
import menus
import music_apps
import wyzcord_api
import wyzcord_guilds
import wyzcord_native
import open_channel
import plugin_loader

music_apps.open_reader = None  # never the players of this computer
P = {p.NAME: p for p in wyzcord.PLUGINS}
ME = "42"
account.me["id"] = ME
sent = []  # events pushed to Phoenix: (event, data)
notes = []
wyzcord_api.hooks["send_event"] = lambda e, d: sent.append((e, d))
wyzcord_api.hooks["connected"] = lambda: True
wyzcord_api.hooks["notify"] = notes.append


def menu(kind, plugin, action, *ids, target=""):
    """Clicks a plugin's entry. Returns what it told you, or None. target: the picture, emoji or marked text."""
    n = len(notes)
    a, b = (*ids, "0")[:2]
    assert menus.menu_click(kind, plugin, action, a, b, wait=True, target=target), (kind, plugin, action)
    return notes[n] if len(notes) > n else None


def native_click(lines):
    """Lines as Phoenix's menus write them to native-requests.txt. Returns what you were told once they are done."""
    wyzcord_native.REQUESTS.write_text(lines)
    notes.clear()
    wyzcord_native.apply_requests()
    for t in threading.enumerate():
        if t.name.startswith("wyzcord-menu-"):
            t.join(10)
    return list(notes)


def shows(kind, plugin, action, item):
    when = menus._menu[(kind, plugin, action)]["when"]
    return when is None or bool(when(item))


def _touch():
    t = time.time_ns() + 10**9
    os.utime(wyzcord.CONFIG, ns=(t, t))


def turn_on(*names):
    """Only these; plugin settings are reset to their defaults."""
    wyzcord.CONFIG.write_text(json.dumps({"plugins": dict.fromkeys(names, True)}))
    _touch()


def set_setting(plugin, key, value):
    """As the settings page does it."""
    P[plugin].SETTINGS.set(key, value)
    _touch()


def send(method, path, body=None):
    """Through the whole proxy; returns (flow, body Discord would get)."""
    f = tflow.tflow()
    f.request = tutils.treq(method=method.encode(), path=path.encode(), host="discord.com", port=443)
    f.request.headers["host"] = "discord.com"
    f.request.content = b""
    if body is not None:
        f.request.headers["content-type"] = "application/json"
        f.request.content = json.dumps(body).encode()
    wyzcord.request(f)
    out = json.loads(f.request.content) if f.request.content else None
    return f, out


def answer(path, data, method="GET"):
    """Returns what Phoenix gets."""
    f = tflow.tflow(resp=True)
    f.request = tutils.treq(method=method.encode(), path=path.encode(), host="discord.com", port=443)
    f.request.headers["host"] = "discord.com"
    wyzcord.request(f)
    f.response = tutils.tresp(status_code=200, content=json.dumps(data).encode())
    f.response.headers["content-type"] = "application/json"
    wyzcord.response(f)
    return json.loads(f.response.content)


def go_to(cid):
    """Opening a channel asks for its history."""
    send("GET", f"/api/v9/channels/{cid}/messages?limit=50")


def dispatch(event, data):
    """Returns wyzcord_api.DROP if one dropped it, else the (edited) data."""
    wyzcord_guilds.on_dispatch(event, data)
    open_channel.on_dispatch(event, data)
    for p in plugin_loader.active().with_hook("on_dispatch"):
        if wyzcord._call(p, "on_dispatch", event, data) is wyzcord_api.DROP:
            return wyzcord_api.DROP
    return data
