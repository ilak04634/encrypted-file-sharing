import argparse
import os
import socket
import sys
from pathlib import Path

from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from client.application import Application, TransferDeclined
from client.network import Client
from protocol import ProtocolError

class FileTransferError(Exception):
    """
    Базовое исключение для ошибок валидации и передачи файлов.
    """


def normalize_path(raw_path: str) -> str:
    """
    Приводит разделители в пути к прямому слешу ``/``.

    :param raw_path: исходный путь к файлу или директории
    :type raw_path: str
    :return: нормализованный путь с разделителями ``/``
    :rtype: str
    :raises TypeError: если передана не строка
    """
    if not isinstance(raw_path, str):
        raise TypeError("Путь должен быть строкой.")
    return Path(raw_path.replace("\\", "/")).as_posix()



def validate_file_path(file_path: str | None) -> str:
    """
    Проверяет, что файл выбран и существует на диске.

    :param file_path: путь к проверяемому файлу
    :type file_path: str | None
    :return: нормализованный путь к существующему файлу
    :rtype: str
    :raises FileTransferError: если путь не задан
    :raises FileNotFoundError: если файл по указанному пути не найден
    """
    if not file_path:
        raise FileTransferError("Выберите файл для отправки.")
    normalized = normalize_path(file_path)
    if not os.path.isfile(normalized):
        raise FileNotFoundError(f"Выбранный файл не найден: {normalized}")
    return normalized


def validate_ip_address(ip_address: str) -> str:
    """
    Проверяет корректность IPv4-адреса получателя.

    :param ip_address: строка с IPv4-адресом
    :type ip_address: str
    :return: очищенный от пробелов IP-адрес
    :rtype: str
    :raises FileTransferError: если адрес пустой или имеет неверный формат
    """
    cleaned_ip = ip_address.strip()
    if not cleaned_ip:
        raise FileTransferError("Укажите IP-адрес получателя.")
    try:
        socket.inet_aton(cleaned_ip)
    except OSError as exc:
        raise FileTransferError("Некорректный IP-адрес получателя.") from exc
    return cleaned_ip


def clamp_progress(value: int) -> int:
    """
    Ограничивает значение прогресса в пределах от 0 до 100.

    :param value: исходное значение прогресса
    :type value: int
    :return: значение в отрезке [0, 100]
    :rtype: int
    """
    return max(0, min(100, value))


def get_drop_area_style(is_selected: bool = False) -> str:
    """
    Формирует QSS-стиль для области перетаскивания и приёма файлов.

    :param is_selected: флаг наличия выбранного файла
    :type is_selected: bool
    :return: строка со стилями Qt Style Sheets
    :rtype: str
    """
    if is_selected:
        return (
            "QLabel { border: 2px solid #3c8dbc; border-radius: 8px; "
            "font-size: 14px; color: #222; background: #eaf4fb; }"
        )
    return (
        "QLabel { border: 2px dashed #888; border-radius: 8px; "
        "font-size: 14px; color: #555; }"
    )


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    """
    Разбирает аргументы командной строки при запуске приложения.

    Позволяет пользователю задать произвольную директорию для сохранения
    входящих файлов и файл по умолчанию для отправки.

    :param argv: список аргументов командной строки
    :type argv: list[str] | None
    :return: объект с распарсенными параметрами запуска
    :rtype: argparse.Namespace
    """
    parser = argparse.ArgumentParser(
        description="Клиент для локального обмена файлами."
    )
    parser.add_argument(
        "--save-dir",
        type=str,
        default="./downloads",
        help="Путь к папке для сохранения принятых файлов.",
    )
    parser.add_argument(
        "--default-file",
        type=str,
        default="",
        help="Путь к файлу, который будет выбран при запуске.",
    )
    return parser.parse_args(argv)


def build_unique_save_path(save_dir: str, filename: str) -> str:
    """
    Формирует свободный путь для сохранения файла в указанной директории.

    Если файл с таким именем уже существует, добавляет числовой суффикс.

    :param save_dir: директория для сохранения файлов
    :type save_dir: str
    :param filename: исходное имя файла
    :type filename: str
    :return: нормализованный свободный путь с разделителями ``/``
    :rtype: str
    """
    base_dir = Path(normalize_path(save_dir))
    safe_name = os.path.basename(filename)
    candidate = base_dir / safe_name
    counter = 1
    while candidate.exists():
        candidate = base_dir / f"{candidate.stem}_{counter}{candidate.suffix}"
        counter += 1
    return candidate.as_posix()



