# SPDX-License-Identifier: GPL-3.0-or-later
"""No file names a folder that only exists on the PC of whoever wrote it."""

import re
from pathlib import Path

from test_spdx import ROOT, tracked

IN_HOME = re.compile(r"""(?:~|\$HOME|home\(\))[/\\ "\x27]+(?:Downloads|Documents|Desktop)["\x27 ]*[/\\][ "\x27]*\w+""")
home = str(Path.home())
found = []
for p in tracked():
    if not p.is_file() or p.stat().st_size > 2_000_000 or p == Path(__file__).resolve():
        continue
    for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        if IN_HOME.search(line) or (len(Path(home).parts) > 2 and re.search(re.escape(home) + r"\b", line)):
            found.append(f"{p.relative_to(ROOT)}:{n}")
assert not found, "a path from somebody's own PC: " + ", ".join(found)
print("no private paths ok")
