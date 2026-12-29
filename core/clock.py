# SPDX-License-Identifier: GPL-3.0-or-later
"""What wyzcord reads from the synced settings: how Discord writes times and dates (13:12 or 1:12 PM, 24 Dec or 12/24),
your status, and whether it may show your activity."""

import base64

import chat_rows
import logins
import settings_proto
import volumes

APPEARANCE, HOUR_CYCLE = 13, 9  # field numbers
LOCALIZATION, LOCALE, TEXT = 12, 1, 1
STATUS, PICKED, SHOW_ACTIVITY, ON = 11, 1, 3, 1
AUTO, HOURS_12, HOURS_24 = 0, 1, 2
AMERICAN = "en-US"
# languages in which Phoenix writes 12 hours by itself
TWELVE = {AMERICAN, "el", "es-419", "hi", "ko", "zh-TW"}

FILE = chat_rows.ChatFile("clock")
_now = {"locale": AMERICAN, "cycle": AUTO}
_accounts = {}  # account id -> what isn't the same for all of yours


def hours_24():
    return _now["cycle"] == HOURS_24 or (_now["cycle"] == AUTO and _now["locale"] not in TWELVE)


def american():
    return _now["locale"] == AMERICAN


def _yours(account=None):
    return _accounts.setdefault(account or logins.this_account(), {"sharing": True, "status": None})


def sharing_activity(account=None):
    """Discord's own setting, of that account or the one that what runs now is about. True if it isn't known."""
    return _yours(account)["sharing"]


def saved_status(account=None):
    """The status that was picked in Discord, or None if it isn't known."""
    return _yours(account)["status"]


def _last(message, number, kind):
    """The last value of a field is the one that counts."""
    found = [value for n, k, value, _at in settings_proto.placed(message) if n == number and k == kind]
    return found[-1] if found else None


def learn(packed):
    """True if something changed. What isn't in a partial update stays as it was."""
    data = base64.b64decode(packed + "=" * (-len(packed) % 4))
    new = dict(_now)
    look = _last(data, APPEARANCE, settings_proto.BYTES)
    if look is not None:
        new["cycle"] = _last(look, HOUR_CYCLE, settings_proto.VARINT) or AUTO
    status = _last(data, STATUS, settings_proto.BYTES)
    if status is not None:
        show = _last(status, SHOW_ACTIVITY, settings_proto.BYTES)  # left out: never changed, so on
        _yours()["sharing"] = show is None or bool(_last(show, ON, settings_proto.VARINT))
        picked = _last(status, PICKED, settings_proto.BYTES)
        text = _last(picked, TEXT, settings_proto.BYTES) if picked else None
        _yours()["status"] = text.decode("utf-8", "replace") if text else "online"
    language = _last(data, LOCALIZATION, settings_proto.BYTES)
    locale = _last(language, LOCALE, settings_proto.BYTES) if language else None
    name = _last(locale, TEXT, settings_proto.BYTES) if locale else None
    if name:
        new["locale"] = name.decode("utf-8", "replace")
    changed = new != _now
    _now.update(new)
    write()
    return changed


def write():
    if FILE.option("hours24", int(hours_24())) | FILE.option("american", int(american())):
        FILE.write()


def on_answer(path, data):
    if volumes.PATH.fullmatch(path) and isinstance(data, dict) and isinstance(data.get("settings"), str):
        learn(data["settings"])


def on_dispatch(event, d):
    if not isinstance(d, dict):
        return
    if event == "READY" and isinstance(d.get("user_settings_proto"), str):
        _yours().update(sharing=True, status="online")  # what is left out was never changed
        learn(d["user_settings_proto"])
    elif event == "USER_SETTINGS_PROTO_UPDATE" and isinstance(d.get("settings"), dict):
        settings = d["settings"]
        if settings.get("type") == volumes.PRELOADED and isinstance(settings.get("proto"), str):
            learn(settings["proto"])
