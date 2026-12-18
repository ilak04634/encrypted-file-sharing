"""TCP-сервер для одной пары клиентов."""

import select
import socket


BUFFER_SIZE = 64 * 1024


class Server:
    """Соединяет двух клиентов и пересылает байты от одного к другому.

    :ivar ip: Адрес интерфейса сервера.
    :ivar port: TCP-порт.
    :ivar listen_queue: Сколько подключений могут ждать приёма.
    :ivar client_sockets: Адрес и порт клиента для каждого сокета.
    :ivar sock: Слушающий сокет.
    :ivar is_work: Пока здесь True, сервер ждёт подключения и данные.
    :ivar pending: Первые байты клиента, который пока ждёт собеседника.
    """

    def __init__(self, ip, port, listen_queue=2):
        """Задать параметры сервера.

        :param ip: Адрес для bind().
        :param port: Порт для bind().
        :param listen_queue: Размер очереди ожидающих подключений.
        :returns: None. Настройки и пустой буфер сохраняются в объекте.
        :rtype: None
        """
        self.ip = ip
        self.port = port
        self.listen_queue = listen_queue
        self.client_sockets = {}
        self.sock = None
        self.is_work = False
        self.pending = bytearray()

    def send_msg(self, msg, client):
        """Переслать байты одному клиенту.

        :param msg: Полученные от собеседника байты.
        :param client: Сокет получателя.
        :returns: None.
        :rtype: None
        :raises OSError: Отправка не удалась.
        """
        client.sendall(msg)

    def accept_client(self):
        """Принять клиента, если в паре есть место.

        :returns: None.
        :rtype: None
        :raises OSError: Ошибка приёма соединения.
        """
        client_socket, client_addr = self.sock.accept()
        if len(self.client_sockets) == 2:
            client_socket.close()
            return
        client_socket.settimeout(30)
        self.client_sockets[client_socket] = client_addr
        print(f"клиент подключен\n\t{client_addr}")
        if self.pending:
            try:
                self.send_msg(self.pending, client_socket)
            except OSError:
                self.close_pair()
            self.pending.clear()

    def listner(self):
        """Слушать порт и пересылать данные, пока работает сервер.

        :returns: None.
        :rtype: None
        :raises OSError: Ошибка запуска или ожидания сокетов.
        """
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind((self.ip, self.port))
        self.sock.listen(self.listen_queue)
        self.is_work = True
        print(f"жду подключения на: {self.sock.getsockname()}")

        while self.is_work:
            sockets_to_check = list(self.client_sockets) + [self.sock]
            if len(self.pending) == BUFFER_SIZE:
                sockets_to_check = [self.sock]
            ready_sockets = select.select(sockets_to_check, [], [], 0.5)[0]
            for current_socket in ready_sockets:
                if current_socket == self.sock:
                    self.accept_client()
                elif current_socket in self.client_sockets:
                    self.relay_data(current_socket)

    def relay_data(self, current_socket):
        """Прочитать часть потока и передать её собеседнику.

        :param current_socket: Сокет, готовый к чтению.
        :returns: None.
        :rtype: None
        """
        try:
            data = current_socket.recv(BUFFER_SIZE - len(self.pending))
            if not data:
                self.close_pair()
            elif len(self.client_sockets) == 1:
                self.pending.extend(data)
            else:
                for client_socket in self.client_sockets:
                    if client_socket != current_socket:
                        self.send_msg(data, client_socket)
        except OSError:
            self.close_pair()

    def disconnect_client(self, client_socket):
        """Закрыть сокет клиента и удалить его адрес.

        :param client_socket: Сокет подключённого клиента.
        :returns: None.
        :rtype: None
        :raises KeyError: Переданный сокет отсутствует в client_sockets.
        """
        client_addr = self.client_sockets.pop(client_socket)
        client_socket.close()
        print("клиент отключился:", client_addr)

    def close_pair(self):
        """Завершить сеанс, чтобы следующий клиент получил новую пару.

        :returns: None.
        :rtype: None
        """
        for client_socket in list(self.client_sockets):
            self.disconnect_client(client_socket)
        self.pending.clear()

    def close(self):
        """Закрыть клиентские и слушающий сокеты.

        :returns: None.
        :rtype: None
        """
        self.is_work = False
        self.close_pair()
        if self.sock is not None:
            self.sock.close()


def main(ip="127.0.0.1"):
    """Запустить ретранслятор и закрыть сокеты при остановке.

    :param ip: Адрес интерфейса, на котором сервер слушает подключения.
    :returns: None.
    :rtype: None
    """
    app = Server(ip, 5001)
    try:
        app.listner()
    except KeyboardInterrupt:
        print("\nсервер остановлен")
    except OSError as error:
        print("ошибка сервера:", error)
    app.close()


if __name__ == "__main__":
    main()
