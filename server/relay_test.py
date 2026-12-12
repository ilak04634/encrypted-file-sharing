"""Регистрация ников и маршрутизация между подключёнными клиентами."""

import socket

import pytest

from protocol import pack_message, receive_message
from server.relay import Server, Session


@pytest.fixture
def connections():
    server = Server("127.0.0.1", 0)
    pairs = [socket.socketpair() for _ in range(3)]
    for client, server_socket in pairs:
        client.settimeout(0.1)
        server.client_sockets[server_socket] = Session(server_socket.getpeername())
    try:
        yield server, pairs
    finally:
        server.close()
        for client, server_socket in pairs:
            client.close()
            server_socket.close()


def send(server, pair, kind, data=b"", **fields):
    client, server_socket = pair
    client.sendall(pack_message({"type": kind, **fields}, data))
    server.relay_data(server_socket)


def expect(pair, kind, data=b""):
    header, payload = receive_message(pair[0])
    assert header["type"] == kind
    assert payload == data
    return header


def login(server, pair, nickname):
    send(server, pair, "login", nickname=nickname)
    expect(pair, "logged_in")


def test_route_two_files_without_reconnecting(connections):
    server, (anna, boris, other) = connections
    for pair, nickname in zip((anna, boris, other), ("anna", "boris", "other")):
        login(server, pair, nickname)
    send(server, other, "ready")
    for _ in range(2):
        send(server, boris, "ready")
        send(server, anna, "offer", recipient="boris", name="file.bin", size=3)
        expect(boris, "offer")
        send(server, boris, "accept")
        expect(anna, "accept")
        send(server, anna, "chunk", b"abc")
        expect(boris, "chunk", b"abc")
        send(server, anna, "end")
        expect(boris, "end")
        send(server, boris, "saved")
        expect(anna, "saved")
        expect(boris, "transfer_done")
    assert set(server.nicknames) == {"anna", "boris", "other"}
    with pytest.raises(TimeoutError):
        receive_message(other[0])


def test_reject_duplicate_and_unavailable_recipient(connections):
    server, (anna, boris, other) = connections
    packet = pack_message({"type": "login", "nickname": "anna"})
    anna[0].sendall(packet[:3])
    server.relay_data(anna[1])
    login(server, boris, "boris")
    anna[0].sendall(packet[3:])
    server.relay_data(anna[1])
    expect(anna, "logged_in")

    send(server, other, "login", nickname="anna")
    assert "уже занят" in expect(other, "error")["message"]

    offer = {"name": "file.bin", "size": 3}
    send(server, anna, "offer", recipient="offline", **offer)
    assert "не в сети" in expect(anna, "error")["message"]
    send(server, anna, "offer", recipient="boris", **offer)
    assert "ещё не ждёт" in expect(anna, "error")["message"]


def test_disconnect_releases_nickname_and_notifies_peer(connections):
    server, (anna, boris, other) = connections
    login(server, anna, "anna")
    login(server, boris, "boris")
    send(server, boris, "ready")
    send(server, anna, "offer", recipient="boris", name="file.bin", size=3)
    expect(boris, "offer")

    boris[0].close()
    server.relay_data(boris[1])
    expect(anna, "aborted")
    login(server, other, "boris")

    send(server, other, "ready")
    send(server, anna, "offer", recipient="boris", name="file.bin", size=3)
    expect(other, "offer")
    send(server, other, "decline")
    expect(anna, "decline")
    expect(other, "transfer_done")
