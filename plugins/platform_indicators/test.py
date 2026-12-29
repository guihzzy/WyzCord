# SPDX-License-Identifier: GPL-3.0-or-later
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from native_c import CC, function, run

from parity_common import ME, P, answer, dispatch, sent, set_setting, turn_on

import account
import devices
import discord_users
import gateway
import wyzcord
import plugin_switch


def test_parity_platform_indicators():
    PI = "PlatformIndicators"
    pi = P[PI]
    pi.FILE = pathlib.Path(tempfile.mkdtemp()) / "native-platforms.txt"  # never your real file
    turn_on(PI)

    d = pi.SETTINGS.defs
    assert all(pi.SETTINGS.get(k) is True for k in d) and all(v["type"] == "bool" for v in d.values())

    # READY: you, a friend, a bot; your sessions give your own icons
    dispatch(
        "READY",
        {
            "user": {"id": ME, "username": "me"},
            "users": [{"id": "7", "username": "bob"}, {"id": "8", "username": "robo", "bot": True}],
            "private_channels": [
                {"id": "50", "type": 1, "recipient_ids": ["7"]},
                {"id": "51", "type": 1, "recipient_ids": ["8"]},
            ],
            "merged_presences": {
                "friends": [
                    {"user_id": "7", "status": "online", "client_status": {"desktop": "online", "mobile": "idle"}},
                    {"user_id": "8", "status": "online", "client_status": {"desktop": "online"}},
                    {"user_id": ME, "status": "dnd", "client_status": {"web": "dnd"}},  # your sessions win
                ]
            },
            "sessions": [
                {"session_id": "all", "status": "online", "client_info": {"client": "unknown", "os": "unknown"}},
                {"session_id": "a", "status": "online", "client_info": {"client": "desktop", "os": "linux"}},
                {"session_id": "b", "status": "idle", "client_info": {"client": "desktop", "os": "windows"}},
                {"session_id": "c", "status": "dnd", "client_info": {"client": "mobile", "os": "android"}},
                {"session_id": "d", "status": "idle", "client_info": {"client": "mobile", "os": "ios"}},
            ],
        },
    )
    # not written until READY_SUPPLEMENTAL (the friends' presences): the old file keeps the icons meanwhile
    assert not pi.FILE.exists()
    dispatch("READY_SUPPLEMENTAL", {})
    text = pi.FILE.read_text(encoding="utf-8").splitlines()
    assert "7\tdesktop:online mobile:idle" in text and "50\tdesktop:online mobile:idle" in text, text
    assert not any(ln.startswith(("8\t", "51\t")) for ln in text), "bots get no icons"
    assert f"{ME}\tdesktop:online mobile:idle" in text, text  # online beats idle, idle beats dnd

    dispatch(
        "SESSIONS_REPLACE", [{"session_id": "x", "status": "idle", "client_info": {"client": "web", "os": "linux"}}]
    )
    assert f"{ME}\tweb:idle" in pi.FILE.read_text(encoding="utf-8").splitlines()
    for order in (1, -1):
        every = [
            ("mobile", "invisible"),
            ("mobile", "dnd"),
            ("vr", "online"),
            ("desktop", "invisible"),
            ("web", "idle"),
        ]
        dispatch("SESSIONS_REPLACE", [{"status": s, "client_info": {"client": c}} for c, s in every[::order]])
        assert f"{ME}\tdesktop:invisible mobile:dnd web:idle" in pi.FILE.read_text(encoding="utf-8").splitlines()
    dispatch("SESSIONS_REPLACE", [{"status": "idle", "client_info": {"client": "web"}}])
    dispatch("PRESENCE_UPDATE", {"user": {"id": ME}, "status": "online", "client_status": {"desktop": "online"}})
    assert f"{ME}\tweb:idle" in pi.FILE.read_text(encoding="utf-8").splitlines()

    before = pi.FILE.read_text(encoding="utf-8")
    dispatch("READY", {"user": {"id": ME, "username": "me"}})
    dispatch("PRESENCE_UPDATE", {"user": {"id": "10"}, "status": "online", "client_status": {"web": "online"}})
    assert pi.FILE.read_text(encoding="utf-8") == before
    pi._hold_until[0] -= pi.HOLD_S + 1
    dispatch("PRESENCE_UPDATE", {"user": {"id": "10"}, "status": "online", "client_status": {"web": "idle"}})
    assert "10\tweb:idle" in pi.FILE.read_text(encoding="utf-8").splitlines()

    pi.AUTHORS.path = pi.FILE.with_name("native-platform-authors.txt")
    dispatch(
        "MESSAGE_CREATE", {"id": "900", "channel_id": "50", "author": {"id": "7", "username": "bob"}, "content": "hi"}
    )
    dispatch(
        "MESSAGE_CREATE",
        {"id": "901", "channel_id": "50", "author": {"id": "8", "username": "robo", "bot": True}, "content": ""},
    )
    assert pi.AUTHORS.path.read_text(encoding="utf-8").splitlines() == ["900\t7"]

    class Req:
        method, wyzcord_path = "GET", "/channels/50/messages"

    pi.on_response(Req, [{"id": "902", "channel_id": "50", "author": {"id": ME, "username": "me"}, "content": ""}])
    assert pi.AUTHORS.path.read_text(encoding="utf-8").splitlines() == ["900\t7", f"902\t{ME}"]

    dispatch("PRESENCE_UPDATE", {"user": {"id": "9"}, "status": "online", "client_status": {"web": "online"}})
    assert "9\tweb:online" in pi.FILE.read_text(encoding="utf-8").splitlines()
    dispatch(
        "GUILD_MEMBER_LIST_UPDATE",
        {
            "ops": [
                {
                    "op": "SYNC",
                    "items": [
                        {
                            "member": {
                                "user": {"id": "9", "username": "hook", "bot": True},
                                "presence": {"status": "online", "client_status": {"web": "online"}},
                            }
                        }
                    ],
                }
            ]
        },
    )
    assert not any(ln.startswith("9\t") for ln in pi.FILE.read_text(encoding="utf-8").splitlines())

    for k in ("list", "badges", "messages"):
        set_setting(PI, k, False)
    assert pi.FILE.read_text(encoding="utf-8") == ""
    set_setting(PI, "messages", True)
    assert "7\tdesktop:online mobile:idle" in pi.FILE.read_text(encoding="utf-8").splitlines()
    rows = {r[1]: r[3] for r in wyzcord.plugin_setting_rows() if r[0] == PI}
    assert rows == {"list": False, "badges": False, "messages": True}, rows

    for line in pi.FILE.read_text(encoding="utf-8").splitlines():
        key, rest = line.split("\t")
        assert key.isdigit() and all(w.split(":")[0] in pi.DEVICES for w in rest.split())
    print("PlatformIndicators parity ok")


