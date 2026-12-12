"""Сохранение предложенного файла или отказ от него."""

import socket

import pytest

from client.application import Application, TransferDeclined, choose_save_path
from client.network import Client
from crypto.aes import encrypt_AES
from protocol import pack_message, receive_message


@pytest.fixture
def file_connection():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(3)
        host, port = listener.getsockname()
        client = Client(host, port)
        with client.sock:
            client.sock.settimeout(3)
            client.sock.connect((host, port))
            sender, address = listener.accept()
            with sender:
                sender.settimeout(3)
                yield Application(client), sender


def test_receive_file(file_connection, tmp_path, monkeypatch):
    app, sender = file_connection
    target = tmp_path / "file.bin"
    key = bytes(range(32))
    monkeypatch.setattr(app, "exchange_key", lambda: key)
    monkeypatch.setattr("builtins.input", lambda prompt: f'"{tmp_path}"')

    def choose_path(name, size):
        assert name == "file.bin"
        assert size == 3
        return choose_save_path(name, size)

    offer = {"type": "offer", "name": "file.bin", "size": 3}
    sender.sendall(pack_message(offer))
    encrypted = encrypt_AES(b"abc", key.decode("latin-1"))
    sender.sendall(pack_message({"type": "chunk"}, encrypted))
    sender.sendall(pack_message({"type": "end"}))
    sender.sendall(pack_message({"type": "transfer_done"}))
    assert app.receive_file(choose_path) == str(target)
    assert target.read_bytes() == b"abc"


def test_receive_file_declined(file_connection):
    app, sender = file_connection
    offer = {"type": "offer", "name": "file.bin", "size": 3}
    sender.sendall(pack_message(offer))
    sender.sendall(pack_message({"type": "transfer_done"}))

    def cancel(name, size):
        return None

    with pytest.raises(TransferDeclined):
        app.receive_file(cancel)
    header, _ = receive_message(sender)
    assert header["type"] == "ready"
    header, data = receive_message(sender)
    assert header["type"] == "decline"
    assert data == b""
