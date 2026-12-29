# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests never write to the real wyzcord.log."""

import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REAL = Path.home() / ".local/share/wyzcord/wyzcord.log"
MARK = f"a line from test_log_isolation {uuid.uuid4().hex}"  # a running proxy may write REAL meanwhile

os.environ.pop("WYZCORD_DATA_DIR", None)  # no help from parity_common: the fallback alone
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"
sys.path.insert(0, str(ROOT / "core"))
import wyzcord


def test_log_isolation():
    assert wyzcord.LOG_FILE != REAL and Path.home() / ".local/share/wyzcord" not in wyzcord.LOG_FILE.parents, (
        wyzcord.LOG_FILE
    )
    assert Path(tempfile.gettempdir()) in wyzcord.LOG_FILE.parents, wyzcord.LOG_FILE
    wyzcord.log.info(MARK)
    for h in wyzcord.log.handlers:
        h.flush()
    assert MARK in wyzcord.LOG_FILE.read_text("utf-8")
    assert not REAL.exists() or MARK not in REAL.read_text("utf-8", errors="replace"), (
        "the test wrote into the real wyzcord.log"
    )

    import wyzcord_native
    import updater

    TMP = Path(tempfile.gettempdir()).resolve()
    plugin = {p.NAME: p for p in wyzcord.PLUGINS}
    for path in (
        wyzcord.CONFIG,
        wyzcord_native.DIR,
        updater.DATA,
        plugin["PlatformIndicators"].FILE,
        plugin["QuickCSS"].DIR,
        plugin["petpet"].DATA,
        plugin["WyzCordBadges"].DATA,
        plugin["Decor"].CACHE,
        plugin["USRBG"].CACHE,
    ):
        path = Path(path).resolve()
        assert TMP in path.parents, path
        assert (
            Path.home() / ".config/wyzcord" not in path.parents
            and Path.home() / ".local/share/wyzcord" not in path.parents
        ), path

    code = "import sys; sys.argv[0] = 'proxy'; sys.path.insert(0, sys.argv[1]); import wyzcord; print(wyzcord.LOG_FILE)"
    home, mine = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), WYZCORD_NO_NATIVE_BRIDGE="1")
    env.pop("WYZCORD_DATA_DIR", None)
    for extra, folder in (({}, home / ".local/share/wyzcord"), ({"WYZCORD_DATA_DIR": str(mine)}, mine)):
        out = subprocess.run(
            [sys.executable, "-c", code, str(ROOT / "core")],
            env=env | extra,
            cwd=str(home),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert out.returncode == 0, out.stderr
        assert Path(out.stdout.strip().splitlines()[-1]) == folder / "wyzcord.log", out.stdout
    print("log isolation ok")


if __name__ == "__main__":
    test_log_isolation()
