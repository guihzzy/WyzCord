# SPDX-License-Identifier: GPL-3.0-or-later
"""Restart Discord, and opening wyzcord while Discord is open. Runs the real `wyzcord` with a stand-in Phoenix, under
another process name so it can't touch a real one."""

import importlib.util
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

from own_processes import only_ours

only_ours()

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "core"))
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"
tmp = Path(tempfile.mkdtemp(prefix="wyzcord-restart-"))
NAME = f"phx{os.getpid()}"
FAKE = """
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
int main(int argc, char **argv) {
    const char *how = getenv("FAKE"), *native = getenv("WYZCORD_NATIVE");
    if (how && !strcmp(how, "hangs")) signal(SIGTERM, SIG_IGN);
    printf("phoenix native=%s port=%s %s\\n", native ? native : "on", getenv("WYZCORD_PORT"), argc > 1 ? argv[1] : "");
    if (how && !strcmp(how, "frozen")) puts("another instance runs and didn't take this launch; exiting");
    fflush(stdout);
    if (how && (!strcmp(how, "frozen") || !strcmp(how, "hands over"))) return 0;
    sleep(60);
    return 0;
}
"""


def launcher_tests():
    root, home, phx = tmp / "wyzcord", tmp / "home", tmp / "phoenix-9.9.9"
    data = home / ".local/share/wyzcord"
    for d in (root / "preload", root / "core", root / "plugins", phx / "bin", data / "mitmproxy", tmp / "bin"):
        d.mkdir(parents=True)
    shutil.copytree(REPO / "launchers", root / "launchers")
    script = (REPO / "wyzcord").read_text(encoding="utf-8")
    names = "PHX_NAMES=(discord-phoenix DiscordDevelopm)"
    assert names in script
    script = script.replace(names, f"PHX_NAMES=({NAME})").replace("for b in discord-phoenix ", f"for b in {NAME} ")
    (root / "wyzcord").write_text(script)
    (root / "preload/Makefile").write_text("all:\n\t@true\n")
    for so in ("wyzcord_preload.so", "wyzcord_preload.aarch64.so"):
        (root / "preload" / so).write_text("")
    (data / "mitmproxy/mitmproxy-ca-cert.pem").write_text("")
    subprocess.run(["cc", "-xc", "-", "-o", str(phx / "bin" / NAME)], input=FAKE.encode(), check=True)
    (tmp / "bin/notify-send").write_text(f'#!/bin/sh\necho "$4" >>"{tmp}/told"\n')
    (tmp / "bin/notify-send").chmod(0o755)
    (tmp / "told").write_text("")
    log = data / "phoenix.log"
    server = socket.socket()  # stands for the proxy
    server.bind(("127.0.0.1", 0))
    server.listen(100)
    port = str(server.getsockname()[1])
    env = {"PATH": f"{tmp}/bin:/usr/bin:/bin", "HOME": str(home), "USER": os.environ.get("USER", "me")}
    env.update(WYZCORD_PORT=port, WYZCORD_PHOENIX=str(phx))

    def wyzcord(*args, **more):
        log.write_text("")
        (tmp / "told").write_text("")
        done = subprocess.run(
            ["bash", str(root / "wyzcord"), *args], env=dict(env, **more), capture_output=True, text=True, timeout=60
        )
        time.sleep(0.4)
        lines = [line for line in log.read_text(encoding="utf-8").splitlines() if "ld.so" not in line]
        return done, lines, (tmp / "told").read_text(encoding="utf-8")

    def opened(**more):
        p = subprocess.Popen([str(phx / "bin" / NAME)], env=dict(env, **more), stdout=subprocess.DEVNULL)
        started.append(p)
        time.sleep(0.2)
        return p

    def ours():
        pids = subprocess.run(["pgrep", "-x", NAME], capture_output=True, text=True).stdout.split()
        return [int(p) for p in pids if is_running(p)]

    def is_running(pid):  # an ended one can wait to be collected
        return ") Z " not in Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")

    if not os.environ.get("CI"):
        assert os.getpid() < 10, "not in a pid namespace of its own"
    started = []
    try:
        first = opened()
        done, out, told = wyzcord("--discord", "--url", "--", "discord://-/x", FAKE="hands over")
        assert done.returncode == 0 and told == "", (done, told)
        assert out == [f"phoenix native=0 port={port} discord://-/x"], out
        assert (data / "update/opened").exists(), "the updater isn't told"
        done, out, told = wyzcord("--discord", FAKE="frozen")
        assert done.returncode == 1 and f"(process {first.pid})" in told, (done, told)
        done, out, told = wyzcord("--restart", "")
        assert done.returncode == 0 and told == "" and first.wait(5) is not None
        assert out == [f"phoenix native=on port={port} "], out
        (new,) = ours()
        os.kill(new, signal.SIGKILL)
        first = opened(FAKE="hangs")
        done, out, told = wyzcord("--restart", "")
        assert done.returncode == 0 and first.wait(5) == -signal.SIGKILL and len(out) == 1, (done, out)
        (new,) = ours()
        os.kill(new, signal.SIGKILL)
        first = subprocess.Popen([str(phx / "bin" / NAME)], env={"PATH": "/usr/bin"}, stdout=subprocess.DEVNULL)
        started.append(first)
        time.sleep(0.2)
        done, out, told = wyzcord("--discord")
        assert done.returncode == 1 and "open without wyzcord" in told and out == [], (done, told)
        first.kill()
        first.wait()
        done, out, told = wyzcord("--restart", "", WYZCORD_PHOENIX=str(tmp / "gone"))
        assert done.returncode == 1 and "no Discord Phoenix found" in told, (done, told)
        channel = home / ".config/discord"
        channel.mkdir(parents=True)
        shutil.copytree(phx, channel / "phoenix-2.0.9")
        (channel / "phoenix-2.0.10").mkdir()
        done, out, told = wyzcord(WYZCORD_PHOENIX="", FAKE="hands over")
        assert done.returncode == 0 and "starting phoenix-2.0.9\n" in done.stdout, done
    finally:
        for p in started:
            p.kill()
        for pid in ours():
            os.kill(pid, signal.SIGKILL)
        server.close()


