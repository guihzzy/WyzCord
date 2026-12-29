# SPDX-License-Identifier: GPL-3.0-or-later
"""mitmproxy loads core/wyzcord.py again after the updater swapped the files: every module is new then, and what
Phoenix told the old ones is kept."""

import sys
import types
from pathlib import Path

from mitmproxy.addons.script import load_script

import parity_common  # noqa: F401  (temp folders; its own copy of wyzcord goes first)

ADDON = str(Path(__file__).resolve().parent.parent / "core" / "wyzcord.py")


def test_reload():
    first = load_script(ADDON)
    api, account, guilds, local = (sys.modules[n] for n in ("wyzcord_api", "account", "wyzcord_guilds", "local_only"))
    api.API_HEADERS["authorization"] = "TOKEN"
    account.me["id"] = "42"
    account.yours.update(("41", "42"))
    session = sys.modules["logins"].sessions["s"] = sys.modules["logins"]._new("login")
    local.ours("1300000000000000007")
    guilds.on_dispatch("GUILD_CREATE", {"id": "1", "name": "One"})
    native = sys.modules["wyzcord_native"]

    second = load_script(ADDON)
    for hook in ("request", "response", "responseheaders", "websocket_message", "websocket_end"):
        assert callable(getattr(second, hook)) and getattr(second, hook) is not getattr(first, hook)
    new = sys.modules["wyzcord_api"]
    assert new is not api and new.API_HEADERS == {"authorization": "TOKEN"} and new.my_id() == "42"
    assert new.is_mine("41") and new.is_mine("42") and not new.someone_else("41"), "every account of yours"
    assert sys.modules["logins"].sessions == {"s": session}
    assert sys.modules["wyzcord_guilds"].guild_name("1") == "One"
    assert sys.modules["local_only"].is_ours("1300000000000000007"), "still kept away from Discord"
    assert native.apply_requests is sys.exit, "the old thread that reads the page's clicks ends"
    assert sys.modules["wyzcord_native"].apply_requests() is False


def test_from_a_version_with_the_chat():
    """It kept who you are in wyzcord_dm."""
    load_script(ADDON)
    older = types.ModuleType("wyzcord_dm")
    older.me, older.history, older.ENABLED = {"id": "77", "username": "bea"}, [], True
    del sys.modules["account"]
    sys.modules["wyzcord_dm"] = older
    load_script(ADDON)
    assert sys.modules["wyzcord_api"].my_id() == "77" and "wyzcord_dm" not in sys.modules
    assert sys.modules["local_only"].is_ours("1000000000000000003"), "what you write there stays on this PC"


def test_from_a_version_without_something():
    """v0.2.3 had no local_only._files."""
    load_script(ADDON)
    sys.modules["account"].me["id"] = "42"
    del sys.modules["local_only"]._files
    load_script(ADDON)
    assert sys.modules["wyzcord_api"].my_id() == "42" and hasattr(sys.modules["local_only"], "_files")


if __name__ == "__main__":
    test_reload()
    test_from_a_version_without_something()
    test_from_a_version_with_the_chat()
    print("reload ok")
