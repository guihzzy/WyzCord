# SPDX-License-Identifier: GPL-3.0-or-later
"""PreviewMessage: the local message, and native.c's reading of the message box with a stand-in for Phoenix."""

import pathlib
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tests"))
from native_c import CC, function, struct

from parity_common import P, turn_on

HERE = pathlib.Path(__file__).resolve().parent
SRC = (HERE / "native.c").read_text(encoding="utf-8")
DRAFT = (HERE.parents[1] / "preload" / "native" / "draft.h").read_text(encoding="utf-8")
TEXT = "**hi** <@5> <@5> <@&77>\n> 100% \u2028\U0001f604\ttab"

HARNESS = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NATIVE_WINDOWS 0
struct native_build { int x; };
static char requests_path[512];
static int mem_read(void *to, const void *from, size_t n) { memcpy(to, from, n); return 1; }
static uint8_t map[64], *entity;
static void *vt[4];
static uint32_t asked[2];
struct two { void *p[2]; };
static struct two read_it(void *m, uint32_t a, uint32_t b) {
    asked[0] = a, asked[1] = b;
    struct two r = {{m == map + 0x28 ? entity : NULL, vt}};
    return r;
}
#define NATIVE_AT(b, i) ((void *)read_it)
#define NATIVE_DATA(b, i) ((const void *)((i) == 1 ? "RichTextState---" : "\0\0\0\0"))
static size_t composer_offset(const uint8_t *i) { (void)i; return 0x10; }
static uint8_t is[16];
static void cp_type_of(uintptr_t fn, uint8_t out[16], const void *self) { (void)fn; (void)self; memcpy(out, is, 16); }
PARTS
int main(int argc, char **argv) {
    (void)argc;
    snprintf(requests_path, sizeof requests_path, "%s", argv[1]);
    const char *text = argv[2];
    static uint8_t state[0x80], pane[0x40];
    uint32_t id[2] = {7, 9};
    size_t n = strlen(text), len = 0;
    memcpy(pane + 0x10, id, 8);
    memcpy(state + 0x38, &text, 8), memcpy(state + 0x40, &n, 8);
    struct draft_rows r = {NULL, 0, 1, 2};
    entity = state;
    printf("%d", draft_text(&r, map, pane, &len) != NULL);        /* another type */
    memcpy(is, "RichTextState---", 16);
    const char *t = draft_text(&r, map, pane, &len);
    printf(" %d %u.%u", t == text && len == n, asked[0], asked[1]);
    printf(" %d%d%d", pmsg_has_text("", 0), pmsg_has_text(" \n\t", 3), pmsg_has_text(" a", 2));
    n = DR_LONGEST + 1, memcpy(state + 0x40, &n, 8);
    printf(" %d", draft_text(&r, map, pane, &len) != NULL);
    entity = NULL;
    printf(" %d", draft_text(&r, map, pane, &len) != NULL);        /* gone */
    printf(" %d\n", pmsg_ask(400000000000000001, text, strlen(text), NULL));
    return 0;
}
"""


def native_request(text):
    parts = "\n".join(re.findall(r"^#define DR_.*", DRAFT, re.M)) + "\n" + struct(DRAFT, "draft_rows") + "\n"
    parts += "\n".join(function(DRAFT, n) for n in ("draft_entity", "draft_text")) + "\n"
    parts += "\n".join(re.findall(r"^#define PMSG_.*", SRC, re.M)) + "\n"
    parts += SRC[SRC.index("struct pmsg_file {") : SRC.index("static int pmsg_files_on(")]
    parts += "\n".join(function(SRC, n) for n in ("pmsg_has_text", "pmsg_escape", "pmsg_copy", "pmsg_ask"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c, exe, out = (pathlib.Path(d) / n for n in ("t.c", "t", "requests"))
        c.write_text(HARNESS.replace("PARTS", parts), encoding="utf-8")
        subprocess.run([CC, "-w", "-o", str(exe), str(c)], check=True)
        said = subprocess.run([str(exe), str(out), text], check=True, capture_output=True, text=True).stdout
        assert said == "0 1 7.9 001 0 0 1\n", said
        return out.read_text(encoding="ascii")


def test_native():
    if not CC or sys.platform == "win32":
        print("skipped: no C compiler")
        return
    line = native_request(TEXT)
    assert line.count("\n") == 1 and len(line.splitlines()) == 1 and line.startswith("!PreviewMessage\tshow 4000")
    shown = click(line.rstrip("\n").split("\t", 1)[1])
    assert shown[0]["content"] == TEXT


def click(args):
    p, shown = P["PreviewMessage"], []
    before, p.send_event = p.send_event, lambda event, data: shown.append(data) if event == "MESSAGE_CREATE" else None
    try:
        p.on_command(args)
    finally:
        p.send_event = before
    return shown


def test_preview():
    import account
    import discord_users
    import local_only
    import wyzcord_guilds

    turn_on("PreviewMessage")
    account.on_ready({"user": {"id": "1", "username": "mika", "avatar": None}})
    discord_users.learn({"id": "5", "username": "suki", "avatar": None})
    wyzcord_guilds.on_dispatch("CHANNEL_CREATE", {"id": "30", "guild_id": "20", "type": 0, "name": "lounge"})
    (m,) = click("show 30 %2a%2ahi%2a%2a%20%3c%405%3e%20%3c%406%3e%20%3c%40%2677%3e%20%20")
    assert m["content"] == "**hi** <@5> <@6> <@&77>"
    assert (m["channel_id"], m["guild_id"], m["author"]["id"], m["flags"]) == ("30", "20", "1", 64)
    assert [u["id"] for u in m["mentions"]] == ["5"] and m["mention_roles"] == ["77"]
    assert local_only.is_ours(m["id"]), "what is done with it stays on this PC"
    assert "guild_id" not in click("show 31 hey")[0], "a DM"
    for bad in ("", None, "show", "show x hey", "show 30 %20%0a", "hide 30 hey"):
        assert click(bad) == [], bad


FILES = r"""
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NATIVE_WINDOWS 0
static char requests_path[512];
static int on = 1, plugin = 1;
static int native_on(const char *n) { (void)n; return plugin; }
static int native_setting_on(const char *n, const char *k, int d) { (void)n, (void)d; return !strcmp(k, "files") && on; }
static int mem_read(void *to, const void *from, size_t n) { return n <= 512 && from ? memcpy(to, from, n), 1 : 0; }
PARTS
static int pushed;
// as Phoenix's own: adds the numbers to the list
static void push(const uint8_t *list, const uint8_t *file, const uint8_t *end) {
    uint64_t *vec = (uint64_t *)(uintptr_t)list;
    for (; file < end; file += PMSG_FILE) memcpy((uint64_t *)(uintptr_t)vec[1] + vec[2]++, file + PMSG_FILE_ID, 8);
    pushed++;
}
static void put(uint8_t *f, uint64_t id, const char *name, uint32_t kind, const uint64_t *arc, int spoiler) {
    uint64_t len = strlen(name);
    memset(f, 0xff, PMSG_FILE);
    memcpy(f + PMSG_FILE_ID, &id, 8), memcpy(f + PMSG_FILE_NAME, &name, 8), memcpy(f + PMSG_FILE_NAME + 8, &len, 8);
    memcpy(f + PMSG_FILE_KIND, &kind, 4), memcpy(f + PMSG_FILE_SOURCE, &arc, 8), f[PMSG_FILE_SPOILER] = (uint8_t)spoiler;
}
#define CHECK(x) do { if (!(x)) { printf("line %d: %s\n", __LINE__, #x); return 1; } } while (0)
int main(int argc, char **argv) {
    (void)argc;
    snprintf(requests_path, sizeof requests_path, "%s", argv[1]);
    uint8_t *pane = calloc(1, PMSG_PANE), *files = malloc(12 * PMSG_FILE);
    uint64_t *vec = (uint64_t *)(pane + 0x448), ids[16];
    static char bytes[3000], path[] = "/home/a b/cat.png";
    for (size_t i = 0; i < sizeof bytes; i++) bytes[i] = (char)i;
    uint64_t disk[5] = {1, 1, 17, (uintptr_t)path, 17}, memory[5] = {2, 1, 3000, (uintptr_t)bytes, 3000}, gone[5] = {0};
    vec[1] = (uintptr_t)ids;
    pmsg_push_orig = push;
    put(files, 4, "cat.png", 1, disk, 0), put(files + PMSG_FILE, 6, "im:age.png", 0, memory, 1);
    put(files + 2 * PMSG_FILE, 7, "odd", 0, gone, 0);
    CHECK(!pmsg_files(pane));
    on = 0;                                                 // the setting is off: only Phoenix's own runs
    pmsg_push(pane + 0x448, files, files + 3 * PMSG_FILE);
    CHECK(pushed == 1 && vec[2] == 3 && !pmsg_clock && !pmsg_waiting[0].list);
    on = 1, pushed = 0, vec[2] = 0;
    pmsg_push(pane + 0x448, files, files + 3 * PMSG_FILE);
    CHECK(pushed == 1 && vec[2] == 3);
    const struct pmsg_waiting *w = pmsg_files(pane);
    CHECK(w && w->n == 3 && w->f[0].on_disk && !strcmp(w->f[0].path, path) && !w->f[0].spoiler);
    CHECK(!w->f[1].on_disk && w->f[1].size == 3000 && w->f[1].spoiler && !w->f[2].bytes && !w->f[2].path[0]);
    CHECK(!pmsg_files(pane + 0x448 + 8) && !pmsg_files(NULL));   // another pane's
    CHECK(pmsg_ask(9, "", 0, w) && pmsg_ask(9, "hi", 2, NULL));
    memory[4] = 2999;                                      // changed since: no copy
    CHECK(pmsg_ask(9, "x", 1, w));
    memory[4] = 3000;
    on = 0;
    CHECK(!pmsg_files(pane));
    on = 1;
    ids[1] = 5;
    CHECK(!pmsg_files(pane));                               // not the list that was noted
    ids[1] = 6, vec[2] = 0;
    CHECK(!pmsg_files(pane));                               // the last one was taken away
    for (int i = 0; i < 12; i++) put(files + i * PMSG_FILE, 20 + (uint64_t)i, "a", 1, disk, 0);
    pmsg_push(pane + 0x448, files, files + 12 * PMSG_FILE);
    w = pmsg_files(pane);
    CHECK(w && w->n == 12 && w->f[PMSG_MOST - 1].id == 29);
    uint64_t *other[5];
    for (int i = 0; i < 5; i++) {                           // the oldest list makes room
        other[i] = calloc(1, 0x4000), other[i][1] = (uintptr_t)calloc(16, 8);
        pmsg_push((uint8_t *)other[i], files, files + PMSG_FILE);
    }
    CHECK(!pmsg_files(pane) && pmsg_files((uint8_t *)other[4]) && !pmsg_files((uint8_t *)other[0]));
    uint64_t stack[3] = {0, (uintptr_t)ids, 0};
    unsigned before = pmsg_waiting[0].used + pmsg_waiting[1].used + pmsg_waiting[2].used + pmsg_waiting[3].used;
    pmsg_push((uint8_t *)stack, files, files + PMSG_FILE);  // its other callers
    CHECK(before == pmsg_waiting[0].used + pmsg_waiting[1].used + pmsg_waiting[2].used + pmsg_waiting[3].used);
    puts("ok");
    return 0;
}
"""


def test_files_native():
    if not CC or sys.platform == "win32":
        return
    parts = "\n".join(re.findall(r"^#define PMSG_.*", SRC, re.M)) + "\n"
    parts += SRC[SRC.index("struct pmsg_file {") : SRC.index("static int pmsg_files_on(")]
    names = ("pmsg_has_text", "pmsg_files_on", "pmsg_string", "pmsg_note")
    parts += "\n".join(function(SRC, n) for n in names)
    parts += "\n" + SRC[SRC.index("typedef void (*pmsg_push_fn)") : SRC.index("static void pmsg_push(")]
    parts += "\n".join(function(SRC, n) for n in ("pmsg_push", "pmsg_files", "pmsg_escape", "pmsg_copy", "pmsg_ask"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c, exe, out = (pathlib.Path(d) / n for n in ("t.c", "t", "requests"))
        c.write_text(FILES.replace("PARTS", parts), encoding="utf-8")
        subprocess.run([CC, "-w", "-fsanitize=address,undefined", "-o", str(exe), str(c)], check=True)
        env = {"ASAN_OPTIONS": "detect_leaks=0:detect_stack_use_after_return=0"}
        said = subprocess.run([str(exe), str(out)], capture_output=True, text=True, env=env)
        assert said.stdout == "ok\n", said.stdout + said.stderr[-2000:]
        lines = out.read_text(encoding="ascii").splitlines()
        assert lines[0] == "!PreviewMessage\tshow 9 - cat%2epng:%2fhome%2fa%20b%2fcat%2epng !im%3aage%2epng:=6 odd:"
        assert lines[1] == "!PreviewMessage\tshow 9 hi" and lines[2].endswith(" !im%3aage%2epng: odd:")
        copy = pathlib.Path(d) / "preview-6"
        assert copy.read_bytes() == bytes(i & 255 for i in range(3000))
        for line in lines:
            assert P["PreviewMessage"].ASKED.fullmatch(line.split("\t", 1)[1]), line


def test_files():
    import io

    from PIL import Image

    import local_only

    turn_on("PreviewMessage")
    p = P["PreviewMessage"]
    assert p.SETTINGS.defs["files"]["default"] is False
    before = p.threading.Thread, p.config_dir
    p.threading.Thread = lambda target, args, **_: type("Now", (), {"start": lambda _self: target(*args)})()
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            home = pathlib.Path(d)
            p.config_dir = lambda: home
            Image.new("RGB", (30, 20), "red").save(home / "a b.png")
            turned = Image.Exif()
            turned[0x0112] = 6
            Image.new("RGB", (30, 20)).save(home / "t.jpg", exif=turned)
            (home / "n.txt").write_text("hello")
            (home / "bad.png").write_bytes(b"\x89PNG\r\n\x1a\nno")
            kept = io.BytesIO()
            Image.new("RGB", (8, 9)).save(kept, "PNG")

            def where(name):
                return "".join(f"%{b:02x}" for b in str(home / name).encode())

            assert click(f"show 30 - a:{where('n.txt')}") == [], "off at first: only the text"
            assert click(f"show 30 hi a:{where('n.txt')}")[0]["attachments"] == []
            p.SETTINGS.store.files = True
            (home / "preview-6").write_bytes(kept.getvalue())
            files = (
                f"a%20b%2epng:{where('a b.png')} t%2ejpg:{where('t.jpg')} !image%2epng:=6 n%2etxt:{where('n.txt')}"
                f" bad%2epng:{where('bad.png')} gone:{where('gone')} big: folder:{where('')} old:=7"
            )
            (m,) = click("show 30 - " + files)
            assert m["content"] == "" and m["flags"] == 64
            a = m["attachments"]
            assert [f["filename"] for f in a] == [
                "a b.png",
                "t.jpg",
                "SPOILER_image.png",
                "n.txt",
                "bad.png",
                "gone",
                "big",
                "folder",
                "old",
            ]
            sizes = [(f.get("width"), f.get("height"), f["content_type"]) for f in a[:3]]
            assert sizes == [(30, 20, "image/png"), (20, 30, "image/jpeg"), (8, 9, "image/png")]
            assert a[2]["flags"] == 8 and "flags" not in a[0]
            assert (a[3]["size"], a[4]["size"], a[5]["size"]) == (5, 10, 0) and "width" not in a[4]
            assert not (home / "preview-6").exists() and (home / "n.txt").exists(), "only its own copy is deleted"
            for f in a:
                path = f["url"].removeprefix("https://cdn.discordapp.com")
                assert f["proxy_url"] == f["url"] and path.endswith("/file"), "a name of theirs would leave the PC"
                assert local_only.is_ours(f["id"])
                got = local_only.file_answer(path + "?width=3")
                assert (got is not None) == ("width" in f), f
            assert got is None and local_only.file_answer(a[2]["url"][26:]).content == kept.getvalue()
            limit, p.LIMIT = p.LIMIT, 3
            assert "width" not in click(f"show 30 - a:{where('a b.png')}")[0]["attachments"][0]
            p.LIMIT = limit
            for bad in ("show 30 - ", "show 30 - a", "show 30 - a:=b", "show 30 - a:../x"):
                assert click(bad) == [], bad
    finally:
        p.threading.Thread, p.config_dir = before
        p.SETTINGS.store.files = False


if __name__ == "__main__":
    test_preview()
    test_native()
    test_files_native()
    test_files()
    print("PreviewMessage ok")
