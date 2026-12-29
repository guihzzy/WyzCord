# SPDX-License-Identifier: GPL-3.0-or-later
"""Takes the nameplate out of a user's collectibles. A profile's list of the same name, for its effect, stays."""

import looks
from wyzcord_api import never_save_emptied

NAME = "NoNameplates"
DESCRIPTION = "Hides the pictures behind other people's names in the lists"
CATEGORY = "Appearance"


def has_nameplate(d):
    worn = d.get("collectibles")
    return isinstance(worn, dict) and "nameplate" in worn


def clear(data):
    found = looks.others(data, has_nameplate)
    for d, uid in found:
        # None, not a missing field: it also clears what Phoenix cached
        d["collectibles"] = {k: v for k, v in d["collectibles"].items() if k != "nameplate"} or None
        looks.note(uid, "collectibles", d["collectibles"])
    return bool(found)


def on_dispatch(event, data):
    return clear(data)


def on_response(req, data):
    return clear(data)


on_resend = on_dispatch
on_save = never_save_emptied
