# SPDX-License-Identifier: GPL-3.0-or-later
"""Removes the indentation a whole code block shares. Tabs in front of a line go to the next multiple of 4 columns; a
block with nothing to remove keeps its tabs. Your own messages show as you sent them."""

import re
import textwrap

from wyzcord_api import NEW_POST, Recent, json_body, outgoing_message, set_json_body, theirs

NAME = "Unindent"
DESCRIPTION = "Removes needless indentation from code blocks"
CATEGORY = "Chat"

FENCE = "```"
LANGUAGE = re.compile(r"[\w.+#-]*")  # what Discord takes as a language when it is alone on the first line
AT_THE_EDGE = re.compile(r"^\S", re.M)  # one such line and nothing is shared
MARGIN = re.compile(r"^[ \t]+", re.M)
MESSAGES = re.compile(r"^/channels/\d+/messages(?:/(\d+))?$")

yours = Recent(1000)  # message id -> the blocks in your own message, which an edit leaves as they are


def unindent(code):
    if not code.strip() or AT_THE_EDGE.search(code):
        return code
    return textwrap.dedent(MARGIN.sub(lambda m: m[0].expandtabs(4), code))


def fix(content, one_line=False, keep=()):
    """Blocks on one line only if one_line. keep: blocks that stay."""
    pieces = content.split(FENCE)
    # every second piece is inside a block; the last never is, as no fence closes it
    for i in range(1, len(pieces) - 1, 2):
        if pieces[i] in keep:
            continue
        first, newline, rest = pieces[i].partition("\n")
        if newline and LANGUAGE.fullmatch(first):
            pieces[i] = first + newline + unindent(rest)
        elif newline or one_line:
            pieces[i] = unindent(pieces[i])
    return FENCE.join(pieces)


def fix_message(msg, forwarded=False):
    changed = False
    if isinstance(msg, dict):
        if isinstance(msg.get("content"), str) and FENCE in msg["content"]:
            if not forwarded and not theirs(msg):
                yours[str(msg.get("id"))] = frozenset(msg["content"].split(FENCE)[1::2])
            else:
                new = fix(msg["content"], one_line=True)
                if new != msg["content"]:
                    msg["content"] = new
                    changed = True
        changed |= fix_message(msg.get("referenced_message"))
        for snap in (msg.get("message_snapshots") or []) if theirs(msg) else []:
            if isinstance(snap, dict):
                changed |= fix_message(snap.get("message"), forwarded=True)
    return changed


def on_request(req):
    body = message = outgoing_message(req)
    if req.method == "POST" and NEW_POST.match(req.wyzcord_path):
        body = json_body(req)
        message = body.get("message") if isinstance(body, dict) else None
    if isinstance(message, dict) and isinstance(message.get("content"), str) and FENCE in message["content"]:
        edited = MESSAGES.match(req.wyzcord_path)
        new = fix(message["content"], keep=yours.get(edited[1], ()) if edited else ())
        if new != message["content"]:
            message["content"] = new
            set_json_body(req, body)


def on_response(req, data):
    if req.method != "GET" or not MESSAGES.match(req.wyzcord_path):
        return False
    if isinstance(data, list):
        return any([fix_message(m) for m in data])
    return fix_message(data)


EVENTS = ("MESSAGE_CREATE", "MESSAGE_UPDATE")


def on_dispatch(event, data):
    if event in EVENTS:
        return fix_message(data)
    return False
