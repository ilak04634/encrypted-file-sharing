"""Передача одного файла между двумя клиентами через ретранслятор."""

import os

from client.network import Client, RequestRejected, TransferAborted
from crypto.aes import decode_AES, encrypt_AES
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

    def exchange_key(self, dh=None):
        """Обменяться открытыми ключами. Оба клиента вызывают этот метод.

        :param dh: Модуль DH. По умолчанию берётся модуль команды.
        :returns: Общий ключ для AES в виде 32 байтов.
        :raises ProtocolError: Не удалось подключить DH или согласовать ключ.
        :raises OSError: Соединение прервано.
        """
        if dh is None:
            try:
                from crypto import diffie_hellman as dh
            except ImportError as error:
                message = f"Не удалось загрузить модуль DH: {error}"
                raise ProtocolError(message) from error

        try:
            group = dh.RFC_3526_PRIMES["2048-bit MODP Group"]
            prime = int(group.replace(" ", ""), 16)
            secret, public = dh.generate_public_key(prime, 2)
            self.network.send_packet({"type": "key", "public": public})
            peer = self.wait_for("key").get("public")
            if type(peer) is not int or not 1 < peer < prime - 1:
                raise ProtocolError("Некорректный открытый ключ")
            shared = dh.generate_shared_key(prime, secret, peer)
            return dh.derive_aes_key(shared, "CLASSIC")
        except dh.DHKeyExchangeError as error:
            message = f"Не удалось согласовать ключ: {error}"
            raise ProtocolError(message) from error

    def send_file(self, path, *, recipient, progress=None):
        """Предложить файл, передать его частями и дождаться записи.

        :param path: Выбранный отправителем путь к исходному файлу.
        :param recipient: Ник получателя, который ждёт файл.
        :param progress: Функция progress(отправлено байт, размер) или None.
        :returns: Количество байтов в сохранённом файле.
        :raises TransferDeclined: Пользователь отменил получение.
        :raises RequestRejected: Получатель недоступен.
        :raises TransferAborted: Получатель отключился во время передачи.
        :raises OSError: Ошибка файла или соединения.
        :raises ProtocolError: Ошибка в ответе собеседника.
        """
        source = open(path, "rb")
        try:
            with source:
                size = os.fstat(source.fileno()).st_size
                self.network.send_packet({
                    "type": "offer",
                    "recipient": recipient,
                    "name": os.path.basename(path),
                    "size": size,
                })
                self.wait_for("accept")
                # Нынешний AES использует ord(), поэтому сохраняем байты ключа
                # как 32 символа с теми же значениями от 0 до 255.
                key = self.exchange_key().decode("latin-1")
                sent = 0
                while sent < size:
                    data = source.read(min(CHUNK_SIZE, size - sent))
                    if not data:
                        raise OSError("Размер исходного файла изменился")
                    encrypted = encrypt_AES(data, key)
                    self.network.send_packet({"type": "chunk"}, encrypted)
                    sent += len(data)
                    if progress is not None:
                        progress(sent, size)
            self.network.send_packet({"type": "end"})
            self.wait_for("saved")
            return sent
        except (RequestRejected, TransferDeclined, TransferAborted):
            raise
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
        :raises TransferAborted: Отправитель отключился во время передачи.
        :raises OSError: Ошибка записи или соединения.
        :raises ProtocolError: Неверные метаданные, тип или объём данных.
        """
        try:
            self.network.send_packet({"type": "ready"})
            offer = self.wait_for("offer")
            name = offer.get("name")
            size = offer.get("size")
            if not isinstance(name, str) or not name:
                raise ProtocolError("В предложении отсутствует имя файла")
            if type(size) is not int or size < 0:
                raise ProtocolError("В предложении неверный размер файла")
            path = choose_path(name, size)
            if not path:
                self.decline_offer()
                raise TransferDeclined("Получение отменено")
            try:
                target = open(path, "xb")
            except (OSError, ValueError) as error:
                self.decline_offer()
                raise TransferDeclined(
                    f"Не удалось открыть файл для записи: {error}"
                ) from error
            try:
                with target:
                    self.network.send_packet({"type": "accept"})
                    key = self.exchange_key().decode("latin-1")
                    self.write_chunks(target, size, key, progress)
            except (Exception, KeyboardInterrupt):
                os.remove(path)
                raise
            self.network.send_packet({"type": "saved"})
            self.wait_for("transfer_done")
            return path
        except (RequestRejected, TransferDeclined, TransferAborted):
            raise
        except (Exception, KeyboardInterrupt):
            self.network.close()
            raise

    def decline_offer(self):
        """Сообщить об отказе и дождаться освобождения пары на сервере."""
        self.network.send_packet({"type": "decline"})
        self.wait_for("transfer_done")

    def write_chunks(self, target, size, key, progress):
        """Расшифровать и записать части файла, проверяя размер.

        :param target: Открытый двоичный файл для записи.
        :param size: Объявленный отправителем размер в байтах.
        :param key: Общий ключ в строковом формате текущего модуля AES.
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
            try:
                data = decode_AES(data, key)
            except (ValueError, IndexError) as error:
                raise ProtocolError(
                    "Не удалось расшифровать часть файла"
                ) from error
            if not data:
                raise ProtocolError("После расшифровки получена пустая часть файла")
            if received + len(data) > size:
                raise ProtocolError("Файл больше заявленного размера")
            target.write(data)
            received += len(data)
            if progress is not None:
                progress(received, size)
        self.wait_for("end")


