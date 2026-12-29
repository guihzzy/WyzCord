# SPDX-License-Identifier: GPL-3.0-or-later
"""The gateway websocket, both ways, past the plugins. Each connection is one compressed stream, so every message is
recompressed with a stream of our own, changed or not."""

import json
import re
from urllib.parse import parse_qs, urlparse

import account
import clock
import connections_page
import devices
import discord_users
import hidden_channels
import injector
import local_only
import logins
import menus
import nested_people
import notices
import wyzcord_api
import wyzcord_guilds
import open_channel
import phoenix_access
import phoenix_fit
import plugin_loader
import presence
import volumes
from gateway_codec import GatewayStream, supported
from logs import log
from settings_store import debug


def is_gateway(flow):
    return flow.request.host.startswith("gateway") and flow.request.host.endswith(".discord.gg")


def connect(flow):
    q = parse_qs(urlparse(flow.request.path).query)
    compress = (q.get("compress") or [None])[0]
    if supported(compress):
        flow.metadata["wyzcord_gw"] = GatewayStream(compress)
    else:
        log.error("unsupported gateway compression %s; gateway plugins off", compress)
    log.info("gateway connect %s (compress=%s)", flow.request.pretty_host, compress)


def websocket_message(flow):
    injector.remember_loop()
    del flow.websocket.messages[:-1]  # mitmproxy would keep them all
    stream = flow.metadata.get("wyzcord_gw")
    if stream is None:
        return
    msg = flow.websocket.messages[-1]
    if msg.from_client:
        if debug():
            _log_client_message(msg)
        if not msg.injected and (_needs_ready(flow, msg) or on_client_message(msg, flow) is wyzcord_api.DROP):
            msg.drop()
    elif msg.injected:
        mark = next((m for m in (injector.INJECT_MARK, injector.HELD_MARK) if m in msg.content), None)
        if mark is None:
            return
        # mitmproxy glues it to the part of Discord's next message that is already here
        begun, _, ours = msg.content.partition(mark)
        flow.metadata["wyzcord_begun"] = flow.metadata.get("wyzcord_begun", b"") + begun
        msg.content = stream.encode(ours if mark is injector.INJECT_MARK else injector.take_held(flow, mark + ours))
    else:
        _on_server_message(flow, stream, msg)


def send_plugin_event(event, data):
    """on_resend plugins still change how people look. Phoenix ignores a server message without guild_id. People from
    introduce() go through all plugins, as if Discord had sent them."""
    if event == "GUILD_MEMBERS_CHUNK":
        injector.on_loop(_send_people, event, data)
        return
    if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE") and not data.get("guild_id"):
        home = (wyzcord_guilds.channel(data.get("channel_id")) or {}).get("guild_id")
        if home:
            data = dict(data, guild_id=home)
    plugins = plugin_loader.active().with_hook("on_resend") if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE") else ()
    if plugins:
        data = json.loads(json.dumps(data))
        people = nested_people.find(data)
        for p in plugins:
            plugin_loader.call(p, "on_resend", event, data)
        injector.on_loop(nested_people.refresh, people)
    injector.send_event(event, data)


def _send_people(event, data):
    data = json.loads(json.dumps(data))
    for p in plugin_loader.active().for_event(event):
        plugin_loader.call(p, "on_dispatch", event, data)
    injector.send_event(event, data)


def websocket_end(flow):
    injector.GATEWAYS.discard(flow)
    logins.ended(flow)


def _on_server_message(flow, stream, msg):
    injector.GATEWAYS.add(flow)
    msg.content = flow.metadata.pop("wyzcord_begun", b"") + msg.content
    try:
        text = stream.decode(msg.content)
    except Exception:
        log.exception(
            "gateway decode failed after %s messages; connection will likely break (%d bytes, text=%s, starts %s)",
            flow.metadata.get("wyzcord_seq"),
            len(msg.content),
            msg.is_text,
            msg.content[:4].hex(),
        )
        return
    if text is None:
        msg.content = b""  # partial zlib message, sent with the rest of it
        msg.drop()
        return
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None
    if isinstance(payload, dict) and payload.get("op") == 0:
        if payload.get("s") is not None:
            flow.metadata["wyzcord_seq"] = payload["s"]
        works = []
        if payload.get("t") == "READY":
            logins.signed_in(flow, payload.get("d"))
        with logins.from_connection(logins.of(flow)), menus.updates_together():
            result = _dispatch(payload.get("t"), payload.get("d"), works)
        if payload.get("t") == "READY":
            presence.signed_in(logins.of(flow))
        if result is wyzcord_api.DROP:
            msg.drop()  # not encoded, so our stream stays in sync
            return
        if (works and injector.hold_event(flow, payload, works)) or injector.wait_behind(flow, payload):
            msg.drop()  # goes in later, see injector.py
            return
        if result or works:
            text = injector.compact(payload)
    msg.content = stream.encode(text)


