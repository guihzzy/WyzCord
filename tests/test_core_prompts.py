# SPDX-License-Identifier: GPL-3.0-or-later
"""Restart prompt, "wyzcord loaded" notification, desktop notifications."""

import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"  # no bridge thread, no live files
from helpers import wait_for
from mitmproxy import websocket
from mitmproxy.test import tflow
from wsproto.frame_protocol import Opcode

import connections_page
import desktop
import notices
import wyzcord
import wyzcord_native


def test_core_prompts():
    wyzcord.CONFIG = Path(tempfile.mkdtemp()) / "settings.json"
    wyzcord_native.DIR = wyzcord.CONFIG.parent / "wyzcord"
    wyzcord_native.ACTIVE = wyzcord_native.DIR / "native-active"
    wyzcord_native.NOTICES = wyzcord_native.DIR / "native-notices.txt"
    wyzcord_native.NOTICES_ACTIVE = wyzcord_native.DIR / "native-notices-active"
    connections_page.hooks["native_page"] = lambda: False
    P = {p.NAME: p for p in wyzcord.PLUGINS}
    assert not wyzcord.DESKTOP_ALERTS, "tests must never show real notifications by default"

    # every desktop notification goes here instead of the screen
    shown = []
    real_desktop_notify = notices.desktop_notify
    notices.desktop_notify = lambda text, title="wyzcord", action=None: shown.append((text, title, action)) or True
    restarts = []
    wyzcord.restart_discord = lambda: restarts.append(1)

    def on(name):
        return (
            bool(json.loads(wyzcord.CONFIG.read_text(encoding="utf-8"))["plugins"].get(name))
            if wyzcord.CONFIG.exists()
            else False
        )

    assert wyzcord.restart_needed("ShowMeYourName") is True
    assert wyzcord.restart_needed("CustomIdle") is False
    assert wyzcord.restart_needed("NoTrack") is True
    assert wyzcord.restart_needed("TextReplace") is False
    sm = P["ShowMeYourName"]
    saved = {h: getattr(sm, h) for h in wyzcord.ALL_HOOKS if hasattr(sm, h)}
    for h in saved:
        delattr(sm, h)
    assert wyzcord.restart_needed("ShowMeYourName") is True
    sm.on_command = lambda args: "x"
    assert wyzcord.restart_needed("ShowMeYourName") is False
    del sm.on_command
    for h, f in saved.items():
        setattr(sm, h, f)
    sm.RESTART_NEEDED = False
    assert wyzcord.restart_needed("ShowMeYourName") is False  # the plugin says so
    del sm.RESTART_NEEDED
    P["CustomIdle"].RESTART_NEEDED = True
    assert wyzcord.restart_needed("CustomIdle") is True
    del P["CustomIdle"].RESTART_NEEDED
    on_click = [
        "CopyFileContents",
        "CopyUserURLs",
        "FriendInvites",
        "ReverseImageSearch",
        "ShowConnections",
        "Translate",
        "UnsuppressEmbeds",
        "ViewRaw",
        "VoiceDownload",
        "petpet",
        "ServerInfo",
        "MemberCount",
        "PauseInvitesForever",
        "PermissionsViewer",
        "KeywordNotify",
    ]
    for n in on_click:
        assert P[n].RESTART_NEEDED is False and wyzcord.restart_needed(n) is False, n
    for p in wyzcord.PLUGINS:
        if [h for h in wyzcord.ALL_HOOKS if hasattr(p, h)] == ["on_command"] and not getattr(p, "NATIVE", False):
            assert wyzcord.restart_needed(p.NAME) is False, p.NAME

    assert wyzcord.restart_needed("NoSuchPlugin") is False
    print("restart needed ok")

    wyzcord.DESKTOP_ALERTS = True
    wyzcord.RESTART_DELAY = 0.3
    page = wyzcord_native.hooks["set_plugin"]
    assert page is wyzcord.set_plugin_from_page
    wyzcord.set_plugin("ShowMeYourName", True)
    page("ShowMeYourName", False)
    page("NoBlockedMessages", True)
    page("ViewRaw", True)
    page("CustomIdle", True)
    page("ShowConnections", True)
    page("ShowConnections", False)
    time.sleep(0.15)
    assert not shown, "waits until the switches stop"
    assert wait_for(lambda: shown)
    time.sleep(0.5)
    assert len(shown) == 1, shown
    text, title, action = shown[0]
    assert text == "Restart Discord to apply No Blocked Messages and Show Me Your Name.", text
    assert title == "wyzcord" and action[0] == "Restart Discord"
    action[1]()
    assert restarts == [1], "the notification's button restarts Discord"
    assert not on("ShowMeYourName") and on("NoBlockedMessages") and on("ViewRaw") and not on("ShowConnections")
    shown.clear()
    page("CustomIdle", False)
    time.sleep(0.6)
    assert not shown
    fr = types.SimpleNamespace(
        wyzcord_path="/users/@me/connections/domain/showmeyourname.wyzcord",
        method="PATCH",
        json=lambda: {"visibility": 1},
    )
    connections_page.on_connection_request(fr)
    assert on("ShowMeYourName")
    assert wait_for(lambda: shown) and shown[0][0] == "Restart Discord to apply Show Me Your Name.", shown
    shown.clear()
    wyzcord.DESKTOP_ALERTS = False
    page("NoBlockedMessages", False)
    time.sleep(0.6)
    assert not shown
    print("settings page restart prompt ok")

    opts = {k: (label, v) for k, label, _d, v in wyzcord.options()}
    assert opts["load_notification"] == ("Notify me when wyzcord loads", True)
    wyzcord.DESKTOP_ALERTS = True

    def ready_through_gateway():
        f = tflow.twebsocketflow()
        f.metadata["wyzcord_gw"] = wyzcord.GatewayStream(None)
        m = websocket.WebSocketMessage(
            Opcode.TEXT, False, json.dumps({"op": 0, "t": "READY", "s": 1, "d": {"user": {"id": "42"}}}).encode()
        )
        f.websocket.messages.append(m)
        wyzcord.websocket_message(f)
        wyzcord.GATEWAYS.discard(f)

    shown.clear()
    ready_through_gateway()
    assert wait_for(lambda: shown)
    n = sum(1 for p in wyzcord.PLUGINS if wyzcord.is_enabled(p, wyzcord.settings()))
    want = "wyzcord v{} loaded · {} plugin{} on".format(wyzcord.updater.current_version(), n, "" if n == 1 else "s")
    assert shown == [(want, "wyzcord", None)], shown
    ready_through_gateway()
    time.sleep(0.2)
    assert len(shown) == 1
    assert wyzcord.loaded_notification() is None
    wyzcord.set_option("motion", False)
    assert opts["motion"][1] is True and {k: v for k, _l, _d, v in wyzcord.options()}["motion"] is False
    wyzcord._loaded["done"] = False
    wyzcord.set_option("load_notification", False)
    assert json.loads(wyzcord.CONFIG.read_text(encoding="utf-8"))["load_notification"] is False
    assert {k: v for k, _l, _d, v in wyzcord.options()}["load_notification"] is False
    ready_through_gateway()
    time.sleep(0.2)
    assert len(shown) == 1
    wyzcord.set_option("load_notification", True)
    wyzcord._loaded["done"] = False
    assert wyzcord.loaded_notification() == want
    wyzcord.DESKTOP_ALERTS = False
    assert "load_notification" in {k for k, *_ in wyzcord_native.hooks["options"]()}
    print("loaded notification ok")

    popen, which, real_name = desktop.subprocess.Popen, desktop.shutil.which, desktop.os.name
    launched = []
    desktop.subprocess.Popen = lambda args, **kw: launched.append((args, kw))
    # the flag doesn't exist on other systems
    fake_flag = not hasattr(desktop.subprocess, "CREATE_NO_WINDOW")
    if fake_flag:
        desktop.subprocess.CREATE_NO_WINDOW = 0x08000000
    try:
        desktop.os.name = "nt"
        desktop.shutil.which = (
            lambda c: r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" if c == "powershell" else None
        )
        nasty = 'v1 loaded · 3 plugins on"; Remove-Item C:\\ -Recurse; $(calc)'
        assert real_desktop_notify("**" + nasty + "**", action=("Restart", lambda: None))
        args, kw = launched[-1]
        assert args[0].endswith("powershell.exe") and "-NoProfile" in args and "Hidden" in args, args
        assert nasty not in " ".join(args), "the text never goes into the script"
        assert kw["env"]["WYZCORD_TOAST_TEXT"] == nasty and kw["env"]["WYZCORD_TOAST_TITLE"] == "wyzcord"
        assert kw["creationflags"] == desktop.subprocess.CREATE_NO_WINDOW
        assert "ToastNotificationManager" in desktop._TOAST_PS and "$env:WYZCORD_TOAST_TEXT" in desktop._TOAST_PS
        desktop.shutil.which = lambda c: "/usr/bin/notify-send" if c == "notify-send" else None
        desktop.os.name = "posix"
        assert real_desktop_notify("hi **there**")
        assert launched[-1][0] == ["notify-send", "-a", "wyzcord", "wyzcord", "hi there"], launched[-1][0]
        clicked = []
        plain_popen = desktop.subprocess.Popen

        def answers(code, said):
            asked = types.SimpleNamespace(returncode=code, communicate=lambda: (said, None))
            desktop.subprocess.Popen = lambda args, **kw: asked if "--wait" in args else plain_popen(args, **kw)

        answers(0, "go\n")
        desktop._notify_send_action(
            "wyzcord", "Restart Discord to apply X.", ("Restart Discord", lambda: clicked.append(1))
        )
        assert clicked == [1]
        answers(0, "")  # closed, not clicked
        desktop._notify_send_action("wyzcord", "x", ("Restart Discord", lambda: clicked.append(1)))
        assert clicked == [1]
        n_before = len(launched)
        answers(1, "")  # an old notify-send
        desktop._notify_send_action("wyzcord", "x", ("Restart Discord", lambda: clicked.append(1)))
        assert len(launched) == n_before + 1 and launched[-1][0] == ["notify-send", "-a", "wyzcord", "wyzcord", "x"]
        desktop.subprocess.Popen = plain_popen
        desktop.shutil.which = lambda c: "/usr/bin/osascript" if c == "osascript" else None
        assert real_desktop_notify('say "hi"', title="wyzcord", action=("Restart", lambda: None))
        args = launched[-1][0]
        assert args[0] == "osascript" and args[-2:] == ['say "hi"', "wyzcord"] and 'say "hi"' not in " ".join(args[:-2])
        desktop.shutil.which = lambda c: None
        assert real_desktop_notify("x") is False
        notices.notify("plugin alert")
        assert shown[-1] == ("plugin alert", "wyzcord", None)
    finally:
        desktop.subprocess.Popen, desktop.shutil.which, desktop.os.name = popen, which, real_name
        if fake_flag:
            del desktop.subprocess.CREATE_NO_WINDOW
    print("desktop notifications ok")


if __name__ == "__main__":
    test_core_prompts()