def button_tests():
    import settings_page

    if os.name == "nt":
        ran = []
        with mock.patch.object(settings_page.subprocess, "Popen", lambda cmd, **kw: ran.append(cmd)):
            settings_page.restart_discord()
        assert ran == [[str(settings_page.updater.ROOT / "wyzcord.exe"), "restart"]], ran
        return
    for platform, script in (("linux", "wyzcord"), ("darwin", "macos/wyzcord")):
        ran = []
        real, settings_page.subprocess.Popen = settings_page.subprocess.Popen, lambda cmd, **kw: ran.append(cmd)
        was, sys.platform = sys.platform, platform
        try:
            settings_page.restart_discord()
        finally:
            sys.platform, settings_page.subprocess.Popen = was, real
        assert ran == [["bash", str(settings_page.updater.ROOT / script), "--restart", str(os.getpid())]], ran


def windows_tests():
    spec = importlib.util.spec_from_file_location("wyzcord_win_restart", REPO / "windows/wyzcord.py")
    win = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(win)
    ran = []

    class Failed(Exception):
        pass

    def fail(text):
        raise Failed(text)

    def popen(cmd, **kw):
        ran.append(cmd)
        return type("P", (), {"wait": staticmethod(lambda: 0)})

    fake = {"CREATE_NO_WINDOW": 0, "run": staticmethod(lambda *a, **kw: None), "Popen": staticmethod(popen)}
    win.subprocess = type("S", (), fake)
    win.time = type("T", (), {"sleep": staticmethod(lambda s: None)})
    win.fail, win.port_open = fail, lambda: False
    installs = win.core_module("discord_installs")
    installs.folder, win.DATA = lambda discord: tmp / discord.program, tmp / "no-data"
    (tmp / "Discord").mkdir()
    (tmp / "Discord/Update.exe").write_text("")
    win.newest_phoenix = lambda: None

    def main(*args, open_=()):
        ran.clear()
        win.tasklist = lambda *a: set(open_)
        sys.argv = ["wyzcord.exe", *args]
        try:
            win.main()
        except Failed as e:
            return str(e)
        return None

    argv = sys.argv
    try:
        assert "didn't close" in main("restart", open_=["1"]) and ran == []
        assert "isn't installed" in main("restart") and ran == []
        assert main() is None and ran == [[str(tmp / "Discord/Update.exe"), "--processStart", "Discord.exe"]]
        # wyzcord.dll of an open Discord, renamed by the setup, can't be deleted yet
        win.ROOT, win.newest_phoenix = tmp / "app", lambda: tmp / "Discord.exe"
        (win.ROOT / "proxy.1.old").mkdir(parents=True)
        for f in ("wyzcord.exe.1.old", "wyzcord.dll", "wyzcord-inject.exe", "wyzcord.dll.1.old"):
            (win.ROOT / f).write_text("")
        held, asked, closed, answer = win.ROOT / "wyzcord.dll.1.old", [], [], [7]  # 7: No
        real_unlink = Path.unlink

        def unlink(path, **kw):
            if path == held and not closed:
                raise PermissionError(path)
            real_unlink(path, **kw)

        win.discord_without_wyzcord, win.start_proxy = lambda name: False, lambda: None
        win.ca_bundle, win.launcher_module = lambda: "", lambda: None
        win.show = lambda text, kind: asked.append(text) or answer[0]
        win.close_discord = lambda name: closed.append(1)
        started = [[str(win.ROOT / "wyzcord-inject.exe"), str(win.ROOT / "wyzcord.dll"), str(tmp / "Discord.exe")]]
        with mock.patch.object(Path, "unlink", unlink):
            assert main(open_=["1"]) is None and ran == started and len(asked) == 1 and not closed
            left = {f.name for f in win.ROOT.iterdir()}
            assert left == {"wyzcord.dll", "wyzcord-inject.exe", held.name}, left
            answer[0] = 6  # 6: Yes
            assert main(open_=["1"]) is None and ran == started and len(asked) == 2 and closed
            assert main(open_=["1"]) is None and len(asked) == 2 and not held.exists()
    finally:
        sys.argv = argv


try:
    if sys.platform.startswith("linux") and shutil.which("cc") and shutil.which("make") and shutil.which("pgrep"):
        launcher_tests()
    button_tests()
    windows_tests()
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("restart ok")
