# Diffie-Hellman Key-agreement (Key-exchange)
import hashlib
import random
import secrets
# Библиотека pycryptodome-4.3.0 (Crypto)
from Crypto.Util.number import getPrime, isPrime


#   EXCEPTIONS


class DHKeyExchangeError(Exception):
    """Базовое исключение для всех ошибок модуля Диффи-Хеллмана."""


class ParameterError(DHKeyExchangeError):
    """Ошибки параметров: группа, кривая, разрядность."""


class PrimeBitLengthException(DHKeyExchangeError, ParameterError):
    """Малое количество бит простого числа."""


class InvalidBitsQuantityException(DHKeyExchangeError, ParameterError):
    """Превышение лимита бит / некорректная длина."""


class ModularInverseException(DHKeyExchangeError):
    """Невозможно вычислить обратный элемент по модулю."""


class InvalidCurvePointException(DHKeyExchangeError):
    """Точка не лежит на кривой / точка на бесконечности / точка вне допустимого диапазона (1, p-1)."""


class KeyDerivationException(DHKeyExchangeError):
    """Ошибка формирования симметричного ключа."""


#   'GENERAL' MODULE (Choosing between Classic Diffie-Hellman and Elliptic Curve Diffie-Hellman)


def choosing_dh_algorithm() -> str | None:
    """Отображает консольное меню для интерактивного выбора алгоритма обмена ключами.

    Запрашивает пользовательский ввод в цикле до тех пор, пока не будет выбран
    один из поддерживаемых протоколов (классический DH или ECDH) либо команда выхода.

    :return: Идентификатор выбранного алгоритма (``'CLASSIC'`` или ``'ECDH'``),
        либо ``None``, если пользователь выбрал выход (``'0'``).
    :rtype: str | None
    """
    while True:
        print('1. Chose Classic Diffie-Hellman Algorithm')
        print('2. Chose Elliptic Curve Diffie-Hellman Algorithm (ECDH)')
        print('0. Exit')
        print('Push the right button')
        type_dh = input()
        if type_dh == '0':
            break
        elif type_dh == '1':
            return 'CLASSIC'
        elif type_dh == '2':
            return 'ECDH'
        else:
            continue


#   'CLASSIC DIFFIE-HELLMAN' MODULE


# RFC 3526: More Modular Exponential (MODP) Diffie-Hellman groups for Internet Key Exchange (IKE)
RFC_GROUPS = [
    '1536-bit MODP Group',
    '2048-bit MODP Group',
    '3072-bit MODP Group',
    '4096-bit MODP Group',
    '6144-bit MODP Group',
]