class DropArea(QLabel):
    """
    Область-виджет для выбора файла отправителем.

    Позволяет выбрать файл перетаскиванием (drag-and-drop) или через
    стандартный диалог проводника по клику.

    :ivar selected_file: нормализованный путь к выбранному файлу или ``None``
    :vartype selected_file: str | None
    """

    def __init__(self, initial_file: str = ""):
        """
        Инициализирует область перетаскивания файла.

        :param initial_file: необязательный путь к файлу при запуске
        :type initial_file: str
        :return: ничего не возвращает
        :rtype: None
        """
        super().__init__("Перетащите файл сюда/нажмите для проводника")
        self.setAlignment(Qt.AlignCenter)
        self.setAcceptDrops(True)
        self.setMinimumHeight(200)
        self.setStyleSheet(get_drop_area_style(is_selected=False))
        self.selected_file: str | None = None

        if initial_file:
            self.set_file(initial_file)

    def dragEnterEvent(self, event):
        """
        Обрабатывает вход курсора с перетаскиваемым объектом в область.

        :param event: событие входа при drag-and-drop
        :type event: QDragEnterEvent
        :return: ничего не возвращает
        :rtype: None
        """
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        """
        Восстанавливает стиль области при выходе перетаскивания за границы.

        :param event: событие выхода курсора при drag-and-drop
        :type event: QDragLeaveEvent
        :return: ничего не возвращает
        :rtype: None
        """
        if not self.selected_file:
            self.setStyleSheet(get_drop_area_style(is_selected=False))
        event.accept()

    def dropEvent(self, event):
        """
        Обрабатывает сброс (drop) файла в область.

        :param event: событие сброса при drag-and-drop
        :type event: QDropEvent
        :return: ничего не возвращает
        :rtype: None
        """
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            self.set_file(path)
            event.acceptProposedAction()

    def mousePressEvent(self, event):
        """
        Открывает диалог выбора файла при нажатии левой кнопкой мыши.

        :param event: событие нажатия кнопки мыши
        :type event: QMouseEvent
        :return: ничего не возвращает
        :rtype: None
        """
        if event.button() == Qt.LeftButton:
            self.open_file_dialog()

    def open_file_dialog(self):
        """
        Открывает стандартный диалог выбора файла.

        :return: ничего не возвращает
        :rtype: None
        """
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите файл", "", "Все файлы (*)"
        )
        if path:
            self.set_file(path)

    def set_file(self, path: str):
        """
        Нормализует путь, сохраняет выбранный файл и обновляет стиль виджета.

        :param path: путь к выбранному файлу
        :type path: str
        :return: ничего не возвращает
        :rtype: None
        """
        normalized = normalize_path(path)
        self.selected_file = normalized
        self.setText(f"Выбран файл:\n{normalized}")
        self.setStyleSheet(get_drop_area_style(is_selected=True))


class ReceiveWidget(QWidget):
    """
    Виджет для режима приёма файлов.

    :ivar save_dir: нормализованный путь к директории сохранения файлов
    :vartype save_dir: str
    :ivar server_ip_input: поле ввода IP-адреса сервера-ретранслятора
    :vartype server_ip_input: QLineEdit
    :ivar status_label: область отображения статуса ожидания и принятого файла
    :vartype status_label: QLabel
    """

    start_listening = pyqtSignal(str)

    def __init__(self, save_dir: str = "./downloads"):
        """
        Инициализирует виджет приёма файлов.

        :param save_dir: директория для сохранения входящих файлов
        :type save_dir: str
        :return: ничего не возвращает
        :rtype: None
        """
        super().__init__()
        self.save_dir = normalize_path(save_dir)

        layout = QVBoxLayout(self)

        server_layout = QHBoxLayout()
        server_layout.addWidget(QLabel("IP сервера:"))
        self.server_ip_input = QLineEdit()
        self.server_ip_input.setPlaceholderText("В формате 192.168.1.15")
        server_layout.addWidget(self.server_ip_input)

        self.status_label = QLabel(
            f"Ожидание входящих файлов...\nПапка сохранения: {self.save_dir}"
        )
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setMinimumHeight(200)
        self.status_label.setStyleSheet(get_drop_area_style(is_selected=False))

        self.listen_button = QPushButton("Начать приём")
        self.listen_button.clicked.connect(
            lambda: self.start_listening.emit(self.server_ip_input.text())
        )

        layout.addLayout(server_layout)
        layout.addWidget(self.status_label, stretch=1)
        layout.addWidget(self.listen_button)

    def show_received_file(self, filename: str, saved_path: str):
        """
        Отображает информацию о принятом файле на вкладке «Приём».

        :param filename: название полученного файла
        :type filename: str
        :param saved_path: путь, по которому сохранён файл
        :type saved_path: str
        :return: ничего не возвращает
        :rtype: None
        """
        self.status_label.setText(
            f"Пришёл файл: {filename}\n"
            f"Сохранён по пути: {normalize_path(saved_path)}"
        )
        self.status_label.setStyleSheet(get_drop_area_style(is_selected=True))


