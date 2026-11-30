import os
import socket
import sys

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QComboBox,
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


qt_dashed_style = (
    "QLabel { border: 2px dashed #888; border-radius: 8px; "
    "font-size: 14px; color: #555; }"
)


class DropArea(QLabel):
    """
    Область-виджет для выбора файла отправителем.

    Позволяет выбрать файл двумя способами: перетащить его в область
    (drag-and-drop) или открыть стандартный диалог выбора файла по клику.
    Выбранный путь сохраняется в атрибуте :attr:`selected_file` и
    отображается в тексте виджета.
    """

    def __init__(self):
        """
        Инициализирует область перетаскивания файла.

        Настраивает выравнивание текста, приём drag-and-drop событий,
        минимальную высоту и стиль рамки. Инициализирует
        :attr:`selected_file` значением ``None``.
        """
        super().__init__("Перетащите файл сюда/нажмите для проводника")
        self.setAlignment(Qt.AlignCenter)
        self.setAcceptDrops(True)
        self.setMinimumHeight(200)
        self.setStyleSheet(qt_dashed_style)
        self.selected_file = None

    def dragEnterEvent(self, event):
        """
        Обрабатывает момент входа курсора с перетаскиваемым объектом в область.

        Принимает событие, только если перетаскиваются URL-адреса (файлы),
        иначе событие игнорируется.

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
        Сбрасывает стиль области, если перетаскивание покинуло её пределы.

        Если файл ещё не выбран, возвращает исходную пунктирную рамку;
        иначе оставляет «выбранный» стиль.

        :param event: событие выхода курсора при drag-and-drop
        :type event: QDragLeaveEvent
        :return: ничего не возвращает
        :rtype: None
        """
        if not self.selected_file:
            self.setStyleSheet(qt_dashed_style)
        event.accept()

    def dropEvent(self, event):
        """
        Обрабатывает сброс (drop) файла в область.

        Берёт первый URL из списка перетаскиваемых объектов, преобразует
        его в локальный путь и передаёт в :meth:`set_file`. Если список
        URL пуст, ничего не делает.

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
        Обрабатывает нажатие кнопкой мыши по области.

        При нажатии левой кнопкой открывает диалог выбора файла через
        :meth:`open_file_dialog`.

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

        Если пользователь выбрал файл, передаёт путь в :meth:`set_file`.

        :return: ничего не возвращает
        :rtype: None
        """
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите ф", "", "Все файлы (*)"
        )
        if path:
            self.set_file(path)

    def set_file(self, path):
        """
        Сохраняет выбранный файл и обновляет внешний вид области.

        Записывает путь в :attr:`selected_file`, отображает его в тексте
        виджета и меняет стиль рамки на «выбранный» (сплошная синяя рамка,
        светлый фон).

        :param path: абсолютный или относительный путь к выбранному файлу
        :type path: str
        :return: ничего не возвращает
        :rtype: None
        """
        self.selected_file = path
        self.setText(f"Выбран файл:\n{path}")
        self.setStyleSheet(
            "QLabel { border: 2px solid #3c8dbc; border-radius: 8px; "
            "font-size: 14px; color: #222; background: #eaf4fb; }"
        )


class ReceiveWidget(QLabel):
    """
    Виджет для режима приёма файлов.

    Отображает текст ожидания входящих файлов и объявляет два сигнала,
    которые в будущем предполагается использовать для подтверждения
    или отклонения приёма.
    """

    accepted = pyqtSignal()
    """Сигнал: приём файла подтверждён."""

    rejected = pyqtSignal()
    """Сигнал: приём файла отклонён."""

    def __init__(self):
        """
        Инициализирует виджет приёма файлов.

        Настраивает выравнивание текста, минимальную высоту и стиль
        пунктирной рамки, аналогичный :class:`DropArea` в исходном
        состоянии.
        """
        super().__init__("Ожидание входящих файлов...")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(200)
        self.setStyleSheet(qt_dashed_style)  # [ИЗМЕНЕНО] используем общую константу


