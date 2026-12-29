# SPDX-License-Identifier: GPL-3.0-or-later
"""On Windows another program can have a file open for longer than wyzcord waits. The newest text still gets there, and
no thread stops."""

import threading
import time

from parity_common import P, turn_on

import chat_rows
import files
import wyzcord_native
import own_plugins
import profile_lines

files.AGAIN = 0.05
patient, files.retry = files.retry, lambda action: action()  # else each try takes 2 seconds on Windows
stopped = []
threading.excepthook = lambda args: stopped.append(args.exc_value)
replace = files.os.replace


class InUse:
    """Nothing can replace these files meanwhile."""

    def __init__(self, *names):
        self.names, self.tries = names, 0

    def __enter__(self):
        files.os.replace = self.replace
        return self

    def __exit__(self, *_error):
        files.os.replace = replace

    def replace(self, old, new):
        if str(new).endswith(self.names):
            self.tries += 1
            raise PermissionError(13, "in use")
        return replace(old, new)


def wait_for(true, seconds=10):
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "it never came"
        time.sleep(0.01)


def text(path):
    return patient(lambda: path.read_text(encoding="utf-8")) if path.exists() else None


def test_waits_longer_each_time():
    path, waits = wyzcord_native.DIR / "waits.txt", []
    timer = threading.Timer

    def noted(wait, *args):
        waits.append(wait)
        return timer(0, *args)

    files.threading.Timer = noted
    try:
        with InUse("waits.txt") as busy:
            assert files.until_written(path, lambda: files.write_atomic(path, "x")) is False
            wait_for(lambda: busy.tries > 12)
        wait_for(lambda: text(path) == "x")  # a try that is still failing now needs the short wait too
    finally:
        files.threading.Timer = timer
    assert waits[:3] == [0.05, 0.1, 0.2] and max(waits) <= files.AGAIN_MOST
    assert not list(path.parent.glob("waits.txt.*.tmp")), "nothing left behind"


def test_menu_entries():
    rows = [("A", "a", "user", "1")]
    before = wyzcord_native.hooks["menu_when_lines"]
    wyzcord_native.hooks["menu_when_lines"] = lambda: rows
    wyzcord_native.WHEN_DELAY = 0.01
    path = wyzcord_native.menu_path().with_name(wyzcord_native.WHEN_FILE)
    try:
        with InUse(wyzcord_native.WHEN_FILE) as busy:
            wyzcord_native.write_when()
            wait_for(lambda: busy.tries > 1)
            rows = [("A", "a", "user", "2")]
        wait_for(lambda: text(path) == "A\ta\tuser\t2\n")
        rows = [("A", "a", "user", "3")]
        wyzcord_native.write_when()
        wait_for(lambda: text(path) == "A\ta\tuser\t3\n")
    finally:
        wyzcord_native.hooks["menu_when_lines"] = before


def test_slow_write_isnt_last():
    """One that waits for the file can't put older entries over newer ones."""
    rows = [("A", "a", "user", "old")]
    before = wyzcord_native.hooks["menu_when_lines"]
    wyzcord_native.hooks["menu_when_lines"] = lambda: rows
    path = wyzcord_native.menu_path().with_name(wyzcord_native.WHEN_FILE)
    waiting, go = threading.Event(), threading.Event()

    def slow(old, new):
        if threading.current_thread().name == "slow":
            waiting.set()
            go.wait(5)
        return replace(old, new)

    files.os.replace = slow
    try:
        first = threading.Thread(target=wyzcord_native.write_when_now, name="slow")
        first.start()
        assert waiting.wait(5)
        rows = [("A", "a", "user", "new")]
        second = threading.Thread(target=wyzcord_native.write_when_now)
        second.start()
        time.sleep(0.05)
        go.set()
        first.join()
        second.join()
        assert text(path) == "A\ta\tuser\tnew\n"
    finally:
        files.os.replace = replace
        wyzcord_native.hooks["menu_when_lines"] = before


def test_page():
    with InUse(wyzcord_native.STATE.name, wyzcord_native.MENU_FILE) as busy:
        wyzcord_native.STATE.unlink(missing_ok=True)
        wyzcord_native.write_state()
        assert busy.tries and text(wyzcord_native.STATE) is None
    wait_for(lambda: text(wyzcord_native.STATE))


def test_chat_rows_and_profiles():
    rows, sections = chat_rows.ChatFile("in-use"), profile_lines.Sections("in-use")
    with InUse("in-use.txt"):
        rows.set("1", "old")
        rows.write()
        rows.set("1", "new")
        sections.set("7", None, profile_lines.ROWS, "Old", ["x"])
        sections.set("7", None, profile_lines.ROWS, "New", ["x"])
    wait_for(lambda: text(rows.path) == "1\tnew\n")
    wait_for(lambda: text(sections.path) == "7\t0\tr\t0\tNew\tx\n")


def test_own_plugins_load():
    """The note of a start that can't be made."""
    state, starts = own_plugins._state, own_plugins._starts_file
    folder = wyzcord_native.DIR / "starts"
    folder.mkdir()
    own_plugins._state, own_plugins._starts_file = lambda: (None, ["Mine"]), lambda: folder  # a folder: no text goes in
    try:
        assert own_plugins._too_many_crashes() is False
    finally:
        own_plugins._state, own_plugins._starts_file = state, starts


def test_plugins():
    forums = P["OverrideForumDefaults"]
    turn_on("OverrideForumDefaults")
    with InUse(forums.FILE.name):
        forums.ours["5"] = {"default_sort_order": 1}
        forums.save()
        forums.ours.clear()
    wait_for(lambda: text(forums.FILE) == "{}")

    emoji = P["FavoriteEmojiFirst"]
    turn_on("FavoriteEmojiFirst")
    emoji.favs_of.update({"1": ["100"], "2": ["200"]})
    with InUse(emoji.NATIVE_FILE.name):
        emoji.write_native("1")
        emoji.write_native("2")
    wait_for(lambda: text(emoji.NATIVE_FILE) == "200\n")

    sessions = P["BetterSessions"]
    turn_on("BetterSessions")
    sessions.fetch = lambda: [{"id_hash": "a", "client_info": {}}]
    with InUse("settings.json") as busy:
        sessions.check()
        assert busy.tries


if __name__ == "__main__":
    test_waits_longer_each_time()
    test_menu_entries()
    test_slow_write_isnt_last()
    test_page()
    test_chat_rows_and_profiles()
    test_own_plugins_load()
    test_plugins()
    time.sleep(0.3)  # the last timers
    assert not stopped, stopped
    print("files in use ok")
