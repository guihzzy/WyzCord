# SPDX-License-Identifier: GPL-3.0-or-later
"""What wyzcord's plugins import. docs/writing-plugins.md explains the hooks and helpers."""

import itertools
import json
import re
from datetime import UTC, datetime

from mitmproxy import http

import account
import desktop
import discord_api
import discord_data
import discord_users
import facade
import host
import local_only
import looks
import menus
import plugin_settings
import plugin_tools
from data_shapes import fits  # noqa: F401
from desktop import copy_text  # noqa: F401
from discord_api import (  # noqa: F401
    WithFile,
    api,
    guild_names,
    my_permissions,
    remember_headers,
    user_action,
    user_context,
    user_triggered,
)
from discord_data import (  # noqa: F401
    APART_LISTS,
    CDN,
    EPHEMERAL,
    IS_VOICE_MESSAGE,
    MESSAGE_LISTS,
    SUPPRESS_NOTIFICATIONS,
    OpenedChannel,
    avatar_url,
    created_ms,
    default_avatar,
    fetch_message,
    id_number,
    is_message,
    new_id,
    server_name,
    top_messages,
)
from discord_users import fetch_profile, find_member, find_user, known_user, without_style  # noqa: F401
from host import api_hooks as hooks
from logins import (  # noqa: F401
    connected_accounts,
    connection_data,
    in_front,
    keeping,
    lacks,
    on_screen,
    several,
    this_account,
)
from menus import (  # noqa: F401
    Ask,
    ask_menu,
    channel_menu,
    emoji_menu,
    group_menu,
    menu_click,
    menu_entries,
    menu_update,
    menu_when_lines,
    message_button,
    message_hover,
    message_menu,
    message_menu_click,
    message_menu_entries,
    picture_menu,
    remove_entries,
    role_guild,
    role_menu,
    server_menu,
    text_menu,
    user_menu,
    viewer_picture,
)
from message_notes import button_name, message_note  # noqa: F401
from open_channel import MessageCopies, OpenLookups  # noqa: F401
from paths import cache_dir, data_dir  # noqa: F401
from plugin_settings import PluginSettings, define_settings  # noqa: F401
from plugin_tools import (  # noqa: F401
    Budget,
    Lookups,
    Recent,
    Send,
    SlashCommand,
    download,
    hold,
    slash_option,
    upload,
)

facade.join(__name__, discord_api, discord_data, discord_users, plugin_tools, menus, plugin_settings, desktop, host)

DROP = object()  # from on_dispatch: hide the event from Phoenix; from on_send: keep it from Discord

SEND_MESSAGE = re.compile(r"^/channels/(\d+)/messages$")
EDIT_MESSAGE = re.compile(r"^/channels/(\d+)/messages/(\d+)$")
NEW_POST = re.compile(r"^/channels/(\d+)/threads$")  # in a forum

PLAYING, STREAMING, LISTENING, WATCHING, CUSTOM, COMPETING = 0, 1, 2, 3, 4, 5


# plugin name -> a function returning {phoenix token: 0xRRGGBBAA}; QuickCSS merges them, also while it is off
palette_layers = {}


def block(status=204, body=None):
    """For on_request: answers the request, so it never reaches Discord."""
    if body is None:
        return http.Response.make(status, b"")
    return http.Response.make(status, json.dumps(body).encode(), {"content-type": "application/json"})


def json_body(req):
    """None if empty, multipart or broken."""
    if "json" not in req.headers.get("content-type", ""):
        return None
    try:
        return json.loads(req.content or b"null")
    except ValueError:
        return None


def set_json_body(req, body):
    req.content = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()


def outgoing_message(req):
    """The body of a message being sent or edited, or None."""
    if req.method == "POST" and SEND_MESSAGE.match(req.wyzcord_path):
        return json_body(req)
    if req.method == "PATCH" and EDIT_MESSAGE.match(req.wyzcord_path):
        return json_body(req)
    return None


