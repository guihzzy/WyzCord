# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on Vencord's BetterSessions (index.tsx, utils.ts), GPL-3.0-or-later,
# Copyright (c) 2023 Vendicated and contributors.
# Other parts are based on phoecord's better_sessions.rs, GPL-3.0-or-later,
# Copyright (C) 2026 Cheterin Group. Changed for wyzcord, December 2026.
"""Tells you when a new device logs in to your account, and shows the names you gave your devices. Discord never sees
those. A reconnect sends READY again, so two checks are always MIN_INTERVAL apart, to keep the requests few."""

import threading
import time

from logs import log
from logs import what as why
from wyzcord_api import api, config, define_settings, hooks, notify, save_config

NAME = "BetterSessions"
DESCRIPTION = "Tells you when a new device logs in to your account, and gives devices a name"
CATEGORY = "Privacy"

lock = threading.Lock()


def table(key):
    found = config(NAME).get(key)
    return found if isinstance(found, dict) else {}


def rename(device, name):
    with lock:
        names = {**table("names"), device: " ".join(name.split())[:60]}
        save_config(NAME, {**config(NAME), "names": {d: n for d, n in names.items() if n}})


def name_rows():
    names, devices = table("names"), table("devices")
    text = (
        "Only you see them, on Discord's Devices page" if devices else "Open Devices in Discord's settings to fill this"
    )
    rows = {"devices": {"type": "info", "label": "Names for your devices", "description": text}}
    for device, (what, where) in devices.items():
        rows[f"name:{device}"] = {
            "type": "string",
            "label": what,
            "description": where,
            "options": [("", "Delete")] if device in names else [],
            "get": lambda device=device: names.get(device, ""),
            "set": lambda name, device=device: rename(device, name),
        }
    return rows


SETTINGS = define_settings(
    NAME,
    {
        "backgroundCheck": {
            "type": "bool",
            "label": "Watch for new logins",
            "description": "Looks again while Discord runs, not only when it starts",
            "default": False,
        },
        "checkInterval": {
            "type": "number",
            "label": "Check every",
            "description": "Minutes between two looks for new logins",
            "default": 20,
        },
    },
    more=name_rows,
)

MIN_INTERVAL = 10  # minutes, whatever checkInterval says
state = {"loop": False, "checked": -1e9}  # time.monotonic()


def sessions_in(data):
    found = data.get("user_sessions") if isinstance(data, dict) else None
    return [s for s in found or [] if isinstance(s, dict) and s.get("id_hash")]


def fetch():
    status, data = api("GET", "/auth/sessions")
    return sessions_in(data) if status == 200 and isinstance(data, dict) else None


def about(session):
    """("Linux · Discord Client", "Athens, Greece")"""
    ci = session.get("client_info") or {}
    return [f"{ci.get('os') or 'Unknown'} · {ci.get('platform') or 'Unknown'}", str(ci.get("location") or "")]


def learn(cfg, sessions):
    cfg["devices"] = {s["id_hash"]: about(s) for s in sessions}
    cfg["names"] = {d: n for d, n in table("names").items() if d in cfg["devices"]}
    return cfg


def check():
    sessions = fetch()
    if sessions is None:
        return
    with lock:
        cfg = config(NAME)
        known = cfg.get("known")
        new = [s for s in sessions if s["id_hash"] not in known] if isinstance(known, list) else []
        cfg["known"] = sorted(s["id_hash"] for s in sessions)  # forgets the ones that are gone
        try:
            save_config(NAME, learn(cfg, sessions))
        except OSError as error:  # the next check saves it
            log.warning("BetterSessions: the devices weren't saved: %s", why(error))
    for s in new:
        ci = s.get("client_info") or {}
        notify(
            f"A device logged in to your account: {ci.get('os') or '?'} · {ci.get('platform') or '?'} · "
            f"{ci.get('location') or '?'}. Not you? Log it out in Discord's Settings, under Devices."
        )


def loop():
    try:
        while True:
            time.sleep(max(MIN_INTERVAL, SETTINGS.store.checkInterval) * 60)
            if not (hooks["plugin_enabled"](NAME) and SETTINGS.store.backgroundCheck):
                return  # the next READY starts it again
            if time.monotonic() - state["checked"] < MIN_INTERVAL * 60:
                continue  # a READY check just ran
            state["checked"] = time.monotonic()
            check()
    finally:
        with lock:
            state["loop"] = False


def on_response(req, data):
    """The system stays, since its icon depends on it."""
    if req.method != "GET" or req.wyzcord_path != "/auth/sessions" or not (sessions := sessions_in(data)):
        return False
    with lock:
        cfg = learn(dict(config(NAME)), sessions)
        if cfg != config(NAME):
            save_config(NAME, cfg)
    names = cfg["names"]
    for s in sessions:
        if s["id_hash"] in names:
            ci = s.get("client_info") or {}
            where = " · ".join(str(ci[k]) for k in ("platform", "location") if ci.get(k))
            s["client_info"] = {**ci, "platform": names[s["id_hash"]], "location": where}
    return bool(names)


EVENTS = ("READY",)


def on_dispatch(event, data):
    if event == "READY":
        if time.monotonic() - state["checked"] >= MIN_INTERVAL * 60:
            state["checked"] = time.monotonic()
            threading.Thread(target=check, daemon=True, name="wyzcord-bettersessions-check").start()
        with lock:
            start = SETTINGS.store.backgroundCheck and not state["loop"]
            state["loop"] = state["loop"] or start
        if start:
            threading.Thread(target=loop, daemon=True, name="wyzcord-bettersessions").start()
    return False
