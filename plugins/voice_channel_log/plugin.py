# SPDX-License-Identifier: GPL-3.0-or-later
"""VoiceChannelLog: logs voice channel activity (joins, leaves, moves, mute/deaf, camera,
screenshare, soundboard, activities) with floating corner notifications and a native log modal.
Scoped per Discord client PID so multiple Discord channels (Dev, Stable, Canary, PTB) never mix."""

import datetime
import json
import os
import re
import threading
import time
from pathlib import Path

import chat_rows
import dialogs
import logins
import paths
import wyzcord_guilds
from files import write_atomic
from wyzcord_api import (
    api,
    channel_menu,
    connection_data,
    define_settings,
    group_menu,
    known_user,
    my_id,
    notify,
    user_action,
)

NAME = "VoiceChannelLog"
DESCRIPTION = "Logs voice channel activity including joins, leaves, soundboard, mute, camera, screenshare, and more."
CATEGORY = "Voice"
NATIVE = True
RESTART_NEEDED = False

MAX_ENTRIES = 200
MAX_TOASTS_FILE = 12
PANEL_FILE = chat_rows.ChatFile("voice-channel-log")
TOAST_FILE = "native-voice-log-toasts.txt"
STORAGE_FILE = "voice-channel-logs.json"

PT_WEEKDAYS = (
    "SEGUNDA-FEIRA",
    "TERÇA-FEIRA",
    "QUARTA-FEIRA",
    "QUINTA-FEIRA",
    "SEXTA-FEIRA",
    "SÁBADO",
    "DOMINGO",
)

PT_MONTHS = (
    "",
    "JANEIRO",
    "FEVEREIRO",
    "MARÇO",
    "ABRIL",
    "MAIO",
    "JUNHO",
    "JULHO",
    "AGOSTO",
    "SETEMBRO",
    "OUTUBRO",
    "NOVEMBRO",
    "DEZEMBRO",
)

_lock = threading.Lock()
_toast_seq = 0
_recent_toasts = []  # list of formatted lines
_user_cache = {}  # uid -> user dict
_user_names = {}  # uid -> display name
_channel_names = {}  # cid -> channel name
_app_names = {}  # app_id -> name
_blocked = set()
_by_pid = {}  # pid -> ClientState
_loaded_logs = None  # list[dict]


class Here:
    pid = None
    session = None
    self_id = None


class ClientState:
    def __init__(self, pid):
        self.pid = pid
        self.self_id = None
        self.my_channel = None
        self.call_start_ms = None
        self.prev_states = {}  # uid -> dict
        self.logged_activities = set()  # f"{uid}-{app_id}"
        self.open_channel = None  # channel currently viewed in modal


def _client(pid):
    key = pid or 0
    st = _by_pid.get(key)
    if st is None:
        st = ClientState(key)
        _by_pid[key] = st
    return st


def _storage_path():
    return paths.config_dir() / STORAGE_FILE


def _load_entries():
    global _loaded_logs
    if _loaded_logs is not None:
        return _loaded_logs
    try:
        raw = json.loads(_storage_path().read_text(encoding="utf-8"))
        _loaded_logs = raw if isinstance(raw, list) else []
    except (OSError, ValueError):
        _loaded_logs = []
    return _loaded_logs


def _save_entries(entries):
    global _loaded_logs
    _loaded_logs = entries[-MAX_ENTRIES:]
    try:
        write_atomic(_storage_path(), json.dumps(_loaded_logs, ensure_ascii=False, indent=2))
    except OSError:
        pass


def _append_log(entry):
    with _lock:
        entries = list(_load_entries())
        entries.append(entry)
        _save_entries(entries)


def _clear_logs(channel_id=None, pid=None):
    with _lock:
        entries = list(_load_entries())
        if channel_id:
            entries = [
                e
                for e in entries
                if not (str(e.get("channelId")) == str(channel_id) and (not pid or e.get("pid") in (None, 0, pid)))
            ]
        elif pid:
            entries = [e for e in entries if e.get("pid") not in (None, 0, pid)]
        else:
            entries = []
        _save_entries(entries)