RFC_3526_PRIMES = {
    "1536-bit MODP Group": "FFFFFFFF FFFFFFFF C90FDAA2 2168C234 C4C6628B \
80DC1CD1 29024E08 8A67CC74 020BBEA6 3B139B22 514A0879 8E3404DD EF9519B3 \
CD3A431B 302B0A6D F25F1437 4FE1356D 6D51C245 E485B576 625E7EC6 F44C42E9 \
A637ED6B 0BFF5CB6 F406B7ED EE386BFB 5A899FA5 AE9F2411 7C4B1FE6 49286651 \
ECE45B3D C2007CB8 A163BF05 98DA4836 1C55D39A 69163FA8 FD24CF5F 83655D23 \
DCA3AD96 1C62F356 208552BB 9ED52907 7096966D 670C354E 4ABC9804 F1746C08 \
CA237327 FFFFFFFF FFFFFFFF",
    "2048-bit MODP Group": "FFFFFFFF FFFFFFFF C90FDAA2 2168C234 C4C6628B \
80DC1CD1 29024E08 8A67CC74 020BBEA6 3B139B22 514A0879 8E3404DD EF9519B3 \
CD3A431B 302B0A6D F25F1437 4FE1356D 6D51C245 E485B576 625E7EC6 F44C42E9 \
A637ED6B 0BFF5CB6 F406B7ED EE386BFB 5A899FA5 AE9F2411 7C4B1FE6 49286651 \
ECE45B3D C2007CB8 A163BF05 98DA4836 1C55D39A 69163FA8 FD24CF5F 83655D23 \
DCA3AD96 1C62F356 208552BB 9ED52907 7096966D 670C354E 4ABC9804 F1746C08 \
CA18217C 32905E46 2E36CE3B E39E772C 180E8603 9B2783A2 EC07A28F B5C55DF0 \
6F4C52C9 DE2BCBF6 95581718 3995497C EA956AE5 15D22618 98FA0510 15728E5A \
8AACAA68 FFFFFFFF FFFFFFFF",
    "3072-bit MODP Group": "FFFFFFFF FFFFFFFF C90FDAA2 2168C234 C4C6628B \
80DC1CD1 29024E08 8A67CC74 020BBEA6 3B139B22 514A0879 8E3404DD EF9519B3 \
CD3A431B 302B0A6D F25F1437 4FE1356D 6D51C245 E485B576 625E7EC6 F44C42E9 \
A637ED6B 0BFF5CB6 F406B7ED EE386BFB 5A899FA5 AE9F2411 7C4B1FE6 49286651 \
ECE45B3D C2007CB8 A163BF05 98DA4836 1C55D39A 69163FA8 FD24CF5F 83655D23 \
DCA3AD96 1C62F356 208552BB 9ED52907 7096966D 670C354E 4ABC9804 F1746C08 \
CA18217C 32905E46 2E36CE3B E39E772C 180E8603 9B2783A2 EC07A28F B5C55DF0 \
6F4C52C9 DE2BCBF6 95581718 3995497C EA956AE5 15D22618 98FA0510 15728E5A \
8AAAC42D AD33170D 04507A33 A85521AB DF1CBA64 ECFB8504 58DBEF0A 8AEA7157 \
5D060C7D B3970F85 A6E1E4C7 ABF5AE8C DB0933D7 1E8C94E0 4A25619D CEE3D226 \
1AD2EE6B F12FFA06 D98A0864 D8760273 3EC86A64 521F2B18 177B200C BBE11757 \
7A615D6C 770988C0 BAD946E2 08E24FA0 74E5AB31 43DB5BFC E0FD108E 4B82D120 \
A93AD2CA FFFFFFFF FFFFFFFF",
    "4096-bit MODP Group": "FFFFFFFF FFFFFFFF C90FDAA2 2168C234 C4C6628B \
80DC1CD1 29024E08 8A67CC74 020BBEA6 3B139B22 514A0879 8E3404DD EF9519B3 \
CD3A431B 302B0A6D F25F1437 4FE1356D 6D51C245 E485B576 625E7EC6 F44C42E9 \
A637ED6B 0BFF5CB6 F406B7ED EE386BFB 5A899FA5 AE9F2411 7C4B1FE6 49286651 \
ECE45B3D C2007CB8 A163BF05 98DA4836 1C55D39A 69163FA8 FD24CF5F 83655D23 \
DCA3AD96 1C62F356 208552BB 9ED52907 7096966D 670C354E 4ABC9804 F1746C08 \
CA18217C 32905E46 2E36CE3B E39E772C 180E8603 9B2783A2 EC07A28F B5C55DF0 \
6F4C52C9 DE2BCBF6 95581718 3995497C EA956AE5 15D22618 98FA0510 15728E5A \
8AAAC42D AD33170D 04507A33 A85521AB DF1CBA64 ECFB8504 58DBEF0A 8AEA7157 \
5D060C7D B3970F85 A6E1E4C7 ABF5AE8C DB0933D7 1E8C94E0 4A25619D CEE3D226 \
1AD2EE6B F12FFA06 D98A0864 D8760273 3EC86A64 521F2B18 177B200C BBE11757 \
7A615D6C 770988C0 BAD946E2 08E24FA0 74E5AB31 43DB5BFC E0FD108E 4B82D120 \
A9210801 1A723C12 A787E6D7 88719A10 BDBA5B26 99C32718 6AF4E23C 1A946834 \
B6150BDA 2583E9CA 2AD44CE8 DBBBC2DB 04DE8EF9 2E8EFC14 1FBECAA6 287C5947 \
4E6BC05D 99B2964F A090C3A2 233BA186 515BE7ED 1F612970 CEE2D7AF B81BDD76 \
2170481C D0069127 D5B05AA9 93B4EA98 8D8FDDC1 86FFB7DC 90A6C08F 4DF435C9 \
34063199 FFFFFFFF FFFFFFFF",
    "6144-bit MODP Group": "FFFFFFFF FFFFFFFF C90FDAA2 2168C234 C4C6628B \
80DC1CD1 29024E08 8A67CC74 020BBEA6 3B139B22 514A0879 8E3404DD EF9519B3 \
CD3A431B 302B0A6D F25F1437 4FE1356D 6D51C245 E485B576 625E7EC6 F44C42E9 \
A637ED6B 0BFF5CB6 F406B7ED EE386BFB 5A899FA5 AE9F2411 7C4B1FE6 49286651 \
ECE45B3D C2007CB8 A163BF05 98DA4836 1C55D39A 69163FA8 FD24CF5F 83655D23 \
DCA3AD96 1C62F356 208552BB 9ED52907 7096966D 670C354E 4ABC9804 F1746C08 \
CA18217C 32905E46 2E36CE3B E39E772C 180E8603 9B2783A2 EC07A28F B5C55DF0 \
6F4C52C9 DE2BCBF6 95581718 3995497C EA956AE5 15D22618 98FA0510 15728E5A \
8AAAC42D AD33170D 04507A33 A85521AB DF1CBA64 ECFB8504 58DBEF0A 8AEA7157 \
5D060C7D B3970F85 A6E1E4C7 ABF5AE8C DB0933D7 1E8C94E0 4A25619D CEE3D226 \
1AD2EE6B F12FFA06 D98A0864 D8760273 3EC86A64 521F2B18 177B200C BBE11757 \
7A615D6C 770988C0 BAD946E2 08E24FA0 74E5AB31 43DB5BFC E0FD108E 4B82D120 \
A9210801 1A723C12 A787E6D7 88719A10 BDBA5B26 99C32718 6AF4E23C 1A946834 \
B6150BDA 2583E9CA 2AD44CE8 DBBBC2DB 04DE8EF9 2E8EFC14 1FBECAA6 287C5947 \
4E6BC05D 99B2964F A090C3A2 233BA186 515BE7ED 1F612970 CEE2D7AF B81BDD76 \
2170481C D0069127 D5B05AA9 93B4EA98 8D8FDDC1 86FFB7DC 90A6C08F 4DF435C9 \
34028492 36C3FAB4 D27C7026 C1D4DCB2 602646DE C9751E76 3DBA37BD F8FF9406 \
AD9E530E E5DB382F 413001AE B06A53ED 9027D831 179727B0 865A8918 DA3EDBEB \
CF9B14ED 44CE6CBA CED4BB1B DB7F1447 E6CC254B 33205151 2BD7AF42 6FB8F401 \
378CD2BF 5983CA01 C64B92EC F032EA15 D1721D03 F482D7CE 6E74FEF6 D55E702F \
46980C82 B5A84031 900B1C9E 59E7C97F BEC7E8F3 23A97A7E 36CC88BE 0F1D45B7 \
FF585AC5 4BD407B2 2B4154AA CC8F6D7E BF48E1D8 14CC5ED2 0F8037E0 A79715EE \
F29BE328 06A1D58B B7C5DA76 F550AA3D 8A1FBFF0 EB19CCB1 A313D55C DA56C9EC \
2EF29632 387FE8D7 6E3C0468 043E8F66 3F4860EE 12BF2D5B 0B7474D6 E694F91E \
6DCC4024 FFFFFFFF FFFFFFFF",
}


