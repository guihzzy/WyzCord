# SPDX-License-Identifier: GPL-3.0-or-later
"""QuickMention: "Mention" in a message's menu writes "<@author> " for the native half to type; nothing is sent."""

import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from helpers import message, temp_xdg

XDG = temp_xdg()  # before the plugins load: their native-*.txt go here
from parity_common import P, answer, dispatch, notes, sent, turn_on

import wyzcord_api


def test_parity_quick_mention():
    N = "QuickMention"
    q = P[N]
    entries = {(p, a): label for p, a, label, _icon in wyzcord_api.message_menu_entries()}
    assert entries[(N, "mention")] == "Mention"
    assert q.request_line("123", 9, 1000.7) == "9\t1000\t<@123> \n"

    turn_on(N)
    f = XDG / "wyzcord" / "native-quick-mention.txt"
    answer("/api/v9/channels/5/messages", [message("11", "5", "hi", "77", "ana", guild_id="9")])
    n = len(sent)
    wyzcord_api.message_menu_click(N, "mention", "5", "11", wait=True)
    seq, at, text = f.read_text(encoding="utf-8").rstrip("\n").split("\t")
    assert text == "<@77> " and abs(int(at) - time.time()) < 5 and seq.isdigit()
    assert len(sent) == n, "nothing sent to Phoenix or Discord"
    wyzcord_api.message_menu_click(N, "mention", "5", "11", wait=True)
    assert int(f.read_text(encoding="utf-8").split("\t")[0]) > int(seq), "a new number each click"

    dispatch("MESSAGE_CREATE", message("12", "5", "yo", "88", "bo", guild_id="9"))
    wyzcord_api.message_menu_click(N, "mention", "5", "12", wait=True)
    assert f.read_text(encoding="utf-8").rstrip("\n").endswith("\t<@88> ")

    before = f.read_text(encoding="utf-8")
    wyzcord_api.message_menu_click(N, "mention", "5", "999", wait=True)
    assert f.read_text(encoding="utf-8") == before and any("QuickMention" in x for x in notes)
    print("QuickMention ok")


if __name__ == "__main__":
    test_parity_quick_mention()
