"""Передача одного файла между двумя клиентами через ретранслятор."""

import os

from client.network import Client
from protocol import ProtocolError


CHUNK_SIZE = 64 * 1024


class TransferDeclined(Exception):
    """Получатель отказался сохранять предложенный файл."""


class Application:
    """Отправляет и принимает файлы. Умеет обмениваться открытыми ключами.

    :ivar network: Клиент, через который приложение общается с собеседником.
    """

    def __init__(self, network):
        """Привязать приложение к сетевому клиенту.

        :param network: Клиент с методами send_packet и receive_packet.
        """
        self.network = network

    def wait_for(self, message_type):
        """Прочитать служебное сообщение ожидаемого типа.

        :param message_type: Какой ответ требуется на этом шаге.
        :returns: Словарь полей полученного заголовка.
        :raises TransferDeclined: Получатель отказался от файла.
        :raises ProtocolError: Получено неожиданное сообщение.
        """
        header, data = self.network.receive_packet()
        if header["type"] == "decline" and message_type == "accept":
            raise TransferDeclined("Получатель отказался от файла")
        if header["type"] != message_type or data:
            raise ProtocolError(f"Ожидалось сообщение {message_type}")
        return header

    def exchange_key(self, dh):
        """Обменяться открытыми ключами. Оба клиента вызывают этот метод.

        :param dh: Модуль команды crypto.diffie_hellman с классическим DH.
        :returns: Общий ключ для AES. Каждый клиент вычисляет его у себя.
        :raises ProtocolError: Собеседник прислал неверный открытый ключ.
        :raises OSError: Соединение прервано.
        """
        try:
            group = dh.RFC_3526_primes["2048-bit MODP Group"]
            prime = int(group.replace(" ", ""), 16)
            secret, public = dh.generate_public_key(prime, 2)
            self.network.send_packet({"type": "key", "public": public})
            peer = self.wait_for("key").get("public")
            if type(peer) is not int or not 1 < peer < prime - 1:
                raise ProtocolError("Некорректный открытый ключ")
            shared = dh.generate_shared_key(prime, secret, peer)
            return dh.derive_aes_key(shared, "CLASSIC")
        except (Exception, KeyboardInterrupt):
            self.network.close()
            raise

    def send_file(self, path, progress=None):
        """Предложить файл, передать его частями и дождаться записи.

        :param path: Выбранный отправителем путь к исходному файлу.
        :param progress: Функция progress(отправлено байт, размер) или None.
        :returns: Количество байтов в сохранённом файле.
        :raises TransferDeclined: Пользователь отменил получение.
        :raises OSError: Ошибка файла или соединения.
        :raises ProtocolError: Ошибка в ответе собеседника.
        """
        try:
            with open(path, "rb") as source:
                size = os.fstat(source.fileno()).st_size
                self.network.send_packet({
                    "type": "offer",
                    "name": os.path.basename(path),
                    "size": size,
                })
                self.wait_for("accept")
                sent = 0
                while sent < size:
                    data = source.read(min(CHUNK_SIZE, size - sent))
                    if not data:
                        raise OSError("Размер исходного файла изменился")
                    self.network.send_packet({"type": "chunk"}, data)
                    sent += len(data)
                    if progress is not None:
                        progress(sent, size)
                if source.read(1):
                    raise OSError("Размер исходного файла изменился")
            self.network.send_packet({"type": "end"})
            self.wait_for("saved")
            return sent
        except (Exception, KeyboardInterrupt):
            self.network.close()
            raise

    def receive_file(self, choose_path, progress=None):
        """Предложить выбор места и сохранить файл под выбранным именем.

        :param choose_path: Функция (имя, размер), возвращающая новый путь.
            Пустая строка или None означает отказ. Занятый путь даёт ошибку.
        :param progress: Функция progress(записано байт, размер) или None.
        :returns: Путь, который вернула функция выбора места сохранения.
        :raises TransferDeclined: Пользователь отменил выбор пути.
        :raises OSError: Ошибка записи или соединения.
        :raises ProtocolError: Неверные метаданные, тип или объём данных.
        """
        try:
            offer = self.wait_for("offer")
            name = offer.get("name")
            size = offer.get("size")
            if not isinstance(name, str) or not name:
                raise ProtocolError("В предложении отсутствует имя файла")
            if type(size) is not int or size < 0:
                raise ProtocolError("В предложении неверный размер файла")
            path = choose_path(name, size)
            if not path:
                self.network.send_packet({"type": "decline"})
                raise TransferDeclined("Получение отменено")
            target = open(path, "xb")
            try:
                with target:
                    self.network.send_packet({"type": "accept"})
                    self.write_chunks(target, size, progress)
            except (Exception, KeyboardInterrupt):
                os.remove(path)
                raise
            self.network.send_packet({"type": "saved"})
            return path
        except (Exception, KeyboardInterrupt):
            self.network.close()
            raise

    def write_chunks(self, target, size, progress):
        """Записать части файла и проверить его итоговый размер.

        :param target: Открытый двоичный файл для записи.
        :param size: Объявленный отправителем размер в байтах.
        :param progress: Функция progress(записано байт, размер) или None.
        :returns: None.
        :raises ProtocolError: Части файла расходятся с предложением.
        :raises OSError: Ошибка записи или соединения.
        """
        received = 0
        while received < size:
            header, data = self.network.receive_packet()
            if header["type"] != "chunk" or not data:
                raise ProtocolError("Ожидалась непустая часть файла")
            if received + len(data) > size:
                raise ProtocolError("Файл больше заявленного размера")
            target.write(data)
            received += len(data)
            if progress is not None:
                progress(received, size)
        self.wait_for("end")


def choose_save_path(name, size):
    """Запросить у получателя место для записи файла.

    :param name: Исходное имя файла с расширением.
    :param size: Исходный размер в байтах.
    :returns: Введённый путь или пустая строка для отказа.
    """
    print(f"Предлагают файл {name!r}, {size} байт.")
    return input("Новый путь для сохранения (Enter — отказ): ")


def main():
    """Запустить консольную проверку передачи или обмена ключами.

    :returns: None.
    """
    address = input("IP сервера [127.0.0.1]: ") or "127.0.0.1"
    action = input("1 — отправить, 2 — получить, 3 — проверить DH: ")
    if action not in ("1", "2", "3"):
        raise ValueError("Выберите 1, 2 или 3")
    network = Client(address, 5001)
    with network.sock:
        app = Application(network)
        network.connect()
        if action == "3":
            from crypto import diffie_hellman

            if not hasattr(diffie_hellman, "generate_public_key"):
                raise ImportError("В этой ветке пока нет реализации DH")
            app.exchange_key(diffie_hellman)
            print("Общий ключ вычислен.")
        else:
            print("Учебная передача без шифрования. AES пока не подключён.")
            if action == "1":
                size = app.send_file(input("Путь к файлу: "))
                print(f"Получатель сохранил {size} байт.")
            else:
                print("Сохранено:", app.receive_file(choose_save_path))


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("Работа остановлена.")
    except (OSError, ValueError, ImportError, TransferDeclined) as error:
        print("Ошибка:", error)
