# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on phoecord's reveal_all_spoilers.rs, GPL-3.0-or-later,
# Copyright (C) 2026 Cheterin Group.
# Other parts are based on Vencord's RevealAllSpoilers (index.ts), GPL-3.0-or-later,
# Copyright (c) 2023 Vendicated and contributors. Changed for wyzcord, December 2026.
"""Opens the spoilers in other people's messages before you see them. Your own keep theirs: the edit box is filled
from the same text, so an edit would remove them for everyone."""

import re

from wyzcord_api import is_message, someone_else, walk

NAME = "RevealSpoilers"
DESCRIPTION = "Shows other people's messages with their spoilers already open"
CATEGORY = "Chat"

IS_SPOILER = 1 << 3
CODE = re.compile(r"```.+?```|``.+?``|`[^`]+`", re.S)


def unspoil(text):
    code = [m.span() for m in CODE.finditer(text)]
    bars, i = [], text.find("||")
    while i >= 0:
        code_end = next((b for a, b in code if a <= i < b), None)
        if code_end is None:
            bars.append(i)
        i = text.find("||", code_end or i + 2)
    drop, k = [], 0
    while k + 1 < len(bars):
        start, end = bars[k], bars[k + 1]
        if end > start + 2:  # ||||: empty, not a spoiler
            drop += (start, end)
            k += 2
        else:
            k += 1
    out, last = [], 0
    for p in drop:
        out.append(text[last:p])
        last = p + 2
    out.append(text[last:])
    return "".join(out)


def reveal(msg):
    changed = False
    if isinstance(msg.get("content"), str) and "||" in msg["content"]:
        new = unspoil(msg["content"])
        changed |= new != msg["content"]
        msg["content"] = new
    for a in msg.get("attachments") or []:
        if isinstance(a, dict):
            if str(a.get("filename", "")).startswith("SPOILER_"):
                a["filename"] = a["filename"][len("SPOILER_") :]
                changed = True
            if (a.get("flags") or 0) & IS_SPOILER:
                a["flags"] &= ~IS_SPOILER
                changed = True
    return changed


def reveal_theirs(d):
    return is_message(d) and someone_else(d["author"].get("id")) and reveal(d)


EVENTS = ("MESSAGE_CREATE", "MESSAGE_UPDATE")


def on_dispatch(event, data):
    if event in EVENTS:
        return walk(data, reveal_theirs)


def on_response(req, data):
    if "/messages" in req.wyzcord_path:
        return walk(data, reveal_theirs)