class SendWorker(QThread):
    """
    Фоновый поток для отправки файла через :class:`Application`.

    :ivar server_ip: IPv4-адрес сервера-ретранслятора
    :vartype server_ip: str
    :ivar port: TCP-порт сервера
    :vartype port: int
    :ivar file_path: путь к отправляемому файлу
    :vartype file_path: str
    """

    progress_changed = pyqtSignal(int)
    finished_success = pyqtSignal(int)
    error_occurred = pyqtSignal(str)

    def __init__(self, server_ip: str, port: int, file_path: str):
        """
        Инициализирует поток отправки файла.

        :param server_ip: IPv4-адрес сервера
        :type server_ip: str
        :param port: TCP-порт сервера
        :type port: int
        :param file_path: путь к локальному файлу
        :type file_path: str
        :return: ничего не возвращает
        :rtype: None
        """
        super().__init__()
        self.server_ip = server_ip
        self.port = port
        self.file_path = file_path

    def _emit_progress(self, sent: int, total: int):
        """
        Переводит байты в проценты и отправляет сигнал обновления шкалы.

        :param sent: количество отправленных байт
        :type sent: int
        :param total: общий размер файла в байтах
        :type total: int
        :return: ничего не возвращает
        :rtype: None
        """
        percent = int(sent * 100 / total) if total > 0 else 100
        self.progress_changed.emit(percent)

    def run(self):
        """
        Выполняет подключение и отправку файла в отдельном потоке.

        :return: ничего не возвращает
        :rtype: None
        """
        network = Client(self.server_ip, self.port)
        try:
            with network.sock:
                network.connect()
                app = Application(network)
                sent_bytes = app.send_file(
                    self.file_path, progress=self._emit_progress
                )
            self.finished_success.emit(sent_bytes)
        except Exception as exc:
            self.error_occurred.emit(str(exc))



class ReceiveWorker(QThread):
    """
    Фоновый поток для ожидания и приёма файла через :class:`Application`.

    :ivar server_ip: IPv4-адрес сервера-ретранслятора
    :vartype server_ip: str
    :ivar port: TCP-порт сервера
    :vartype port: int
    :ivar save_dir: директория для сохранения входящих файлов
    :vartype save_dir: str
    """

    progress_changed = pyqtSignal(int)
    file_received = pyqtSignal(str, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, server_ip: str, port: int, save_dir: str):
        """
        Инициализирует поток приёма файла.

        :param server_ip: IPv4-адрес сервера
        :type server_ip: str
        :param port: TCP-порт сервера
        :type port: int
        :param save_dir: папка для сохранения файлов
        :type save_dir: str
        :return: ничего не возвращает
        :rtype: None
        """
        super().__init__()
        self.server_ip = server_ip
        self.port = port
        self.save_dir = save_dir

    def _emit_progress(self, received: int, total: int):
        """
        Переводит принятые байты в проценты для шкалы прогресса.

        :param received: количество записанных байт
        :type received: int
        :param total: общий размер файла в байтах
        :type total: int
        :return: ничего не возвращает
        :rtype: None
        """
        percent = int(received * 100 / total) if total > 0 else 100
        self.progress_changed.emit(percent)

    def _choose_path(self, name: str, size: int) -> str:
        """
        Коллбэк выбора пути для :meth:`Application.receive_file`.

        :param name: исходное имя входящего файла
        :type name: str
        :param size: размер файла в байтах
        :type size: int
        :return: свободный путь для записи файла
        :rtype: str
        """
        return build_unique_save_path(self.save_dir, name)

    def run(self):
        """
        Ожидает входящий файл от сервера и сохраняет его на диск.

        :return: ничего не возвращает
        :rtype: None
        """
        network = Client(self.server_ip, self.port)
        try:
            with network.sock:
                network.connect()
                app = Application(network)
                saved_path = app.receive_file(
                    choose_path=self._choose_path,
                    progress=self._emit_progress,
                )
            filename = os.path.basename(saved_path)
            self.file_received.emit(filename, saved_path)
        except Exception as exc:
            self.error_occurred.emit(str(exc))



