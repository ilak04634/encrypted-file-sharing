"""Сохранение предложенного файла или отказ от него."""

import socket

import pytest

from client.application import Application, TransferDeclined, choose_save_path
from client.network import Client
from crypto import diffie_hellman as dh
from crypto.aes import encrypt_AES
from protocol import ProtocolError, pack_message, receive_message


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
            client.connect()
            sender, address = listener.accept()
            with sender:
                sender.settimeout(3)
                yield Application(client), sender


def test_receive_file(file_connection, tmp_path, monkeypatch):
    app, sender = file_connection
    target = tmp_path / "file.bin"
    group = dh.RFC_3526_PRIMES["2048-bit MODP Group"]
    prime = int(group.replace(" ", ""), 16)
    secret, public = dh.generate_public_key(prime, 2)
    original_send = app.network.send_packet

    def respond_to_key(header, data=b""):
        original_send(header, data)
        if header["type"] == "senders_data":
            accepted, _ = receive_message(sender)
            assert accepted["type"] == "accept"
            reply, _ = receive_message(sender)
            assert reply["type"] == "senders_data"
            shared = dh.generate_shared_key(prime, secret, reply["degree"])
            key = dh.derive_aes_key(shared, "CLASSIC")
            encrypted = encrypt_AES(b"abc", key.decode("latin-1"))
            sender.sendall(pack_message({"type": "chunk"}, encrypted))
            sender.sendall(pack_message({"type": "end"}))

    monkeypatch.setattr(app.network, "send_packet", respond_to_key)
    monkeypatch.setattr("builtins.input", lambda prompt: f'"{tmp_path}"')

    def choose_path(name, size):
        assert name == "file.bin"
        assert size == 3
        return choose_save_path(name, size)

    offer = {"type": "offer", "name": "file.bin", "size": 3}
    sender.sendall(pack_message(offer))
    sender.sendall(pack_message({
        "type": "recipients_data",
        "prime": prime,
        "generator": 2,
        "degree": public,
    }))
    assert app.receive_file(choose_path) == str(target)
    assert target.read_bytes() == b"abc"
    header, data = receive_message(sender)
    assert header["type"] == "saved"
    assert data == b""


def test_receive_file_declined(file_connection):
    app, sender = file_connection
    offer = {"type": "offer", "name": "file.bin", "size": 3}
    sender.sendall(pack_message(offer))

    def cancel(name, size):
        return None

    with pytest.raises(TransferDeclined):
        app.receive_file(cancel)
    header, data = receive_message(sender)
    assert header["type"] == "decline"
    assert data == b""


def test_choose_save_path_invalid_name(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: str(tmp_path))

    with pytest.raises(ProtocolError):
        choose_save_path("..", 3)


@pytest.mark.parametrize("field", ["prime", "generator"])
def test_exchange_key_missing_parameter(file_connection, field):
    app, sender = file_connection
    header = {
        "type": "recipients_data",
        "prime": 23,
        "generator": 5,
        "degree": 8,
    }
    del header[field]
    sender.sendall(pack_message(header))

    with pytest.raises(ProtocolError):
        app.exchange_key()


def test_exchange_key_unsupported_algorithm(file_connection):
    app, sender = file_connection
    with pytest.raises(ProtocolError):
        app.exchange_key("UNKNOWN")