def generate_diffie_hellman_params(
        rfc_flag: bool = True, bit_length: int = 1024
) -> tuple[int, int]:
    """Генерирует публичные параметры (простое число и генератор) для классического DH.

    При ``rfc_flag=True`` выбирает случайное безопасное простое число из
    стандартизированных групп MODP согласно RFC 3526 (от 1536 до 6144 бит).
    При ``rfc_flag=False`` генерирует новое случайное простое число заданной разрядности.
    В обоих случаях используется стандартный генератор ``g = 2``.

    :param rfc_flag: Использовать ли предустановленные группы RFC 3526.
        По умолчанию ``True``.
    :type rfc_flag: bool
    :param bit_length: Битовая длина генерируемого простого числа (используется
        только при ``rfc_flag=False``). Должна быть не меньше 1024. По умолчанию ``1024``.
    :type bit_length: int
    :raises PrimeBitLengthException: Если при ``rfc_flag=False`` разрядность сгенерированного
        простого числа меньше 1024 бит.
    :return: Кортеж ``(prime, generator)``, где ``prime`` — модуль группы,
        а ``generator`` — генератор ``2``.
    :rtype: tuple[int, int]
    """
    generator = 2

    if rfc_flag:
        rfc_3526_primes_index = secrets.randbelow(len(RFC_3526_PRIMES))
        group_name = RFC_GROUPS[rfc_3526_primes_index]
        prime = RFC_3526_PRIMES[group_name].replace(' ', '')
        return int(prime, 16), generator

    try:
        prime = getPrime(bit_length)
    except (ValueError, TypeError) as err:
        raise PrimeBitLengthException(
            f'Некорректная битовая длина {bit_length} для генерации простого числа'
        ) from err

    if prime.bit_length() < 1024:
        raise PrimeBitLengthException(
            f'Введенное количество бит {prime.bit_length()} < 1024 в кодировке простого числа недостаточно'
        )
    return prime, generator


