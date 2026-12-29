# SPDX-License-Identifier: GPL-3.0-or-later
"""HideMedia: toggled from the menu, stripped everywhere."""

import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from helpers import PATH, FakeApi, message, remove

from parity_common import ME, P, answer, dispatch, menu, notes, send, sent, shows, turn_on

import wyzcord
import wyzcord_api
import wyzcord_native


def test_parity_hide_media():
    N = "HideMedia"
    h = P[N]
    G, C, M, M2 = "100", "200", "300", "301"
    asked = []

    def msg(mid=M, **kw):
        m = message(
            mid,
            C,
            "look",
            "7",
            "a",
            attachments=[{"id": "1", "filename": "a.png"}],
            embeds=[{"type": "image", "url": "u"}],
            sticker_items=[{"id": "9"}],
            components=[{"type": 1}],
            reactions=[{"count": 1}],
        )
        m.update(kw)
        return m

    wyzcord_api.api = h.api = FakeApi(
        {
            f"/channels/{C}/messages?limit=1&around={M2}": lambda *_: (200, [msg(M2)]),
            f"/channels/{C}": (200, {"id": C, "type": 1}),
        },
        asked,
        record=PATH,
    )

    turn_on(N)
    assert h.hidden() == []
    dispatch("MESSAGE_CREATE", msg(guild_id=G))
    n = len(sent)
    assert shows("button", N, "hide", M) and not shows("button", N, "show", M) and not shows("button", N, "hide", "1")
    assert menu("message", N, "toggle", C, M) is None and h.hidden() == [M] and not asked
    assert shows("button", N, "show", M) and not shows("button", N, "hide", M)
    e, up = sent[n]
    assert e == "MESSAGE_UPDATE" and up["id"] == M and up["guild_id"] == G and "reactions" not in up
    assert up["attachments"] == [] and up["embeds"] == [] and up["components"] == []
    assert up["sticker_items"], "Phoenix doesn't read them in an update"
    assert up["content"] == "look"

    m = dispatch("MESSAGE_UPDATE", msg(guild_id=G))
    assert m["attachments"] == [] and m["embeds"] == []
    hist = answer(f"/api/v9/channels/{C}/messages", [msg(guild_id=G), msg("999")])
    assert hist[0]["attachments"] == [] and hist[1]["attachments"]
    assert menu("message", N, "toggle", C, "302").startswith("Media hidden. (Couldn't load the message")
    fwd = dispatch(
        "MESSAGE_CREATE",
        msg(
            "302",
            attachments=[],
            embeds=[],
            sticker_items=[],
            components=[],
            message_snapshots=[
                {"message": {"content": "", "attachments": [{"id": "2"}], "sticker_items": [{"id": "9"}]}}
            ],
        ),
    )
    inner = fwd["message_snapshots"][0]["message"]
    assert inner["attachments"] == [] and inner["sticker_items"] == []

    n = len(sent)
    assert menu("message", N, "toggle", C, M) is None and M not in h.hidden()
    assert sent[n][1]["attachments"] == [{"id": "1", "filename": "a.png"}]
    assert dispatch("MESSAGE_UPDATE", msg())["attachments"]

    # an edit without its author: showing the media again must not undo it, nor may its embeds show
    menu("message", N, "toggle", C, M)
    edited = {"id": M, "channel_id": C, "guild_id": G, "content": "edited", "embeds": [{"type": "image", "url": "v"}]}
    assert dispatch("MESSAGE_UPDATE", dict(edited))["embeds"] == []
    menu("message", N, "toggle", C, M)
    up = sent[-1][1]
    assert up["content"] == "edited" and up["embeds"] == edited["embeds"] and up["attachments"], up

    del asked[:]
    assert menu("message", N, "toggle", C, M2) is None
    assert asked == [f"/channels/{C}/messages?limit=1&around={M2}", f"/channels/{C}"]
    assert "guild_id" not in sent[-1][1], "a DM has none"
    dispatch("MESSAGE_CREATE", msg("400", attachments=[], embeds=[], sticker_items=[], components=[]))
    assert "no attachments" in menu("message", N, "toggle", C, "400")
    assert h.hidden() == ["302", M2]

    # only a sticker: native.c hides it, so without that there's no button
    only = {"attachments": [], "embeds": [], "components": [], "guild_id": G}
    active, stickers = wyzcord_native.DIR / "native-hide-media-active", wyzcord_native.DIR / "native-hide-stickers.txt"
    dispatch("MESSAGE_CREATE", msg("500", **only))
    assert not shows("button", N, "hide", "500") and "stickers" in menu("message", N, "toggle", C, "500")
    active.write_text(f"{os.getpid()}\n", encoding="utf-8")
    dispatch("MESSAGE_CREATE", msg("501", **only))
    assert shows("button", N, "hide", "501") and menu("message", N, "toggle", C, "501") is None
    assert stickers.read_text(encoding="utf-8").splitlines() == ["302\t1", M2 + "\t1", "501\t1"]
    hist = answer(f"/api/v9/channels/{C}/messages", [msg("501", **only)])
    assert hist[0]["sticker_items"], "taken out here it couldn't come back"
    assert menu("message", N, "toggle", C, "501") is None and "501" not in stickers.read_text(encoding="utf-8")
    remove(active)
    print("HideMedia ok")