def test_switched_on_later():
    """What Discord said while it was off, without a restart."""
    PI = "PlatformIndicators"
    pi = P[PI]
    pi.FILE = pathlib.Path(tempfile.mkdtemp()) / "native-platforms.txt"
    turn_on(PI)
    dispatch("PRESENCE_UPDATE", {"user": {"id": "72"}, "client_status": {"web": "online"}})
    turn_on()
    pi.FILE.unlink()

    def person(uid, style=None, **more):
        return {"id": uid, "username": f"u{uid}", "display_name_styles": style, "public_flags": 0, **more}

    tag = {"tag": "BEAR", "identity_guild_id": "9", "identity_enabled": True, "badge": "x"}
    styled = {"font_id": 3, "effect_id": 1, "colors": [1]}
    users = [person("70", primary_guild=tag), person("71", styled), person("72"), person("73", bot=True)]
    gateway._dispatch(
        "READY",
        {
            "user": person(ME),
            "users": users,
            "relationships": [{"id": u, "type": 1, "user_id": u} for u in ("70", "71", "72")],
            "private_channels": [
                {"id": "80", "type": 1, "recipient_ids": ["70"]},
                {"id": "83", "type": 1, "recipient_ids": ["73"]},
                {"id": "84", "type": 3, "recipient_ids": ["70", "71"]},
            ],
            "sessions": [{"status": "idle", "client_info": {"client": "web"}}],
        },
    )
    on = [{"user_id": u, "client_status": {"mobile": "dnd"}} for u in ("70", "73")]
    gateway._dispatch("READY_SUPPLEMENTAL", {"merged_presences": {"friends": on, "guilds": []}})
    gateway._dispatch("PRESENCE_UPDATE", {"user": {"id": "71"}, "client_status": {"desktop": "online"}})
    assert not pi.FILE.exists()

    n = len(sent)
    plugin_switch.set_plugin(PI, True)
    text = sorted(pi.FILE.read_text(encoding="utf-8").splitlines())
    here = [ln for ln in text if ln.split("\t")[0] in ("70", "71", "72", "73", "80", "83", "84", ME)]
    assert here == sorted(["70\tmobile:dnd", "71\tdesktop:online", "80\tmobile:dnd", f"{ME}\tweb:idle"]), text
    chunks = [d for e, d in sent[n:] if e == "GUILD_MEMBERS_CHUNK"]
    again = {m["user"]["id"]: m["user"] for c in chunks for m in c["members"]}
    assert set(again) == {"70", "72"}, "those without a style of their own, no bots, not you"
    assert again["70"]["primary_guild"] == tag, "Phoenix takes the whole person"
    plugin_switch.set_plugin(PI, False)
    print("PlatformIndicators switched on later ok")


