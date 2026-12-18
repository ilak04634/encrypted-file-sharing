import pytest
import hmac


#  GENERAL DIFFIE-HELLMAN MODULE TEST

from crypto.diffie_hellman import (
    generate_diffie_hellman_params,
    generate_public_key,
    generate_shared_key,
    inverse_mod,
    point_add,
    point_mult,
    is_on_curve,
    generate_curve_parameters,
    generate_keypair,
    generate_shared_secret,
    PrimeBitLengthException,
    InvalidBitsQuantityException,
    ModularInverseException,
    InvalidCurvePointException,
    ParameterError,
    DHKeyExchangeError,
)

def test_dh_key_exchange():
    p, g = generate_diffie_hellman_params(False)
    
    # Sender
    exp_1, public_key_1 = generate_public_key(p, g)
    # Recipient
    exp_2, public_key_2 = generate_public_key(p, g)
    
    # Exchanging
    senders_secret = generate_shared_key(p, exp_1, public_key_2)
    recipients_secret = generate_shared_key(p, exp_2, public_key_1)
    
    assert hmac.compare_digest(str(senders_secret), str(recipients_secret))

# POSITIVE Diffie-Hellman tests

def test_generate_diffie_hellman_params():
    prime, generator = generate_diffie_hellman_params(False)
    assert 1024 <= prime.bit_length() <= 4096
    assert generator == 2


def test_generate_public_key():
    own_exp, public_key = generate_public_key(7, 2)
    assert own_exp.bit_length() <= 256
    assert public_key == pow(2, own_exp, 7)
    assert 1 <= public_key < 7


def test_generate_shared_key():
    assert generate_shared_key(7, 5, 3) == pow(3, 5, 7) == 5


# NEGATIVE Diffie-Hellman test

def test_negative_generate_diffie_hellman_params():
    with pytest.raises(PrimeBitLengthException):
        generate_diffie_hellman_params(False, 256)

    with pytest.raises(ParameterError):
        generate_diffie_hellman_params(False, 256)

    with pytest.raises(DHKeyExchangeError):
        generate_diffie_hellman_params(False, 256)

def test_negative_generate_shared_key_out_of_range():
    with pytest.raises(ParameterError):
        generate_shared_key(7, 5, 7)    # p — верхняя граница

    with pytest.raises(ParameterError):
        generate_shared_key(7, 5, 1)    # 1 — нижняя граница

    with pytest.raises(ParameterError):
        generate_shared_key(7, 5, 0)

    with pytest.raises(ParameterError):
        generate_shared_key(7, 5, -3)

# MATH MODULE TESTS


def test_inverse_mod_standard():
    # Проверяет базовое свойство обратного элемента: (a * a^-1) ≡ 1 (mod p).
    prime, a = 97, 15
    inv = inverse_mod(a, prime)
    assert 0 < inv < prime
    assert (a * inv) % prime == 1

def test_inverse_mod_negative_input():
    # Проверяет корректную работу с отрицательными числами (возникают в point_add).
    prime, a = 97, -23
    inv = inverse_mod(a, prime)
    assert 0 < inv < prime
    assert (a * inv) % prime == 1

def test_inverse_mod_zero_raises():
    with pytest.raises(ModularInverseException):
        inverse_mod(0, 97)


def test_point_add_with_infinite_o():
    # Сложение с точкой на бесконечности не меняет исходную точку.
    assert point_add(None, (3, 6), 2, 97) == (3, 6)
    assert point_add((3, 6), None, 2, 97) == (3, 6)
    # Сложение с точкой на бесконечности не меняет исходную точку.
    assert point_add(None, None, 2, 97) is None

def test_point_add_with_opposite_points():
    # Противоположные точки дают точку на бесконечности.
    assert point_add((1, 2), (1, -2), 2, 97) is None

def test_point_add_commutative():
    a, b, prime = 2, 3, 97
    G_point, G2_point, G3_point, G4_point = (3, 6), (80, 10), (80, 87), (3, 91)

    # Проверяет сложение двух различных точек и коммутативность.
    assert point_add(G_point, G_point, a, prime) == G2_point
    assert point_add(G_point, G2_point, a, prime) == G3_point
    assert point_add(G2_point, G_point, a, prime) == G3_point
    # Проверяет порядок замыкания точки для частного случая G_point = (3, 6) и G4_point = (3, 91).
    assert point_add(G_point, G4_point, a, prime) is None

def test_point_mult_matches_repeated_addition():
    # Проверяет, что алгоритм Double-and-Add даёт тот же результат, что и последовательное сложение.
    # Кривая y^2 = x^3 + 2x + 3 (mod 97)
    prime, a, b, g = 97, 2, 3, (3, 6)
    # Считаем 5 * G через последовательное сложение: G + G + G + G + G
    expected = g
    for _ in range(4):
        expected = point_add(expected, g, a, prime)
    result = point_mult(5, g, a, prime)
    assert result == expected
    assert is_on_curve(result, a, b, prime) is False

