# SPDX-License-Identifier: GPL-3.0-or-later
"""The wyzcord page's own options, buttons, themes and backup rows."""

import os
import subprocess
import sys
import threading
import time

import colours

import backup
import launcher
import notices
import wyzcord_native
import own_guard
import own_plugins
import phoenix_fit
import plugin_info
import plugin_loader
import settings_store
import themes
import updater
from desktop import copy_text, edit_text, open_path
from logs import LOG_FILE, log, what


def options():
    """[(key, label, description, on)]"""
    data = settings_store.settings()
    return [
        (
            "auto_update",
            "Update automatically",
            "Tells you about new versions. A click on Update Now gets them"
            if updater.git_click()
            else "Downloads new versions and uses them the next time Discord starts",
            bool(data.get("auto_update", True)),
        ),
        (
            "test_versions",
            "Get beta versions",
            "New and barely tested. Discord could break or not start. Switch this off to go back",
            bool(data.get("test_versions")),
        ),
        (
            "launcher",
            "Open wyzcord with Discord",
            "Makes your usual Discord shortcut open Discord with wyzcord",
            launcher.enabled(),
        ),
        (
            "debug",
            "Debug logging",
            "Writes the name of every request and event to wyzcord's log",
            bool(data.get("debug")),
        ),
        (
            "load_notification",
            "Notify me when wyzcord loads",
            "Tells you the version and how many plugins are on when Discord starts",
            bool(data.get("load_notification", True)),
        ),
        (
            "motion",
            "Moving bunny and clouds",
            "Switch this off to keep the pictures on wyzcord's pages still",
            bool(data.get("motion", True)),
        ),
    ]


def set_option(key, on):
    if key == "launcher":
        try:
            for line in launcher.inject() if on else launcher.uninject():
                log.info("launcher: %s", line)
        except Exception as e:
            log.warning("launcher: couldn't %s: %s", "inject" if on else "uninject", e)
    elif key in ("debug", "auto_update", "test_versions", "load_notification", "motion"):
        settings_store.edit_settings(lambda data: data.update({key: on}))
    log.info("option %s turned %s", key, "on" if on else "off")
    if key == "auto_update" and on:
        threading.Thread(target=updater.check_once, daemon=True).start()
    elif key == "test_versions":
        threading.Thread(target=updater.test_versions_changed, args=(on,), daemon=True).start()


