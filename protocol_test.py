"""Чтение сообщения протокола из сокета."""

import socket

import pytest

from protocol import pack_message, receive_message


def test_receive_message():
    sender, receiver = socket.socketpair()
    with sender, receiver:
        sender.sendall(pack_message({"type": "chunk"}, b"abc"))
        sender.shutdown(socket.SHUT_WR)
        header, data = receive_message(receiver)
        assert header == {"type": "chunk", "data_size": 3}
        assert data == b"abc"


def test_receive_message_interrupted():
    sender, receiver = socket.socketpair()
    with sender, receiver:
        packet = pack_message({"type": "chunk"}, b"abc")
        sender.sendall(packet[:-1])
        sender.shutdown(socket.SHUT_WR)
        with pytest.raises(ConnectionError):
            receive_message(receiver)