def read_console_path(prompt):
    """Прочитать путь, в том числе скопированный из Проводника в кавычках.

    :param prompt: Сообщение с просьбой ввести путь.
    :returns: Путь без внешних кавычек или пустая строка.
    """
    path = input(prompt).strip()
    if len(path) >= 2 and path[0] in ('"', "'") and path[-1] == path[0]:
        return path[1:-1]
    return path


def choose_save_path(name, size):
    """Принять путь к новому файлу или к существующей папке.

    :param name: Исходное имя файла с расширением.
    :param size: Исходный размер в байтах.
    :returns: Путь к новому файлу или пустая строка для отказа.
    :raises ProtocolError: Входящее имя нельзя использовать как имя файла.
    """
    print(f"Предлагают файл {name!r}, {size} байт.")
    path = read_console_path(
        "Путь к папке или новому файлу (Enter — отказ): "
    )
    if os.path.isdir(path):
        if name in (".", "..") or any(char in name for char in "/\\:"):
            raise ProtocolError("Некорректное имя входящего файла")
        path = os.path.join(path, name)
    return path


def main():
    """Один раз войти по нику и выполнять передачи до выхода.

    :returns: None.
    """
    address = input("IP сервера [127.0.0.1]: ") or "127.0.0.1"
    nickname = input("Твой ник: ")
    network = Client(address, 5001)
    with network.sock:
        network.connect(nickname)
        app = Application(network)
        while True:
            action = input("1 — отправить, 2 — ждать файл, 0 — выйти: ")
            if action == "0":
                return
            try:
                if action == "1":
                    recipient = input("Ник получателя: ")
                    path = read_console_path("Путь к файлу: ")
                    size = app.send_file(path, recipient=recipient)
                    print(f"Получатель сохранил {size} байт.")
                elif action == "2":
                    print("Ожидаем предложение файла.")
                    print("Сохранено:", app.receive_file(choose_save_path))
                else:
                    print("Выберите 1, 2 или 0.")
            except (OSError, ProtocolError, TransferDeclined) as error:
                if network.sock.fileno() == -1:
                    raise
                print("Ошибка:", error)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("Работа остановлена.")
    except (OSError, ValueError, ImportError, TransferDeclined) as error:
        print("Ошибка:", error)