def generate_public_key(prime: int, generator: int) -> tuple[int, int]:
    """Генерирует пару ключей (секретную экспоненту и открытый ключ) для классического DH.

    Создаёт криптографически стойкое случайное 256-битное число в качестве
    закрытого ключа и вычисляет публичный ключ по формуле :math:`A = g^a \\ b (mod p)`.

    :param prime: Простое число (модуль группы).
    :type prime: int
    :param generator: Генератор мультипликативной группы.
    :type generator: int
    :return: Кортеж ``(own_exp, public_key)``, где ``own_exp`` — закрытый ключ
        (секретная экспонента), а ``public_key`` — публичный ключ.
    :rtype: tuple[int, int]
    """
    own_exp = secrets.randbelow(2**256 - 2) + 2
    public_key = pow(generator, own_exp, prime)
    return own_exp, public_key


def generate_shared_key(prime: int, own_exp: int, shared_public_key: int) -> int:
    """Вычисляет общий секретный ключ в классическом протоколе Диффи — Хеллмана.

    Возводит публичный ключ собеседника в степень собственной секретной
    экспоненты по модулю простого числа ``prime`` (:math:`S = B^a \\bmod p`).

    :param prime: Простое число (модуль группы).
    :type prime: int
    :param own_exp: Собственный закрытый ключ (секретная экспонента).
    :type own_exp: int
    :param shared_public_key: Публичный ключ второй стороны.
    :type shared_public_key: int
    :raises ParameterError: Публичный ключ собеседника вне допустимого диапазона (1, p-1).
    :return: Общее секретное число.
    :rtype: int
    """
    if not (1 < shared_public_key < prime - 1):
        raise ParameterError(
            'Публичный ключ собеседника вне допустимого диапазона (1, p-1).'
        )

    shared_key = pow(shared_public_key, own_exp, prime)
    return shared_key


#   'ELLIPTIC CURVE DIFFIE-HELLMAN' MATH MODULE


def inverse_mod(inverse_coef, prime):
    """Вычисляет мультипликативное обратное числа по модулю простого числа.

    Находит такое целое число ``x`` в диапазоне ``[0, prime - 1]``, что
    ``(inverse_coef * x) ≡ 1 (mod prime)``, используя расширенный алгоритм Евклида.

    :param inverse_coef: Число, для которого вычисляется обратный элемент.
    :type inverse_coef: int
    :param prime: Простое число (модуль).
    :type prime: int
    :raises ModularInverseException: Если ``inverse_coef`` равен нулю.
    :return: Мультипликативное обратное по модулю ``prime``.
    :rtype: int
    """
    if inverse_coef == 0:
        raise ModularInverseException(
            'Обратное число не может равняться нулю.'
        )
    if inverse_coef < 0:
        inverse_coef %= prime
    s, old_s = 0, 1
    rem, old_rem = prime, inverse_coef
    while rem != 0:
        quotient = old_rem // rem
        old_rem, rem = rem, old_rem - quotient * rem
        old_s, s = s, old_s - quotient * s
    return old_s % prime


