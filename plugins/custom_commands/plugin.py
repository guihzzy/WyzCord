# SPDX-License-Identifier: GPL-3.0-or-later
# Parts are based on Vencord's CustomCommands, GPL-3.0-or-later: index.ts,
# Copyright (c) 2022 Vendicated and contributors; settings.ts,
# Copyright (c) 2026 Vendicated and contributors. Changed for wyzcord, December 2026.
"""Sends a saved message for /name or `.name`. Saved as tagsList, {name: {name, message}}. Older versions had one
text, `messages` ("name = message; ..."), which still works and wins until the first change on the page."""

import re

from wyzcord_api import (
    SEND_MESSAGE,
    Send,
    SlashCommand,
    block,
    config,
    define_settings,
    json_body,
    local_message,
    notify,
    save_config,
    send_event,
    set_json_body,
    slash_option,
    typed_command,
)

NAME = "CustomCommands"
DESCRIPTION = "Adds your own / commands, which send a saved message"
SETUP = "add your messages in its settings"
CATEGORY = "Chat"
RESTART_NEEDED = False

BLANK = re.compile(r"\{\{([^{}=]+)(?:=(.*?))?\}\}")  # {{name}} or {{name=default}}
NAME_RE = re.compile(r"^[\w-]{1,32}$")


def all_tags():
    return {**tags(), **written_tags()}


def save(table):
    cfg = config(NAME)
    cfg.pop("messages", None)  # all of them are in the table
    cfg["tagsList"] = table
    save_config(NAME, cfg)


def add(text):
    name, _, message = (p.strip() for p in text.partition("="))
    name = name.lstrip("./")
    if not NAME_RE.match(name) or not message:
        notify("Write a new command as name = message, such as hi = Hello all. The name is one word.")
        raise ValueError("name = message")
    save({**all_tags(), name: {"name": name, "message": message}})


def change(name, message):
    """Without a message the command goes."""
    table = all_tags()
    if message.strip():
        table[name] = {"name": name, "message": message.strip()}
    else:
        table.pop(name, None)
    save(table)


def saved():
    return {
        f"command:{name}": {
            "type": "string",
            "label": f"/{name}",
            "description": "",
            "options": [("", "Delete")],
            "get": lambda tag=tag: str(tag.get("message") or "").replace("\n", "\\n"),
            "set": lambda message, name=name: change(name, message),
        }
        for name, tag in sorted(all_tags().items(), key=lambda item: item[0].lower())
        if isinstance(tag, dict)
    }


SETTINGS = define_settings(
    NAME,
    {
        "add": {
            "type": "add",
            "label": "New command",
            "description": "Its name, an equals sign and the message, such as hi = Hello all",
            "set": add,
        },
        "blanks": {
            "type": "info",
            "label": "Blanks",
            "description": "With the message Hello {{who}}, Discord asks you who when you use the command",
        },
    },
    more=saved,
)


def written_tags():
    """{name: tag}. Parts that aren't "name = message" are skipped."""
    out = {}
    for part in str(config(NAME).get("messages") or "").split(";"):
        name, _, message = (p.strip() for p in part.partition("="))
        if message and NAME_RE.match(name):
            out[name] = {"name": name, "message": message}
    return out


def tags():
    t = config(NAME).get("tagsList")
    return dict(t) if isinstance(t, dict) else {}


def blank_parts(m):
    """(name, default or None) of a BLANK match."""
    return m[1].strip().lower(), None if m[2] is None else m[2].strip()


def blanks(message):
    """{name: default or None}. A name used more than once has the first default."""
    found = {}
    for name, default in map(blank_parts, BLANK.finditer(message)):
        if name and found.get(name) is None:
            found[name] = default
    return found


def fill(message, values):
    defaults = blanks(message)

    def text_for(m):
        name, default = blank_parts(m)
        for text in (values.get(name), default, defaults.get(name)):
            if text is not None:
                return text
        return m[0]

    return BLANK.sub(text_for, message).replace("\\n", "\n")


YES, NO = ("true", "yes", "on", "1"), ("false", "no", "off", "0")
ONLY_ME = re.compile(
    rf"(?<![^\s;])-{{0,2}}ephemeral(?:\s*[=:]\s*(\w+)|\s+({'|'.join(YES + NO)}))?(?![^\s;])", re.IGNORECASE
)
ONLY_KNOWS = 'only knows "ephemeral" or "ephemeral=true".'