def _write_panel():
    PANEL_FILE.clear()
    PANEL_FILE.option("scoped", "1")
    for pid, st in list(_by_pid.items()):
        if pid and st.my_channel:
            PANEL_FILE.set(str(pid), str(st.my_channel))
    PANEL_FILE.write()


def _avatar_url(uid, size=64, guild_id=None, member_avatar=None):
    s = str(uid)
    if guild_id and isinstance(member_avatar, str) and member_avatar:
        ext = "gif" if member_avatar.startswith("a_") else "png"
        return f"https://cdn.discordapp.com/guilds/{guild_id}/users/{s}/avatars/{member_avatar}.{ext}?size={size}"
    u = _user_cache.get(s) or known_user(s) or {}
    av = u.get("avatar")
    if av:
        ext = "gif" if str(av).startswith("a_") else "webp"
        return f"https://cdn.discordapp.com/avatars/{s}/{av}.{ext}?size={size}"
    try:
        idx = (int(s) >> 22) % 6
    except ValueError:
        idx = 0
    return f"https://cdn.discordapp.com/embed/avatars/{idx}.png"


def _resolve_user_name(uid):
    s = str(uid)
    u = _user_cache.get(s) or known_user(s)
    if isinstance(u, dict):
        name = u.get("global_name") or u.get("username")
        if name:
            _user_names[s] = str(name)
            return str(name)
    return _user_names.get(s, s)


def _resolve_channel_name(cid):
    s = str(cid)
    cached = _channel_names.get(s)
    if cached and cached != s:
        return cached
    ch = wyzcord_guilds.channel(s) if hasattr(wyzcord_guilds, "channel") else None
    if isinstance(ch, dict):
        name = ch.get("name")
        if name:
            _channel_names[s] = str(name)
            return str(name)
        recips = ch.get("recipients") or []
        names = [
            r.get("global_name") or r.get("username")
            for r in recips
            if isinstance(r, dict) and (r.get("global_name") or r.get("username"))
        ]
        if names:
            joined = ", ".join(names)
            _channel_names[s] = joined
            return joined
    return s


def _resolve_app_name(app_id):
    s = str(app_id)
    if s in _app_names:
        return _app_names[s]
    try:
        status, body = api("GET", f"/applications/public?application_ids={s}")
        if 200 <= status < 300 and isinstance(body, list) and body:
            name = body[0].get("name")
            if name:
                _app_names[s] = str(name)
                return str(name)
    except Exception:
        pass
    return "Atividade"


def _clean(text):
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or "")).strip()


def _emit_toast(pid, uid, username, channel_id, status, body, color, member_avatar=None):
    global _toast_seq
    if not SETTINGS.store.showNotifications:
        return
    ch = wyzcord_guilds.channel(str(channel_id)) if hasattr(wyzcord_guilds, "channel") else None
    guild_id = ch.get("guild_id") if isinstance(ch, dict) else None
    display = _resolve_user_name(uid)
    if display == str(uid) and username:
        display = str(username)
    avatar = _avatar_url(uid, size=128, guild_id=guild_id, member_avatar=member_avatar)
    pos = SETTINGS.store.notificationPosition or "top-right"
    with _lock:
        _toast_seq += 1
        line = "\t".join(
            [
                str(_toast_seq),
                str(int(pid or 0)),
                _clean(pos),
                _clean(color),
                _clean(status),
                _clean(display),
                _clean(body),
                _clean(avatar),
                "agora",
            ]
        )
        _recent_toasts.append(line)
        if len(_recent_toasts) > MAX_TOASTS_FILE:
            del _recent_toasts[:-MAX_TOASTS_FILE]
        payload = "\n".join(_recent_toasts) + "\n"
    try:
        write_atomic(paths.config_dir() / TOAST_FILE, payload)
    except OSError:
        pass