def test_edits_keep_the_files():
    N = "HideMedia"
    h = P[N]
    turn_on(N)
    old, new = {"id": "81", "filename": "a.png"}, {"id": "0", "filename": "b.png", "uploaded_filename": "x/b"}

    def mine(mid):
        return message(mid, "200", "hi", ME, attachments=[dict(old)], embeds=[{"type": "rich"}], guild_id="100")

    def edit(mid, **body):
        return send("PATCH", f"/api/v9/channels/200/messages/{mid}", body)

    dispatch("MESSAGE_CREATE", mine("801"))
    assert edit("801", attachments=[])[1] == {"attachments": []}, "not hidden: you removed the file yourself"
    assert menu("message", N, "toggle", "200", "801") is None
    for lists in ({"attachments": []}, {"attachments": None, "embeds": [], "components": []}):
        assert edit("801", content="new", **lists)[1] == {"content": "new"}, lists
    added = edit("801", content="new", attachments=[dict(new)])[1]
    assert added["attachments"] == [old, new], "a file you add comes behind the hidden one"
    kept = h.seen.pop("801")
    flow, _ = edit("801", attachments=[dict(new)])
    assert flow.response.status_code == 400 and notes[-1] == h.SHOW_FIRST
    h.seen["801"] = kept

    # off: the files are back, so an empty list is your own doing again
    turn_on()
    del sent[:]
    h.on_switch(False)
    assert [d["attachments"] for _e, d in sent if d["id"] == "801"] == [[old]]
    assert edit("801", attachments=[])[1] == {"attachments": []}
    turn_on(N)
    config = {"plugins": {N: True}, "config": {N: {"hidden": ["801"]}}}
    wyzcord.CONFIG.write_text(json.dumps(config))
    del sent[:]
    h.on_switch(True)
    assert [d["attachments"] for _e, d in sent if d["id"] == "801"] == [[]], "on again: hidden again"
    assert edit("801", content="x", attachments=[])[1] == {"content": "x"}

    # wyzcord started again with the plugin off: it can't know what Phoenix has, so it asks once
    config["plugins"] = {}
    wyzcord.CONFIG.write_text(json.dumps(config))
    h.emptied.clear(), h.whole.clear()
    flow, _ = edit("801", attachments=[])
    assert flow.response.status_code == 400 and notes[-1] == h.ONCE_MORE
    assert edit("801", attachments=[])[1] == {"attachments": []}


if __name__ == "__main__":
    test_parity_hide_media()
    test_edits_keep_the_files()