def point_add(point_1, point_2, a, prime):
    """Выполняет операцию сложения двух точек на эллиптической кривой.

    Поддерживает сложение различных точек, удвоение точки (при ``point_1 == point_2``)
    и обработку нейтрального элемента — точки на бесконечности (``None``).

    :param point_1: Координаты первой точки ``(x1, y1)`` или ``None``.
    :type point_1: tuple[int, int] | None
    :param point_2: Координаты второй точки ``(x2, y2)`` или ``None``.
    :type point_2: tuple[int, int] | None
    :param a: Коэффициент ``a`` уравнения эллиптической кривой ``y^2 = x^3 + ax + b``.
    :type a: int
    :param prime: Простое число (характеристика конечного поля).
    :type prime: int
    :return: Результирующая точка ``(x3, y3)`` или ``None``, если сумма даёт
        точку на бесконечности.
    :rtype: tuple[int, int] | None
    """

    if point_1 is None:
        return point_2
    if point_2 is None:
        return point_1

    if not (
        isinstance(point_1, tuple)
        and len(point_1) == 2
        and all(isinstance(c, int) and not isinstance(c, bool) for c in point_1)
    ):
        raise InvalidCurvePointException(
            "Некорректные координаты первой точки."
        )
    if not (
        isinstance(point_2, tuple)
        and len(point_2) == 2
        and all(isinstance(c, int) and not isinstance(c, bool) for c in point_2)
    ):
        raise InvalidCurvePointException(
            "Некорректные координаты второй точки."
        )

    x1, y1 = point_1
    x2, y2 = point_2

    if x1 == x2 and (y1 != y2 or y1 == 0):
        return None

    try:
        if x1 == x2 and y1 == y2:
            slope = (3 * x1 * x1 + a) * inverse_mod(2 * y1, prime) % prime
        else:
            slope = (y2 - y1) * inverse_mod(x2 - x1, prime) % prime
    except ModularInverseException as error:
        raise ModularInverseException(
            "Ошибка сложения точек: невозможно найти обратный элемент по модулю."
        ) from error

    x3 = (slope * slope - x1 - x2) % prime
    y3 = (slope * (x1 - x3) - y1) % prime
    return x3, y3


def point_mult(mult, point, a, prime):
    """Выполняет скалярное умножение точки эллиптической кривой на число.

    Вычисляет ``mult * point`` за логарифмическое время методом удвоения
    и сложения (Double-and-Add) с использованием битового представления множителя.

    :param mult: Целое неотрицательное число (скалярный множитель).
    :type mult: int
    :param point: Исходная точка кривой ``(x, y)`` или ``None`` (точка на бесконечности).
    :type point: tuple[int, int] | None
    :param a: Коэффициент ``a`` уравнения эллиптической кривой.
    :type a: int
    :param prime: Простое число (характеристика конечного поля).
    :type prime: int
    :return: Результирующая точка ``(x, y)`` или ``None``, если получена
        точка на бесконечности.
    :rtype: tuple[int, int] | None
    """
    if mult == 0 or point is None:
        return None
    result = None
    addend = point
    while mult > 0:
        if mult & 1:
            result = point_add(result, addend, a, prime)
        addend = point_add(addend, addend, a, prime)
        mult >>= 1
    return result


def is_on_curve(point, a, b, prime):
    """Проверяет, принадлежит ли заданная точка эллиптической кривой.

    Подставляет координаты точки ``(x, y)`` в уравнение Вейерштрасса
    ``y^2 ≡ x^3 + ax + b (mod prime)`` и сверяет левую и правую части.
    Точка на бесконечности (``None``) считается невалидной для обмена ключами.

    :param point: Координаты проверяемой точки ``(x, y)`` или ``None``.
    :type point: tuple[int, int] | None
    :param a: Коэффициент ``a`` уравнения эллиптической кривой.
    :type a: int
    :param b: Коэффициент ``b`` уравнения эллиптической кривой.
    :type b: int
    :param prime: Простое число (характеристика конечного поля).
    :type prime: int
    :return: ``True``, если точка лежит на кривой; ``False``, если нет или передано ``None``.
    :rtype: bool
    """
    if point is None:
        return False

    if not isinstance(point, tuple) or len(point) != 2:
        return False

    if any((isinstance(value, int) and not isinstance(value, bool)) == 0 for value in point):
        return False

    x, y = point

    if not (0 <= x < prime and 0 <= y < prime):
        return False

    return (y * y - (x * x * x + a * x + b)) % prime == 0


# 'ELLIPTIC CURVE DIFFIE-HELLMAN' MODULE


# SEC 2 (Standardized): Recommended Elliptic Curve Domain Parameters (256-bit curves)
ECDH_CURVES = ['secp256r1 (NIST P-256)', 'secp256k1']

