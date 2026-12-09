"""Подключение клиента к локальному TCP-серверу."""

import socket

import pytest

from client.network import Client


def test_connect():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(3)
        host, port = server.getsockname()
        client = Client(host, port)
        with client.sock:
            client.connect()
            peer, address = server.accept()
            with peer:
                assert address == client.sock.getsockname()


def test_connect_without_listener():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        host, port = server.getsockname()
        client = Client(host, port)
        with client.sock, pytest.raises(ConnectionRefusedError):
            client.sock.settimeout(5)
            client.connect()