def _format_pt_date(ts_ms):
    d = datetime.datetime.fromtimestamp(ts_ms / 1000.0)
    return f"{PT_WEEKDAYS[d.weekday()]}, {d.day} DE {PT_MONTHS[d.month]} DE {d.year}"


def _format_hhmm(ts_ms):
    return datetime.datetime.fromtimestamp(ts_ms / 1000.0).strftime("%H:%M")


def _format_elapsed(start_ms, event_ms):
    if not start_ms or event_ms < start_ms:
        return ""
    mins = int((event_ms - start_ms) // 60000)
    hrs, rem = divmod(mins, 60)
    if hrs > 0:
        return f"{hrs}h {rem}m into the call"
    if rem > 0:
        return f"{rem}m into the call"
    return "start of call"


def _format_detail(entry):
    kind = entry.get("kind", "")
    detail = entry.get("detail", "")
    if kind == "join":
        return "→ Entrou no canal de voz"
    if kind == "leave":
        return "← Saiu do canal de voz"
    if kind == "move":
        if detail.startswith("moved to ") and entry.get("newChannelId"):
            return f"⇄ Moveu para {_resolve_channel_name(entry['newChannelId'])}"
        if detail.startswith("moved from ") and entry.get("oldChannelId"):
            return f"⇄ Moveu de {_resolve_channel_name(entry['oldChannelId'])}"
        return "⇄ Moveu de canal de voz"
    if kind == "mute":
        return "Desmutado pelo servidor" if "unmuted" in detail else "Mutado pelo servidor"
    if kind == "deaf":
        return "Desensurdecido pelo servidor" if "undeafened" in detail else "Ensurdecido pelo servidor"
    if kind == "video":
        return "Desligou a câmera" if "off" in detail else "Ligou a câmera"
    if kind == "stream":
        return "Encerrou a transmissão" if "stopped" in detail else "Iniciou uma transmissão"
    if kind == "soundboard":
        em = entry.get("emojiName")
        return f"Tocou soundboard ({em})" if em else "Tocou um som do soundboard"
    if kind == "activity":
        return f"Iniciou atividade {entry.get('activityName') or ''}".strip()
    if kind == "activity_stop":
        return f"Encerrou atividade {entry.get('activityName') or ''}".strip()
    return detail


def open_logs_modal(channel_id=None, pid=None):
    pid = pid or logins.current_pid() or 0
    st = _client(pid)
    target_cid = str(channel_id) if channel_id else (str(st.my_channel) if st.my_channel else None)
    st.open_channel = target_cid

    with _lock:
        all_entries = list(_load_entries())
    if target_cid:
        filtered = [
            e
            for e in all_entries
            if str(e.get("channelId")) == target_cid and (not pid or e.get("pid") in (None, 0, pid))
        ]
    elif pid:
        filtered = [e for e in all_entries if e.get("pid") in (None, 0, pid)]
    else:
        filtered = all_entries

    recent = list(reversed(filtered[-80:]))
    ch_label = _resolve_channel_name(target_cid) if target_cid else ""
    title = f"Logs de Voz: {ch_label}" if ch_label else "Logs de Voz"
    subtitle = f"ID do canal: {target_cid}" if target_cid else f"{len(filtered)} registros"

    rows = []
    if not recent:
        rows.append(("", "Nenhum log para exibir.", "", "Entre em um canal de voz para registrar eventos.", "", ""))
    else:
        for e in recent:
            uid = str(e.get("userId") or "")
            name = _resolve_user_name(uid)
            if name == uid and e.get("username"):
                name = str(e["username"])
            ts = int(e.get("ts") or 0)
            hhmm = _format_hhmm(ts) if ts else ""
            elapsed = _format_elapsed(st.call_start_ms, ts) if ts else ""
            date_s = _format_pt_date(ts) if ts else ""
            second = " • ".join(p for p in (hhmm, elapsed, date_s) if p)
            text = f"{_format_detail(e)}  (ID: {uid})"
            rows.append((_avatar_url(uid, size=64), name, second, text, "", ""))

    buttons = []
    if filtered:
        buttons.append(("Exportar Logs (.json)", f"export {pid} {target_cid or ''}"))
        buttons.append(("Limpar logs", f"clear {pid} {target_cid or ''}"))
    else:
        buttons.append(("Fechar", "close"))

    if not dialogs.show(
        NAME,
        title,
        text=subtitle,
        buttons=buttons,
        rows=rows,
        place=f"{pid}:{target_cid or 'all'}",
        pid=pid or None,
    ):
        notify(f"{title}: {len(filtered)} registros.")


def _export_logs(pid, channel_id):
    with _lock:
        all_entries = list(_load_entries())
    if channel_id:
        filtered = [
            e
            for e in all_entries
            if str(e.get("channelId")) == str(channel_id) and (not pid or e.get("pid") in (None, 0, pid))
        ]
    elif pid:
        filtered = [e for e in all_entries if e.get("pid") in (None, 0, pid)]
    else:
        filtered = all_entries
    if not filtered:
        notify("Nenhum log para exportar.")
        return
    label = _resolve_channel_name(channel_id) if channel_id else "voice-channel"
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", label) or "voice-channel"
    downloads = Path.home() / "Downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    out = downloads / f"voice-logs-{safe}.json"
    out.write_text(json.dumps(filtered, ensure_ascii=False, indent=2), encoding="utf-8")
    notify(f"Logs exportados em {out}")


SETTINGS = define_settings(
    NAME,
    {
        "logJoinLeave": {
            "type": "bool",
            "label": "Log Join / Leave / Move",
            "description": "Log when users join, leave, or move between voice channels",
            "default": True,
        },
        "logMuteDeafen": {
            "type": "bool",
            "label": "Log Mute / Deafen",
            "description": "Log when users mute, deafen, or are server muted/deafened",
            "default": True,
        },
        "logVideo": {
            "type": "bool",
            "label": "Log Camera",
            "description": "Log when users turn their camera on or off",
            "default": True,
        },
        "logStream": {
            "type": "bool",
            "label": "Log Screenshare",
            "description": "Log when users start or stop screensharing",
            "default": True,
        },
        "logSoundboard": {
            "type": "bool",
            "label": "Log Soundboard",
            "description": "Log when users play soundboard sounds",
            "default": True,
        },
        "logActivity": {
            "type": "bool",
            "label": "Log Activities",
            "description": "Log when users start or stop embedded activities",
            "default": True,
        },
        "showNotifications": {
            "type": "bool",
            "label": "Mostrar notificações flutuantes",
            "description": "Exibir notificações flutuantes de eventos no canal de voz",
            "default": True,
        },
        "notificationPosition": {
            "type": "select",
            "label": "Posição das notificações",
            "description": "Posição das notificações flutuantes de logs de voz",
            "options": [
                ("top-right", "Superior Direito"),
                ("bottom-right", "Inferior Direito"),
                ("top-left", "Superior Esquerdo"),
                ("bottom-left", "Inferior Esquerdo"),
            ],
            "default": "top-right",
        },
        "ignoreBlockedUsers": {
            "type": "bool",
            "label": "Ignorar usuários bloqueados",
            "description": "Não registrar nem notificar usuários bloqueados",
            "default": False,
        },
    },
)


def _is_blocked(uid):
    return bool(SETTINGS.store.ignoreBlockedUsers and str(uid) in _blocked)


def _record_guild(st, g):
    if not isinstance(g, dict):
        return
    for ch in g.get("channels") or ():
        if isinstance(ch, dict) and ch.get("id") and ch.get("name"):
            _channel_names[str(ch["id"])] = str(ch["name"])
    for m in g.get("members") or ():
        u = m.get("user") if isinstance(m, dict) else None
        if isinstance(u, dict) and u.get("id"):
            uid = str(u["id"])
            _user_cache[uid] = u
            _user_names[uid] = m.get("nick") or u.get("global_name") or u.get("username") or uid
    for vs in g.get("voice_states") or ():
        if isinstance(vs, dict) and vs.get("user_id"):
            uid = str(vs["user_id"])
            st.prev_states[uid] = {
                "channelId": str(vs["channel_id"]) if vs.get("channel_id") else None,
                "mute": bool(vs.get("mute")),
                "deaf": bool(vs.get("deaf")),
                "selfMute": bool(vs.get("self_mute")),
                "selfDeaf": bool(vs.get("self_deaf")),
                "video": bool(vs.get("self_video")),
                "stream": bool(vs.get("self_stream")),
            }
            if st.self_id and uid == st.self_id and vs.get("channel_id"):
                st.my_channel = str(vs["channel_id"])
                if not st.call_start_ms:
                    st.call_start_ms = int(time.time() * 1000)


EVENTS = (
    "READY",
    "GUILD_CREATE",
    "RELATIONSHIP_ADD",
    "RELATIONSHIP_REMOVE",
    "VOICE_STATE_UPDATE",
    "VOICE_CHANNEL_EFFECT_SEND",
    "EMBEDDED_ACTIVITY_UPDATE_V2",
)


def on_dispatch(event, data):
    if not isinstance(data, dict):
        return False
    here = connection_data(Here)
    pid = logins.current_pid() or here.pid or 0
    if pid:
        here.pid = pid
    st = _client(pid)

    if event == "READY":
        here.session = data.get("session_id")
        u = data.get("user") or {}
        if isinstance(u, dict) and u.get("id"):
            here.self_id = str(u["id"])
            st.self_id = here.self_id
            _user_cache[st.self_id] = u
        for r in data.get("relationships") or ():
            if isinstance(r, dict) and r.get("type") == 2 and r.get("id"):
                _blocked.add(str(r["id"]))
        for ch in data.get("private_channels") or ():
            if isinstance(ch, dict) and ch.get("id"):
                recips = ch.get("recipients") or []
                for ru in recips:
                    if isinstance(ru, dict) and ru.get("id"):
                        _user_cache[str(ru["id"])] = ru
        st.my_channel = None
        st.call_start_ms = None
        st.prev_states.clear()
        for g in data.get("guilds") or ():
            _record_guild(st, g)
        _write_panel()
        return False

    if event == "GUILD_CREATE":
        _record_guild(st, data)
        _write_panel()
        return False

    if event == "RELATIONSHIP_ADD":
        rid = data.get("id")
        if rid:
            if data.get("type") == 2:
                _blocked.add(str(rid))
            else:
                _blocked.discard(str(rid))
        return False

    if event == "RELATIONSHIP_REMOVE":
        rid = data.get("id")
        if rid:
            _blocked.discard(str(rid))
        return False

    me = st.self_id or here.self_id or (str(my_id()) if my_id() else None)
    if me and not st.self_id:
        st.self_id = me

    if event == "VOICE_STATE_UPDATE":
        uid = data.get("user_id")
        if not uid:
            return False
        uid = str(uid)
        if _is_blocked(uid):
            return False

        member = data.get("member") if isinstance(data.get("member"), dict) else {}
        member_avatar = member.get("avatar") if isinstance(member.get("avatar"), str) else None
        muser = member.get("user") if isinstance(member.get("user"), dict) else None
        if muser and str(muser.get("id")) == uid:
            _user_cache[uid] = muser
            _user_names[uid] = muser.get("global_name") or muser.get("username") or member.get("nick") or uid

        username = _resolve_user_name(uid)
        prev = st.prev_states.get(uid) or {
            "channelId": None,
            "mute": False,
            "deaf": False,
            "selfMute": False,
            "selfDeaf": False,
            "video": False,
            "stream": False,
        }
        nxt = {
            "channelId": str(data["channel_id"]) if data.get("channel_id") else None,
            "mute": bool(data.get("mute")),
            "deaf": bool(data.get("deaf")),
            "selfMute": bool(data.get("self_mute")),
            "selfDeaf": bool(data.get("self_deaf")),
            "video": bool(data.get("self_video")),
            "stream": bool(data.get("self_stream")),
        }
        if nxt["channelId"]:
            st.prev_states[uid] = nxt
        else:
            st.prev_states.pop(uid, None)

        now_ms = int(time.time() * 1000)

        # Only update this client's own voice channel if this event belongs to THIS client's session
        is_my_session = (not here.session) or (data.get("session_id") == here.session)
        if me and uid == me and is_my_session and prev["channelId"] != nxt["channelId"]:
            st.my_channel = nxt["channelId"]
            if nxt["channelId"]:
                st.call_start_ms = now_ms
            else:
                st.call_start_ms = None
                st.logged_activities.clear()
            _write_panel()

        def affects_my_call(cid):
            return bool(cid and st.my_channel and str(cid) == str(st.my_channel)) or bool(
                cid and me and uid == me and is_my_session
            )

        if SETTINGS.store.logJoinLeave and prev["channelId"] != nxt["channelId"]:
            if not prev["channelId"] and nxt["channelId"]:
                if affects_my_call(nxt["channelId"]):
                    _append_log(
                        {
                            "ts": now_ms,
                            "pid": pid,
                            "channelId": nxt["channelId"],
                            "userId": uid,
                            "username": username,
                            "kind": "join",
                            "detail": f"joined #{_resolve_channel_name(nxt['channelId'])}",
                        }
                    )
                    _emit_toast(pid, uid, username, nxt["channelId"], "Entrou", "entrou no canal de voz!", "#22c55e", member_avatar)
            elif prev["channelId"] and not nxt["channelId"]:
                if affects_my_call(prev["channelId"]):
                    _append_log(
                        {
                            "ts": now_ms,
                            "pid": pid,
                            "channelId": prev["channelId"],
                            "userId": uid,
                            "username": username,
                            "kind": "leave",
                            "detail": f"left #{_resolve_channel_name(prev['channelId'])}",
                        }
                    )
                    _emit_toast(pid, uid, username, prev["channelId"], "Saiu", "saiu do canal de voz!", "#ef4444", member_avatar)
            elif prev["channelId"] and nxt["channelId"]:
                if affects_my_call(prev["channelId"]):
                    _append_log(
                        {
                            "ts": now_ms,
                            "pid": pid,
                            "channelId": prev["channelId"],
                            "userId": uid,
                            "username": username,
                            "kind": "move",
                            "oldChannelId": prev["channelId"],
                            "newChannelId": nxt["channelId"],
                            "detail": f"moved to #{_resolve_channel_name(nxt['channelId'])}",
                        }
                    )
                if affects_my_call(nxt["channelId"]):
                    _append_log(
                        {
                            "ts": now_ms,
                            "pid": pid,
                            "channelId": nxt["channelId"],
                            "userId": uid,
                            "username": username,
                            "kind": "move",
                            "oldChannelId": prev["channelId"],
                            "newChannelId": nxt["channelId"],
                            "detail": f"moved from #{_resolve_channel_name(prev['channelId'])}",
                        }
                    )
                if affects_my_call(nxt["channelId"]):
                    _emit_toast(pid, uid, username, nxt["channelId"], "Entrou", "entrou no canal de voz!", "#22c55e", member_avatar)
                elif affects_my_call(prev["channelId"]):
                    _emit_toast(pid, uid, username, prev["channelId"], "Saiu", "saiu do canal de voz!", "#ef4444", member_avatar)

        if nxt["channelId"] and affects_my_call(nxt["channelId"]):
            if SETTINGS.store.logMuteDeafen and prev["selfMute"] != nxt["selfMute"]:
                _emit_toast(
                    pid,
                    uid,
                    username,
                    nxt["channelId"],
                    "Microfone",
                    "mutou o próprio microfone!" if nxt["selfMute"] else "desmutou o microfone!",
                    "#f59e0b" if nxt["selfMute"] else "#22c55e",
                    member_avatar,
                )
            if SETTINGS.store.logMuteDeafen and prev["selfDeaf"] != nxt["selfDeaf"]:
                _emit_toast(
                    pid,
                    uid,
                    username,
                    nxt["channelId"],
                    "Fone de Ouvido",
                    "ensurdeceu o áudio (fone desativado)!" if nxt["selfDeaf"] else "reativou o áudio do fone!",
                    "#ef4444" if nxt["selfDeaf"] else "#22c55e",
                    member_avatar,
                )
            if SETTINGS.store.logMuteDeafen and prev["mute"] != nxt["mute"]:
                _append_log(
                    {
                        "ts": now_ms,
                        "pid": pid,
                        "channelId": nxt["channelId"],
                        "userId": uid,
                        "username": username,
                        "kind": "mute",
                        "detail": "was server muted" if nxt["mute"] else "was server unmuted",
                    }
                )
                _emit_toast(
                    pid,
                    uid,
                    username,
                    nxt["channelId"],
                    "Mutado Servidor" if nxt["mute"] else "Desmutado Servidor",
                    "foi mutado no servidor!" if nxt["mute"] else "foi desmutado no servidor!",
                    "#ef4444" if nxt["mute"] else "#22c55e",
                    member_avatar,
                )
            if SETTINGS.store.logMuteDeafen and prev["deaf"] != nxt["deaf"]:
                _append_log(
                    {
                        "ts": now_ms,
                        "pid": pid,
                        "channelId": nxt["channelId"],
                        "userId": uid,
                        "username": username,
                        "kind": "deaf",
                        "detail": "was server deafened" if nxt["deaf"] else "was server undeafened",
                    }
                )
                _emit_toast(
                    pid,
                    uid,
                    username,
                    nxt["channelId"],
                    "Ensurdecido Servidor" if nxt["deaf"] else "Desensurdecido Servidor",
                    "foi ensurdecido no servidor!" if nxt["deaf"] else "foi desensurdecido no servidor!",
                    "#ef4444" if nxt["deaf"] else "#22c55e",
                    member_avatar,
                )
            if SETTINGS.store.logVideo and prev["video"] != nxt["video"]:
                _append_log(
                    {
                        "ts": now_ms,
                        "pid": pid,
                        "channelId": nxt["channelId"],
                        "userId": uid,
                        "username": username,
                        "kind": "video",
                        "detail": "turned camera on" if nxt["video"] else "turned camera off",
                    }
                )
                _emit_toast(
                    pid,
                    uid,
                    username,
                    nxt["channelId"],
                    "Câmera",
                    "abriu a câmera / vídeo!" if nxt["video"] else "fechou a câmera / vídeo!",
                    "#22c55e" if nxt["video"] else "#ef4444",
                    member_avatar,
                )
            if SETTINGS.store.logStream and prev["stream"] != nxt["stream"]:
                _append_log(
                    {
                        "ts": now_ms,
                        "pid": pid,
                        "channelId": nxt["channelId"],
                        "userId": uid,
                        "username": username,
                        "kind": "stream",
                        "detail": "started streaming" if nxt["stream"] else "stopped streaming",
                    }
                )
                _emit_toast(
                    pid,
                    uid,
                    username,
                    nxt["channelId"],
                    "Transmissão",
                    "começou a compartilhar a tela!" if nxt["stream"] else "parou de compartilhar a tela!",
                    "#a855f7" if nxt["stream"] else "#ef4444",
                    member_avatar,
                )
        return False

    if event == "VOICE_CHANNEL_EFFECT_SEND":
        if not SETTINGS.store.logSoundboard:
            return False
        uid = data.get("user_id")
        cid = data.get("channel_id")
        sound_id = data.get("sound_id")
        if not (uid and cid and sound_id) or _is_blocked(uid):
            return False
        uid, cid = str(uid), str(cid)
        if not (st.my_channel and cid == str(st.my_channel)) and uid != me:
            return False
        emoji = data.get("emoji") if isinstance(data.get("emoji"), dict) else {}
        emoji_name = emoji.get("name")
        emoji_label = f" ({emoji_name})" if emoji_name else ""
        username = _resolve_user_name(uid)
        _append_log(
            {
                "ts": int(time.time() * 1000),
                "pid": pid,
                "channelId": cid,
                "userId": uid,
                "username": username,
                "kind": "soundboard",
                "soundId": str(sound_id),
                "emojiName": emoji_name,
                "detail": f"played soundboard sound {sound_id}{emoji_label}",
            }
        )
        _emit_toast(pid, uid, username, cid, "Efeito Sonoro", f"tocou um efeito no Soundboard!{emoji_label}", "#f59e0b")
        return False

    if event == "EMBEDDED_ACTIVITY_UPDATE_V2":
        if not SETTINGS.store.logActivity:
            return False
        loc = data.get("location") if isinstance(data.get("location"), dict) else {}
        cid = loc.get("channel_id")
        app_id = data.get("application_id") or data.get("applicationId")
        if not (cid and app_id):
            return False
        cid, app_id = str(cid), str(app_id)
        if not (st.my_channel and cid == str(st.my_channel)):
            return False
        participants = data.get("participants") or []
        cur_ids = set()
        joined = []
        for p in participants:
            puid = p.get("user_id") if isinstance(p, dict) else None
            if not puid:
                continue
            puid = str(puid)
            cur_ids.add(puid)
            if _is_blocked(puid):
                continue
            k = f"{puid}-{app_id}"
            if k not in st.logged_activities:
                st.logged_activities.add(k)
                joined.append(puid)
        left = []
        for k in list(st.logged_activities):
            if k.endswith(f"-{app_id}"):
                puid = k[: -(len(app_id) + 1)]
                if puid not in cur_ids:
                    st.logged_activities.discard(k)
                    left.append(puid)
        if not joined and not left:
            return False

        now_ms = int(time.time() * 1000)

        def _finish_activity():
            app_name = _resolve_app_name(app_id)
            for puid in joined:
                uname = _resolve_user_name(puid)
                _append_log(
                    {
                        "ts": now_ms,
                        "pid": pid,
                        "channelId": cid,
                        "userId": puid,
                        "username": uname,
                        "kind": "activity",
                        "applicationId": app_id,
                        "activityName": app_name,
                        "detail": f"started activity {app_name}",
                    }
                )
                _emit_toast(pid, puid, uname, cid, "Atividade", f"iniciou a atividade {app_name}!", "#3b82f6")
            for puid in left:
                uname = _resolve_user_name(puid)
                _append_log(
                    {
                        "ts": now_ms,
                        "pid": pid,
                        "channelId": cid,
                        "userId": puid,
                        "username": uname,
                        "kind": "activity_stop",
                        "applicationId": app_id,
                        "activityName": app_name,
                        "detail": f"stopped activity {app_name}",
                    }
                )
                _emit_toast(pid, puid, uname, cid, "Atividade", f"encerrou a atividade {app_name}!", "#ef4444")

        threading.Thread(target=_finish_activity, daemon=True, name="wyzcord-vcl-app").start()
        return False

    return False


def on_command(args):
    parts = (args or "").split()
    if not parts:
        return
    cmd = parts[0]
    if cmd == "open":
        pid = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else (logins.current_pid() or 0)
        cid = parts[2] if len(parts) > 2 else None
        open_logs_modal(cid, pid)
    elif cmd == "export":
        pid = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        cid = parts[2] if len(parts) > 2 else None
        _export_logs(pid, cid)
    elif cmd == "clear":
        pid = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        cid = parts[2] if len(parts) > 2 else None
        _clear_logs(cid, pid)
        open_logs_modal(cid, pid)


def _is_voice_or_dm(cid):
    ch = wyzcord_guilds.channel(str(cid)) if hasattr(wyzcord_guilds, "channel") else None
    if not isinstance(ch, dict):
        return True
    return ch.get("type") in (1, 2, 3, 13, None)


def _menu_open(cid):
    open_logs_modal(cid, logins.current_pid() or 0)


channel_menu(NAME, "logs", "Logs de Voz", _menu_open, icon="Clock", when=_is_voice_or_dm)
group_menu(NAME, "logs", "Logs de Voz", _menu_open, icon="Clock")