def test_never_your_own_style():
    """Phoenix's profile editor starts from it and could save it, on any of your accounts."""
    PI = "PlatformIndicators"
    turn_on(PI)
    account.yours.update((ME, "43"))

    def person(uid):
        return {"id": uid, "username": f"u{uid}", "display_name_styles": None}

    def styled(*users):
        return [bool(u["display_name_styles"]) for u in users]

    try:
        d = {"user": person(ME), "users": [person("43"), person("7")]}
        dispatch("READY", d)
        assert styled(d["user"], *d["users"]) == [False, False, True]
        d = person("43")
        dispatch("USER_UPDATE", d)
        m = {"id": "1", "channel_id": "5", "content": "", "author": person(ME), "mentions": [person("43"), person("7")]}
        dispatch("MESSAGE_CREATE", m)
        assert styled(d, m["author"], *m["mentions"]) == [False, False, False, True]
        profile = answer("/api/v9/users/43/profile", {"user": person("43"), "mutual_friends": [person("7")]})
        assert styled(profile["user"], *profile["mutual_friends"]) == [False, True]
        # an account that hasn't logged in through this proxy yet
        assert styled(answer("/api/v9/users/@me", person("44"))) == [False]
        assert styled(answer("/api/v9/users/44/profile", {"user": person("44")})["user"]) == [False]
        n = len(sent)
        discord_users.learn([person("43"), person(ME), person("7")])
        devices.friends.update(("43", ME, "7"))
        plugin_switch.set_plugin(PI, False)
        plugin_switch.set_plugin(PI, True)
        again = [m["user"]["id"] for e, d in sent[n:] if e == "GUILD_MEMBERS_CHUNK" for m in d["members"]]
        assert "7" in again and not {"43", ME} & set(again)
    finally:
        account.yours.clear()
        P[PI].mine.clear()
        devices.reset()
    print("PlatformIndicators never your own style ok")


def test_devices():
    def say(event, d):
        devices.on_dispatch(event, d)

    devices.reset()
    items = [{"member": {"user": {"id": "1"}, "presence": {"client_status": {"web": "idle"}}}}, {"group": {"id": "x"}}]
    say("GUILD_MEMBER_LIST_UPDATE", {"ops": [{"op": "SYNC", "items": items}, {"op": "DELETE", "index": 1}]})
    say("GUILD_MEMBERS_CHUNK", {"presences": [{"user": {"id": "2"}, "client_status": {"vr": "online"}}]})
    guilds = [[{"user_id": "3", "client_status": {"desktop": "dnd"}}], None]
    say("READY_SUPPLEMENTAL", {"merged_presences": {"guilds": guilds, "friends": None}})
    assert devices.online == {"1": {"web": "idle"}, "2": {"vr": "online"}, "3": {"desktop": "dnd"}}
    say("PRESENCE_UPDATE", {"user": {"id": "1"}, "client_status": {}})
    say("PRESENCE_UPDATE", {"user": {"id": "2"}, "status": "online"})
    assert set(devices.online) == {"2", "3"}, "offline goes, no devices said changes nothing"
    say("RELATIONSHIP_ADD", {"id": "5", "type": 1, "user": {"id": "5"}})
    say("RELATIONSHIP_ADD", {"id": "6", "type": 3})
    assert devices.friends == {"5"}
    say("RELATIONSHIP_REMOVE", {"id": "5", "type": 1})
    say("SESSIONS_REPLACE", [{"status": "online"}, None])
    assert not devices.friends and devices.sessions == [{"status": "online"}]
    events = ("GUILD_MEMBER_LIST_UPDATE", "GUILD_MEMBERS_CHUNK", "READY_SUPPLEMENTAL", "PRESENCE_UPDATE", "READY")
    for event in events + ("RELATIONSHIP_ADD", "SESSIONS_REPLACE"):
        for bad in (None, 5, [], [None], {}, {"ops": [None, {"item": 3}]}, {"presences": 4}, {"user": 5}):
            say(event, bad)
        for bad in ({"merged_presences": [1]}, {"sessions": 3, "relationships": "x"}):
            say(event, bad)
    assert not devices.online, "READY starts anew"
    print("devices ok")


