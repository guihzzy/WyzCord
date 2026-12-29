# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows what's typed in the chat bar as a message that only you see, with a setting also the files waiting there.
Nothing is uploaded for it: Phoenix loads the pictures from wyzcord, and other files are only named."""

import io
import re
import threading
from pathlib import Path
from urllib.parse import unquote

import account
import wyzcord_guilds
from wyzcord_api import define_settings, known_user, local_file, local_message, send_event
from paths import config_dir
from pictures import LIMIT, image_type

NAME = "PreviewMessage"
DESCRIPTION = "Shows you your message as it will look, before you send it"
CATEGORY = "Chat"
HOW = "Type something, then click the eye in the chat bar"
NATIVE = True
RESTART_NEEDED = False

SETTINGS = define_settings(
    NAME,
    {
        "files": {
            "type": "bool",
            "label": "Waiting files",
            "description": "Shows the pictures and names of files you haven't sent yet too",
            "default": False,
        },
    },
)

# native.c, pmsg_ask()
ASKED = re.compile(r"show (\d+) (\S+)((?: !?[\w%]*:(?:=\d+|[\w%]*))*)", re.ASCII)
MENTION = re.compile(r"<@!?(\d+)>")
ROLE = re.compile(r"<@&(\d+)>")
SPOILER = "SPOILER_"
IS_SPOILER = 1 << 3
SIDEWAYS = (5, 6, 7, 8)  # a photo's Exif orientation


def on_command(args):
    m = ASKED.fullmatch(args or "")
    if not m or not account.my_id():
        return
    text = "" if m[2] == "-" else unquote(m[2]).strip()
    files = m[3].split() if SETTINGS.store.files else []
    if files:
        threading.Thread(target=show, args=(m[1], text, files), daemon=True, name="wyzcord-preview").start()
    elif text:
        show(m[1], text)


def show(channel_id, text, files=()):
    msg = preview(channel_id, text)
    for file in files:
        name, _, where = file.partition(":")
        add_file(msg, unquote(name.lstrip("!")) or "file", where, name.startswith("!"))
    send_event("MESSAGE_CREATE", msg)


def add_file(msg, name, where, spoiler=False):
    more = {}
    if spoiler or name.startswith(SPOILER):
        name = SPOILER + name.removeprefix(SPOILER)
        more["flags"] = IS_SPOILER
    data, size = contents(where)
    kind = image_type(data) if data else None
    area = measure(data) if kind else None
    if area:
        local_file(msg, name, data, kind, width=area[0], height=area[1], **more)
    else:
        local_file(msg, name, None, "application/octet-stream", size=size, **more)


def contents(where):
    """(the bytes or None, the size) of a file on this PC, or of the copy native.c made of a pasted one."""
    copy = where.startswith("=")
    path = config_dir() / f"preview-{where[1:]}" if copy else Path(unquote(where))
    try:
        if not path.is_file():
            return None, 0
        with path.open("rb") as f:
            size = f.seek(0, io.SEEK_END)
            f.seek(0)
            return (f.read() if size <= LIMIT else None), size
    except (OSError, ValueError):
        return None, 0
    finally:
        if copy:
            path.unlink(missing_ok=True)


def measure(data):
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as picture:
            width, height = picture.size
            return (height, width) if picture.getexif().get(0x0112) in SIDEWAYS else (width, height)
    except Exception:  # cut off or damaged: only named then
        return None


def preview(channel_id, text):
    msg = local_message(channel_id, text)
    msg["author"] = account.my_profile()
    people = (known_user(uid) for uid in dict.fromkeys(MENTION.findall(text)))
    msg["mentions"] = [u for u in people if u]
    msg["mention_roles"] = list(dict.fromkeys(ROLE.findall(text)))
    guild = (wyzcord_guilds.channel(channel_id) or {}).get("guild_id")
    if guild:
        msg["guild_id"] = guild
    return msg
