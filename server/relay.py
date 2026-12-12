"""TCP-ретранслятор для подключённых клиентов с никами."""

import select
import socket

from protocol import ProtocolError, pack_message, take_message


BUFFER_SIZE = 64 * 1024
SENDER_MESSAGES = {"key", "chunk", "end"}
RECIPIENT_MESSAGES = {"accept", "key", "decline", "saved"}


class Session:
    """Состояние одного подключения на сервере.

    :ivar address: Адрес клиента, полученный от сокета.
    :ivar nickname: Зарегистрированный ник, если клиент уже вошёл.
    :ivar buffer: Байты, из которых сервер собирает сообщения клиента.
    :ivar waiting: Готов ли клиент принять предложение о передаче.
    :ivar peer: Сокет собеседника во время передачи.
    :ivar sending: Является ли клиент отправителем в текущей паре.
    """

    def __init__(self, address):
        """Создать сеанс до регистрации ника.

        :param address: Адрес клиента.
        """
        self.address = address
        self.nickname = None
        self.buffer = bytearray()
        self.waiting = False
        self.peer = None
        self.sending = False


class Server:
    """Связывает клиентов по никам и пересылает сообщения между ними.

    :ivar ip: Адрес интерфейса сервера.
    :ivar port: TCP-порт.
    :ivar listen_queue: Сколько подключений могут ждать приёма.
    :ivar client_sockets: Сокеты и состояние каждого подключения.
    :ivar nicknames: Зарегистрированные ники и соответствующие сокеты.
    :ivar sock: Слушающий сокет.
    :ivar is_work: Пока здесь True, сервер ждёт подключения и данные.
    """

    def __init__(self, ip, port, listen_queue=2):
        """Задать параметры сервера.

        :param ip: Адрес для bind().
        :param port: Порт для bind().
        :param listen_queue: Размер очереди ожидающих подключений.
        """
        self.ip = ip
        self.port = port
        self.listen_queue = listen_queue
        self.client_sockets = {}
        self.nicknames = {}
        self.sock = None
        self.is_work = False

    def send_packet(self, client, header, data=b""):
        """Отправить пакет и убрать клиента, если сокет недоступен.

        :param client: Сокет адресата.
        :param header: Заголовок сообщения.
        :param data: Байты сообщения.
        :returns: True, если удалось записать данные в сокет.
        """
        packet = pack_message(header, data)
        try:
            client.sendall(packet)
        except OSError:
            self.disconnect_client(client)
            return False
        return True

    def accept_client(self):
        """Принять соединение и выделить буфер для его пакетов."""
        client, address = self.sock.accept()
        client.settimeout(30)
        self.client_sockets[client] = Session(address)
        print("клиент подключен:", address)

    def listner(self):
        """Слушать порт и обрабатывать сокеты, готовые к чтению."""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind((self.ip, self.port))
        self.sock.listen(self.listen_queue)
        self.is_work = True
        print(f"жду подключения на: {self.sock.getsockname()}")

        while self.is_work:
            sockets_to_check = [self.sock] + list(self.client_sockets)
            ready_sockets = select.select(sockets_to_check, [], [], 0.5)[0]
            for current_socket in ready_sockets:
                if current_socket == self.sock:
                    self.accept_client()
                elif current_socket in self.client_sockets:
                    self.relay_data(current_socket)

    def relay_data(self, client):
        """Обработать полные пакеты из очередной порции данных.

        :param client: Сокет, готовый к чтению.
        """
        try:
            data = client.recv(BUFFER_SIZE)
            if not data:
                self.disconnect_client(client)
                return

            buffer = self.client_sockets[client].buffer
            buffer.extend(data)
            while client in self.client_sockets:
                message = take_message(buffer)
                if message is None:
                    return
                header, data = message
                self.handle_packet(client, header, data)
        except (OSError, ProtocolError):
            self.disconnect_client(client)

    def handle_packet(self, client, header, data):
        """Распознать запрос к серверу или переслать пакет собеседнику.

        :param client: Сокет автора сообщения.
        :param header: Проверенный заголовок.
        :param data: Байты сообщения.
        """
        session = self.client_sockets[client]
        kind = header["type"]
        if session.peer is not None:
            self.relay_transfer(client, header, data)
        elif session.nickname is None:
            if kind != "login" or data:
                self.reject(client, "Сначала зарегистрируйте ник")
                return
            self.register(client, header.get("nickname"))
        elif kind == "ready" and not data:
            session.waiting = True
        elif kind == "offer" and not data:
            self.start_transfer(client, header)
        elif kind not in SENDER_MESSAGES and kind not in RECIPIENT_MESSAGES:
            self.reject(client, "Неизвестный запрос")
        # После обрыва часть уже отправленных пакетов может быть ещё в пути.

    def reject(self, client, message):
        """Сообщить клиенту причину отказа.

        :param client: Сокет клиента.
        :param message: Причина отказа.
        """
        self.send_packet(client, {"type": "error", "message": message})

    def register(self, client, nickname):
        """Закрепить свободный ник за подключением.

        :param client: Сокет клиента.
        :param nickname: Ник из запроса клиента.
        """
        if not isinstance(nickname, str) or not (
            1 <= len(nickname.strip()) <= 32 and nickname.isprintable()
        ):
            self.reject(client, "Введите ник длиной от 1 до 32 символов")
            return
        nickname = nickname.strip()
        if nickname in self.nicknames:
            self.reject(client, f"Ник {nickname!r} уже занят")
            return

        self.client_sockets[client].nickname = nickname
        self.nicknames[nickname] = client
        self.send_packet(client, {"type": "logged_in"})

    def start_transfer(self, client, header):
        """Связать двух клиентов и переслать предложение файла.

        :param client: Сокет отправителя.
        :param header: Предложение с ником адресата, именем и размером файла.
        """
        nickname = header.get("recipient")
        if not isinstance(nickname, str) or not nickname.strip():
            self.reject(client, "Укажите ник получателя")
            return
        nickname = nickname.strip()
        recipient = self.nicknames.get(nickname)
        sender = self.client_sockets[client]
        if recipient is None:
            self.reject(client, f"Получатель {nickname!r} не в сети")
        elif recipient == client:
            self.reject(client, "Выберите другого получателя")
        elif sender.waiting:
            self.reject(client, "Сейчас вы ожидаете входящий файл")
        elif self.client_sockets[recipient].peer is not None:
            self.reject(client, f"Получатель {nickname!r} занят")
        elif not self.client_sockets[recipient].waiting:
            self.reject(client, f"Получатель {nickname!r} ещё не ждёт файл")
        else:
            receiver = self.client_sockets[recipient]
            sender.peer = recipient
            sender.sending = True
            receiver.peer = client
            receiver.waiting = False
            self.send_packet(recipient, header)

    def relay_transfer(self, client, header, data):
        """Переслать пакет собеседнику и обработать завершение передачи.

        :param client: Сокет автора сообщения.
        :param header: Заголовок пакета.
        :param data: Байты пакета.
        """
        session = self.client_sockets[client]
        kind = header["type"]
        allowed = SENDER_MESSAGES if session.sending else RECIPIENT_MESSAGES
        if kind not in allowed or (kind != "chunk" and data):
            raise ProtocolError("Неожиданное сообщение во время передачи")

        peer = session.peer
        if self.send_packet(peer, header, data) and kind in {"decline", "saved"}:
            self.release_pair(client)
            self.send_packet(client, {"type": "transfer_done"})

    def release_pair(self, client):
        """Освободить пару и оставить открытыми оба подключения.

        :param client: Сокет одного из участников передачи.
        :returns: Сокет второго участника или None.
        """
        session = self.client_sockets[client]
        peer = session.peer
        if peer is not None:
            session.peer = None
            session.sending = False
            self.client_sockets[peer].peer = None
            self.client_sockets[peer].sending = False
        return peer

    def disconnect_client(self, client):
        """Закрыть подключение, освободить ник и уведомить собеседника.

        :param client: Сокет отключившегося клиента.
        """
        if client not in self.client_sockets:
            return
        peer = self.release_pair(client)
        session = self.client_sockets.pop(client)
        if session.nickname is not None:
            del self.nicknames[session.nickname]
        client.close()
        print("клиент отключился:", session.address)
        if peer is not None:
            self.send_packet(peer, {"type": "aborted"})

    def close(self):
        """Остановить сервер и закрыть все сокеты."""
        self.is_work = False
        for client in list(self.client_sockets):
            self.release_pair(client)
            self.disconnect_client(client)
        if self.sock is not None:
            self.sock.close()


if __name__ == "__main__":
    app = Server("127.0.0.1", 5001)
    try:
        app.listner()
    except KeyboardInterrupt:
        print("\nсервер остановлен")
    except OSError as error:
        print("ошибка сервера:", error)
    app.close()