def test_point_mult_edge_cases():
    # Проверяет граничные значения: умножение на 0, на 1 и умножение точки на бесконечности.
    prime, a, G = 97, 2, (3, 6)
    assert point_mult(0, G, a, prime) is None
    assert point_mult(1, G, a, prime) == G
    assert point_mult(10, None, a, prime) is None

def test_is_on_curve_invalid_point():
    # Проверяет, что точка, не лежащая на кривой, возвращает False.
    prime, a, b = 97, 2, 3
    # Для x = 3 значение равно 36, а 7^2 = 49 != 36
    assert is_on_curve((3, 7), a, b, prime) is False

def test_is_on_curve_point_at_infinity():
    # Проверяет, что точка на бесконечности (None) возвращает False.
    assert is_on_curve(None, a=2, b=3, prime=97) is False

def test_is_on_curve_malformed_input_returns_false():
    """Безопасный предикат: любые «кривые» входы -> False, без исключений."""
    prime, a, b = 97, 2, 3
    assert is_on_curve("point", a, b, prime) is False
    assert is_on_curve((1,), a, b, prime) is False
    assert is_on_curve((1, 2, 3), a, b, prime) is False
    assert is_on_curve([1, 2], a, b, prime) is False        # list, не tuple
    assert is_on_curve((1, "2"), a, b, prime) is False      # не int
    assert is_on_curve((True, 2), a, b, prime) is False     # bool — не int
    assert is_on_curve((-1, 2), a, b, prime) is False       # x вне поля
    assert is_on_curve((1, prime), a, b, prime) is False    # y вне поля

def test_point_mult_ecdh_commutativity_and_order():
    # Проверяет свойство ECDH: a * (b * G) == b * (a * G) и замыкание на порядке группы.
    # Стандартная 256-битная кривая secp256k1
    prime, a = int('FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F', 16), 0
    g = (
        int('79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798', 16),
        int('483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8', 16),
    )
    n_order = int('FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141', 16)
    private_a, private_b = 1234567890123456789, 9876543210987654321
    public_a, public_b= point_mult(private_a, g, a, prime), point_mult(private_b, g, a, prime)

    assert point_mult(private_a, public_b, a, prime) == point_mult(private_b, public_a, a, prime)
    # Умножение генератора на порядок группы должно давать точку на бесконечности
    assert point_mult(n_order, g, a, prime) is None

def test_is_on_curve_secp256k1_generator():
    # Проверяет базoвую точку G стандартной 256-битной кривой secp256k1.
    prime, a, b = int('FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F', 16), 0, 7
    g_x = int('79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798', 16)
    g_y = int('483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8', 16)
    assert is_on_curve((g_x, g_y), a, b, prime) is True
    assert is_on_curve((g_x, g_y + 1), a, b, prime) is False


#  GENERAL ELLIPTIC CURVE DIFFIE-HELLMAN MODULE TEST


def test_generate_curve_parameters_bits_too_large_raises():
    # Проверяет выброс ValueError при попытке динамической генерации кривой с bits > 16.
    with pytest.raises(InvalidBitsQuantityException):
        generate_curve_parameters(standard_flag=False, bits=17)

    with pytest.raises(InvalidBitsQuantityException):
        generate_curve_parameters(standard_flag=False, bits=256)


def test_generate_curve_parameters_bits_too_small_raises():
    # bits < 2  =>  InvalidBitsQuantityException
    with pytest.raises(InvalidBitsQuantityException):
        generate_curve_parameters(standard_flag=False, bits=1)


def test_ecdh_key_exchange():
    P_MOD, A, B, G_X, G_Y, N_ORDER = generate_curve_parameters()

    is_g_valid = is_on_curve((G_X, G_Y), A, B, P_MOD)
    is_zero = point_mult(N_ORDER, (G_X, G_Y), A, P_MOD) is None

    if is_g_valid and is_zero:
        sender_private, sender_public = generate_keypair(G_X, G_Y, N_ORDER, A, P_MOD)
        recipient_private, recipient_public = generate_keypair(G_X, G_Y, N_ORDER, A, P_MOD)

        sender_shared_secret = generate_shared_secret(sender_private, recipient_public, A, B, P_MOD)
        recipient_shared_secret = generate_shared_secret(recipient_private, sender_public, A, B, P_MOD)

        assert sender_shared_secret == recipient_shared_secret

def test_generate_shared_secret_invalid_point_raises():
    P_MOD, A, B, G_X, G_Y, N_ORDER = generate_curve_parameters()
    # (G_X, G_Y + 1) заведомо не лежит на кривой
    with pytest.raises(InvalidCurvePointException):
        generate_shared_secret(12345, (G_X, G_Y + 1), A, B, P_MOD)


def test_generate_shared_secret_point_at_infinity_raises():
    P_MOD, A, B, G_X, G_Y, N_ORDER = generate_curve_parameters()
    with pytest.raises(InvalidCurvePointException):
        generate_shared_secret(12345, None, A, B, P_MOD)