def _dispatch(event, d, works=None):
    """True if d was changed, DROP to hide it from Phoenix. What plugins return as later(work) is added to works."""
    changed = False
    logins.on_dispatch(event, d)
    try:
        wyzcord_guilds.on_dispatch(event, d)  # before plugins can change it
    except Exception:
        log.exception("the shared server view could not read %s", event)
    try:
        discord_users.on_dispatch(event, d)
    except Exception:
        log.exception("could not note the people in %s", event)
    try:
        devices.on_dispatch(event, d)
    except Exception:
        log.exception("could not note the devices in %s", event)
    try:
        hidden_channels.on_dispatch(event, d)
    except Exception:
        log.exception("could not read %s for hidden channels", event)
    try:
        open_channel.on_dispatch(event, d)
    except Exception:
        log.exception("could not bring the waiting messages up to date with %s", event)
    if event == "READY":
        changed = _on_ready(d)
    try:
        clock.on_dispatch(event, d)
    except Exception:
        log.exception("could not read the time format in %s", event)
    try:
        changed |= volumes.on_dispatch(event, d)
    except Exception:
        log.exception("could not read the volumes in %s", event)
    people = nested_people.find(d) if event in nested_people.EVENTS else []
    for p in plugin_loader.active().for_event(event):
        result = plugin_loader.call(p, "on_dispatch", event, d)
        if result is wyzcord_api.DROP:
            log.info("%s dropped %s", getattr(p, "NAME", "?"), event)
            return result
        if isinstance(result, wyzcord_api.Later):
            if works is not None:
                works.append(logins.keeping(result.work))
        elif result:
            changed = True
    nested_people.refresh(people)
    if debug():
        log.info("GW event %s%s", event, " (changed by plugin)" if changed else "")
    return changed


def _on_ready(d):
    changed = False
    nested_people.reset()
    try:
        account.on_ready(d)
        wyzcord_api.menu_update("user", *account.yours)  # entries that are only in your own menu
        # also in GET /users/@me/connections
        changed = isinstance(d, dict) and connections_page.on_connections_response(d.get("connected_accounts"))
    except Exception:
        log.exception("could not read READY")
    try:
        changed |= isinstance(d, dict) and phoenix_access.open_phoenix(d.get("apex_experiments"))
    except Exception:
        log.exception("could not read READY's experiments")
    try:
        phoenix_fit.on_ready()
    except Exception:
        log.exception("could not check what fits this Phoenix")
    try:
        notices.loaded_notification()
    except Exception:
        log.exception("could not show the wyzcord loaded notification")
    return changed


def _needs_ready(flow, msg):
    """A proxy that is new, after a crash for example, has seen no READY of this account, and a resumed session gets
    none: end the session, so Phoenix logs in anew."""
    if not re.search(rb'"op"\s*:\s*6\b', msg.content):
        return False
    try:
        payload = json.loads(msg.content)
        if payload.get("op") != 6 or logins.resumes(flow, payload["d"]):
            return False
        injector.inject(flow, True, injector.INJECT_MARK + injector.compact({"op": 9, "d": False}), False)
    except Exception:
        log.exception("could not ask Phoenix for a new session")
        return False
    log.info("a new proxy: asked Phoenix to log in again instead of resuming")
    return True


def on_client_message(msg, flow=None):
    """Plain JSON. Returns DROP to keep it from Discord. No flow: tests."""
    try:
        payload = json.loads(msg.content)
    except Exception:
        return wyzcord_api.DROP if local_only.names_ours(msg.content) else None
    if not isinstance(payload, dict):
        return None
    allowed, changed = local_only.may_send(payload)
    if not allowed:
        return wyzcord_api.DROP  # about something wyzcord made up
    allowed, cut = hidden_channels.may_send(payload)
    if not allowed:
        log.info("a hidden channel, not sent: op %s", payload.get("op"))
        return wyzcord_api.DROP
    if changed or cut:
        msg.content = injector.compact(payload)
    if not isinstance(payload.get("d"), dict):
        return None
    op, d = payload.get("op"), payload["d"]
    connection = _connection(flow, op, d)
    if logins.on_send(connection, op, d):
        _another_account(connection)
    wyzcord_guilds.on_send(op, d)
    with logins.from_connection(connection):
        open_channel.on_send(op, d)
    wanted = wyzcord_api.presence_of(op, d)
    if wanted is not None:
        presence.from_phoenix(connection, wanted)
    with logins.from_connection(connection):
        edited = presence.apply_send(op, d)
    if edited is wyzcord_api.DROP:
        return edited
    if edited | volumes.on_send(op, d):
        msg.content = injector.compact(payload)
    sent = wyzcord_api.presence_of(op, d)
    if sent is not None:
        presence.sent(connection, sent, op)
    return None


def _another_account(connection):
    """You switched accounts in Discord: files for the native side are about the one on the screen."""
    with logins.from_connection(connection):
        for p in plugin_loader.active().with_hook("on_account"):
            plugin_loader.call(p, "on_account")
        wyzcord_api.menu_update("user", *account.yours)
    presence.switched_account()


def _connection(flow, op, d):
    if flow is None:
        return logins.nowhere
    if op == 2:
        about = d.get("properties")
        return logins.signs_in(flow, d.get("token"), about.get("client_launch_id") if isinstance(about, dict) else None)
    # none: wyzcord was updated while it was open
    return logins.of(flow) or logins.signs_in(flow, None)


def _log_client_message(msg):
    try:
        log.info("GW client->discord op=%s", json.loads(msg.content).get("op"))
    except (AttributeError, ValueError):
        log.info("GW client->discord (%d bytes, not json)", len(msg.content))
