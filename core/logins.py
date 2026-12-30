# SPDX-License-Identifier: GPL-3.0-or-later
"""Which login is whose. Two Discords can be connected at the same time, and one Discord keeps every account of its
account switcher connected, so what comes from one must not go out as the other."""

import base64
import contextlib
import itertools
import re
import threading
import time

import account
import injector
import whose_socket

QUIET = 60.0  # seconds without its connection or a request, then a login isn't in use
KEEP = 30  # sessions, and logins
UNSURE = object()  # from a Discord, but not known which
PLACE = re.compile(r"/(?:channels|guilds)/(\d+)|[?&]guild_id=(\d+)")  # what a request is about

sessions = {}  # Discord's session id -> its connection, see _new(). It outlives the websocket: Phoenix resumes
seen = {}  # login (the authorization header) -> {"headers", "base", "at", "account"}
opened = {}  # channel id -> the login that opened it last
_now = threading.local()
_turn = itertools.count(1)


def _new(login=None):
    return {
        "login": login,
        "account": account_of(login),
        "session": None,
        "launch": None,  # the same for all accounts of one Discord
        "front": 0,  # the highest of them is the account on the screen, see on_send()
        "places": None,  # ids of its servers and DMs, None until Discord said
        "flow": None,
        "closed": -1e9,  # time.monotonic()
        "presence": None,  # as Phoenix sent it, before plugins changed it
        "sent": None,
        "sent_at": -1e9,
        "timer": None,
        "plugins": {},  # what plugins keep for this connection
    }


# The connections


def of(flow):
    return flow.metadata.get("wyzcord_login")


def is_open(connection):
    return connection["flow"] in injector.GATEWAYS


def open_connections():
    """Those that signed in, or are about to."""
    return [c for c in map(of, list(injector.GATEWAYS)) if c]


def signs_in(flow, login, launch=None):
    """Phoenix starts a new session. What it had before the connection broke goes on."""
    login = login if isinstance(login, str) else None
    before = of(flow)
    if before is None and login:
        before = next((c for c in reversed(sessions.values()) if c["login"] == login and not is_open(c)), None)
    if before is None or before["login"] != login:
        before = _new(login)
    if before["launch"] != launch:  # Discord was opened again
        before.update(launch=launch, front=0)
    sessions.pop(before["session"], None)
    before.update(session=None, flow=flow)
    flow.metadata["wyzcord_login"] = before
    return before


def signed_in(flow, ready):
    """READY says whose it is."""
    here = of(flow) or signs_in(flow, None)
    user = ready.get("user") if isinstance(ready, dict) else None
    if isinstance(user, dict) and user.get("id"):
        here["account"] = str(user["id"])
        if here["login"] in seen:
            seen[here["login"]]["account"] = here["account"]
        _remember(here, ready.get("session_id"))


def resumes(flow, d):
    """False if this proxy doesn't know whose session it is: a resumed one gets no READY."""
    session, login = d.get("session_id"), d.get("token")
    here = sessions.get(session)
    if here is None:
        # an older wyzcord that was updated while Discord was open knew you, but not the session
        whose = account_in(login)
        if whose is None or not account.is_mine(whose):
            return False
        here = dict(_new(login), account=whose)
    here["flow"] = flow
    flow.metadata["wyzcord_login"] = here
    _remember(here, session)
    return True


def _remember(connection, session):
    if not session:
        return
    connection["session"] = session
    sessions[session] = connection
    for old in [s for s, c in sessions.items() if not is_open(c) and c is not connection][
        : max(0, len(sessions) - KEEP)
    ]:
        del sessions[old]


def ended(flow):
    here = of(flow)
    if here and here["flow"] is flow:
        here.update(flow=None, closed=time.monotonic())


def complete():
    """Those from an older wyzcord lack what it didn't note yet."""
    for connection in list(sessions.values()):
        connection.update({key: value for key, value in _new().items() if key not in connection})


# Which account is on the screen, and what each has


def on_send(connection, op, d):
    """True if another account came on the screen: Phoenix says so at once with "active" in its heartbeat (op 40). The
    others say they aren't, and so does this one while the window is hidden."""
    if op == 41 and connection["launch"] is None:
        connection["launch"] = d.get("client_launch_id")
    if op != 40 or not isinstance(d.get("qos"), dict) or d["qos"].get("active") is not True:
        return False
    before = _in_front(connection)
    connection["front"] = next(_turn)
    return before is not connection