class MainWindow(QMainWindow):
    """
    Главное окно приложения «Файлообменник».

    Содержит верхнюю панель с локальным IP и переключателем режимов
    «Отправка» / «Приём», индикатор прогресса и стек страниц
    (:class:`QStackedWidget`), где первая страница — отправитель,
    вторая — получатель.
    """

    def __init__(self):
        """
        Создаёт и компонует все элементы интерфейса главного окна.

        Инициализирует верхнюю панель (IP, кнопки режимов), прогресс-бар,
        стек страниц, страницу отправителя (:class:`DropArea`,
        поле IP получателя, кнопка отправки) и страницу получателя
        (:class:`ReceiveWidget`). Устанавливает центральный виджет окна.
        """
        super().__init__()
        self.setWindowTitle("Файлообменник")
        self.resize(600, 450)

        self.encryption_combo = QComboBox()
        self.encryption_combo.addItems(["Алгоритм 1", "Алгоритм 2"])
        self.encryption_combo.setToolTip("Выберите алгоритм шифрования")

        # верх панель
        self.ip_label = QLabel(f"Ваш IP: {self.get_local_ip()}")

        # Переключатель режимов
        self.btn_mode_send = QPushButton("Отправка")
        self.btn_mode_receive = QPushButton("Приём")
        self.btn_mode_send.setCheckable(True)
        self.btn_mode_receive.setCheckable(True)
        self.btn_mode_send.setChecked(True)  # По умолчанию отправка

        self.btn_mode_send.clicked.connect(lambda: self.switch_mode(0))
        self.btn_mode_receive.clicked.connect(lambda: self.switch_mode(1))

        top_layout = QHBoxLayout()
        top_layout.addWidget(self.ip_label)
        top_layout.addStretch()

        top_layout.addWidget(QLabel("Шифрование:"))
        top_layout.addWidget(self.encryption_combo)

        top_layout.addWidget(self.btn_mode_send)
        top_layout.addWidget(self.btn_mode_receive)

        # Выбор шифрования


        # прогресс бар
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setStyleSheet("""
                QProgressBar {
                    border: none;
                    background-color: #e0e0e0;
                    border-radius: 3px;
                }
                QProgressBar::chunk {
                    background-color: #3c8dbc;
                    border-radius: 3px;
                }
            """)

        # стакаем
        self.stack = QStackedWidget()

        # отправитель
        sender_page = QWidget()
        sender_layout = QVBoxLayout(sender_page)

        target_layout = QHBoxLayout()
        target_layout.addWidget(QLabel("IP получателя:"))
        self.device_chose = QLineEdit()
        self.device_chose.setPlaceholderText("В формате 192.168.1.15")
        target_layout.addWidget(self.device_chose)

        self.drop_area = DropArea()

        self.confirm_button = QPushButton("Отправить файл")
        self.confirm_button.clicked.connect(self.on_confirm)

        sender_layout.addLayout(target_layout)
        sender_layout.addWidget(self.drop_area, stretch=1)
        sender_layout.addWidget(self.confirm_button)

        # получатель
        self.receive_page = ReceiveWidget()

        self.stack.addWidget(sender_page)  # ind0
        self.stack.addWidget(self.receive_page)  # ind1

        # final rasp
        main_layout = QVBoxLayout()
        main_layout.addLayout(top_layout)
        main_layout.addWidget(self.progress_bar)
        main_layout.addSpacing(10)  # отдел прогрс
        main_layout.addWidget(self.stack, stretch=1)

        container = QWidget()
        container.setLayout(main_layout)
        self.setCentralWidget(container)

    def switch_mode(self, index: int):
        """
        Переключает активную страницу стека и состояние кнопок режимов.

        :param index: индекс страницы в :attr:`stack` (0 — отправка,
            1 — приём)
        :type index: int
        :return: ничего не возвращает
        :rtype: None
        """
        self.stack.setCurrentIndex(index)
        self.btn_mode_send.setChecked(index == 0)
        self.btn_mode_receive.setChecked(index == 1)

    def set_progress(self, value: int):
        """
        Устанавливает значение индикатора прогресса с ограничением в диапазон.

        Значение обрезается до отрезка [0, 100], чтобы избежать выхода
        за пределы, заданные :meth:`QProgressBar.setRange`.

        :param value: желаемое значение прогресса в процентах
        :type value: int
        :return: ничего не возвращает
        :rtype: None
        """
        self.progress_bar.setValue(max(0, min(100, value)))

    def get_selected_algorithm(self) -> str:
        """
        Возвращает выбранный пользователем алгоритм шифрования.

        :return: текст выбранного пункта в комбобоксе
        :rtype: str
        """
        return self.encryption_combo.currentText()

    def on_confirm(self):
        """
        Обрабатывает нажатие кнопки «Отправить файл».

        Проверяет, что выбран файл (через :attr:`drop_area.selected_file`),
        указан IP получателя и что файл существует. Дополнительно
        валидирует формат IP-адреса. При ошибке показывает предупреждение
        и прерывает работу. При успешной проверке блокирует кнопку,
        сбрасывает и заполняет прогресс, затем выводит информацию
        об отправке и возвращает кнопку в активное состояние.

        :return: ничего не возвращает
        :rtype: None
        """
        file_path = self.drop_area.selected_file
        device = self.device_chose.text().strip()
        if not file_path or not device:
            QMessageBox.warning(self, "Ошибка", "Выберите файл и укажите IP устройства.")
            return

        if not os.path.isfile(file_path):
            QMessageBox.warning(self, "Ошибка", "Выбранный файл не найден.")
            return

        try:
            socket.inet_aton(device)
        except OSError:
            QMessageBox.warning(
                self, "Ошибка", "Некорректный IP-адрес получателя."
            )
            return

        self.confirm_button.setEnabled(False)
        self.set_progress(0)
        print(f"Отправка файла: {file_path} -> {device}")
        self.set_progress(100)
        self.confirm_button.setEnabled(True)

    @staticmethod
    def get_local_ip():
        """
        Определяет локальный IP-адрес машины.

        Создаёт UDP-сокет и «подключается» к внешнему адресу
        ``8.8.8.8:80`` (пакеты не отправляются), после чего читает
        локальный адрес через :meth:`socket.socket.getsockname`.
        В случае любой ошибки возвращает строку ``"не определён"``.

        :return: локальный IPv4-адрес или строка ``"не определён"``
        :rtype: str
        """
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        except Exception:
            return "не определён"
        finally:
            s.close()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    app.exec()