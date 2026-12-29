# SPDX-License-Identifier: GPL-3.0-or-later
"""ARM64 support: launchers, updater and installer pick the files for the CPU, and the native parts build to a stub
where they have no port."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "installer"))
import importlib.util

import wyzcord_installer
from own_processes import only_ours

import updater

# core/wyzcord.py has the same name


def test_arm():
    _spec = importlib.util.spec_from_file_location("wyzcord_win_launcher", ROOT / "windows/wyzcord.py")
    win_launcher = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(win_launcher)

    tmp = Path(tempfile.mkdtemp(prefix="wyzcord-arm-test-"))

    def fake_pe(path, machine, pe_offset=0x80):
        head = bytearray(0x200)
        head[0:2] = b"MZ"
        head[0x3C:0x40] = pe_offset.to_bytes(4, "little")
        head[pe_offset : pe_offset + 4] = b"PE\0\0"
        head[pe_offset + 4 : pe_offset + 6] = machine.to_bytes(2, "little")
        path.write_bytes(bytes(head))
        return path

    def fake_elf(path, machine):
        head = bytearray(64)
        head[0:4] = b"\x7fELF"
        head[4], head[5] = 2, 1  # 64-bit, little-endian
        head[18:20] = machine.to_bytes(2, "little")  # e_machine
        path.write_bytes(bytes(head))
        path.chmod(0o755)
        return path

    x64 = fake_pe(tmp / "x64.exe", 0x8664)
    arm = fake_pe(tmp / "arm.exe", 0xAA64)
    assert win_launcher.pe_machine(x64) == 0x8664
    assert win_launcher.pe_machine(arm) == 0xAA64
    assert win_launcher.pe_machine(tmp / "missing.exe") is None
    (tmp / "junk.exe").write_bytes(b"not a program")
    assert win_launcher.pe_machine(tmp / "junk.exe") is None
    assert win_launcher.hooks_for(x64, tmp) == (tmp / "wyzcord-inject.exe", tmp / "wyzcord.dll")
    assert win_launcher.hooks_for(arm, tmp) == (tmp / "wyzcord-inject-arm64.exe", tmp / "wyzcord-arm64.dll")
    assert win_launcher.hooks_for(tmp / "missing.exe", tmp) == (tmp / "wyzcord-inject.exe", tmp / "wyzcord.dll")
    # WYZCORD_TEST_PHOENIX_ARM64=path\to\Discord.exe
    real = os.environ.get("WYZCORD_TEST_PHOENIX_ARM64")
    if real:
        assert win_launcher.pe_machine(real) == 0xAA64, hex(win_launcher.pe_machine(real) or 0)

    # Windows: tasklist answers in the console's code page. Its 0x81 is a German ü, and nothing in cp1252
    run = subprocess.run
    for answer, ids in ((b"INFORMATION: ausgef\x81hrt.", set()), (b'"Discord.exe","12","Console","1","9 K"', {"12"})):
        prints = [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({answer!r})"]
        fake = lambda _cmd, prints=prints, **kw: run(prints, **{**kw, "encoding": "cp1252"})  # noqa: E731
        with (
            mock.patch.object(subprocess, "run", fake),
            mock.patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True),
        ):
            assert win_launcher.tasklist() == ids, answer

    updater.windows_arm64 = lambda: True
    assert updater.asset_names("windows")[0] == "wyzcord-update-windows-arm64.exe"
    assert "wyzcord-update-windows.exe" in updater.asset_names("windows")  # older releases have no ARM64 one
    if os.name != "nt":
        real_uname = os.uname
        for system, machine, first in (
            ("linux", "aarch64", "wyzcord-update-linux-arm64.tar.gz"),
            ("linux", "x86_64", "wyzcord-update-linux-x86_64.tar.gz"),
            ("macos", "arm64", "wyzcord-update-macos-arm64.zip"),
        ):
            os.uname = lambda machine=machine: mock.Mock(machine=machine)
            with mock.patch.object(sys, "platform", "darwin" if system == "macos" else "linux"):
                assert updater.asset_names(system) == (first, *updater.ASSETS[system])
        os.uname = lambda: mock.Mock(machine="x86_64")
        for answer, cpu in (("1\n", "arm64"), ("0\n", "x86_64"), ("", "x86_64")):
            with (
                mock.patch.object(sys, "platform", "darwin"),
                mock.patch.object(subprocess, "run", lambda *_a, answer=answer, **_kw: mock.Mock(stdout=answer)),
            ):
                assert updater.asset_names("macos")[0] == f"wyzcord-update-macos-{cpu}.zip", answer
        os.uname = real_uname
    updater.windows_arm64 = lambda: False
    assert updater.asset_names("windows") == updater.ASSETS["windows"]
    wyzcord_installer.windows_arm64 = lambda: True
    assert wyzcord_installer.windows_setup_names() == (
        "wyzcord-update-windows-arm64.exe",
        "wyzcord-update-windows.exe",
        "wyzcord-setup.exe",
    )
    wyzcord_installer.windows_arm64 = lambda: False
    assert wyzcord_installer.windows_setup_names() == ("wyzcord-update-windows.exe", "wyzcord-setup.exe")
    nsi = (ROOT / "windows/installer.nsi").read_text(encoding="utf-8")
    for f in ("wyzcord.dll", "wyzcord-inject.exe", "wyzcord-arm64.dll", "wyzcord-inject-arm64.exe"):
        assert f'File "{f}"' in nsi and f'Delete "$INSTDIR\\{f}"' in nsi, f

    if shutil.which("make"):

        def planned(*args):
            return subprocess.run(["make", "-n", "-B", *args], capture_output=True, text=True, check=True).stdout

        assert "-o wyzcord_preload.aarch64.so.tmp" in planned("-C", str(ROOT / "preload"), "ARCH=aarch64")
        assert "-o wyzcord_preload.so.tmp" in planned("-C", str(ROOT / "preload"), "ARCH=x86_64")
        w = planned("-C", str(ROOT / "windows"), "ARCH=aarch64", "CC=aarch64-w64-mingw32-clang")
        assert "-o wyzcord-arm64.dll" in w and "-o wyzcord-inject-arm64.exe" in w
        w = planned("-C", str(ROOT / "windows"), "CC=x86_64-w64-mingw32-gcc")
        assert "-o wyzcord.dll" in w and "-o wyzcord-inject.exe" in w

    # it's the other CPU's library, which isn't built here
    if sys.platform.startswith("linux") and shutil.which("make") and shutil.which("cc"):
        host_arm = os.uname().machine in ("aarch64", "arm64")
        other_lib = ROOT / "preload" / ("wyzcord_preload.so" if host_arm else "wyzcord_preload.aarch64.so")
        if other_lib.exists():
            print("skip: the launcher test needs", other_lib.name, "not to exist")
        else:
            home = tmp / "home"
            phx = home / ".config/discorddevelopment/phoenix-2.0.2"
            (phx / "bin").mkdir(parents=True)
            bin_ = fake_elf(phx / "bin/DiscordDevelopment", 62 if host_arm else 183)
            env = dict(os.environ, HOME=str(home), WYZCORD_PORT="1", XDG_DATA_HOME=str(home / "data"))
            env.pop("WYZCORD_PHOENIX", None)
            r = subprocess.run(["bash", str(ROOT / "wyzcord")], env=env, capture_output=True, text=True, timeout=300)
            assert r.returncode == 0 and "opens without it" in r.stderr, (r.returncode, r.stderr)
            assert f"{other_lib.name} is missing" in r.stderr, r.stderr
            fake_elf(bin_, 40)  # 32-bit ARM: not supported
            r = subprocess.run(["bash", str(ROOT / "wyzcord")], env=env, capture_output=True, text=True, timeout=300)
            assert r.returncode == 1 and "doesn't support" in r.stderr, r.stderr

    shutil.rmtree(tmp, ignore_errors=True)
    print("ALL ARM TESTS PASSED")


if __name__ == "__main__":
    only_ours()
    test_arm()
