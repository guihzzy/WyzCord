# SPDX-License-Identifier: GPL-3.0-or-later
"""Your presence: what Phoenix sends to Discord, and how plugins change it."""

import json
import threading
import time

import clock
import injector
import logins
import plugin_loader
from logs import log
from wyzcord_api import DROP

# Seconds between presence updates (op 3) of one connection, counting Phoenix's own. Earlier resends become one, sent
# when the time is up.
PRESENCE_GAP = 15.0
SWITCH_GAP = 5.0  # the same after you switched accounts, so the new one doesn't wait for long
UNKNOWN = "unknown"  # Phoenix signs in with it, and Discord takes the status you picked


def _copy(d):
    return json.loads(json.dumps(d))


def apply_send(op, d):
    """True if a plugin edited it, DROP if it mustn't go out."""
    changed = False
    for p in plugin_loader.active().with_hook("on_send"):
        result = plugin_loader.call(p, "on_send", op, d)
        if result is DROP:
            return DROP
        if result:
            changed = True
    return changed


def from_phoenix(connection, d):
    """Before plugins change it."""
    connection["presence"] = _copy(d)


def sent(connection, d, op=3):
    """From Phoenix or from us."""
    connection["sent"] = _copy(d)
    if op == 3:
        connection["sent_at"] = time.monotonic()


def resend_presence():
    """So a changed setting applies now, on each connection with its own presence. Safe from any thread."""
    injector.on_loop(_resend_all, PRESENCE_GAP)


def switched_account():
    """What plugins do can depend on which account is on the screen."""
    injector.on_loop(_resend_all, SWITCH_GAP)


def signed_in(connection):
    """READY said what your status is."""
    injector.on_loop(_resend_safely, connection, SWITCH_GAP)


def _resend_all(gap):
    for connection in logins.open_connections():
        _resend_safely(connection, gap)


def _resend_safely(connection, gap):
    try:
        _resend(connection, gap)
    except Exception:
        log.exception("could not resend presence")


def _resend(connection, gap):
    flow = connection["flow"]
    # Discord ends a connection that sends one before it has signed in; from then on events have numbers
    if not connection["presence"] or not logins.is_open(connection) or flow.metadata.get("wyzcord_seq") is None:
        return
    with logins.from_connection(connection):
        wanted = _copy(connection["presence"])
        if wanted.get("status") == UNKNOWN:
            wanted["status"] = clock.saved_status()
        d = _copy(wanted)
        dropped = apply_send(3, d) is DROP
    if dropped or d == connection["sent"] or not d.get("status"):
        return
    if d == wanted and connection["sent"] == connection["presence"]:
        return  # nothing of ours was in it or is now
    wait = connection["sent_at"] + gap - time.monotonic()
    if wait > 0:
        _resend_in(connection, wait, gap)
        return
    injector.inject(flow, False, injector.compact({"op": 3, "d": d}), True)
    sent(connection, d)


def _resend_in(connection, seconds, gap):
    if connection["timer"] is not None:
        if gap == PRESENCE_GAP:
            return
        connection["timer"].cancel()
    t = threading.Timer(seconds, _timer_done, (connection, gap))
    t.daemon = True
    connection["timer"] = t
    t.start()


def _timer_done(connection, gap):
    connection["timer"] = None
    injector.on_loop(_resend_safely, connection, gap)
