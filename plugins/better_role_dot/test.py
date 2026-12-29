# SPDX-License-Identifier: GPL-3.0-or-later
"""BetterRoleDot: a click on the dot. The role's menu is in tests/test_role_menu.py."""

import colorsys
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from native_c import FILES, function, run

from parity_common import P, notes, set_setting, turn_on

SRC = pathlib.Path(__file__).with_name("native.c").read_text(encoding="utf-8")


def test_name_beside_dot():
    """The dot's colour goes to the name of the same message, and only where Discord left it without one."""
    colours = [0xFF7EB6, 0xFFB454, 0x7EE0A8, 0xB39BFF, 0x7FD0FF, 0x000000, 0xFFFFFF, 0x808080, 0x0000FF]
    checks = ""
    for c in colours:
        hue, light, sat = colorsys.rgb_to_hls(*((c >> k & 255) / 255 for k in (16, 8, 0)))
        checks += f"    near(bdb_rgba((float[4]){{{hue:.7f}f, {sat:.7f}f, {light:.7f}f, 1}}), {c << 8 | 255:#x}u);\n"
    names = "bdb_dot_colour bdb_rgba bdb_note bdb_name".split()
    code = (
        FILES
        + "\n#include <assert.h>\nstatic int on = 1;\nstatic int native_on(const char *n) { (void)n; return on; }\n"
        + "\n".join(re.findall(r"^#define BDB_\w+ .*", SRC, re.M))
        + "\n"
        + SRC[SRC.index("struct bdb_seen {") : SRC.index("static uint32_t bdb_rgba")]
        + "\n".join(function(SRC, n) for n in names)
        + r"""
static void near(uint32_t a, uint32_t b) {
    for (int k = 0; k < 32; k += 8) assert(abs((int)(a >> k & 255) - (int)(b >> k & 255)) <= 1);
}
static void note(const char *text, int64_t kind, float hue) {
    uint8_t id[24] = {0}, dot[0x40] = {0};
    size_t n = strlen(text);
    float c[4] = {hue, 1, 0.5f, 1};
    memcpy(id + 8, &text, 8), memcpy(id + 16, &n, 8);
    memcpy(dot, &kind, 8), memcpy(dot + 0x30, c, 16);
    bdb_note(id, dot);
}
int main(void) {
    uint32_t c = 7;
"""
        + checks
        + r"""
    note("role-dot-100000000000000005", -1, 0);
    assert(!bdb_name(6, 0, &c) && !bdb_name(100000000000000005ull, 1, &c) && c == 7);
    assert(bdb_name(100000000000000005ull, 0, &c) && c == 0xff0000ff);
    note("reply-role-dot-100000000000000005", -1, 0.5f);   // another place's
    note("role-dot-12x", -1, 0.5f);
    note("role-dot-9", -2, 0.5f);                          // no dot
    note("role-dot-9", -1, 1.5f);                          // not a colour
    assert(!bdb_name(9, 0, &c) && bdb_name(100000000000000005ull, 0, &c) && c == 0xff0000ff);
    note("role-dot-9", 3, 0.5f);                           // a gradient's first
    assert(bdb_name(9, 0, &c) && c == 0x00ffffff);
    on = 0;
    assert(!bdb_name(9, 0, &c));
    return 0;
}
"""
    )
    run(code)
    assert P["BetterRoleDot"].SETTINGS.store.bothStyles is False


def test_dot():
    N = "BetterRoleDot"
    pl = P[N]
    turn_on(N)
    copied = []
    pl.copy_text = lambda text: copied.append(text) or True
    pl.on_command("3498db")
    set_setting(N, "format", "rgb")
    pl.on_command("0000ff")
    assert copied == ["#3498db", "rgb(0, 0, 255)"] and notes[-2:] == ["Copied #3498db", "Copied rgb(0, 0, 255)"]
    pl.on_command("nonsense")
    assert len(copied) == 2
    pl.copy_text = lambda text: False
    pl.on_command("0000ff")
    assert notes[-1] == "Couldn't reach the clipboard; here it is: rgb(0, 0, 255)"
    print("BetterRoleDot ok")


if __name__ == "__main__":
    test_name_beside_dot()
    test_dot()
