# SPDX-License-Identifier: GPL-3.0-or-later
"""Which connections to this proxy a process has. Only asked when two accounts are connected and you click something."""

import ctypes
import os
import re
import struct
import subprocess
import sys

from logs import log, what


def owned(pid, pairs):
    """The (its port, our port) pairs that belong to the process. Empty if the system won't say."""
    if not pairs:
        return set()
    try:
        if os.name == "nt":
            theirs = _table_pairs(_windows_table(), pid)
        elif sys.platform == "darwin":
            theirs = _lsof_pairs(_lsof(pid))
        else:
            theirs = _linux_pairs(pid)
    except (OSError, ValueError, struct.error, subprocess.SubprocessError) as error:
        log.warning("could not see which Discord a click came from: %s", what(error))
        return set()
    return theirs & set(pairs)


def _linux_pairs(pid):
    mine = set()
    folder = f"/proc/{int(pid)}/fd"
    for fd in os.listdir(folder):
        try:
            mine.add(os.readlink(f"{folder}/{fd}"))
        except OSError:  # closed meanwhile
            pass
    pairs = set()
    for table in ("tcp", "tcp6"):
        try:
            with open(f"/proc/net/{table}", encoding="ascii") as f:
                rows = [line.split() for line in f][1:]
        except FileNotFoundError:  # no IPv6
            continue
        for row in rows:
            if f"socket:[{row[9]}]" in mine:
                pairs.add(tuple(int(end.rpartition(":")[2], 16) for end in row[1:3]))
    return pairs


def _lsof(pid):
    asked = ["/usr/sbin/lsof", "-nP", "-a", "-p", str(int(pid)), "-iTCP", "-Fn"]
    return subprocess.run(asked, capture_output=True, text=True, timeout=5).stdout


def _lsof_pairs(text):
    ends = re.findall(r"^n\S*:(\d+)->\S*:(\d+)$", text, re.M)
    return {(int(theirs), int(ours)) for theirs, ours in ends}


AF_INET, OWNER_PID_CONNECTIONS, TOO_SMALL = 2, 4, 122
ROW = struct.Struct("<I4sH2x4sH2xI")  # MIB_TCPROW_OWNER_PID: state, address and port at both ends, pid


def _windows_table():
    ask = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    size = ctypes.c_ulong(1 << 16)
    for _ in range(5):  # it can grow in between
        table = ctypes.create_string_buffer(size.value)
        error = ask(table, ctypes.byref(size), False, AF_INET, OWNER_PID_CONNECTIONS, 0)
        if error != TOO_SMALL:
            break
    if error:
        raise OSError(error, "GetExtendedTcpTable")
    return table.raw


def _table_pairs(table, pid):
    (count,) = struct.unpack_from("<I", table)
    pairs = set()
    for i in range(count):
        _state, _from, theirs, _to, ours, owner = ROW.unpack_from(table, 4 + i * ROW.size)
        if owner == pid:
            pairs.add((_swapped(theirs), _swapped(ours)))
    return pairs


def _swapped(port):
    """The ports are in network order."""
    return (port & 0xFF) << 8 | port >> 8


def pid_of(flow):
    """The OS PID of the Discord process owning this mitmproxy flow, or None. Cached on flow.metadata."""
    if flow is None:
        return None
    meta = getattr(flow, "metadata", None)
    if isinstance(meta, dict) and "wyzcord_pid" in meta:
        return meta["wyzcord_pid"]
    pid = None
    try:
        peer = getattr(getattr(flow, "client_conn", None), "peername", None)
        sock = getattr(getattr(flow, "client_conn", None), "sockname", None)
        if peer and sock and os.name == "nt":
            want = (int(peer[1]), int(sock[1]))
            table = _windows_table()
            (count,) = struct.unpack_from("<I", table)
            for i in range(count):
                _state, _from, theirs, _to, ours, owner = ROW.unpack_from(table, 4 + i * ROW.size)
                if (_swapped(theirs), _swapped(ours)) == want:
                    pid = int(owner)
                    break
    except (OSError, ValueError, TypeError, struct.error) as error:
        log.warning("could not resolve PID of flow: %s", what(error))
    if isinstance(meta, dict) and pid is not None:
        meta["wyzcord_pid"] = pid
    return pid
