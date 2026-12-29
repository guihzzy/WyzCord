# SPDX-License-Identifier: GPL-3.0-or-later
"""Without a network a request fails, and the next one on the same connection of Phoenix's asks Discord again."""

import h2.config
import h2.connection
import h2.events
from mitmproxy import connection
from mitmproxy.addons.proxyserver import Proxyserver
from mitmproxy.proxy import commands, events, layers, server_hooks
from mitmproxy.proxy.context import Context
from mitmproxy.proxy.layers.http import HTTPMode
from mitmproxy.test import taddons

import parity_common  # noqa: F401  (loads wyzcord with temp folders)

import wyzcord

OPTIONS = taddons.context(Proxyserver()).options


def asks(forget):
    """How often Discord is asked for two requests, the first of them offline."""
    client = connection.Client(
        peername=("127.0.0.1", 1), sockname=("127.0.0.1", 2), state=connection.ConnectionState.OPEN
    )
    client.alpn = b"h2"
    context = Context(client, OPTIONS)
    context.server.address = ("discord.com", 443)
    layer = layers.HttpLayer(context, HTTPMode.transparent)
    phoenix = h2.connection.H2Connection(h2.config.H2Configuration(header_encoding="utf-8"))
    phoenix.initiate_connection()
    opened, statuses = [], []

    def feed(event):
        for command in layer.handle_event(event):
            if isinstance(command, commands.OpenConnection):
                opened.append(command.connection)
                command.connection.error = "no network"  # as mitmproxy's own server does
                if forget:
                    wyzcord.server_connect_error(server_hooks.ServerConnectionHookData(command.connection, client))
                feed(events.OpenConnectionCompleted(command, "no network"))
            elif isinstance(command, commands.SendData):
                for got in phoenix.receive_data(command.data):
                    if isinstance(got, h2.events.ResponseReceived):
                        statuses.append(dict(got.headers)[":status"])
            elif isinstance(command, commands.StartHook):
                feed(events.HookCompleted(command))

    feed(events.Start())
    for sid in (1, 3):
        head = [(":method", "GET"), (":scheme", "http"), (":authority", "discord.com"), (":path", "/api/v9/x")]
        phoenix.send_headers(sid, head, end_stream=True)
        feed(events.DataReceived(client, phoenix.data_to_send()))
    assert statuses == ["502", "502"], statuses
    return len(opened)


def test_asks_again():
    assert asks(forget=False) == 1, "mitmproxy no longer needs this"
    assert asks(forget=True) == 2


if __name__ == "__main__":
    test_asks_again()
    print("online again ok")
