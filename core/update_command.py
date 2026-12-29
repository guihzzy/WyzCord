# SPDX-License-Identifier: GPL-3.0-or-later
"""`wyzcord update` in a terminal. The launcher restarts Discord afterwards."""

import json
import sys

import paths
import updater


def _settings():
    try:
        return json.loads((paths.config_dir() / "settings.json").read_bytes())
    except (OSError, ValueError):
        return {}


_said = []


def _progress():
    line = updater.strip()[1].partition("\u2026")[0]  # without the percentage
    if updater.status["state"] == "updating" and line not in _said:
        _said.append(line)
        print("wyzcord:", line, flush=True)


def main():
    updater.hooks.update(test_versions=lambda: bool(_settings().get("test_versions")), changed=_progress)
    updater.check_once(force=True)
    state = updater.status["state"]
    if state == "ready":
        print(f"wyzcord: v{updater.status['latest']} is installed")
    elif state == "current":
        print(f"wyzcord: v{updater.shown_version()} is the newest version")
    else:
        text = updater.about_lines()[1]
        print(text if text.startswith("wyzcord ") else f"wyzcord: {text}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