TYPED_COMMAND = re.compile(r"^\s*[./]([\w-]+)(?:\s+(.*?))?\s*$", re.S)


def typed_command(content, is_word):
    """(word as typed, rest or "") for `.word rest`, else None. "/" works too, but opens Discord's own command picker,
    so tell people to type the dot."""
    m = TYPED_COMMAND.match(content) if isinstance(content, str) else None
    if not m or not is_word(m.group(1)):
        return None
    return m.group(1), m.group(2) or ""


class Later:
    def __init__(self, work):
        self.work = work


def later(work):
    """work() runs in a thread while only this request, answer or event waits.

    From on_request or on_cdn it may return an http.Response. From on_response it changes the data and returns True if
    it did, 1.5 s at most. From on_dispatch 2 s at most; the channel's later events wait behind it.
    """
    return Later(work)


def send_event(event, data):
    hooks["send_event"](event, data)


NO_SERVER = "1"  # a server that can't exist


def introduce(users):
    """Makes Phoenix know these users, for their name and avatar on a profile card."""
    for event, data in member_events(users):
        send_event(event, data)


def member_events(users):
    """[(event, data)]. Nothing shows: they come as members of a server that doesn't exist and goes away again."""
    members = [{"user": dict(u), "roles": [], "nick": None, "flags": 0} for u in users]
    if not members:
        return []
    chunk = {"guild_id": NO_SERVER, "members": members, "chunk_index": 0, "chunk_count": 1, "not_found": []}
    return [("GUILD_MEMBERS_CHUNK", chunk), ("GUILD_DELETE", {"id": NO_SERVER})]


def presence_of(op, d):
    """Op 3 updates the presence, op 2 (identify) has the first one."""
    if op == 3 and isinstance(d, dict):
        return d
    if op == 2 and isinstance(d, dict) and isinstance(d.get("presence"), dict):
        return d["presence"]
    return None


def resend_presence():
    hooks["resend_presence"]()


def notice(title, body=""):
    """A banner in Discord, else a desktop notification. True if shown."""
    return bool(hooks["notice"](title, body))


# Webhooks have discriminator 0000, so Phoenix doesn't take it for a real user.
WYZCORD_USER = {
    "id": host.WYZCORD_USER_ID,
    "username": "wyzcord",
    "global_name": "wyzcord",
    "discriminator": "0000",
    "avatar": host.WYZCORD_AVATAR,
    "bot": True,
    "public_flags": 0,
}
_counter = itertools.count()


def local_message(channel_id, content, nonce=None):
    """A message from wyzcord that only the user sees; send_event() shows it."""
    msg = {
        "id": new_id(next(_counter) & 0xFFF),
        "channel_id": channel_id,
        "type": 0,
        "content": content,
        "author": dict(WYZCORD_USER),
        "timestamp": datetime.now(UTC).isoformat(),
        "edited_timestamp": None,
        "tts": False,
        "mention_everyone": False,
        "mentions": [],
        "mention_roles": [],
        "attachments": [],
        "embeds": [],
        "pinned": False,
        "flags": EPHEMERAL,
        "components": [],
    }
    if nonce is not None:
        msg["nonce"] = nonce
    local_only.ours(msg["id"])
    return msg


def local_file(msg, name, data, kind="text/plain; charset=utf-8", size=None, **more):
    """Phoenix shows it in its viewer and loads it from wyzcord. data: a text or bytes, or None and its size for one that
    is only named."""
    fid = new_id(next(_counter) & 0xFFF)
    body = data.encode() if isinstance(data, str) else data
    url = f"{CDN}/attachments/{msg['channel_id']}/{fid}/{name if isinstance(data, str) else 'file'}"  # no name of theirs in an address
    if body is None:
        local_only.ours(fid)
    else:
        local_only.keep_file(fid, body, kind)
    msg["attachments"].append(
        {
            "id": fid,
            "filename": name,
            "size": size if body is None else len(body),
            "url": url,
            "proxy_url": url,  # the media server's requests don't come by here
            "content_type": kind,
            **more,
        }
    )


