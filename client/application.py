"""Передача одного файла между двумя клиентами через ретранслятор."""

import os

from client.network import Client
from crypto import diffie_hellman as dh
from crypto.aes import decode_AES, encrypt_AES
from protocol import ProtocolError


CHUNK_SIZE = 64 * 1024


class TransferDeclined(Exception):
    """Получатель отказался сохранять предложенный файл."""


class Application:
    """Управляет отправкой и приёмом файлов.

    :ivar network: Клиент для обмена сообщениями с собеседником.
    :ivar algorithm: Режим обмена ключами, CLASSIC или ECDH.
    :ivar is_initiator: True у стороны, которая первой отправляет параметры.
        Методы отправки и получения файла сами устанавливают свою роль.
    """

    def __init__(self, network, algorithm: str = "CLASSIC",
                 is_initiator: bool = False):
        """Привязать приложение к сетевому клиенту.

        :param network: Сетевой клиент с методами ``send_packet`` и
            ``receive_packet``.
        :type network: client.network.Client
        :param algorithm: Режим обмена ключами, ``"CLASSIC"`` или ``"ECDH"``.
        :type algorithm: str
        :param is_initiator: Роль стороны в обмене ключами: ``True`` —
            инициатор, ``False`` — ответчик.
        :type is_initiator: bool
        :returns: None. Поля приложения сохраняются в созданном объекте.
        :rtype: None
        """
        self.network = network
        self.algorithm = algorithm
        self.is_initiator = is_initiator

    def wait_for(self, message_type):
        """Прочитать служебное сообщение ожидаемого типа.

        :param message_type: Какой ответ требуется на этом шаге.
        :returns: Словарь полей полученного заголовка.
        :rtype: dict
        :raises TransferDeclined: Получатель отказался от файла.
        :raises ProtocolError: Получено неожиданное сообщение.
        :raises OSError: Ошибка соединения или чтения сообщения.
        """
        header, data = self.network.receive_packet()
        if header["type"] == "decline" and message_type == "accept":
            raise TransferDeclined("Получатель отказался от файла")
        if header["type"] != message_type or data:
            raise ProtocolError(f"Ожидалось сообщение {message_type}")
        return header

    def exchange_key(self, algorithm: str | None = None):
        """Обменяться открытыми ключами и получить общий AES-ключ.

        Обе стороны вызывают метод одновременно. Инициатор
        (:attr:`is_initiator` = ``True``) первым отправляет параметры
        обмена и свой открытый ключ в сообщении ``recipients_data``.
        Для CLASSIC передаются prime и generator, а для ECDH — параметры
        кривой и базовой точки. Ответчик ждёт ``recipients_data``,
        вычисляет свой открытый ключ и отправляет его обратно в
        ``senders_data``. Затем каждая сторона вычисляет общий секрет и
        выводит из него 32-байтовый AES-ключ с помощью
        :func:`crypto.diffie_hellman.derive_aes_key`.

        :param algorithm: Режим ``"CLASSIC"`` или ``"ECDH"``.
            При None или пустой строке используется :attr:`algorithm`,
            заданный при создании объекта.
        :type algorithm: str | None
        :returns: Общий ключ для AES в виде 32 байтов.
        :rtype: bytes
        :raises ProtocolError: Алгоритм не поддерживается, получены
            некорректные параметры или открытый ключ собеседника, либо не
            удалось согласовать общий секрет
            (:exc:`crypto.diffie_hellman.DHKeyExchangeError`).
        :raises OSError: Соединение прервано во время обмена.
        """

        alg = algorithm or self.algorithm

        print("self.algorithm =", self.algorithm)
        print(f"Выбранный тип генерации ключей - {alg}")

        try:
            if alg == 'CLASSIC':
                if self.is_initiator:
                    prime, generator = dh.generate_diffie_hellman_params()
                    own_degree, public_degree = dh.generate_public_key(
                        prime, generator
                    )

                    self.network.send_packet({
                        "type": "recipients_data",
                        "to_side": "recipient",
                        "prime": prime,
                        "generator": generator,
                        "degree": public_degree,
                    })

                    senders_data = self.wait_for("senders_data")
                    remote_public = senders_data.get("degree")
                    if (
                        type(remote_public) is not int
                        or not 1 < remote_public < prime - 1
                    ):
                        raise ProtocolError("Некорректный открытый ключ")

                    shared = dh.generate_shared_key(
                        prime, own_degree, remote_public
                    )
                    return dh.derive_aes_key(shared, alg)

                else:
                    recipients_data = self.wait_for("recipients_data")
                    prime = recipients_data.get("prime")
                    generator = recipients_data.get("generator")
                    remote_public = recipients_data.get("degree")
                    if type(prime) is not int or prime <= 3:
                        raise ProtocolError("Некорректный параметр prime")
                    if (
                        type(generator) is not int
                        or not 1 < generator < prime
                    ):
                        raise ProtocolError("Некорректный генератор")
                    if (
                        type(remote_public) is not int
                        or not 1 < remote_public < prime - 1
                    ):
                        raise ProtocolError("Некорректный открытый ключ")

                    own_degree, public_degree = dh.generate_public_key(
                        prime, generator
                    )

                    self.network.send_packet({
                        "type": "senders_data",
                        "to_side": "sender",
                        "degree": public_degree,
                    })

                    shared = dh.generate_shared_key(
                        prime, own_degree, remote_public
                    )
                    return dh.derive_aes_key(shared, alg)

            if alg == 'ECDH':
                if self.is_initiator:
                    prime, a, b, g_x, g_y, n_order = (
                        dh.generate_curve_parameters(standard_flag=True)
                    )
                    own_private, public_key = dh.generate_keypair(
                        g_x, g_y, n_order, a, prime
                    )

                    self.network.send_packet({
                        "type": "recipients_data",
                        "to_side": "recipient",
                        "prime": prime,
                        "a": a,
                        "b": b,
                        "g_x": g_x,
                        "g_y": g_y,
                        "n_order": n_order,
                        "degree": list(public_key),
                    })

                    senders_data = self.wait_for("senders_data")
                    remote_public = senders_data.get("degree")

                    if (
                        not isinstance(remote_public, (list, tuple))
                        or len(remote_public) != 2
                        or not all(
                            type(coord) is int for coord in remote_public
                        )
                    ):
                        raise ProtocolError("Некорректный открытый ключ")

                    shared = dh.generate_shared_secret(
                        own_private, (remote_public[0], remote_public[1]),
                        a, b, prime
                    )
                    return dh.derive_aes_key(shared, alg)

                else:
                    recipients_data = self.wait_for("recipients_data")
                    prime = recipients_data.get("prime")
                    a = recipients_data.get("a")
                    b = recipients_data.get("b")
                    g_x = recipients_data.get("g_x")
                    g_y = recipients_data.get("g_y")
                    n_order = recipients_data.get("n_order")
                    remote_public = recipients_data.get("degree")

                    if (
                        not all(
                            type(param) is int
                            for param in (prime, a, b, g_x, g_y, n_order)
                        )
                        or not isinstance(remote_public, (list, tuple))
                        or len(remote_public) != 2
                        or not all(
                            type(coord) is int for coord in remote_public
                        )
                    ):
                        raise ProtocolError(
                            "Некорректные параметры ECDH или открытый ключ"
                        )

                    own_private, public_key = dh.generate_keypair(
                        g_x, g_y, n_order, a, prime
                    )

                    self.network.send_packet({
                        "type": "senders_data",
                        "to_side": "sender",
                        "degree": list(public_key),
                    })

                    shared = dh.generate_shared_secret(
                        own_private, (remote_public[0], remote_public[1]),
                        a, b, prime
                    )
                    return dh.derive_aes_key(shared, alg)

            else:
                raise ProtocolError(
                    f"Неизвестный алгоритм обмена ключами: {alg}"
                )

        except dh.DHKeyExchangeError as error:
            message = f"Не удалось согласовать ключ: {error}"
            raise ProtocolError(message) from error

    def send_file(self, path, progress=None):
        """Предложить файл, передать его частями и дождаться записи.

        :param path: Выбранный отправителем путь к исходному файлу.
        :param progress: Обработчик прогресса или None. Получает число
            отправленных байтов и общий размер файла.
        :returns: Количество байтов в сохранённом файле.
        :rtype: int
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
                self.is_initiator = True
                # Текущий AES принимает 32 однобайтовых символа ключа.
                key = self.exchange_key().decode("latin-1")
                sent = 0
                while sent < size:
                    data = source.read(min(CHUNK_SIZE, size - sent))
                    if not data:
                        raise OSError("Размер исходного файла изменился")
                    encrypted = encrypt_AES(data, key)
                    if sent == 0:
                        print("Байты файла до AES:", data[:16])
                        print("Шифротекст после AES (hex):", encrypted[:32])
                    self.network.send_packet({"type": "chunk"}, encrypted)
                    sent += len(data)
                    if progress is not None:
                        progress(sent, size)
            self.network.send_packet({"type": "end"})
            self.wait_for("saved")
            return sent
        except (Exception, KeyboardInterrupt):
            self.network.close()
            raise

    def receive_file(self, choose_path, progress=None):
        """Предложить выбор места и сохранить файл под выбранным именем.

        :param choose_path: Выбирает путь по имени и размеру файла.
            Возвращает строку или объект пути. Если путь занят, запрашивается
            другой. None или пустая строка означают отказ.
        :param progress: Обработчик прогресса или None. Получает число
            записанных байтов и общий размер файла.
        :returns: Путь, который вернула функция выбора места сохранения.
        :rtype: str | os.PathLike
        :raises TransferDeclined: Пользователь отменил выбор пути.
        :raises OSError: Ошибка записи или соединения.
        :raises ProtocolError: Ошибка заголовка или данных передачи.
        """
        try:
            offer = self.wait_for("offer")
            name = offer.get("name")
            size = offer.get("size")
            if not isinstance(name, str) or not name:
                raise ProtocolError("В предложении отсутствует имя файла")
            if type(size) is not int or size < 0:
                raise ProtocolError("В предложении неверный размер файла")
            while True:
                path = choose_path(name, size)
                if not path:
                    self.network.send_packet({"type": "decline"})
                    raise TransferDeclined("Получение отменено")
                try:
                    target = open(path, "xb")
                except FileExistsError:
                    print("Файл уже существует. Укажи путь с другим именем.")
                else:
                    break
            try:
                with target:
                    self.network.send_packet({"type": "accept"})
                    self.is_initiator = False
                    key = self.exchange_key().decode("latin-1")
                    self.write_chunks(target, size, key, progress)
            except (Exception, KeyboardInterrupt):
                os.remove(path)
                raise
            self.network.send_packet({"type": "saved"})
            return path
        except (Exception, KeyboardInterrupt):
            self.network.close()
            raise

    def write_chunks(self, target, size, key, progress):
        """Расшифровать и записать части файла, проверяя размер.

        :param target: Открытый двоичный файл для записи.
        :param size: Объявленный отправителем размер в байтах.
        :param key: Общий ключ в строковом формате текущего модуля AES.
        :param progress: Обработчик прогресса или None. Получает число
            записанных байтов и общий размер файла.
        :returns: None.
        :rtype: None
        :raises ProtocolError: Части файла расходятся с предложением.
        :raises OSError: Ошибка записи или соединения.
        """
        received = 0
        while received < size:
            header, data = self.network.receive_packet()
            if header["type"] != "chunk" or not data:
                raise ProtocolError("Ожидалась непустая часть файла")
            if received == 0:
                print("Полученный шифротекст (hex):", data[:32])
            try:
                data = decode_AES(data, key)
            except (ValueError, IndexError) as error:
                raise ProtocolError(
                    "Не удалось расшифровать часть файла"
                ) from error
            if not data:
                raise ProtocolError(
                    "После расшифровки получена пустая часть файла"
                )
            if received + len(data) > size:
                raise ProtocolError("Файл больше заявленного размера")
            if received == 0:
                print("Байты файла после расшифровки:", data[:16])
            target.write(data)
            received += len(data)
            if progress is not None:
                progress(received, size)
        self.wait_for("end")


def read_console_path(prompt):
    """Прочитать путь, при необходимости убрав внешние кавычки.

    :param prompt: Сообщение с просьбой ввести путь.
    :returns: Путь без внешних кавычек или пустая строка.
    :rtype: str
    :raises EOFError: Ввод из консоли завершён.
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
    :rtype: str
    :raises ProtocolError: Некорректное имя входящего файла.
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
    """Запустить консольную проверку передачи или обмена ключами.

    :returns: None.
    :rtype: None
    :raises ValueError: Выбран неизвестный пункт меню.
    :raises OSError: Ошибка файла или подключения.
    :raises ProtocolError: Ошибка протокола или обмена ключами.
    :raises TransferDeclined: Получатель отказался от файла.
    """
    address = input("IP сервера [127.0.0.1]: ") or "127.0.0.1"
    action = input("1 — отправить, 2 — получить, 3 — проверить DH: ")
    type_algorithm = input("1 — CLASSIC, 2 — ECDH: ")
    dict_algorithm = {'1': 'CLASSIC', '2': 'ECDH'}

    if action not in ("1", "2", "3"):
        raise ValueError("Выберите 1, 2 или 3")
    network = Client(address, 5001)
    with network.sock:
        app = Application(network, dict_algorithm[type_algorithm])
        network.connect()
        if action == "3":
            role = input("Роль (1 — инициатор, 2 — ответчик): ")
            app.is_initiator = (role == "1")
            key = app.exchange_key()
            print(f"Общий ключ вычислен: {key.hex()}")
        elif action == "1":
            path = read_console_path("Путь к файлу: ")
            size = app.send_file(path)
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