ECDH_CURVE_PARAMS = {
    'secp256r1 (NIST P-256)': {
        'prime': int(
            'FFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF',
            16,
        ),
        'a': int(
            'FFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFC',
            16,
        ),
        'b': int(
            '5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B',
            16,
        ),
        'G_X': int(
            '6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296',
            16,
        ),
        'G_Y': int(
            '4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5',
            16,
        ),
        'N_ORDER': int(
            'FFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551',
            16,
        ),
    },
    'secp256k1': {
        'prime': int(
            'FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F',
            16,
        ),
        'a': 0,
        'b': 7,
        'G_X': int(
            '79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798',
            16,
        ),
        'G_Y': int(
            '483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8',
            16,
        ),
        'N_ORDER': int(
            'FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141',
            16,
        ),
    },
}


def generate_curve_parameters(
    standard_flag: bool = True, bits: int = 16
) -> tuple[int, int, int, int, int, int] | None:
    """Возвращает параметры несингулярной эллиптической кривой и базовую точку.

    При ``standard_flag=True`` мгновенно возвращает проверенные 256-битные параметры
    из стандарта SEC 2 (``secp256r1`` или ``secp256k1``). При ``standard_flag=False``
    выполняет учебную генерацию случайной кривой с полным перебором точек
    (ограничено ``bits <= 16`` во избежание зависания).

    :param standard_flag: Использовать ли предустановленные 256-битные кривые.
        По умолчанию ``True``.
    :type standard_flag: bool
    :param bits: Битовая длина поля для учебной генерации (только при
        ``standard_flag=False``). Не должна превышать 16 бит. По умолчанию ``16``.
    :type bits: int
    :raises InvalidBitsQuantityException: Если при динамической генерации указано ``bits < 2`` или ``bits > 16``.
    :return: Кортеж параметров ``(prime, a, b, G_X, G_Y, N_ORDER)``.
    :rtype: tuple[int, int, int, int, int, int]
    """
    if standard_flag:
        curve_name = secrets.choice(ECDH_CURVES)
        params = ECDH_CURVE_PARAMS[curve_name]
        return (
            params['prime'],
            params['a'],
            params['b'],
            params['G_X'],
            params['G_Y'],
            params['N_ORDER'],
        )

    if bits < 2 or bits > 16:
        raise InvalidBitsQuantityException(
            'Динамический подсчёт точек поддерживается только для 2 <= bits <= 16. '
            'Для 256-битной криптографии используйте standard_flag=True.'
        )

    try:
        prime = getPrime(bits)
    except (ValueError, TypeError) as error:
        raise InvalidBitsQuantityException(
            f'Некорректная битовая длина: {bits}'
        ) from error

    while True:
        a = secrets.randbelow(prime - 1)
        b = secrets.randbelow(prime - 1)
        if (discriminant := (4 * pow(a, 3, prime) + 27 * pow(b, 2, prime)) % prime) == 0:
            continue

        all_points = []
        y_squares = {pow(y, 2, prime): y for y in range(prime)}

        for x in range(prime):
            rhs = (pow(x, 3, prime) + a * x + b) % prime
            if rhs in y_squares:
                y = y_squares[rhs]
                all_points.append((x, y))

        total_group_order = len(all_points) * 2 + 1
        random.shuffle(all_points)

        for candidate_g in all_points:
            g_order = None
            for potential_n in range(2, total_group_order + 1):
                if (
                        total_group_order % potential_n == 0
                        and isPrime(potential_n)
                        and point_mult(potential_n, candidate_g, a, prime) is None
                ):
                    g_order = potential_n
                    break

            if g_order and isPrime(g_order) and g_order >= 100:
                g_x, g_y = candidate_g
                n_order = g_order
                return prime, a, b, g_x, g_y, n_order


