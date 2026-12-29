# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on Vencord's CustomIdle (index.ts), GPL-3.0-or-later,
# Copyright (c) 2024 Vendicated and contributors. Changed for wyzcord, December 2026.
"""Changes how long you can be away before you show as idle. Phoenix sends "idle" after PHOENIX_IDLE_MINUTES and
on_send holds it back, so going idle sooner isn't possible. "afk" isn't touched: Discord uses it to send notifications
to your phone."""

import threading
import time
import weakref

from wyzcord_api import (
    config,
    connection_data,
    define_settings,
    menu_update,
    my_id,
    notify,
    presence_of,
    resend_presence,
    save_config,
    this_account,
    user_menu,
)

NAME = "CustomIdle"
DESCRIPTION = "Changes when you show as idle, and can keep you idle after you come back"
SETUP = "set the minutes in its settings"
CATEGORY = "Utility"
PHOENIX_IDLE_MINUTES = 10
BACK_ONLINE_MESSAGE = (
    "You're back, but others still see you as idle. To go online, right-click yourself in a member list: Exit Idle."
)

SETTINGS = define_settings(
    NAME,
    {
        "idleTimeout": {
            "type": "number",
            "label": "Idle timeout",
            "description": "Minutes until you show as idle, 10 or more, or 0 for never",
            "default": 10,
        },
        "remainInIdle": {
            "type": "bool",
            "label": "Stay idle",
            "description": "Keeps you idle after you come back, until you change it yourself",
            "default": True,
            "on_change": lambda on: None if on else exit_idle(),
        },
    },
)

_all = weakref.WeakSet()


class Idle:
    """One connection's: another Discord can be open with another account."""

    def __init__(self):
        self.account = None
        self.last_status = "online"  # before Phoenix made you idle
        self.timer = None
        self.allowed = False  # the timeout ran out
        self.held = False  # you came back, but remainInIdle keeps you idle
        self.since = 0  # from the idle presence we let through
        _all.add(self)

    def hold(self, on):
        """Exit Idle shows in your menu meanwhile."""
        if on != self.held:
            self.held = on
            menu_update("user", self.account or my_id())

    def let(self):
        self.allowed = True
        self.timer = None
        resend_presence()

    def reset(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self.allowed = False
        self.hold(False)


def held(user_id=None):
    """Those kept idle, of one account or all."""
    return [i for i in _all if i.held and user_id in (None, i.account or my_id())]


def _migrate():
    """The old `minutes` setting counted from Phoenix's own idle; 0 was never."""
    cfg = config(NAME)
    if "minutes" in cfg:
        m = cfg.pop("minutes")
        if "idleTimeout" not in cfg:
            cfg["idleTimeout"] = int(m) + PHOENIX_IDLE_MINUTES if m else 0
        save_config(NAME, cfg)


def auto_idle(p, last_status):
    """Idle because you left, not because you picked it."""
    return p.get("status") == "idle" and last_status != "idle" and (p.get("afk") is True or bool(p.get("since")))


def exit_idle(user_id=None):
    kept = held(user_id)
    for idle in kept:
        idle.reset()
    if kept:
        resend_presence()


def on_switch(_on):
    for idle in list(_all):
        idle.reset()


def menu_exit(user_id, _guild_id):
    exit_idle(user_id)
    return "You'll show as online again in a moment."


user_menu(NAME, "exit", "Exit Idle", menu_exit, when=lambda user_id: bool(held(user_id)))


def on_send(op, d):
    p = presence_of(op, d)
    if not p:
        return False
    idle = connection_data(Idle)
    idle.account = this_account() or idle.account
    if op == 2:  # a new connection ends being kept idle
        idle.reset()
    _migrate()
    if auto_idle(p, idle.last_status):
        idle.hold(False)
        minutes = SETTINGS.store.idleTimeout
        delay = minutes - PHOENIX_IDLE_MINUTES
        if minutes > 0 and delay <= 0:
            idle.allowed = True
        if idle.allowed:
            idle.since = p.get("since") or int(time.time() * 1000)
            return False
        if minutes > 0 and idle.timer is None:
            idle.timer = threading.Timer(delay * 60, idle.let)
            idle.timer.daemon = True
            idle.timer.start()
        p["status"] = idle.last_status
        p["since"] = 0
        return True
    # you're back, or you picked a status
    if idle.allowed and SETTINGS.store.remainInIdle and p.get("status") == idle.last_status:
        if not idle.held:
            idle.hold(True)
            notify(BACK_ONLINE_MESSAGE)
        p["status"] = "idle"
        p["since"] = idle.since
        return True
    if p.get("status") in ("online", "dnd", "idle", "invisible"):
        idle.last_status = p["status"]
    idle.reset()
    return False