def test_lists_are_drawn_again():
    """Phoenix keeps finished rows: switched on or off, all of them once more."""
    if not CC:
        print("no C compiler, skipped")
        return
    src = pathlib.Path(__file__).with_name("native.chat.c").read_text(encoding="utf-8")
    c = """#include <stdint.h>
#include <stdio.h>
enum { PLACE_LIST, SYNC_THEMES, REFRESH, RD_MAX_VIEWS = 2 };
static int plugin, list = 1, synced, drawn, woken, patched;
static int platforms_on(void) { return plugin; }
static int place_on(int place) { return place == PLACE_LIST && list; }
static void friend_rows_sync(int on) { patched = on; }
static uint32_t sync_themes(void *none, void *app) { return none || !app ? 0 : ++synced; }
static void refresh(void *app) { drawn += app != NULL; }
static void *at(int i) { return i == SYNC_THEMES ? (void *)sync_themes : (void *)refresh; }
static void rd_redraw(int i) { woken += i == 0; }
static void *names_app = &plugin;
#define NAMES_AGAIN 3
"""
    c += function(src, "names_tick")
    c += """
static void ticks(int on, int in_lists) {
    plugin = on, list = in_lists, synced = drawn = woken = 0;
    for (int i = 0; i < 10; i++) names_tick();
    printf("%d%d%d%d ", synced, drawn, woken, patched);
}
int main(void) { ticks(0, 1), ticks(1, 1), ticks(1, 1), ticks(1, 0), ticks(0, 0), ticks(1, 1); }
"""
    assert run(c).split() == ["0000", "3331", "0001", "3330", "0000", "3331"]
    print("PlatformIndicators lists ok")


def test_plain_names_stay_still():
    """A name of one colour in Discord's own font is drawn once, not 60 times a second. Others keep moving."""
    if not CC:
        print("no C compiler, skipped")
        return
    src = pathlib.Path(__file__).with_name("native.c").read_text(encoding="utf-8")
    c = "#include <stdint.h>\n#include <stdio.h>\n"
    c += "".join(line + "\n" for line in src.splitlines() if line.startswith("#define NAME_"))
    c += function(src, "keep_plain_still")
    c += """
int main(void) {
    static const uint8_t names[][3] = {{2, 0, 0}, {1, 0, 0}, {0, 0, 0}, {2, 1, 0}, {2, 0, 3}, {7, 0, 0}};
    for (int i = 0; i < 6; i++) {
        uint8_t self[0x110] = {0};
        for (int k = 0; k < 3; k++) self[NAME_MOTION + k] = names[i][k];
        keep_plain_still(self);
        printf("%d%d%d ", self[NAME_MOTION], self[NAME_EFFECT], self[NAME_FONT]);
    }
}
"""
    assert run(c).split() == ["100", "100", "000", "210", "203", "700"]
    print("PlatformIndicators names ok")


if __name__ == "__main__":
    test_parity_platform_indicators()
    test_switched_on_later()
    test_never_your_own_style()
    test_devices()
    test_lists_are_drawn_again()
    test_plain_names_stay_still()
