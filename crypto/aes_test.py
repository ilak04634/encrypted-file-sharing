import pytest
import crypto.aes

def test_AES_positive():
    # Проверяет общую работоспособность функций шифрования и дешифрования путем сравнения исходного сообщения и вывода decode_AES(encrypt_AES())
    # Так же важным моментом является то, что, так как в моей программе все функции кроме encode и decode - внутренние, то их тестирование не имеет смысла, если проходит тест внешних функций (то есть тех, с которыми может взаимодействовать пользователь или другие скрипты)
    key = '12345678987654321234567898765432' #Случайный тестовый ключ
    message = 'Hello, Cipher World'.encode('utf-8')
    code = crypto.aes.encrypt_AES(message, key)
    reverse = crypto.aes.decode_AES(code, key)
    assert reverse == message

def test_encrypt_AES_negative():
    # Проверяет, какие ошибки выведет функция при неверном типе данных message, key и неверной длине ключа
    with pytest.raises(TypeError):
        crypto.aes.encrypt_AES('bad_message', '12345678987654321234567898765432')
    with pytest.raises(TypeError):
        crypto.aes.encrypt_AES('normal_message'.encode('utf-8'), 1)
    with pytest.raises(ValueError):
        crypto.aes.encrypt_AES('normal_message'.encode('utf-8'), '1234567898765432123456789876543')

def test_decode_AES_negative():
    # Проверяет, какие ошибки выведет функция при неверном типе данных message, key и неверной длине ключа
    normal_coded_message = crypto.aes.encrypt_AES('normal_message'.encode('utf-8'), '12345678987654321234567898765432')
    with pytest.raises(TypeError):
        crypto.aes.decode_AES('bad_message', '12345678987654321234567898765432')
    with pytest.raises(TypeError):
        crypto.aes.decode_AES(normal_coded_message, 1)
    with pytest.raises(ValueError):
        crypto.aes.decode_AES(normal_coded_message, '1234567898765432123456789876543')
        
def test_Rcon_get_positive():
    t = crypto.aes.Rcon_get(23)
    assert(t == [106, 0, 0, 0])

def test_Rcon_get_negative():
    with pytest.raises(TypeError):
        crypto.aes.Rcon_get('string')