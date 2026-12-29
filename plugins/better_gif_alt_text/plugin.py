# SPDX-License-Identifier: GPL-3.0-or-later
"""Says what a GIF shows in its alt text, from its file name. GIFs from the picker are embeds, which have no
`description`."""

import re
import textwrap

from wyzcord_api import MESSAGE_LISTS, is_message, theirs, walk

NAME = "BetterGifAltText"
DESCRIPTION = "Describes GIFs by their name or tags instead of the word GIF"
CATEGORY = "Chat"
HOW = "Screen readers read it out, nothing changes on screen"
RESTART_NEEDED = False

MAX_TEXT = 120  # a screen reader reads all of it
MAX_WORD = 25  # longer ones are ids


def gif_words(filename):
    stem = re.sub(r"(?i)^SPOILER_|\.gif$", "", filename)
    words = (part.strip("0123456789") for part in re.split(r"[\s_.,+()\[\]-]+", stem))
    words = [w for w in words if 0 < len(w) <= MAX_WORD and not re.search(r"\d", w)]
    return textwrap.shorten(" ".join(words), MAX_TEXT, placeholder="…")


def altify(att):
    if not isinstance(att, dict) or att.get("description"):
        return False
    ctype = att.get("content_type")
    if ctype != "image/gif" and not (not ctype and str(att.get("filename") or "").lower().endswith(".gif")):
        return False
    words = gif_words(str(att.get("filename") or ""))
    att["description"] = f"GIF: {words}" if words else "GIF"
    return True


def fix(node):
    def fn(m):
        if not is_message(m) or not theirs(m):  # your own: an edit would save it as your description
            return False
        parts = [m] + [(s or {}).get("message") or {} for s in m.get("message_snapshots") or []]
        return any([altify(a) for part in parts for a in part.get("attachments") or []])

    return walk(node, fn)


EVENTS = ("MESSAGE_CREATE", "MESSAGE_UPDATE")


def on_dispatch(event, data):
    if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE") and isinstance(data, dict):
        return fix(data)
    return False


def on_response(req, data):
    if req.method == "GET" and MESSAGE_LISTS.match(req.wyzcord_path):
        return fix(data)
    return False
