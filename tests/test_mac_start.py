# SPDX-License-Identifier: GPL-3.0-or-later
"""macos/wyzcord starts Phoenix with its library. macOS takes DYLD_* away from what nohup, env and its other own
programs start, and GitHub's Macs don't show that. Here stand-ins do the same, around a pretend Phoenix."""

import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from own_processes import only_ours

if not sys.platform.startswith("linux") or not shutil.which("bash"):
    print("SKIPPED: the pretend Mac is a Linux one")
    sys.exit(0)
only_ours()

REPO = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp(prefix="wyzcord-mac-start-"))
home, root, programs = tmp / "home", tmp / "wyzcord", tmp / "bin"
for folder in (home, root / "core", root / "plugins", root / "launchers", root / "macos", programs):
    folder.mkdir(parents=True)


def program(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + text + "\n", encoding="utf-8")
    path.chmod(0o755)


for name in ("nohup", "env", "sh", "bash", "nice"):
    program(programs / name, f'unset "${{!DYLD_@}}"; exec {shutil.which(name)} "$@"')
program(programs / "uname", "echo Darwin")
program(programs / "stat", 'shift 2; exec /usr/bin/stat -c %Y "$@"')  # BSD's -f %m
program(programs / "PlistBuddy", "echo 2.0.9")
for name in ("xattr", "codesign", "open"):
    program(programs / name, "exit 0")

script = (REPO / "macos/wyzcord").read_text(encoding="utf-8")
assert "/usr/libexec/PlistBuddy" in script
(root / "macos/wyzcord").write_text(script.replace("/usr/libexec/PlistBuddy", "PlistBuddy"), encoding="utf-8")
shutil.copy(REPO / "launchers/common.sh", root / "launchers")
library = root / "macos/wyzcord_mac.dylib"
library.write_text("")

# it closes the terminal on itself (HUP), then says what it got
app = tmp / "Discord.app"
(app / "Contents/Helpers/Discord Helper (Media Engine).app").mkdir(parents=True)
program(
    app / "Contents/MacOS/Discord",
    'kill -HUP $$; printf "%s\\n" "$DYLD_INSERT_LIBRARIES" "$WYZCORD_PORT" "$WYZCORD_CA" "$0" "$@" >"$HOME/got.new"\n'
    'mv "$HOME/got.new" "$HOME/got"',
)
data = home / ".local/share/wyzcord"
ca = data / "mitmproxy/mitmproxy-ca-cert.pem"
ca.parent.mkdir(parents=True)
ca.write_text("")

with socket.socket() as proxy:
    proxy.bind(("127.0.0.1", 0))
    proxy.listen()
    port = str(proxy.getsockname()[1])
    env = {"HOME": str(home), "PATH": f"{programs}:/usr/bin:/bin", "WYZCORD_PORT": port}
    env |= {"WYZCORD_PHOENIX": str(app), "WYZCORD_NO_DIALOG": "1"}
    r = subprocess.run(
        ["/bin/bash", str(root / "macos/wyzcord"), "--one", "two words"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    got = home / "got"
    for _ in range(200):
        if got.exists():
            break
        time.sleep(0.05)

log = data / "phoenix.log"
assert got.exists(), (
    f"Phoenix didn't start: {r.stdout}{r.stderr}{log.read_text(encoding='utf-8') if log.exists() else ''}"
)
copy = data / "phoenix/2.0.9/Discord.app/Contents/MacOS/Discord"
found = got.read_text(encoding="utf-8").splitlines()
assert found == [str(library), port, str(ca), str(copy), "--one", "two words"], found
shutil.rmtree(tmp)
print("mac start ok")