def generate_keypair(g_x, g_y, n_order, a, prime):
    """Генерирует пару ключей (приватный и публичный) для протокола ECDH.

    Выбирает криптографически стойкое случайное целое число в диапазоне
    ``[1, n_order - 1]`` в качестве приватного ключа и вычисляет
    соответствующую ему точку на эллиптической кривой ``Q = private_key * G``.

    :param g_x: Координата ``X`` базовой точки (генератора) кривой ``G``.
    :type g_x: int
    :param g_y: Координата ``Y`` базовой точки (генератора) кривой ``G``.
    :type g_y: int
    :param n_order: Порядок базовой точки ``G`` (простое число).
    :type n_order: int
    :param a: Коэффициент ``a`` уравнения эллиптической кривой.
    :type a: int
    :param prime: Простое число (характеристика конечного поля).
    :type prime: int
    :return: Кортеж ``(private_key, public_key)``, где ``private_key`` — скаляр,
        а ``public_key`` — координаты точки ``(x, y)`` на кривой.
    :rtype: tuple[int, tuple[int, int]]
    """
    if not isinstance(n_order, int) or isinstance(n_order, bool) or n_order <= 2:
        raise ParameterError(
            "Порядок базовой точки (n_order) должен быть целым числом больше 2."
        )

    private_key = secrets.randbelow(n_order - 2) + 2
    public_key = point_mult(private_key, (g_x, g_y), a, prime)
    return private_key, public_key


def generate_shared_secret(private_key, side_public_key, a, b, prime):
    """Вычисляет общую секретную точку в протоколе ECDH.

    Проверяет принадлежность полученного публичного ключа эллиптической кривой
    (защита от атак на невалидных кривых), после чего выполняет скалярное
    умножение публичной точки собеседника на собственный приватный ключ.

    :param private_key: Собственный секретный ключ (скаляр).
    :type private_key: int
    :param side_public_key: Публичный ключ второй стороны в виде координат ``(x, y)``.
    :type side_public_key: tuple[int, int]
    :param a: Коэффициент ``a`` уравнения эллиптической кривой.
    :type a: int
    :param b: Коэффициент ``b`` уравнения эллиптической кривой.
    :type b: int
    :param prime: Простое число (характеристика конечного поля).
    :type prime: int
    :raises InvalidCurvePointException: Если публичный ключ собеседника не лежит на кривой
        или результатом умножения стала точка на бесконечности (``None``).
    :raises ModularInverseException: Если при сложении точек возникла ошибка деления по модулю.
    :return: Координаты общей секретной точки ``(x, y)``.
    :rtype: tuple[int, int]
    """
    if not is_on_curve(side_public_key, a, b, prime):
        raise InvalidCurvePointException(
            "Критическая ошибка: Публичный ключ не лежит на кривой!"
        )

    shared_point = point_mult(private_key, side_public_key, a, prime)

    if shared_point is None:
        raise InvalidCurvePointException(
            "Критическая ошибка: Получена точка на бесконечности!"
        )
    return shared_point


# 'DERIVE TO AES' SHA256 MODULE


def derive_aes_key(shared_key, dh_type: str) -> bytes:
    """
    Формирует 256-битный ключ шифрования AES из общего секрета DH или ECDH.

    Преобразует общий секрет в последовательность байтов в формате big-endian
    и вычисляет её криптографический хэш SHA-256. Также сохраняет результат
    в глобальную переменную ``aes_key``.

    :param shared_key: Общий секрет, полученный по итогам обмена ключами:
        целое число для ``'CLASSIC'`` или кортеж координат ``(X, Y)``
        для ``'ECDH'``.
    :type shared_key: int | tuple[int, int]
    :param dh_type: Идентификатор использованного протокола
        (``'CLASSIC'`` или ``'ECDH'``).
    :type dh_type: str
    :return: 32-байтовый (256-битный) ключ для симметричного шифра AES.
    :rtype: bytes
    """
    try:
        match dh_type, shared_key:
            case 'CLASSIC', int() as secret if not isinstance(secret, bool):
                length = (secret.bit_length() + 7) // 8
                key_bytes = secret.to_bytes(length, byteorder='big')
            case 'ECDH', (int() as x, int() as y) if not (
                isinstance(x, bool) or isinstance(y, bool)
            ):
                byte_len = (max(x, y).bit_length() + 7) // 8
                key_bytes = (
                    x.to_bytes(byte_len, 'big')
                    + y.to_bytes(byte_len, 'big')
                )
            case _:
                raise KeyDerivationException(
                    "Несоответствие типа протокола и формата секрета"
                )
    except OverflowError as err:
        raise KeyDerivationException(
            "Секретный ключ не может быть отрицательным числом."
        ) from err

    return hashlib.sha256(key_bytes).digest()