# SPDX-License-Identifier: GPL-3.0-or-later
"""Events wyzcord puts into the gateway's compressed stream."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
os.environ["WYZCORD_NO_NATIVE_BRIDGE"] = "1"  # no bridge thread, no live files
from compression import zstd
from mitmproxy import websocket
from mitmproxy.test import tflow
from wsproto.frame_protocol import Opcode

import account
import injector
import wyzcord

f = tflow.twebsocketflow()
gw = wyzcord.GatewayStream("zstd-stream")
f.metadata["wyzcord_gw"] = gw
dz = zstd.ZstdDecompressor()


def server_msg(obj, injected=False):
    raw = (
        (wyzcord.INJECT_MARK + json.dumps(obj).encode())
        if injected
        else gw_server.compress(json.dumps(obj).encode(), mode=zstd.ZstdCompressor.FLUSH_BLOCK)
    )
    m = websocket.WebSocketMessage(Opcode.BINARY, False, raw, injected=injected)
    f.websocket.messages.append(m)
    wyzcord.websocket_message(f)
    return json.loads(dz.decompress(m.content))


gw_server = zstd.ZstdCompressor()
assert server_msg({"op": 0, "t": "HELLO_TEST", "s": 5, "d": {}})["s"] == 5
assert f.metadata["wyzcord_seq"] == 5 and f in wyzcord.GATEWAYS
assert (
    server_msg({"op": 0, "t": "MESSAGE_CREATE", "s": 5, "d": {"content": "hi"}}, injected=True)["d"]["content"] == "hi"
)
assert server_msg({"op": 0, "t": "X", "s": 6, "d": {}})["t"] == "X"
print("injection codec ok")

# after a crash the new proxy has seen no READY of this session: a RESUME is answered with "session over"
sent = []
real_inject, injector.inject = injector.inject, lambda *a: sent.append(a)


def client_msg(obj):
    m = websocket.WebSocketMessage(Opcode.TEXT, True, json.dumps(obj).encode())
    f.websocket.messages.append(m)
    wyzcord.websocket_message(f)
    return m.dropped


resume = {"op": 6, "d": {"token": "x", "session_id": "s", "seq": 6}}
known = dict(account.me)
account.me["id"] = "0"
assert client_msg(resume) and len(sent) == 1
flow, to_phoenix, raw, _text = sent.pop()
assert flow is f and to_phoenix and json.loads(raw[len(wyzcord.INJECT_MARK) :]) == {"op": 9, "d": False}
assert not client_msg({"op": 1, "d": 6}) and not client_msg({"op": 2, "d": {"token": "x", "note": '"op":6'}})
account.me["id"] = "42"
assert client_msg(resume) and len(sent) == 1, "someone signed in, but nobody knows whose session this is"
sent.clear()
server_msg({"op": 0, "t": "READY", "s": 1, "d": {"user": {"id": "42"}, "session_id": "s"}})
assert not client_msg(resume) and not sent
account.me.update(known)
injector.inject = real_inject
print("resume after a crash ok")
