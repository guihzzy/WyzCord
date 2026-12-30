# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows how long you've been in a call. Only the voice state of this Phoenix's own session counts, not of your other
devices."""

import time

import chat_rows
import logins
from wyzcord_api import connection_data, define_settings, my_id

NAME = "CallTimer"
DESCRIPTION = "Shows how long you've been in the current call"
CATEGORY = "Voice"
NATIVE = True
RESTART_NEEDED = False

FILE = chat_rows.ChatFile("call-timer")
state = {"channel": None, "since": None}
by_pid = {}  # discord pid -> {"channel": cid, "since": ms}


class Here:
    """Of one account: another one can be connected too."""

    session = channel = pid = None


def _write(_value=None):
    FILE.clear()
    if by_pid:
        FILE.option("scoped", "1")
        FILE.option("since", "")
        for pid, info in list(by_pid.items()):
            if info.get("since"):
                FILE.set(str(pid), str(info["since"]))
    else:
        FILE.option("scoped", "0")
        FILE.option("since", state["since"] or "")
    FILE.option("format", SETTINGS.store.format)
    FILE.write()


SETTINGS = define_settings(
    NAME,
    {
        "format": {
            "type": "select",
            "label": "Format",
            "description": "How the time is written",
            "options": [("stopwatch", "Stopwatch: 1d 02:03:04"), ("human", "Words: 1d 2h 3m 4s")],
            "default": "stopwatch",
            "on_change": _write,
        },
    },
)


def joined(channel, pid=None):
    if pid:
        cur = by_pid.get(pid) or {"channel": None, "since": None}
        if channel != cur["channel"]:
            by_pid[pid] = {"channel": channel, "since": int(time.time() * 1000) if channel else None}
            _write()
        return
    if channel != state["channel"]:
        state.update(channel=channel, since=int(time.time() * 1000) if channel else None)
        _write()


def moved(here, channel):
    pid = logins.current_pid() or here.pid
    if pid:
        here.pid = pid
    before, here.channel = here.channel, channel
    cur_ch = (by_pid.get(pid) or {}).get("channel") if pid else state["channel"]
    if channel or cur_ch in (None, before):  # else the call is another account's
        joined(channel, pid)


EVENTS = ("READY", "VOICE_STATE_UPDATE")


def on_dispatch(event, data):
    if not isinstance(data, dict):
        return False
    here = connection_data(Here)
    if event == "READY":
        here.session = data.get("session_id")
        moved(here, None)  # a new session is in no call yet
    elif event == "VOICE_STATE_UPDATE":
        me = my_id()
        if me and str(data.get("user_id")) == str(me) and (not here.session or data.get("session_id") == here.session):
            moved(here, data.get("channel_id"))
    return False
