# SPDX-License-Identifier: GPL-3.0-or-later
"""InAppNotices, the proxy's half: notices go to the Phoenix that draws them (native-notices.txt), or become desktop
notifications when none can."""

import datetime
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"  # no bridge thread, no live files
from helpers import remove, wait_for

import notices
import wyzcord
import wyzcord_api
import wyzcord_guilds
import wyzcord_native


def test_in_app_notices():
    TMP = Path(tempfile.mkdtemp())
    wyzcord.CONFIG = TMP / "settings.json"
    # the bridge's files, in the temp folder (never the real ~/.config/wyzcord)
    wyzcord_native.DIR = TMP / "wyzcord"
    wyzcord_native.ACTIVE = wyzcord_native.DIR / "native-active"
    wyzcord_native.NOTICES = wyzcord_native.DIR / "native-notices.txt"
    wyzcord_native.NOTICES_ACTIVE = wyzcord_native.DIR / "native-notices-active"
    wyzcord_native.DIR.mkdir(parents=True)
    assert not wyzcord.DESKTOP_ALERTS, "tests must never show real notifications by default"

    shown = []  # desktop notifications land here instead of the screen
    notices.desktop_notify = lambda text, title="wyzcord", action=None: shown.append((text, title, action)) or True
    wyzcord.restart_discord = lambda: None
    P = {p.NAME: p for p in wyzcord.PLUGINS}

    def lines():
        try:
            return wyzcord_native.NOTICES.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []

    def phoenix(pid):
        """What the native half writes: its pid on its first frame, 0 if it gave up."""
        if pid is None:
            remove(wyzcord_native.NOTICES_ACTIVE, missing_ok=True)
        else:
            wyzcord_native.NOTICES_ACTIVE.write_text(f"{pid}\n")

    def reset():
        shown.clear()
        remove(wyzcord_native.NOTICES, missing_ok=True)

    p = P["InAppNotices"]
    assert wyzcord.is_enabled(p, wyzcord.settings())
    assert (ROOT / "plugins/in_app_notices/native.c").exists()
    print("plugin ok")

    phoenix(None)
    assert not wyzcord_native.notices_active() and not wyzcord_native.notice("t", "b")
    assert lines() == [], "nothing written while no Phoenix draws them"
    phoenix(os.getpid())
    assert wyzcord_native.notices_active()
    assert wyzcord_native.notice("wyzcord", "one\ttwo\nthree")
    assert wyzcord_native.notice("title only")
    assert lines() == ["wyzcord\tone two three", "title only\t"], lines()
    reset()
    assert wyzcord_native.notice("t", "x" * 5000)
    body = lines()[0].split("\t")[1]
    assert len(body) == wyzcord_native.NOTICE_CHARS and body.endswith("\u2026"), "a banner, not a page"
    phoenix(0)
    assert not wyzcord_native.notices_active() and not wyzcord_native.notice("x")
    phoenix(2**22 + 12345)  # a pid no process has
    assert not wyzcord_native.notices_active()
    # the C side reads it from the start then
    phoenix(os.getpid())
    wyzcord_native.NOTICES.write_text("x" * (wyzcord_native.NOTICES_MAX + 1))
    assert wyzcord_native.notice("fresh", "start")
    assert lines() == ["fresh\tstart"]
    reset()
    phoenix(None)
    threading.Timer(0.4, phoenix, args=(os.getpid(),)).start()
    t0 = time.monotonic()
    assert wyzcord_native.notice("late", "", wait=3.0)
    assert 0.3 < time.monotonic() - t0 < 2.5 and lines() == ["late\t"]
    phoenix(None)
    t0 = time.monotonic()
    assert not wyzcord_native.notice("never", "", wait=0.5) and time.monotonic() - t0 >= 0.5
    print("bridge ok")

    reset()
    phoenix(os.getpid())
    assert wyzcord.show_notice("wyzcord", "hello")
    assert lines() == ["wyzcord\thello"] and shown == []
    reset()
    phoenix(None)
    assert wyzcord.show_notice("wyzcord", "hello")
    assert lines() == [] and shown == [("hello", "wyzcord", None)]
    reset()
    assert not wyzcord.show_notice("wyzcord", "hello", in_app_only=True) and shown == []
    reset()
    phoenix(os.getpid())
    wyzcord.set_plugin("InAppNotices", False)
    assert wyzcord.show_notice("wyzcord", "hello") and lines() == [] and shown == [("hello", "wyzcord", None)]
    wyzcord.set_plugin("InAppNotices", True)
    reset()
    assert wyzcord_api.notice("MyPlugin", "did a thing") and lines() == ["MyPlugin\tdid a thing"] and shown == []
    print("show_notice ok")

    reset()
    wyzcord_api.notify("**AddAttachments**: added `a.png`")
    assert lines() == ["wyzcord\tAddAttachments: added a.png"] and shown == [], (lines(), shown)
    wyzcord.updater.hooks["notify"]("wyzcord v9 is installed. Restart Discord to use it.")
    assert lines()[-1] == "wyzcord\twyzcord v9 is installed. Restart Discord to use it."
    reset()
    phoenix(None)
    wyzcord_api.notify("**X** happened")
    assert lines() == [] and shown == [("X happened", "wyzcord", None)]
    reset()
    phoenix(os.getpid())
    wyzcord_api.notify("**Bea** said `hi`:\n> snake_case 5 > 3\nhttps://x.y/a_b")
    wyzcord_api.notify("```json\n{}\n```")
    assert lines() == ["wyzcord\tBea said hi: snake_case 5 > 3 https://x.y/a_b", "wyzcord\t{}"], lines()
    wyzcord_guilds.on_dispatch("GUILD_CREATE", {"id": "5", "channels": [{"id": "50", "type": 0, "name": "general"}]})
    assert notices.plain("<#50> <#51> <@99> <https://x.y/a>") == "#general a channel someone https://x.y/a"
    wyzcord_guilds.on_dispatch("GUILD_ROLE_CREATE", {"guild_id": "5", "role": {"id": "60", "name": "Mods"}})
    assert notices.plain("<@&60> <@&61>") == "@Mods a role"
    when = datetime.datetime(2023, 11, 4, 9, 5, 7)
    at = int(when.timestamp())
    assert notices.plain(f"<t:{at}> <t:{at}:t> <t:{at}:d>") == "4 November 2023 09:05 09:05 04/11/2023"
    assert notices.plain(f"<t:{at}:F>, <t:{at}:T>") == "Saturday, 4 November 2023 09:05, 09:05:07"
    now = int(time.time())
    assert notices.plain(f"<t:{now - 90}:R>, <t:{now + 7205}:R>") == "1 minute ago, in 2 hours"
    assert notices.plain("<t:99999999999999999:f>") == "<t:99999999999999999:f>"
    print("plugin messages ok")

    wyzcord.DESKTOP_ALERTS = True

    def prompt(name):
        wyzcord._restart_prompt["before"][name] = not wyzcord.is_enabled(P[name], wyzcord.load_settings())
        return wyzcord.send_restart_prompt()

    reset()
    wyzcord.set_plugin("ViewRaw", True)
    assert prompt("ViewRaw") == "Restart Discord to apply Copy Raw Data."
    assert lines() == ["wyzcord\tRestart Discord to apply Copy Raw Data."] and shown == []
    reset()
    phoenix(None)
    wyzcord.set_plugin("ViewRaw", False)
    text = prompt("ViewRaw")
    assert text == "Restart Discord to apply Copy Raw Data."
    assert lines() == [] and len(shown) == 1 and shown[0][0] == text and shown[0][2][0] == "Restart Discord"
    print("restart prompt ok")

    n = sum(1 for p in wyzcord.PLUGINS if wyzcord.is_enabled(p, wyzcord.settings()))
    want = "wyzcord v{} loaded · {} plugin{} on".format(wyzcord.updater.current_version(), n, "" if n == 1 else "s")
    reset()
    phoenix(os.getpid())
    wyzcord._loaded["done"] = False
    assert wyzcord.loaded_notification() == want
    assert wait_for(lambda: lines()) and lines() == ["wyzcord\t" + want[len("wyzcord ") :]] and shown == []
    reset()
    phoenix(None)
    wyzcord_native.ACTIVE.write_text(f"{os.getpid()}\n")
    wyzcord._loaded["done"] = False
    assert wyzcord.loaded_notification() == want
    time.sleep(0.5)
    assert lines() == [] and shown == []
    phoenix(os.getpid())
    assert wait_for(lambda: lines()) and shown == []
    reset()
    phoenix(None)
    remove(wyzcord_native.ACTIVE)
    wyzcord._loaded["done"] = False
    assert wyzcord.loaded_notification() == want
    assert wait_for(lambda: shown, 1.0) and shown == [(want, "wyzcord", None)] and lines() == []
    wyzcord.DESKTOP_ALERTS = False
    print("loaded notification ok")


def test_sign_in_checks():
    """Address 0 where a table lacks one, so each OS's ian_nodes must check every one it calls."""
    src = (ROOT / "plugins/in_app_notices/native.c").read_text(encoding="utf-8")
    parts = src[src.index("static uint8_t *ian_nstyle(") : src.index("static void *ian_nbanners(")]
    used = set(re.findall(r"NATIVE_AT\(ian_b, (IAN_\w+)\)", parts))
    assert {"IAN_NODE_STYLE", "IAN_NTEXT_STYLE", "IAN_NTEXT_COLOR", "IAN_NTEXT_SET"} <= used, used
    blocks = re.findall(r"ian_nodes = (b->fn\[IAN_AUTH_PAGE\][^;]*);", src)
    assert len(blocks) == 2, "one check for macOS, one for the others"
    for os_block in blocks:
        checked = set(re.findall(r"b->fn\[(IAN_\w+)\]\.addr", os_block))
        mac = "IAN_NTEXT_SET" in checked
        missing = {u for u in used if mac or not u.startswith("IAN_NTEXT")} - checked
        assert not missing, f"used unchecked: {missing}"
    print("sign-in checks ok")


if __name__ == "__main__":
    test_sign_in_checks()
    test_in_app_notices()
