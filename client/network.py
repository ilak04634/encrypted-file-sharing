"""Подключение клиента к TCP-серверу."""

import socket

from protocol import pack_message, receive_message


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

    def connect(self):
        """Подключиться к серверу.

        :returns: None.
        :raises OSError: Подключение не удалось.
        """
        self.sock.connect((self.ip, self.port))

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
        return receive_message(self.sock)

    def close(self):
        """Закрыть соединение.

        :returns: None.
        """
        self.sock.close()
