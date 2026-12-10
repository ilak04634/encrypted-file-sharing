"""
Модульные тесты для функций клиента из ``client/GUI.py``.
"""

import os
import sys
from pathlib import Path

import pytest

# Настройка offscreen-режима Qt, чтобы импорт PyQt5 работал без дисплея
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Добавляем корневую директорию проекта в sys.path для корректного импорта
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from client.GUI import (  # noqa: E402
    FileTransferError,
    clamp_progress,
    normalize_path,
    parse_cli_args,
    validate_file_path,
    validate_ip_address,
)


class TestNormalizePath:
    """Тесты для функции ``normalize_path``."""

    def test_positive_unix_and_windows_separators(self):
        """Положительный сценарий: замена обратных слешей на прямые."""
        assert normalize_path("folder/subfolder/file.txt") == (
            "folder/subfolder/file.txt"
        )
        assert normalize_path("folder\\subfolder\\file.txt") == (
            "folder/subfolder/file.txt"
        )

    def test_negative_invalid_type(self):
        """Отрицательный сценарий: передача некорректного типа (None)."""
        with pytest.raises(TypeError):
            normalize_path(None)  # type: ignore[arg-type]


class TestValidateFilePath:
    """Тесты для функции ``validate_file_path``."""

    def test_positive_existing_file(self, tmp_path: Path):
        """Положительный сценарий: файл существует и путь нормализован."""
        sample_file = tmp_path / "test_doc.txt"
        sample_file.write_text("hello", encoding="utf-8")

        result = validate_file_path(str(sample_file))
        assert result == sample_file.as_posix()
        assert "\\" not in result

    def test_negative_empty_path(self):
        """Отрицательный сценарий: передана пустая строка или None."""
        with pytest.raises(FileTransferError):
            validate_file_path("")

        with pytest.raises(FileTransferError):
            validate_file_path(None)

    def test_negative_nonexistent_file(self, tmp_path: Path):
        """Отрицательный сценарий: файл по указанному пути не существует."""
        missing_file = tmp_path / "missing.bin"
        with pytest.raises(FileNotFoundError):
            validate_file_path(str(missing_file))


class TestValidateIpAddress:
    """Тесты для функции ``validate_ip_address``."""

    def test_positive_valid_ip_with_spaces(self):
        """Положительный сценарий: корректный IPv4-адрес с пробелами."""
        assert validate_ip_address("  192.168.1.15  ") == "192.168.1.15"
        assert validate_ip_address("127.0.0.1") == "127.0.0.1"

    def test_negative_empty_ip(self):
        """Отрицательный сценарий: пустая строка вместо IP-адреса."""
        with pytest.raises(FileTransferError):
            validate_ip_address("   ")

    def test_negative_invalid_ip_format(self):
        """Отрицательный сценарий: некорректный формат IP-адреса."""
        with pytest.raises(FileTransferError):
            validate_ip_address("999.999.1.1")

        with pytest.raises(FileTransferError):
            validate_ip_address("not_an_ip")


class TestClampProgress:
    """Тесты для функции ``clamp_progress``."""

    def test_positive_within_bounds(self):
        """Положительный сценарий: значения внутри диапазона [0, 100]."""
        assert clamp_progress(0) == 0
        assert clamp_progress(55) == 55
        assert clamp_progress(100) == 100

    def test_negative_out_of_bounds(self):
        """Отрицательный сценарий: значения меньше 0 и больше 100."""
        assert clamp_progress(-25) == 0
        assert clamp_progress(150) == 100


class TestParseCliArgs:
    """Тесты для функции ``parse_cli_args``."""

    def test_positive_custom_arguments(self):
        """Положительный сценарий: передача пользовательских путей."""
        args = parse_cli_args(
            ["--save-dir", "custom/in", "--default-file", "docs/report.pdf"]
        )
        assert args.save_dir == "custom/in"
        assert args.default_file == "docs/report.pdf"

    def test_positive_default_arguments(self):
        """Положительный сценарий: значения аргументов по умолчанию."""
        args = parse_cli_args([])
        assert args.save_dir == "./downloads"
        assert args.default_file == ""

    def test_negative_unknown_argument(self):
        """Отрицательный сценарий: передача неизвестного флага CLI."""
        with pytest.raises(SystemExit):
            parse_cli_args(["--unknown-flag", "123"])
