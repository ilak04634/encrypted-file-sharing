"""Подключение клиента к TCP-серверу."""

import socket

from protocol import ProtocolError, pack_message, receive_message


class RequestRejected(ProtocolError):
    """Сервер отклонил запрос, например когда получатель не готов."""


class TransferAborted(ProtocolError):
    """Сервер отменил передачу после отключения собеседника."""


class Client:
    """Клиент подключается к серверу и через него общается со вторым клиентом.

    :ivar ip: Адрес сервера.
    :ivar port: TCP-порт сервера.
    :ivar sock: Сокет, через который клиент отправляет и получает байты.
    """

    def __init__(self, ip, port):
        """Создать сокет.

        :param ip: Адрес сервера.
        :param port: TCP-порт сервера.
        """
        self.ip = ip
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    def connect(self, nickname):
        """Подключиться и зарегистрировать ник на сервере.

        :param nickname: Уникальный ник клиента в этом сеансе.
        :returns: None.
        :raises OSError: Соединение установить не удалось.
        :raises ProtocolError: Сервер отклонил регистрацию.
        """
        try:
            self.sock.connect((self.ip, self.port))
            self.send_packet({"type": "login", "nickname": nickname})
            header, data = self.receive_packet()
            if header["type"] != "logged_in" or data:
                raise ProtocolError("Сервер не подтвердил регистрацию")
        except (OSError, ProtocolError, KeyboardInterrupt):
            self.close()
            raise

    def send_packet(self, header, data=b""):
        """Отправить одно сообщение по протоколу приложения.

        :param header: Словарь с типом и другими полями сообщения.
        :param data: Байты, которые нужно передать вместе с заголовком.
        :returns: None.
        :raises ValueError: Недопустимый заголовок или размер данных.
        :raises OSError: Ошибка отправки.
        """
        packet = pack_message(header, data)
        self.sock.sendall(packet)

    def receive_packet(self):
        """Дождаться одного полного сообщения.

        :returns: Пара (заголовок, байты данных).
        :raises ValueError: Получено некорректное сообщение.
        :raises OSError: Соединение закрыто или произошла ошибка чтения.
        """
        header, data = receive_message(self.sock)
        if header["type"] == "error":
            raise RequestRejected(header.get("message", "Сервер отклонил запрос"))
        if header["type"] == "aborted":
            raise TransferAborted("Собеседник отключился во время передачи")
        return header, data

    def close(self):
        """Закрыть соединение.

        :returns: None.
        """
        self.sock.close()
