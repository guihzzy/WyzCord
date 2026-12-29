# SPDX-License-Identifier: GPL-3.0-or-later
"""BetterFolders: the bar's slide, and what its options start as."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from native_c import function, run

from parity_common import P, wyzcord, set_setting, turn_on

SRC = pathlib.Path(__file__).with_name("native.c").read_text(encoding="utf-8")


def test_slide():
    """The bar's width on its way, turned round half open, and at once without a timer."""
    code = (
        r"""
#include <assert.h>
typedef void (*tick)(void);
static long long now = 1000;
static int drawn, no_timer, bar_pointed;
static tick next;
static long long wyzcord_now_ms(void) { return now; }
static int rd_after(int ms, tick fn) { return no_timer ? -1 : (now += ms, next = fn, 0); }
static void bar_redraw(void) { drawn++; }
"""
        + SRC[SRC.index("static int bar_wide;") : SRC.index("static int bar_pointed;")]
        + function(SRC, "bar_step")
        + function(SRC, "bar_set")
        + r"""
static int go(void) {   // to the end, never back
    int n = 0;
    float to = (float)bar_wide;
    while (next) {
        tick fn = next;
        float was = bar_slide.part;
        next = 0, fn();
        assert(bar_slide.part >= 0 && bar_slide.part <= 1 && (to > 0 ? bar_slide.part >= was : bar_slide.part <= was));
        assert(++n < 100);
    }
    return n;
}
int main(void) {
    bar_set(1, 0);
    assert(bar_slide.part == 1 && !bar_slide.since && next == bar_redraw && go() == 1);
    bar_set(0, 1);
    assert(bar_slide.part == 1 && bar_slide.since && go() > 10 && bar_slide.part == 0 && !bar_slide.since);
    bar_set(1, 1);
    for (int i = 0; i < 5; i++) next();
    float half = bar_slide.part;
    assert(half > 0 && half < 1);
    bar_set(0, 1);
    assert(bar_slide.part == half && go() && bar_slide.part == 0);
    bar_set(1, 1), now += 100000;   // a long pause
    assert(go() == 1 && bar_slide.part == 1);
    next = 0, no_timer = 1;
    bar_set(0, 1);
    assert(bar_slide.part == 0 && !bar_slide.since && !next);
    return 0;
}
"""
    )
    run(code)


def test_parity_better_folders():
    N = "BetterFolders"
    bf = P[N]
    turn_on(N)
    assert bf.SETTINGS.store.closeOthers is True and bf.SETTINGS.store.sidebar is True
    more = ("sidebarAnim", "closeAllFolders", "closeAllHomeButton", "closeServerFolder", "forceOpen")
    assert not any(bf.SETTINGS.defs[key]["default"] for key in more), "off at first, as in Vencord"

    set_setting(N, "closeOthers", "on")
    assert bf.SETTINGS.store.closeOthers is True
    wyzcord.set_plugin_setting(N, "sidebar", "0")
    assert bf.SETTINGS.store.sidebar is False and bf.SETTINGS.store.closeOthers is True
    wyzcord.set_plugin_setting(N, "closeOthers", "0")
    assert bf.SETTINGS.store.closeOthers is False
    print("BetterFolders parity ok")


if __name__ == "__main__":
    test_slide()
    test_parity_better_folders()