def open_link(url):
    """http(s) only. True if it was handed over."""
    if not re.match(r"^https?://[^\s]+$", str(url or "")):
        return False
    return bool(hooks["open_link"](url))


def my_id():
    return hooks["my_id"]()


def someone_else(uid):
    """False also while your own id isn't known. Check it before changing a user, member or message in a way an edit
    screen would show and save."""
    return bool(my_id() and uid) and not is_mine(uid)


def is_mine(uid):
    """Is it any account of yours? my_id() is only one."""
    return uid is not None and (str(uid) == str(my_id()) or str(uid) in account.yours)


def theirs(message):
    """May a plugin change what this message holds? Not your own: see someone_else()."""
    author = message.get("author") if isinstance(message, dict) else None
    return isinstance(author, dict) and someone_else(author.get("id"))


def drop_ours(req, ours):
    """For on_save: takes values a plugin only showed out of a change Phoenix is about to save, as a form sends back
    whatever it was filled with. ours: {field: the values shown}. Returns the fields it took out."""
    body = json_body(req)
    if not isinstance(body, dict):
        return []
    gone = [k for k, values in ours.items() if k in body and body[k] in values]
    for k in gone:
        del body[k]
    if gone:
        set_json_body(req, body)
    return gone


_asked = plugin_tools.Recent(200)  # what wasn't saved the first time


def ask_if_left(req, key, ours, text):
    """For on_save, when a name was typed on to and it isn't certain what was meant: if ours(value) is still true for
    body[key] after every plugin's on_save, it isn't saved, and text says why. The same save goes through the second
    time."""
    req.wyzcord_left = [*getattr(req, "wyzcord_left", ()), (key, ours, text)]


def answer_if_left(req):
    """After every on_save."""
    checks = getattr(req, "wyzcord_left", ())
    body = json_body(req) if checks else None
    if not isinstance(body, dict):
        return None
    for key, ours, text in checks:
        value = body.get(key)
        if isinstance(value, str) and ours(value):
            save = (req.wyzcord_path, key, value)
            if save in _asked:
                return None
            _asked[save] = True
            host.notify(text)
            return block(400, {"message": text, "code": 50035})
    return None


# code as Discord reads it: a block ends at the first ```, `code` at as many ` as it began with
_CODE = re.compile(r"\\.|(?P<code>```.+?```|(?<!`)(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`))", re.S)


def outside_code(text, change, in_code=lambda code: code):
    """text with change(part) for what isn't code. in_code gets each piece of code with its backticks."""
    out, end = [], 0
    for m in _CODE.finditer(text):
        if m["code"]:
            out += [change(text[end : m.start()]), in_code(m["code"])]
            end = m.end()
    return "".join(out) + change(text[end:])


MEMBER_PATH = re.compile(r"^/guilds/\d+/members/(\d+)$")  # a PATCH of it changes a nickname
MY_DETAILS = re.compile(
    r"^/(?:users/@me|guilds/\d+/(?:members|profile)/@me)(?:/\w+)?$"
)  # your own profile and nicknames


def never_save_emptied(req):
    """on_save for a plugin that empties how others look. Someone can count as somebody else until their account signs
    in: what they were shown must not be saved. What you take off yourself is."""
    body = json_body(req) if looks.emptied and MY_DETAILS.match(req.wyzcord_path) else None
    if not isinstance(body, dict):
        return None
    gone = {
        name for name, given in looks.given_to(this_account()) if name in body and looks.is_empty(body[name], given)
    }
    if not gone:
        return None
    host.log_line("not saved, as wyzcord had emptied it: " + ", ".join(sorted(gone)))
    left = {name: value for name, value in body.items() if name not in gone}
    if not left:
        return block(400, {"message": "wyzcord kept your profile as it was.", "code": 0})
    set_json_body(req, left)
    return None