def on_dispatch(event, d):
    here = getattr(_now, "connection", None)
    if here is None or not isinstance(d, dict):
        return
    if event == "READY":
        here["places"] = _ids(d.get("guilds")) | _ids(d.get("private_channels"))
    elif here["places"] is None:
        return
    elif event == "READY_SUPPLEMENTAL":
        here["places"] |= _ids(d.get("lazy_private_channels"))
    elif event == "GUILD_CREATE" or (event == "CHANNEL_CREATE" and not d.get("guild_id")):
        here["places"] |= _ids([d])
    elif (event == "GUILD_DELETE" and not d.get("unavailable")) or event == "CHANNEL_DELETE":
        here["places"] -= _ids([d])


def _ids(things):
    return {str(t["id"]) for t in things or [] if isinstance(t, dict) and t.get("id")}


def opens(channel_id):
    """The Discord that what runs now came from shows this channel."""
    if isinstance(current(), str):
        opened.pop(channel_id, None)
        opened[channel_id] = current()
        while len(opened) > KEEP * 10:
            opened.pop(next(iter(opened)), None)


def _who(connection):
    return connection["account"] or connection["login"]


def _known():
    return list({id(c): c for c in (*list(sessions.values()), *open_connections())}.values())


def _there():
    """Those that are connected, or just lost their connection."""
    now = time.monotonic()
    return [c for c in _known() if c["login"] and (is_open(c) or now - c["closed"] < QUIET)]


def connected_accounts():
    return {_who(c) for c in _there()}


def _in_front(connection):
    """The connection of the account that is on the screen of the same Discord, or None if that isn't known."""
    if connection["launch"] is None:
        return connection
    same = [c for c in _known() if c["launch"] == connection["launch"]] or [connection]
    first = max(same, key=lambda c: c["front"])
    return first if first["front"] or len({_who(c) for c in same}) == 1 else None


def in_front():
    """Is what runs now about the account on the screen of its Discord? None if that isn't known."""
    here = getattr(_now, "connection", None)
    if here is None or here is nowhere:
        return True
    if here["launch"] is None:
        return True if len(connected_accounts()) < 2 else None
    first = _in_front(here)
    return first and _who(first) == _who(here)


def _fronts():
    """The accounts on the screen of each Discord, and all of one that hasn't said which."""
    return {_who(_in_front(c) or c) for c in _there()}


def on_screen():
    """The id of the account on the screen, or None if two Discords are open or it isn't known."""
    fronts = _fronts()
    who = fronts.pop() if len(fronts) == 1 else None
    return who if who in account.yours else None


def whose():
    """The id of the account that what runs now is about: where it came from, else the one on the screen."""
    here = current()
    return account_of(here) if isinstance(here, str) else on_screen()


def current_pid():
    """The OS PID of the Discord client process for the current dispatch, or None."""
    here = getattr(_now, "connection", None)
    if not isinstance(here, dict):
        return None
    flow = here.get("flow")
    if flow is None:
        return here.get("pid")
    pid = whose_socket.pid_of(flow)
    if pid is not None:
        here["pid"] = pid
    return pid


def lacks(place, who=None):
    """Is it certain that this account, or the one that what runs now is about, doesn't have this server or DM?"""
    who = who or whose()
    theirs = [c["places"] for c in _there() if _who(c) == who]
    return bool(theirs) and not any(places is None or str(place) in places for places in theirs)


def anyone_has(place):
    return any(str(place) in (c["places"] or ()) for c in _there())


def one_discord():
    launches = {c["launch"] for c in _there()}
    return len(launches) == 1 and None not in launches


def _place(path):
    """(the server or DM that the path is about, the account that opened that channel last), or Nones"""
    import wyzcord_guilds  # circular

    m = PLACE.search(path)
    if not m:
        return None, None
    place = m[1] or m[2]
    home = (wyzcord_guilds.channel(place) or {}).get("guild_id") if "/channels/" in m[0] else None
    return home or place, account_of(opened.get(place))


# The logins


def account_in(login):
    """A login starts with its account's id in base64. Only used to recognise an id that is known anyway."""
    if not isinstance(login, str):
        return None
    first = login.split(".")[0]
    try:
        uid = base64.urlsafe_b64decode(first + "=" * (-len(first) % 4)).decode("ascii")
    except ValueError:
        return None
    return uid if uid.isdigit() and 17 <= len(uid) <= 20 else None