def take_only_me(rest):
    """(rest without "ephemeral", is it on, why it isn't understood or None). It counts at the start, at the end and
    between semicolons, as elsewhere it's a word of yours."""
    on = False
    for m in reversed(list(ONLY_ME.finditer(rest))):
        before, after = rest[: m.start()].strip(), rest[m.end() :].strip()
        if before and after and before[-1] != ";" and after[0] != ";":
            continue
        said = (m[1] or m[2] or "yes").lower()
        if said not in YES + NO:
            return rest, on, ONLY_KNOWS
        on = on or said in YES
        rest = "; ".join(part for part in (before.rstrip("; "), after.lstrip("; ")) if part)
    if re.search(r"\bephemeral\s*[=:]", rest, re.IGNORECASE):
        return rest, on, ONLY_KNOWS
    return rest, on, None


def parse_values(message, rest):
    """What was typed after .name: ({blank: text}, why it isn't understood or None)."""
    wanted, rest, values = blanks(message), rest.strip(), {}
    if not rest:
        return values, None
    if not wanted:
        return values, "takes nothing after its name."
    parts = [part.partition("=") for part in rest.split(";") if part.strip()]
    names = [name.strip().lower() for name, _, _ in parts]
    # the "=" of a link is no name
    if any(sign and (n in wanted or re.fullmatch(r"[\w -]+", n)) for n, (_, sign, _) in zip(names, parts, strict=True)):
        for name, (typed, sign, value) in zip(names, parts, strict=True):
            if not sign or name not in wanted or name in values:
                return values, f'has no place for "{typed.strip()}".'
            values[name] = value.strip()
        return values, None
    needed = [n for n, default in wanted.items() if default is None] or list(wanted)
    if len(needed) > 1:
        return values, "has more than one blank, so each needs its name."
    return {needed[0]: rest}, None


def still_empty(message, values):
    """Why it can't be sent yet, or None."""
    names = [n for n, default in blanks(message).items() if default is None and not str(values.get(n) or "").strip()]
    return f"still needs: {', '.join(names)}." if names else None


def find_tag(name):
    t = {k: v for k, v in all_tags().items() if isinstance(v, dict) and v.get("message")}
    if name in t:
        return t[name]
    low = name.lower()
    return next((v for k, v in t.items() if k.lower() == low), None)


def run(name, tag):
    def send(_channel_id, values):
        only_me = values.pop("ephemeral", False)
        problem = still_empty(tag["message"], values)
        if problem:
            return f"Nothing was sent. `/{name}` {problem}"
        text = fill(tag["message"], {name: str(value) for name, value in values.items()})
        return text if only_me else Send(text)

    return send


def slash_commands():
    out = []
    for name, tag in all_tags().items():
        if not isinstance(tag, dict) or not tag.get("message"):
            continue
        options = [
            slash_option(blank, f"Without it: {default}" if default else blank, required=default is None)
            for blank, default in blanks(tag["message"]).items()
            if blank != "ephemeral"
        ]
        options.append(slash_option("ephemeral", "Only you see it", "switch"))
        out.append(SlashCommand(name.lower(), tag["message"].replace("\\n", " "), run(name, tag), options))
    return out


def on_request(req):
    m = SEND_MESSAGE.match(req.wyzcord_path)
    if req.method != "POST" or not m:
        return None
    body = json_body(req)
    if not isinstance(body, dict) or not isinstance(body.get("content"), str):
        return None
    cm = typed_command(body["content"], find_tag)
    if not cm:
        return None
    name, message = cm[0], find_tag(cm[0])["message"]
    rest, only_me, problem = take_only_me(cm[1])
    values = {}
    if not problem:
        values, problem = parse_values(message, rest)
    problem = problem or still_empty(message, values)
    text = not_sent(name, message, problem, body) if problem else fill(message, values)
    if problem or only_me:
        msg = local_message(m.group(1), text, body.get("nonce"))
        send_event("MESSAGE_CREATE", msg)
        return block(200, msg)
    body["content"] = text
    set_json_body(req, body)
    return None


def not_sent(name, message, problem, body):
    """With what they typed, as it's gone from the box."""
    lines = [f"Nothing was sent. `.{name}` {problem}"]
    if blanks(message):
        lines[0] += f" Write it like this: `.{name} {'; '.join(blank + '=...' for blank in blanks(message))}`"
    lines.append("To send it as normal text, put a `\\` in front.")
    if body.get("attachments"):
        lines.append("Your files have to be added again.")
    return "\n".join([*lines, "You wrote:", body["content"]])