def restart_discord():
    """A separate process does it, because this proxy is stopped too."""
    root = updater.ROOT
    if os.name == "nt":
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        finish = updater.UPDATE_DIR / "finish-update.ps1"
        if finish.is_file():
            ps = os.path.join(
                os.environ.get("SystemRoot", r"C:\Windows"),
                "System32",
                "WindowsPowerShell",
                "v1.0",
                "powershell.exe",
            )
            if not os.path.isfile(ps):
                ps = "powershell.exe"
            subprocess.Popen(
                [
                    ps,
                    "-NoProfile",
                    "-NonInteractive",
                    "-WindowStyle",
                    "Hidden",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(finish),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                env=env,
                creationflags=flags,
            )
            return
        exe = root / "wyzcord.exe"
        # a fresh PyInstaller environment for it (see windows/wyzcord.py)
        subprocess.Popen(
            [str(exe), "restart"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            env=env,
            creationflags=flags,
        )
    else:
        subprocess.Popen(
            [
                "bash",
                str(root / ("macos/wyzcord" if sys.platform == "darwin" else "wyzcord")),
                "--restart",
                str(os.getpid()),
            ],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def open_css():
    """Turns QuickCSS on too, as the file does nothing without it."""
    import plugin_switch  # circular

    plugin = plugin_loader.find("QuickCSS")
    path = plugin.open_file()
    if not plugin_loader.is_on("QuickCSS"):
        plugin_switch.set_plugin("QuickCSS", True)
    edit_text(path)


# sent to the page as made-up plugins; a native side that doesn't know them skips them
THEMES, COLOURS, BACKUP, LIST, RISK = "~themes", "~colours", "~backup", "~list", "~risk"
_backup_status = {"text": ""}
_list_status = {"text": "", "until": 0.0}
LIST_SECONDS = 6


def page_rows():
    """[(part, key, type, value, label, description, choices)], as plugin settings."""
    import plugin_switch  # circular

    rows = [(THEMES, name, "bool", on, title, text, ()) for name, title, text, on in themes.listing()]
    rows += colours.rows(COLOURS)
    rows += own_plugins.page_rows()
    rows.append((BACKUP, "status", "text", _backup_status["text"], "", "", ()))
    rows.append((BACKUP, "left_out", "text", backup.LEFT_OUT_TEXT, "", "", ()))
    said = _list_status["text"] if time.monotonic() < _list_status["until"] else ""
    rows.append((LIST, "status", "text", said, "", "", ()))
    rows += [
        (RISK, name, "text", "1" if agreed else "0", risk, "", ()) for name, risk, agreed in plugin_switch.risk_rows()
    ]
    return rows


def set_page_value(part, key, value):
    """False if part is a real plugin instead."""
    if part == THEMES:
        themes.set_on(key, value == "1")
    elif part == COLOURS:
        try:
            colours.change(key, value)
        except ValueError as e:
            log.warning("colours: %s: not %s, nothing changed", key, e)
    elif part == RISK and value == "1":
        import plugin_switch  # circular

        plugin_switch.agree(key)
    return part in (THEMES, COLOURS, BACKUP, LIST, RISK, own_plugins.PART)


def _say(text):
    """Also as a banner, because the page only redraws when something moves on it."""
    _backup_status["text"] = text
    wyzcord_native.write_state()
    notices.show_notice("Backup & Restore", text)


def save_backup():
    try:
        path = backup.export_settings()
    except (OSError, ValueError) as e:
        log.warning("backup: %s", e)
        _say("Couldn't save the backup")
        return
    _say(f"Saved {path.name} in {path.parent.name}")


def restore_backup():
    path = backup.pick_file()  # blocks until the dialog closes
    if path is None:
        return
    ok, text = backup.import_settings(path)
    log.info("restore: %s", text)
    _say(text)


def _in_background(run):
    threading.Thread(target=run, daemon=True, name="wyzcord-page").start()


def _system():
    """As in the list of .github/ISSUE_TEMPLATE/bug_report.yml."""
    if os.name == "nt":
        return "Windows on ARM" if updater.windows_arm64() else "Windows x64"
    machine = updater.processor()
    if sys.platform == "darwin":
        return "macOS (Apple Silicon)" if machine == "arm64" else "macOS (Intel)"
    return "Linux " + {"arm64": "ARM64", "x86_64": "x86-64"}.get(machine, machine)


MOST_CHARS = 1900  # a Discord message has 2000, and people write something with it


def _names(names, room):
    """Ends with "and 4 more" when they are longer than room."""
    text = ", ".join(names)
    for shown in range(len(names) - 1, -1, -1):
        if len(text) <= room:
            break
        text = ", ".join([*names[:shown], f"and {len(names) - shown} more"])
    return text


def plugins_list():
    """For bug reports: the versions, the system and the names of the plugins that are on, nothing else."""
    fit, saved = wyzcord_native.fit(), settings_store.settings().get("plugins", {})
    on, off, unfit, failed = [], [], [], []
    for p in plugin_loader.PLUGINS:
        if own_guard.is_own(p):
            continue
        name = plugin_info.label(p)
        if not saved.get(p.NAME, getattr(p, "ENABLED_BY_DEFAULT", False)):
            off.append(name)
            continue
        on.append(name)
        if phoenix_fit.is_off(p.NAME):
            unfit.append(name)
        if plugin_loader.had_errors(p.NAME):
            failed.append(name)
    mine = [f"{name} (error)" if wrong else name for name, wrong in own_plugins.switched_on()]
    text = f"wyzcord v{updater.shown_version()}, Discord Phoenix {fit.version if fit else 'unknown'}, {_system()}"
    for title, names in (
        ("Off with this Phoenix", unfit),
        ("Had errors", failed),
        ("My own plugins", mine),
    ):
        if names:
            text += f"\n{title}: {_names(names, 300)}"
    head = f"\nPlugins on ({len(on)} of {len(on) + len(off)}): "
    room = MOST_CHARS - len(text) - len(head)
    names = _names(on, room) or "none"
    if len(", ".join(on)) > room and len(off) < len(on):  # then all of them fit
        names = "all" + (" except " + _names(off, room - 11) if off else "")
    first, *rest = text.split("\n")
    return "\n".join([first + head + names, *rest])


def copy_plugins():
    text = "Copied. Paste it into your bug report"
    if not copy_text(plugins_list()):
        linux = sys.platform.startswith("linux")
        text = "Not copied. It needs wl-clipboard or xclip" if linux else "Couldn't reach the clipboard"
    _list_status.update(text=text, until=time.monotonic() + LIST_SECONDS)
    wyzcord_native.write_state()
    notices.show_notice("Plugins List", text)  # as in _say()
    timer = threading.Timer(LIST_SECONDS, wyzcord_native.write_state)
    timer.daemon = True
    timer.start()


PAGE_ACTIONS = {
    "open_settings": lambda: open_path(settings_store.CONFIG.parent),
    "open_logs": lambda: open_path(LOG_FILE.parent),
    "open_source": lambda: open_path("https://github.com/guihzzy/WyzCord"),
    "open_releases": lambda: open_path("https://github.com/guihzzy/WyzCord/releases"),
    "open_chat": lambda: open_path("https://wyzcord.dev/discord"),
    # from check_rows in preload/ui/sidebar.c, not a button
    "no_page_rows": lambda: phoenix_fit.rows_missing("no row there opens a page the way wyzcord knows"),
    "no_last_row": lambda: phoenix_fit.rows_missing("the Log Out row never came"),
    "check_updates": lambda: threading.Thread(target=updater.check_now, daemon=True).start(),
    "try_again": lambda: threading.Thread(target=updater.try_again, daemon=True).start(),
    "apply_update": lambda: threading.Thread(target=updater.apply_now, daemon=True).start(),
    "restart": lambda: restart_discord(),
    "open_css": lambda: open_css(),
    "open_themes": lambda: open_path(themes.folder()),
    "open_plugins": lambda: open_path(own_plugins.open_folder()),
    "open_guide": lambda: open_path("https://github.com/guihzzy/WyzCord/blob/main/docs/writing-plugins.md"),
    "allow_plugins": own_plugins.allow,
    "copy_plugins": lambda: _in_background(copy_plugins),
    "export_settings": lambda: _in_background(save_backup),
    "import_settings": lambda: _in_background(restore_backup),
}


def page_action(name):
    """The "*name" lines in core/wyzcord_native.py."""
    run = PAGE_ACTIONS.get(name)
    if not run:
        return
    try:
        run()
        log.info("page: %s", name)
    except Exception as e:
        log.warning("page: couldn't %s: %s", name, what(e))


def open_link(url):
    try:
        open_path(url)
        return True
    except Exception as e:
        log.warning("couldn't open a link: %s", what(e))
        return False
