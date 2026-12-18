"""Одно сообщение TCP: длина заголовка, заголовок JSON и данные."""

import json


MAX_HEADER_SIZE = 16 * 1024
MAX_DATA_SIZE = 1024 * 1024


class ProtocolError(ValueError):
    """В сообщении неверный заголовок или размер данных."""


def check_header(header):
    """Проверить обязательные поля заголовка.

    :param header: Словарь с типом сообщения и размером данных в байтах.
    :returns: None.
    :rtype: None
    :raises ProtocolError: Тип сообщения или длина данных некорректны.
    """
    if not isinstance(header, dict):
        raise ProtocolError("Заголовок должен быть словарём")
    if not isinstance(header.get("type"), str) or not header["type"]:
        raise ProtocolError("В заголовке нужен тип сообщения")
    size = header.get("data_size")
    if type(size) is not int or not 0 <= size <= MAX_DATA_SIZE:
        raise ProtocolError("Некорректный размер данных в сообщении")


def pack_message(header, data=b""):
    """Собрать сообщение для отправки через sendall.

    :param header: Словарь с полем type и сведениями о сообщении.
    :param data: Байты для передачи. Можно отправить только заголовок.
    :returns: Готовое сообщение в виде bytes.
    :rtype: bytes
    :raises ProtocolError: Некорректный заголовок или данные.
    """
    if not isinstance(header, dict) or not isinstance(data, bytes):
        raise ProtocolError("Нужны словарь заголовка и данные в байтах")
    header = header.copy()
    header["data_size"] = len(data)
    check_header(header)
    try:
        header_bytes = json.dumps(header, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as error:
        raise ProtocolError("Не удалось записать заголовок в JSON") from error
    if len(header_bytes) > MAX_HEADER_SIZE:
        raise ProtocolError("Слишком большой заголовок")
    header_size = len(header_bytes).to_bytes(4, "big")
    return header_size + header_bytes + data


def read_exact(sock, size):
    """Прочитать заданное число байтов за один или несколько вызовов.

    :param sock: Подключённый сокет.
    :param size: Сколько байтов нужно прочитать.
    :returns: Прочитанные байты. При размере 0 вернутся пустые байты.
    :rtype: bytes
    :raises ValueError: Задан отрицательный размер.
    :raises ConnectionError: Соединение закрыто до окончания чтения.
    :raises OSError: Ошибка чтения из сокета.
    """
    if size < 0:
        raise ValueError("Размер не может быть отрицательным")
    data = bytearray()
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise ConnectionError("Соединение закрыто во время чтения")
        data.extend(part)
    return bytes(data)


def receive_message(sock):
    """Прочитать одно сообщение из подключённого сокета.

    :param sock: Сокет, из которого читаем байты.
    :returns: Пара (словарь заголовка, байты данных).
    :rtype: tuple[dict, bytes]
    :raises ProtocolError: Получен некорректный заголовок.
    :raises ConnectionError: Соединение закрыто до получения сообщения.
    :raises OSError: Ошибка чтения из сокета.
    """
    header_size = int.from_bytes(read_exact(sock, 4), "big")
    if not 0 < header_size <= MAX_HEADER_SIZE:
        raise ProtocolError("Некорректная длина заголовка")
    header_bytes = read_exact(sock, header_size)
    try:
        header = json.loads(header_bytes.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise ProtocolError("Не удалось прочитать заголовок JSON") from error
    check_header(header)
    data = read_exact(sock, header["data_size"])
    return header, data
