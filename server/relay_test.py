"""Пересылка данных между двумя клиентами."""

import socket

import pytest

from server.relay import Server


@pytest.fixture
def connected_pair():
    server = Server("127.0.0.1", 0)
    first, from_first = socket.socketpair()
    second, to_second = socket.socketpair()
    with first, from_first, second, to_second:
        second.settimeout(3)
        server.client_sockets[from_first] = first.getsockname()
        server.client_sockets[to_second] = second.getsockname()
        yield server, first, from_first, second


def test_relay_data(connected_pair):
    server, first, from_first, second = connected_pair
    first.sendall(b"A")
    server.relay_data(from_first)
    assert second.recv(1) == b"A"


def test_relay_data_after_disconnect(connected_pair):
    server, first, from_first, second = connected_pair
    first.close()
    server.relay_data(from_first)
    assert server.client_sockets == {}
    assert second.recv(1) == b""
