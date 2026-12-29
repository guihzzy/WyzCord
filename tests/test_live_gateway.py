# SPDX-License-Identifier: GPL-3.0-or-later
"""Connects to Discord's real gateway through the running wyzcord proxy, as Phoenix does. No login needed. Skipped
without the proxy."""

import asyncio
import json
import os
import socket
import ssl
import zlib

import websockets
from compression import zstd


def test_live_gateway():
    PORT = int(os.environ.get("WYZCORD_PORT", 47443))
    BUNDLE = os.path.expanduser("~/.local/share/wyzcord/ca-bundle.pem")

    async def check(compress):
        ctx = ssl.create_default_context(cafile=BUNDLE)
        q = "v=9&encoding=json" + (f"&compress={compress}" if compress else "")
        raw = socket.create_connection(("127.0.0.1", PORT))
        async with websockets.connect(
            f"wss://gateway.discord.gg/?{q}", sock=raw, ssl=ctx, server_hostname="gateway.discord.gg"
        ) as ws:
            data = await asyncio.wait_for(ws.recv(), 10)
            if compress == "zstd-stream":
                text = zstd.ZstdDecompressor().decompress(data)
            elif compress == "zlib-stream":
                text = zlib.decompressobj().decompress(data)
            else:
                text = data
            hello = json.loads(text)
            assert hello["op"] == 10, hello
            await ws.send(json.dumps({"op": 1, "d": None}))
            print(f"{compress or 'none':12} HELLO ok, interval={hello['d']['heartbeat_interval']}")

    def proxy_up():
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=2).close()
            return True
        except OSError:
            return False

    if not os.path.exists(BUNDLE) or not proxy_up():
        print(f"SKIPPED: needs {BUNDLE} and the wyzcord proxy on 127.0.0.1:{PORT}")
        return

    async def main():
        for c in ("zstd-stream", "zlib-stream", None):
            await check(c)

    asyncio.run(main())


if __name__ == "__main__":
    test_live_gateway()
