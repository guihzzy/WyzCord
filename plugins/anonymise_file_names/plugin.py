# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on Vencord's AnonymiseFileNames (index.tsx), GPL-3.0-or-later,
# Copyright (c) 2022 Vendicated and contributors. Changed for wyzcord, December 2026.
"""Renames the files you upload, keeping only their type. Phoenix names a file twice, for its upload slot and in the
message. The slot always gets a new one, as its file can still be renamed or not in the message, which has the name that
people see. A "SPOILER_" in front stays."""

import hashlib
import json
import re
import secrets
import string
import time

import wyzcord_native
from files import until_written, write_atomic
from logs import log, what
from wyzcord_api import EDIT_MESSAGE, NEW_POST, SEND_MESSAGE, data_dir, define_settings, json_body, set_json_body

NAME = "AnonymiseFileNames"
DESCRIPTION = "Gives the files you upload random names"
HOW = None
CATEGORY = "Privacy"
NATIVE = True
PARTLY_NATIVE = True
RESTART_NEEDED = False

RANDOM, CONSISTENT, TIMESTAMP = 0, 1, 2
CHARS = string.ascii_lowercase + string.digits
MAX_LENGTH = 64
# in "Letter to Dr. Smith" the end is part of the name
EXTENSION = re.compile(r"(?i)(?<=.)(\.tar)?\.[a-z0-9]{1,12}$")
UPLOAD_SLOTS = re.compile(r"^/channels/\d+/attachments$")
INTERACTIONS = "/interactions"  # a slash command, or a form with files
SPOILER = "SPOILER_"

SETTINGS = define_settings(
    NAME,
    {
        "anonymiseByDefault": {
            "type": "bool",
            "label": "Rename uploads",
            "description": "Renames every file you upload",
            "default": True,
        },
        "method": {
            "type": "select",
            "label": "Method",
            "description": "How the new name is made",
            "default": RANDOM,
            "options": [(RANDOM, "Random Characters"), (CONSISTENT, "Consistent"), (TIMESTAMP, "Timestamp")],
        },
        "randomisedLength": {
            "type": "number",
            "label": "Random length",
            "description": "How many random characters the new name has",
            "default": 7,
        },
        "consistent": {
            "type": "string",
            "label": "Fixed name",
            "description": "The name every file gets with the Consistent method",
            "default": "image",
        },
    },
)

_names = {}  # original name -> new name
_slots = {}  # an upload slot's name (as slot_key) -> the id Phoenix gave the file
_chosen = {}  # that id -> what its button was set to
FILE = data_dir() / "file-names.json"  # both, for when wyzcord starts again under a running Phoenix


def phoenix():
    fit = wyzcord_native.fit()
    return fit.pid if fit else None


def load():
    try:
        kept = json.loads(FILE.read_text(encoding="utf-8"))
        if kept["phoenix"] and kept["phoenix"] == phoenix():
            _slots.update(kept["slots"])
            _chosen.update(kept["chosen"])
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError) as e:
        log.warning("AnonymiseFileNames: could not read %s: %s", FILE.name, what(e))


def save():
    until_written(
        FILE, lambda: write_atomic(FILE, json.dumps({"phoenix": phoenix(), "slots": _slots, "chosen": _chosen}))
    )


def slot_key(slot):
    """It can have the file's name in it, which the file on this PC shouldn't."""
    return hashlib.sha256(str(slot).encode()).hexdigest()[:24]


load()


def random_stem():
    length = min(max(int(SETTINGS.store.randomisedLength), 1), MAX_LENGTH)
    return "".join(secrets.choice(CHARS) for _ in range(length))


STEMS = {
    RANDOM: random_stem,
    CONSISTENT: lambda: SETTINGS.store.consistent,
    TIMESTAMP: lambda: str(time.time_ns() // 1_000_000),
}


def new_name(name):
    kept = EXTENSION.search(name)
    return STEMS[SETTINGS.store.method]() + (kept[0] if kept else "")


def anon(name):
    if name not in _names:
        spoiler = name.startswith(SPOILER)
        _names[name] = (SPOILER if spoiler else "") + new_name(name[len(SPOILER) :] if spoiler else name)
        if len(_names) > 500:
            _names.pop(next(iter(_names)))
    return _names[name]


def wanted(attachment):
    """Its button decides, and the setting for the files it wasn't used on."""
    fid = _slots.get(slot_key(attachment.get("uploaded_filename")))
    return _chosen.get(fid, SETTINGS.store.anonymiseByDefault)


def rename(items, done=False):
    """done: this is the message itself, so forget the names; the same file uploaded again gets a new one."""
    changed = False
    used = []
    for a in items or []:
        if not isinstance(a, dict) or not isinstance(a.get("filename"), str):
            continue
        if done and not wanted(a):
            used.append(a["filename"])
            continue
        if a["filename"] not in _names.values():
            old = a["filename"]
            a["filename"] = anon(old)
            changed = True
            if done:
                used.append(old)
    for old in used:
        _names.pop(old, None)
    return changed


def on_request(req):
    path, holder = req.wyzcord_path, None  # holder: what in the body has the files, "" for the body itself
    if req.method == "PATCH" and EDIT_MESSAGE.match(path):
        holder = ""
    elif req.method == "POST":
        if UPLOAD_SLOTS.match(path) or SEND_MESSAGE.match(path):
            holder = ""
        elif NEW_POST.match(path):
            holder = "message"
        elif path == INTERACTIONS:
            holder = "data"
    body = json_body(req) if holder is not None else None
    message = body.get(holder) if holder and isinstance(body, dict) else body
    if not isinstance(message, dict):
        return
    if UPLOAD_SLOTS.match(path):
        changed = rename(message.get("files"))
    else:
        files = message.get("attachments")
        if req.method == "PATCH":  # the others were there before
            files = [a for a in files or [] if isinstance(a, dict) and a.get("uploaded_filename")]
        changed = rename(files, done=True)
    if changed:
        set_json_body(req, body)


def on_response(req, data):
    if req.method != "POST" or not UPLOAD_SLOTS.match(req.wyzcord_path) or not isinstance(data, dict):
        return
    for slot in data.get("attachments") or []:
        if isinstance(slot, dict) and isinstance(slot.get("upload_filename"), str):
            _slots[slot_key(slot["upload_filename"])] = str(slot.get("id"))
            if len(_slots) > 500:
                _slots.pop(next(iter(_slots)))
    save()


def on_command(args):
    """ "rename 3" or "keep 3". "start": a new Phoenix, which counts from 1 again."""
    verb, _, fid = args.partition(" ")
    if verb == "start":
        _chosen.clear()
    elif verb in ("rename", "keep") and fid.isdigit():
        _chosen[fid] = verb == "rename"
    else:
        return
    save()
