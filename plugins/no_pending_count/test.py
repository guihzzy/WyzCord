# SPDX-License-Identifier: GPL-3.0-or-later
"""NoPendingCount: the address table on every OS (each patch zeroes a register), and the switch."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
import check_native

from parity_common import P

FNS = {"NP_DM_ROW", "NP_HOME_BADGE", "NP_HOME_COUNT", "NP_TITLE", "NP_APP_BADGE"}
NITRO = "NPN_ROW"
p = check_native.native_plugins()["no_pending_count"]
assert p["name"] == "NoPendingCount" and set(p["os"]) == {"linux", "windows", "mac"}
for osname, tables in p["all"][0]["os"].items():
    t = list(tables.values())[-1]
    assert set(t["fn"]) == FNS and not t["start"], osname
    assert len(t["patch"]) == (7 if osname == "mac" else 8), osname
    counts = t["patch"]
    hit = set()
    for at, frm, to in counts:
        owner = [n for n, (a, ln, _h) in t["fn"].items() if a <= at and at + len(frm) <= a + ln]
        assert len(owner) == 1 and len(frm) == len(to) and frm != to, (osname, hex(at))
        hit |= set(owner)
        if osname == "mac":
            word = int.from_bytes(to, "little")
            # mov xN, xzr, or str xzr, [xN, #imm], or adds w8, wzr, wzr
            assert word == 0x2B1F03E8 or (word & 0xFFFFFFE0) == 0xAA1F03E0 or (word & 0xFFC0001F) == 0xF900001F, hex(
                word
            )
        else:
            assert to[0] in (0x31, 0x45), (osname, hex(at))  # xor reg, reg first
    assert hit == FNS, (osname, FNS - hit)
    # the last two are the message requests', which a setting leaves out
    last = {n for n, (a, ln, _h) in t["fn"].items() for at, _frm, _to in counts[-2:] if a <= at < a + ln}
    assert last == {"NP_HOME_BADGE", "NP_HOME_COUNT"}, osname

# the setting's own table: a jump to the same place, now always taken, in the Nitro row
assert 'NATIVE_PLUGIN_IF(no_pending_offers, "NoPendingCount", "nitroOffers",' in p["code"]
for osname, tables in p["all"][1]["os"].items():
    assert set(tables) <= set(p["os"][osname]) and tables
    for version, t in tables.items():
        some = t["patch"]
        assert len(some) == 1 and set(t["fn"]) == {NITRO}, (osname, version)
        for at, frm, to in some:
            a, ln, _h = t["fn"][NITRO]
            assert a <= at and at + len(frm) <= a + ln
            if osname == "mac":
                old, new = (int.from_bytes(x, "little") for x in (frm, to))
                assert old & 0xFF00001F == 0x54000000 and new == 0x14000000 | (old >> 5 & 0x7FFFF)
            else:
                assert (frm[0], to[0]) == (0x74, 0xEB) and frm[1:] == to[1:]
assert P["NoPendingCount"].SETTINGS.store.nitroOffers is False

print("NoPendingCount native ok")
