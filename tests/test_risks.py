# SPDX-License-Identifier: GPL-3.0-or-later
"""Risky plugins (RISK): the text's form, the question before one goes on, and every way around the page."""

import json
import re
import sys

from parity_common import ROOT, P

sys.path.insert(0, str(ROOT / "tools"))
import gen_docs

import backup
import connections_page
import notices
import wyzcord  # noqa: F401
import wyzcord_native
import own_plugins
import plugin_info
import plugin_switch
import settings_store

told = []
notices.show_notice = lambda title, body="", **_: told.append((title, body)) or True
connections_page.hooks["send_event"] = lambda *a: None
RISKY = {name for name, plugin in P.items() if hasattr(plugin, "RISK")}


def save(data):
    settings_store.CONFIG.write_text(json.dumps(data), encoding="utf-8")


def saved():
    return json.loads(settings_store.CONFIG.read_text(encoding="utf-8"))


def request(text):
    wyzcord_native.REQUESTS.parent.mkdir(parents=True, exist_ok=True)
    wyzcord_native.REQUESTS.write_text(text, encoding="utf-8")
    assert wyzcord_native.apply_requests() is True


def test_texts():
    wrong = []
    for name in sorted(RISKY):
        wrong += [f"{name}: RISK {p}" for p in plugin_info.problems(P[name].RISK, plugin_info.RISK_MAX)]
    assert not wrong, "\n" + "\n".join(wrong)
    assert RISKY


def test_the_page_gets_them():
    save({"plugins": {}, plugin_info.AGREED: ["FakeNitro", 3]})
    wyzcord_native.write_state()
    lines = wyzcord_native.STATE.read_text(encoding="utf-8").splitlines()
    found = {line.split("\t")[1]: line.split("\t") for line in lines if line.startswith("%~risk\t")}
    assert set(found) == RISKY
    assert found["FakeNitro"] == ["%~risk", "FakeNitro", "text", "1", P["FakeNitro"].RISK, "", ""], found["FakeNitro"]
    assert found["Decor"][3] == "0"


def test_the_yes_is_kept():
    save({"plugins": {"MessageLogger": True}})
    request("%~risk\tFakeNitro\t1\nFakeNitro\t1\n%~risk\tClearURLs\t1\n%~risk\tNoSuch\t1\n%~risk\tDecor\t0\n")
    assert saved() == {"plugins": {"MessageLogger": True, "FakeNitro": True}, "risks_agreed": ["FakeNitro"]}


def test_already_on_stays_on():
    save({"plugins": {"MessageLogger": True}})
    told.clear()
    wyzcord_native.write_state()
    assert plugin_switch.is_enabled(P["MessageLogger"], settings_store.settings())
    assert plugin_switch.is_enabled(P["NoTrack"], settings_store.settings())
    assert not told and saved() == {"plugins": {"MessageLogger": True}}


def test_connections():
    """No question box there: the second switch within a minute is the yes."""
    save({"plugins": {}})
    told.clear()
    cards = {c["id"]: c["name"] for c in connections_page.fake_connections()}
    assert cards["fakenitro.wyzcord"].startswith(f"Fake Nitro: \u26a0 RISKY: {P['FakeNitro'].RISK}. Sends")
    assert "RISKY" not in cards["clearurls.wyzcord"]

    class Req:
        method, body = "PATCH", {"visibility": 1}

        def __init__(self, name):
            self.wyzcord_path = f"/users/@me/connections/domain/{name.lower()}.wyzcord"

        def json(self):
            return self.body

    def switch(name):
        return json.loads(connections_page.on_connection_request(Req(name)).content)["visibility"]

    assert switch("FakeNitro") == 0 and saved() == {"plugins": {}}
    assert told == [
        (
            "Fake Nitro is risky",
            f"{P['FakeNitro'].RISK}. It is still off. Switch it on again within a minute if you want it.",
        )
    ]
    assert switch("Decor") == 0  # each has its own
    assert switch("ClearURLs") == 1 and len(told) == 2
    assert switch("FakeNitro") == 1 and saved()["risks_agreed"] == ["FakeNitro"]
    plugin_switch._asked["Decor"] -= plugin_switch.ASK_AGAIN
    assert switch("Decor") == 0, "too late, so it's a new question"
    assert not plugin_switch.ask_first("FakeNitro", True) and not plugin_switch.ask_first("Decor", False)
    assert plugin_switch.ask_first("Decor", True), "switching it off took the question back"


def test_settings_file_and_backup():
    """Neither asks, and somebody's yes isn't part of a backup."""
    save({"plugins": {"Decor": True}, "risks_agreed": ["Decor"]})
    assert plugin_switch.is_enabled(P["Decor"], settings_store.settings())
    data = json.loads(backup._snapshot(settings_store.settings()))
    assert data["settings"] == {"plugins": {"Decor": True}}
    now = {"plugins": {}, "risks_agreed": ["FakeNitro"]}
    backup._merge(now, data["settings"])
    assert now == {"plugins": {"Decor": True}, "risks_agreed": ["FakeNitro"]}


def test_own_plugins():
    """RISK works in the user's own too."""
    mine = own_plugins.Entry("mine", None, None)
    mine.key, mine.info.RISK = "Mine", "Sends  a lot"
    own_plugins._entries.append(mine)
    try:
        save({"plugins": {}})
        assert ("Mine", "Sends a lot", False) in plugin_switch.risk_rows()
        request("%~risk\tMine\t1\n")
        assert ("Mine", "Sends a lot", True) in plugin_switch.risk_rows()
    finally:
        own_plugins._entries.remove(mine)


def test_docs():
    docs = gen_docs.PLUGINS_MD.read_text(encoding="utf-8")
    site = gen_docs.SITE_PLUGINS.read_text(encoding="utf-8")
    assert set(re.findall(r"\*\*(\w+)\*\* \| \u26a0 \*\*RISKY:\*\*", docs)) == RISKY
    assert set(re.findall(r'<dt id="(\w+)">\w+</dt><dd><b class="risk">Risky: ', site)) == RISKY


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("risks ok")