def walk(node, fn):
    """fn(d) on every dict inside node; it returns True if it changed d. True if any did."""
    changed = False
    stack = [node]
    while stack:  # READY has 50,000 dicts, so no function call for each value
        n = stack.pop()
        if isinstance(n, dict):
            if fn(n):
                changed = True
            stack += [v for v in n.values() if v and isinstance(v, (dict, list))]
        elif isinstance(n, list):
            stack += [v for v in n if v and isinstance(v, (dict, list))]
    return changed


def clear_keys(node, keys, empty=None):
    """Never on an account of yours."""

    def wanted(d):
        for k in keys:
            if d.get(k) is not None and d[k] != empty:
                return True
        return bool(empty) and "username" in d and "id" in d and d.get(keys[0]) is None

    found = looks.others(node, wanted)
    for d, uid in found:
        for k in keys:
            if d.get(k) is not None or (k == keys[0] and empty and "username" in d and "id" in d):
                # its own copy, and faster than deepcopy() for the 10,000 people in READY
                d[k] = empty and {name: v[:] if isinstance(v, list) else v for name, v in empty.items()}
                looks.note(uid, k, empty)
    return bool(found)


def users_in(node):
    """Every dict with an id and a username."""
    found = []
    walk(node, lambda d: found.append(d) if "username" in d and "id" in d else None)
    return found


_MESSAGES_PATH = re.compile(r"^/channels/\d+/(?:messages(?:/\d+)?|pins|messages/pins)$")


def messages_in(event=None, data=None, path=None):
    """In a gateway event (event, data) or an API answer (path, data)."""
    found = []

    def add(m):
        if isinstance(m, dict) and isinstance(m.get("message"), dict) and "id" not in m:
            m = m["message"]  # the newer pins list wraps each one
        if isinstance(m, dict) and str(m.get("id", "")).isdigit() and m.get("channel_id"):
            found.append(m)

    if event is not None:
        if event in ("MESSAGE_CREATE", "MESSAGE_UPDATE") and isinstance(data, dict) and "content" in data:
            add(data)
        return found
    path = path or ""
    if _MESSAGES_PATH.match(path):
        items = data.get("items") if isinstance(data, dict) and "items" in data else data
        for m in items if isinstance(items, list) else [items]:
            add(m)
    elif path.endswith("/messages/search") and isinstance(data, dict):
        for group in data.get("messages") or []:
            for m in group if isinstance(group, list) else [group]:
                add(m)
    return found


def watch_messages(note):
    """EVENTS, on_dispatch, on_response = watch_messages(note)"""

    def on_dispatch(event, data):
        for msg in messages_in(event, data):
            note(msg)

    def on_response(req, data):
        for msg in messages_in(data=data, path=req.wyzcord_path):
            note(msg)

    return ("MESSAGE_CREATE", "MESSAGE_UPDATE"), on_dispatch, on_response


def hide_fields(*keys, empty=None):
    """on_dispatch, on_response = hide_fields("clan"). empty: a value that shows nothing, for fields where None leaves
    Phoenix's cached one."""
    return lambda event, data: clear_keys(data, keys, empty), lambda req, data: clear_keys(data, keys, empty)


def spotify_in(activities):
    for a in activities or []:
        if isinstance(a, dict) and a.get("type") == LISTENING:
            if str((a.get("party") or {}).get("id") or "").startswith("spotify:") or a.get("name") == "Spotify":
                return a
    return None


def who(user):
    if not isinstance(user, dict):
        return "someone"
    return user.get("global_name") or user.get("username") or user.get("id") or "someone"


def id_list(text):
    """The ids in a setting, with commas or spaces between them."""
    return {p for p in re.split(r"[\s,]+", text or "") if p}