def account_of(login):
    if login is None:
        return None
    known = seen.get(login, {}).get("account")
    if known is None:
        known = next((c["account"] for c in list(sessions.values()) if c["login"] == login and c["account"]), None)
    return known or account_in(login)


def used(login, headers, base):
    """Phoenix sent a request with it."""
    old = seen.pop(login, None)
    whose = old["account"] if old and old["account"] else account_of(login)
    seen[login] = {"headers": headers, "base": base, "at": time.monotonic(), "account": whose}
    while len(seen) > KEEP:
        seen.pop(next(iter(seen)), None)


def forget(login):
    """It was logged out."""
    seen.pop(login, None)
    for connection in _known():
        if connection["login"] == login:
            connection["front"] = 0


def _connected():
    return {c["account"] or c["login"] for c in open_connections() if c["login"]}


def accounts():
    """Of every login known, connected or not. One whose account isn't known yet counts as its own."""
    return {s["account"] or login for login, s in list(seen.items())} | _connected()


def several():
    return len(accounts()) > 1


def _login_for(who):
    """The newest one that Phoenix has used for a request."""
    return next((login for login, s in reversed(list(seen.items())) if (s["account"] or login) == who), None)


def to_ask_with(reads_by_itself, path=""):
    """The login for a request of wyzcord's: "" for the last one Phoenix used, None if it isn't certain whose it has to
    be."""
    known = accounts()
    if len(known) < 2:
        return next(filter(None, map(_login_for, known)), "")
    here = current()
    if here is UNSURE:
        return None
    place, opener = _place(path)
    if here is not None:
        who = account_of(here) or here
        if not reads_by_itself and place and who != opener and lacks(place, who) and anyone_has(place):
            return None  # what was clicked is another account's
        return _login_for(who)
    if not reads_by_itself:
        return None
    # nothing says where it's from, and it changes nothing: the account that has it, or else the one on the screen
    now, there = time.monotonic(), connected_accounts()
    fronts = _fronts()
    busy = {s["account"] or login for login, s in list(seen.items()) if now - s["at"] < QUIET}
    fronts |= busy - there  # not known which Discord it's in
    fit = there | busy | fronts
    if place and anyone_has(place):
        fit = {who for who in fit if who == opener or not lacks(place, who)}
    elif opener in fit:
        return _login_for(opener)
    for some in (fit, fit & fronts):
        if len(some) == 1:
            return _login_for(some.pop())
    return _login_for(opener) if opener in fit else None


# Where what runs now came from


def current():
    """The login of the Discord that the event, request or click came from. None: nothing said so."""
    return getattr(_now, "login", None)


def this_account():
    """The id of the account that the event, request or click is about, or None if that isn't certain."""
    here = current()
    if here is UNSURE:
        return None
    return account_of(here) or (None if several() or len(account.yours) > 1 else account.my_id())


def connection_data(make):
    """What a plugin keeps for the connection its on_send is called for, from make() the first time."""
    kept = (getattr(_now, "connection", None) or nowhere)["plugins"]
    if make not in kept:  # an update of wyzcord brings a new one
        kept[make] = make()
    return kept[make]


nowhere = _new()  # for what no connection sent


@contextlib.contextmanager
def using(login, connection=None):
    before = current(), getattr(_now, "connection", None)
    _now.login, _now.connection = login, connection
    try:
        yield
    finally:
        _now.login, _now.connection = before


def from_connection(connection):
    return using(connection["login"] if connection else None, connection)


def keeping(fn):
    """fn for another thread, or for later: it still comes from the same Discord."""
    login, connection = current(), getattr(_now, "connection", None)
    if login is None:
        return fn

    def run(*args, **kwargs):
        with using(login, connection):
            return fn(*args, **kwargs)

    return run


def clicked_in(pid):
    """using() the login of that Phoenix. pid None: its native part is older and doesn't say."""
    if not several():
        return using(next(reversed(seen), None))  # it stays this one if another account signs in meanwhile
    return using(_login_in(pid) or UNSURE)


def _login_in(pid):
    """Of the account on its screen."""
    if pid is None:
        return None
    ends = {}
    for c in open_connections():
        client = getattr(c["flow"], "client_conn", None)
        if client is not None and client.peername and client.sockname:
            ends[client.peername[1], client.sockname[1]] = c
    fronts = [_in_front(ends[pair]) for pair in whose_socket.owned(pid, ends)]
    found = {front and front["login"] for front in fronts}
    return found.pop() if len(found) == 1 else None