class MainWindow(QMainWindow):
    """
    Главное окно приложения «Файлообменник».

    :ivar save_dir: нормализованный путь к папке сохранения принятых файлов
    :vartype save_dir: str
    :ivar encryption_combo: выпадающий список выбора алгоритма шифрования
    :vartype encryption_combo: QComboBox
    :ivar ip_label: метка с локальным IP-адресом
    :vartype ip_label: QLabel
    :ivar btn_mode_send: кнопка переключения в режим отправки
    :vartype btn_mode_send: QPushButton
    :ivar btn_mode_receive: кнопка переключения в режим приёма
    :vartype btn_mode_receive: QPushButton
    :ivar progress_bar: индикатор прогресса передачи файла
    :vartype progress_bar: QProgressBar
    :ivar stack: стек страниц режимов отправки и приёма
    :vartype stack: QStackedWidget
    :ivar device_chose: поле ввода IP-адреса получателя
    :vartype device_chose: QLineEdit
    :ivar drop_area: область выбора файла для отправки
    :vartype drop_area: DropArea
    :ivar confirm_button: кнопка запуска отправки файла
    :vartype confirm_button: QPushButton
    :ivar receive_page: виджет страницы приёма файлов
    :vartype receive_page: ReceiveWidget
    """

    def __init__(self, save_dir: str = "./downloads", default_file: str = ""):
        """
        Создаёт и компонует все элементы интерфейса главного окна.

        :param save_dir: путь к папке сохранения входящих файлов
        :type save_dir: str
        :param default_file: путь к файлу по умолчанию для отправки
        :type default_file: str
        :return: ничего не возвращает
        :rtype: None
        """
        super().__init__()
        self.save_dir = normalize_path(save_dir)
        self.setWindowTitle("Файлообменник")
        self.resize(600, 450)

        self.encryption_combo = QComboBox()
        self.encryption_combo.addItems(["Алгоритм 1", "Алгоритм 2"])
        self.encryption_combo.setToolTip("Выберите алгоритм шифрования")
        self.ip_label = QLabel(f"Ваш IP: {self.get_local_ip()}")
        self.btn_mode_send = QPushButton("Отправка")
        self.btn_mode_receive = QPushButton("Приём")
        self.btn_mode_send.setCheckable(True)
        self.btn_mode_receive.setCheckable(True)
        self.btn_mode_send.setChecked(True)
        self.btn_mode_send.clicked.connect(lambda: self.switch_mode(0))
        self.btn_mode_receive.clicked.connect(lambda: self.switch_mode(1))
        top_layout = QHBoxLayout()
        top_layout.addWidget(self.ip_label)
        top_layout.addStretch()
        top_layout.addWidget(QLabel("Шифрование:"))
        top_layout.addWidget(self.encryption_combo)
        top_layout.addWidget(self.btn_mode_send)
        top_layout.addWidget(self.btn_mode_receive)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                border: none;
                background-color: #e0e0e0;
                border-radius: 3px;
            }
            QProgressBar::chunk {
                background-color: #3c8dbc;
                border-radius: 3px;
            }
            """
        )
        self.stack = QStackedWidget()
        sender_page = QWidget()
        sender_layout = QVBoxLayout(sender_page)
        target_layout = QHBoxLayout()
        target_layout.addWidget(QLabel("IP получателя:"))
        self.device_chose = QLineEdit()
        self.device_chose.setPlaceholderText("В формате 192.168.1.15")
        target_layout.addWidget(self.device_chose)
        self.drop_area = DropArea(initial_file=default_file)
        self.confirm_button = QPushButton("Отправить файл")
        self.confirm_button.clicked.connect(self.on_confirm)
        sender_layout.addLayout(target_layout)
        sender_layout.addWidget(self.drop_area, stretch=1)
        sender_layout.addWidget(self.confirm_button)
        self.receive_page = ReceiveWidget(save_dir=self.save_dir)
        self.stack.addWidget(sender_page)
        self.stack.addWidget(self.receive_page)
        main_layout = QVBoxLayout()
        main_layout.addLayout(top_layout)
        main_layout.addWidget(self.progress_bar)
        main_layout.addSpacing(10)
        main_layout.addWidget(self.stack, stretch=1)
        container = QWidget()
        container.setLayout(main_layout)
        self.setCentralWidget(container)

        self.send_worker = None
        self.receive_worker = None

    def switch_mode(self, index: int):
        """
        Переключает активную страницу стека и состояние кнопок режимов.

        :param index: индекс страницы в :attr:`stack` (0 — отправка, 1 — приём)
        :type index: int
        :return: ничего не возвращает
        :rtype: None
        """
        self.stack.setCurrentIndex(index)
        self.btn_mode_send.setChecked(index == 0)
        self.btn_mode_receive.setChecked(index == 1)


    def start_receiving(self, raw_ip: str):
        """
        Запускает фоновый поток ожидания входящего файла с сервера.

        :param raw_ip: строка с IP-адресом сервера
        :type raw_ip: str
        :return: ничего не возвращает
        :rtype: None
        """
        if self.receive_worker is not None and self.receive_worker.isRunning():
            return

        try:
            server_ip = validate_ip_address(raw_ip)
        except FileTransferError as exc:
            QMessageBox.warning(self, "Ошибка", str(exc))
            return

        self.set_progress(0)
        self.receive_worker = ReceiveWorker(server_ip, 5001, self.save_dir)
        self.receive_worker.progress_changed.connect(self.set_progress)
        self.receive_worker.file_received.connect(
            self.receive_page.show_received_file
        )
        self.receive_worker.error_occurred.connect(self.on_transfer_error)
        self.receive_worker.start()

    def set_progress(self, value: int):
        """
        Устанавливает значение индикатора прогресса в диапазоне.

        :param value: желаемое значение прогресса в процентах
        :type value: int
        :return: ничего не возвращает
        :rtype: None
        """
        self.progress_bar.setValue(clamp_progress(value))

    def get_selected_algorithm(self) -> str:
        """
        Возвращает выбранный пользователем алгоритм шифрования.

        :return: название выбранного алгоритма
        :rtype: str
        """
        return self.encryption_combo.currentText()

    def on_confirm(self):
        """
        Валидирует параметры и запускает фоновую отправку файла.

        :return: ничего не возвращает
        :rtype: None
        """
        try:
            file_path = validate_file_path(self.drop_area.selected_file)
            device_ip = validate_ip_address(self.device_chose.text())
        except (FileTransferError, FileNotFoundError) as exc:
            QMessageBox.warning(self, "Ошибка", str(exc))
            return

        self.confirm_button.setEnabled(False)
        self.set_progress(0)

        self.send_worker = SendWorker(device_ip, 5001, file_path)
        self.send_worker.progress_changed.connect(self.set_progress)
        self.send_worker.finished_success.connect(self.on_send_finished)
        self.send_worker.error_occurred.connect(self.on_transfer_error)
        self.send_worker.start()
    
    def on_send_finished(self, sent_bytes: int):
        """
        Обрабатывает успешное завершение передачи файла.

        :param sent_bytes: количество переданных байт
        :type sent_bytes: int
        :return: ничего не возвращает
        :rtype: None
        """
        self.set_progress(100)
        self.confirm_button.setEnabled(True)
        QMessageBox.information(
            self, "Готово", f"Файл успешно отправлен ({sent_bytes} байт)."
        )

    def on_transfer_error(self, error_message: str):
        """
        Отображает ошибку сетевой передачи и восстанавливает состояние UI.

        :param error_message: текст сообщения об ошибке
        :type error_message: str
        :return: ничего не возвращает
        :rtype: None
        """
        self.confirm_button.setEnabled(True)
        QMessageBox.warning(self, "Ошибка передачи", error_message)

    @staticmethod
    def get_local_ip() -> str:
        """
        Определяет локальный IPv4-адрес машины.

        Создаёт UDP-сокет и имитирует подключение к внешнему адресу
        8.8.8.8:80 без отправки пакетов для определения активного
        сетевого интерфейса.

        :return: локальный IPv4-адрес или строка "не определён"
        :rtype: str
        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
        except OSError:
            return "не определён"
        finally:
            sock.close()


def main() -> int:
    """
    Точка входа в приложение при запуске из консоли.

    Разбирает аргументы командной строки, создаёт директорию сохранения
    и запускает графический интерфейс.

    :return: код завершения приложения
    :rtype: int
    """
    args = parse_cli_args()
    save_dir = normalize_path(args.save_dir)
    os.makedirs(save_dir, exist_ok=True)
    app = QApplication(sys.argv)
    window = MainWindow(save_dir=save_dir, default_file=args.default_file)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())