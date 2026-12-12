"""Подключение клиента к локальному TCP-серверу."""

import socket

import pytest

from client.network import Client
from protocol import pack_message, receive_message


def test_connect(monkeypatch):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(3)
        host, port = server.getsockname()
        client = Client(host, port)
        with client.sock:
            receive_packet = client.receive_packet

            def reply_to_login():
                peer, address = server.accept()
                with peer:
                    assert address == client.sock.getsockname()
                    header, data = receive_message(peer)
                    assert header["type"] == "login"
                    assert header["nickname"] == "anna"
                    assert data == b""
                    peer.sendall(pack_message({"type": "logged_in"}))
                return receive_packet()

            monkeypatch.setattr(client, "receive_packet", reply_to_login)
            client.connect("anna")


def test_connect_without_listener():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        host, port = server.getsockname()
        client = Client(host, port)
        with client.sock, pytest.raises(ConnectionRefusedError):
            client.sock.settimeout(5)
            client.connect("anna")
