# SPDX-License-Identifier: GPL-3.0-or-later
"""Discord keeps every account of its account switcher connected, each online with its own status. Here only the one on
the screen is: Discord hears that the others are invisible and do nothing.

Phoenix isn't told, so it never saves this as your status. Their messages and notifications keep coming, and "afk" stays
as it is, since Discord goes by it for notifications on your phone."""

import clock
import wyzcord_guilds
from wyzcord_api import in_front, is_mine, presence_of, resend_presence, this_account

NAME = "OneAccountOnline"
DESCRIPTION = "Shows your other accounts as offline until you switch to them"
CATEGORY = "Privacy"
RESTART_NEEDED = False
RUN_LAST = True  # the other plugins see the status you picked
EVENTS = ("READY_SUPPLEMENTAL", "VOICE_STATE_UPDATE")


def on_send(op, d):
    p = presence_of(op, d)
    if not p or in_front() is not False:  # None: not known
        return False
    if wyzcord_guilds.voice_of(this_account()):
        return False
    if p.get("status") == "unknown" and not clock.saved_status():
        return False  # nothing to go back to yet, READY brings it
    change = p.get("status") != "invisible" or bool(p.get("activities"))
    p.update(status="invisible", activities=[])
    return change


def on_dispatch(event, data):
    """You joined a call or left it."""
    if event == "READY_SUPPLEMENTAL" or (event == "VOICE_STATE_UPDATE" and is_mine(data.get("user_id"))):
        resend_presence()
    return False
