# SPDX-License-Identifier: GPL-3.0-or-later
"""CustomCommands: the messages from the setting and saved ones, and how they are filled in."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from parity_common import P, notes, send, sent, set_setting, turn_on

import wyzcord_api
import plugin_commands


def test_parity_custom_commands():
    N = "CustomCommands"
    cc = P[N]
    MSG = "/api/v9/channels/9/messages"

    assert cc.blanks("hi {{who}} {{ Mood = happy }} {{who}} {{}} {{ }}") == {"who": None, "mood": "happy"}
    # a default may hold a "=", and counts for the same name elsewhere unless that has its own
    assert cc.fill("{{a=x=1}} {{A}} {{a=y}} {{b}} {{ }}", {}) == "x=1 x=1 y {{b}} {{ }}"
    assert cc.fill("{{a=x}} {{A}} {{a=y}} {{b=}}!", {"a": "z"}) == "z z z !"

    turn_on()
    _, b = send("POST", MSG, {"content": "/greet"})
    assert b["content"] == "/greet"

    turn_on(N)

    def save_tag(name, message):
        """As older versions saved them."""
        wyzcord_api.save_config(N, {"tagsList": {name: {"name": name, "message": message}}})

    save_tag("greet", "Hello {{who}}, you seem {{mood=fine}}.\\nBye")

    _, b = send("POST", MSG, {"content": "/greet who=Ven"})
    assert b["content"] == "Hello Ven, you seem fine.\nBye", b
    _, b = send("POST", MSG, {"content": "/greet who=Ven; mood=happy", "nonce": "1"})
    assert b == {"content": "Hello Ven, you seem happy.\nBye", "nonce": "1"}, b
    _, b = send("POST", MSG, {"content": "/GREET Ven"})  # one required argument: the whole rest
    assert b["content"] == "Hello Ven, you seem fine.\nBye", b
    _, b = send("POST", MSG, {"content": ".greet who=Ven"})
    assert b["content"] == "Hello Ven, you seem fine.\nBye", b
    _, b = send("POST", MSG, {"content": ".greet Ven"})
    assert b["content"] == "Hello Ven, you seem fine.\nBye", b
    for other in ("/greets", "greet", "hi /greet", "/track", ".greets", ".hi there", "...", ". greet", "..greet"):
        _, b = send("POST", MSG, {"content": other})
        assert b["content"] == other, other
    _, b = send("PATCH", MSG + "/5", {"content": "/greet"})
    assert b["content"] == "/greet"

    n = len(sent)
    f, _ = send("POST", MSG, {"content": "/greet who=me; ephemeral=true", "nonce": "77"})
    assert f.response is not None and f.response.status_code == 200
    ev, msg = sent[n]
    assert ev == "MESSAGE_CREATE" and msg["channel_id"] == "9" and msg["flags"] == 64 and msg["nonce"] == "77"
    assert msg["content"] == "Hello me, you seem fine.\nBye"

    save_tag("hi", "stored")
    assert send("POST", MSG, {"content": ".hi"})[1]["content"] == "stored"
    assert send("POST", MSG, {"content": "/greet who=Ven"})[1]["content"] == "/greet who=Ven"
    written = "hi = Hello all; bye=See you, {{who=friend}}; nonsense ;two words = no"
    wyzcord_api.save_config(N, {**wyzcord_api.config(N), "messages": written})
    for typed, out in (
        (".hi", "Hello all"),
        (".bye", "See you, friend"),
        (".bye Ann", "See you, Ann"),
        (".nonsense", ".nonsense"),
        (".two", ".two"),
    ):
        assert send("POST", MSG, {"content": typed})[1]["content"] == out, typed
    print("CustomCommands ok")


def test_only_what_is_understood():
    """A message is never replaced by one that loses a part of it or still has an empty blank."""
    N = "CustomCommands"
    turn_on(N)
    messages = {
        "hi": "Hello all",
        "greet": "Hello {{who}}",
        "two": "{{who}} is {{mood}}",
        "calm": "{{who}}, {{mood=fine}}",
        "secret": "the code is 5",
    }
    wyzcord_api.save_config(N, {"tagsList": {k: {"name": k, "message": v} for k, v in messages.items()}})

    def typed(content, **more):
        """(what Discord gets or None, what only you see or None)"""
        n = len(sent)
        f, body = send("POST", "/api/v9/channels/9/messages", {"content": content, "nonce": "7", **more})
        if f.response is None:
            assert len(sent) == n
            return body["content"], None
        event, msg = sent[n]
        assert f.response.status_code == 200 and event == "MESSAGE_CREATE" and len(sent) == n + 1
        assert msg["flags"] == 64 and msg["nonce"] == "7"
        return None, msg["content"]

    for content, why in (
        (".hi is what I type every day", "takes nothing after its name."),
        (".hi\nand more", "takes nothing"),
        (".greet", "still needs: who."),
        (".greet who=", "still needs: who."),
        (".greet whoo=Sam", 'has no place for "whoo".'),
        (".greet who=Sam; Bob", 'has no place for "Bob".'),
        (".greet who=Sam; who=Bob", 'has no place for "who".'),
        (".two Sam", "has more than one blank, so each needs its name."),
        (".two who=Sam", "still needs: mood."),
        (".calm Sam; mood=ok", 'has no place for "Sam".'),
        (".secret ephemeral=ture", "only knows"),
        (".secret ephemeral=", "only knows"),
        (".greet Sam; ephemeral: true!", "only knows"),
    ):
        out, seen = typed(content)
        assert out is None and seen.startswith("Nothing was sent. `." + content[1:].split()[0] + "` "), content
        assert why in seen and seen.endswith("You wrote:\n" + content), seen
    assert "`.two who=...; mood=...`" in typed(".two Sam")[1]
    assert "files" not in typed(".two Sam")[1] and "files" in typed(".two Sam", attachments=[{"id": "0"}])[1]

    for content, out in (
        (".greet Sam", "Hello Sam"),
        (".greet https://a.example/?b=1", "Hello https://a.example/?b=1"),
        (".greet my ephemeral friend", "Hello my ephemeral friend"),
        (".two who=Sam; mood=a=b", "Sam is a=b"),
        (".calm Sam", "Sam, fine"),
        (".secret ephemeral=false", "the code is 5"),
        ("\\.hi is what I type", "\\.hi is what I type"),
    ):
        assert typed(content) == (out, None), content
    for word in ("ephemeral", "Ephemeral", "--ephemeral", "ephemeral=true", "ephemeral = Yes", "ephemeral: on"):
        assert typed(".secret " + word) == (None, "the code is 5"), word
        assert typed(".greet Sam " + word) == typed(".greet Sam; " + word) == (None, "Hello Sam"), word
        assert typed(f".greet {word} who=Sam") == typed(f".greet {word}; who=Sam") == (None, "Hello Sam"), word
        assert typed(f".two who=Sam; {word}; mood=ok") == (None, "Sam is ok"), word
    assert typed(".secret ephemeral true") == (None, "the code is 5")

    slash = {c.name: c for c in P[N].slash_commands()}
    assert slash["two"].run("9", {"who": "Sam"}) == "Nothing was sent. `/two` still needs: mood."
    assert slash["two"].run("9", {"who": "Sam", "mood": "ok", "ephemeral": True}) == "Sam is ok"


def test_the_list():
    N = "CustomCommands"
    turn_on(N)
    wyzcord_api.save_config(
        N,
        {
            "messages": "hi = Hello all; bye = See you",
            "tagsList": {"hi": {"name": "hi", "message": "old"}, "Sig": {"name": "Sig", "message": "one\ntwo"}},
        },
    )

    def rows():
        found = [r for r in plugin_commands.plugin_setting_rows() if r[0] == N and r[1].startswith("command:")]
        assert all(r[2] == "string" and r[6] == [("", "Delete")] for r in found)
        return {r[4]: r[3] for r in found}

    def says(typed):
        return send("POST", "/api/v9/channels/9/messages", {"content": typed})[1]["content"]

    assert rows() == {"/bye": "See you", "/hi": "Hello all", "/Sig": "one\\ntwo"}
    set_setting(N, "add", ".tea = one; two = 2 {{who}}")
    assert rows() == {"/bye": "See you", "/hi": "Hello all", "/Sig": "one\\ntwo", "/tea": "one; two = 2 {{who}}"}
    assert "messages" not in wyzcord_api.config(N)
    assert says(".tea Sam") == "one; two = 2 Sam" and says(".hi") == "Hello all" and says(".sig") == "one\ntwo"
    set_setting(N, "command:hi", " Hey ")
    set_setting(N, "command:bye", "")
    assert says(".hi") == "Hey" and says(".bye") == ".bye" and len(rows()) == 3
    n = len(notes)
    for bad in ("", "nothing", "two words = x", "x ="):
        plugin_commands.set_plugin_setting(N, "add", bad)
    assert len(rows()) == 3 and len(notes) == n + 4


if __name__ == "__main__":
    test_parity_custom_commands()
    test_only_what_is_understood()
    test_the_list()
