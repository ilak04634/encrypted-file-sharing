# Следующие четыре функции - функции получения констант MDS
def MDS_get() -> list[list[int]]:
    '''
    Функция выводит стандартную матрицу MDS-константу 4*4

    :return: MDS матрица, представляющая собой двумерный список
    :rtype: list
    '''
    return [ [0x02, 0x03, 0x01, 0x01], [0x01, 0x02, 0x03, 0x01], [0x01, 0x01, 0x02, 0x03], [0x03, 0x01, 0x01, 0x02] ]

def inv_MDS_get() -> list[list[int]]:
    '''
    Функция выводит стандартную обратную матрицу MDS-константу 4*4

    :return: MDS матрица(обратная), представляющая собой двумерный список
    :rtype: list
    '''
    return [ [0x0E, 0x0B, 0x0D, 0x09], [0x09, 0x0E, 0x0B, 0x0D], [0x0D, 0x09, 0x0E, 0x0B], [0x0B, 0x0D, 0x09, 0x0E] ]

# Следующие три функции - функции, обслуживающие математики поля Галуа
def affine_transformation(b: int) -> int: # Функция афинного преобразования, нужна для получения S_Box
    '''
    Функция выполняет аффинное преобразование байта в поле Галуа GF(2^8)

    :param b: Входной байт(целое число от 0 до 255)
    :type b: int
    :return: Преобразованный байт (целое число от 0 до 255)
    :rtype: int
    '''
    c = 0x63
    n_b = 0
    for i in range(8):
        bit = (((b >> i) & 1) ^ ((b >> ((i + 4) % 8)) & 1) ^ ((b >> ((i + 5) % 8)) & 1) ^ ((b >> ((i + 6) % 8)) & 1) ^ ((b >> ((i + 7) % 8)) & 1) ^ ((c >> i) & 1))
        n_b |= (bit << i)
    return n_b

def GF_multiply(a: int, b: int) -> int:
    '''
    Выполняет умножение двух байтов в поле Галуа GF(2^8)

    :param a: Первый множитель (целое число от 0 до 255)
    :type a: int
    :param b: Второй множитель (целое число от 0 до 255)
    :type b: int
    :return: Байт, получившийся после умножения (целое число от 0 до 255)
    :rtype: int
    '''
    p = 0
    for u in range(8):
        if b & 1:
            p = p ^ a
        bit_set = a & 0x80
        a = (a << 1) & 0xFF
        if bit_set:
            a = a ^ 0x1B
        b >>= 1
    return p

def GF2_inverse(x: int) -> int:
    '''
    Находит обратный элемент для байта в поле Галуа GF(2^8)

    :param x: Исходный байт (целое число от 0 до 255)
    :type x: int
    :return: Обратный байт (целое число от 0 до 255)
    :rtype: int
    '''
    if x == 0:
        return 0
    result = 1
    base = x
    power = 254
    while power > 0:
        if power & 1:
            result = GF_multiply(result, base)
        base = GF_multiply(base, base)
        power >>= 1
    return result

def Box_get() -> list[int]:
    '''
    Генерация таблицы-константы S-Box (список из 256 байт)

    :return: Список из 256 целых чисел
    :rtype: list
    '''
    S_Box = [0] * 256
    for i in range(256):
        S_Box[i] = affine_transformation(GF2_inverse(i))
    return S_Box

def inv_S_Box_get(S_Box: list[int]) -> list[int]:
    '''
    Генерация обратной таблицы-константы S-Box (список из 256 байт)

    :param S_Box: Изначальная таблица S-Box
    :type S_Box: list
    :return: Список из 256 целых чисел
    :rtype: list
    '''
    ans = [0] * 256
    for i in range(len(S_Box)):
        ans[S_Box[i]] = i
    return ans

def Rcon_get(i: int) -> list[int]:
    '''
    Вычисляет раундовую константу Rcon для заданного шага расширения ключа

    :param i: Номер раунда при расширении ключа
    :type i: int
    :return: Слово из четырех байтов формата [rc, 0, 0, 0]
    :rtype: list
    '''
    if not isinstance(i, int):
        raise TypeError('В функцию получения Rcon константы пришел параметр i неверного типа (передайте int)')

    if i == 0:
        rc = 0
    else:
        rc = 1
        for u in range(1,i):
            if rc & 0x80:
                rc = ((rc << 1) ^ 0x1B) & 0xFF
            else:
                rc = (rc << 1) & 0xFF
    return [rc, 0, 0, 0]

# Следующие три функции - служебные для функции расширения ключа
def Rot_Word(word: list[int]) -> list[int]:
    '''
    Выполняет циклический сдвиг байтов слова влево

    :param word: Список из четырех байтов
    :type word: list
    :return: Сдвинутый список из четырех байтов
    :rtype: list
    '''
    return [word[1], word[2], word[3], word[0]]

def Sub_Word(word: list[int], S_Box: list[int]) -> list[int]:
    '''
    Заменяет каждый из четырех байтов слова на соответсвутющее значение из таблицы S-Box

    :param word: Список из четырех байтов (слово), байты которого и будут заменяться
    :type word: list
    :param S_Box: Таблица подстановок S_Box
    :type S_Box: list
    :return: Список из четырех преобразованных байт
    :rtype: list
    '''
    return [S_Box[word[0]], S_Box[word[1]], S_Box[word[2]], S_Box[word[3]]]

def XoR_words(w1: list[int], w2: list[int], w3: list[int] | None = None) -> list[int]:
    '''
    Выполняет побайтовую операцию XOR над двумя или тремя четырехбайтовыми словами

    :param w1: Первое 4-байтовое слово
    :type w1: list
    :param w2: Второе 4-байтовое слово
    :type w2: list
    :param w3: Третье, опциональное 4-байтовое слово
    :type w3: list
    :return: Результат побайтового XOR
    :rtype: list
    '''
    if w3 is None:
        return [b1 ^ b2 for b1, b2 in zip(w1, w2)]
    return [b1 ^ b2 ^ b3 for b1, b2, b3 in zip(w1, w2, w3)]
    
def Key_Expansion(key: list[int], S_Box: list[int]) -> list[list[int]]:
    '''
    Расширяет 32-байтовый ключ до 60 раундовых слов

    :param key: Список из 32 целых чисел
    :type key: list
    :param S_Box: Таблица подстановок S_Box
    :type S_Box: list
    :return: Список из 60 слов (кажое слово - список из четырех байтов)
    :rtype: list
    '''
    W = [0]*60
    for i in range(8):
        W[i] = list(key[i*4:(i+1)*4])
    
    for i in range(8,60):
        if i % 8 == 0:
            W[i] = XoR_words(W[i-8], Sub_Word(Rot_Word(W[i-1]), S_Box), Rcon_get(i//8))
        elif i % 4 == 0 and i % 8 != 0:
            W[i] = XoR_words(W[i-8], Sub_Word(W[i-1], S_Box))
        else:
            W[i] = XoR_words(W[i-1], W[i-8])

    return W

# Следующие четыре функции служебные для encrypt_AES и decode_AES
def Add_Round_Key(a: list[list[int]], b: list[list[int]]) -> list[list[int]]:
    '''
    Функция накладывает раундовый ключ на матрицу состояния с помощью операции XOR

    :param a: Матрица состояния 4x4
    :type a: list
    :param b: Фрагмент расширенного ключа (4 слова)
    :type b: list
    :return: Обновленная матрица состояния 4x4
    :rtype: list
    '''
    for i in range(4):
        for j in range(4):
            a[j][i] ^= b[i][j]
    return a

def Sub_Bytes(a: list[list[int]], S_Box: list[int]) -> list[list[int]]:
    '''
    Выполняет замену каждого байта матрицы состояния по таблице подстановок S_Box

    :param a: Матрица состояния
    :type a: list
    :param S_Box: Прямая (при шифровании) и обратная (при расшифровке) константа S_Box
    :type S_Box: list
    :return: Обновленная матрица состояния
    :rtype: list
    '''
    for i in range(4):
        for j in range(4):
            a[j][i] = S_Box[a[j][i]]
    return a
        
def Shift_Rows(a: list[list[int]], mode: str | None = None) -> list[list[int]]:
    '''
    Выполняет циклический сдвиг матрицы состояния

    :param a: Матрица состояния
    :type a: list
    :param mode: Параметр, отвечающий за режим работы функции (значение mode = 'inv' при расшифровке - сдвиг вправо)
    :type mode: str
    :return: Новая матрица состояния
    :rtype: list
    '''
    res = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
    for i in range(4):
        for j in range(4):
            if mode == 'inv':
                # Обратный циклический сдвиг вправо для дешифрования
                res[i][(j + i) % 4] = a[i][j]
            else:
                # Прямой циклический сдвиг влево для шифрования
                res[i][(j - i) % 4] = a[i][j]
    return res
    
def Mix_Columns(a: list[list[int]], MDS: list[list[int]]) -> list[list[int]]:
    '''
    Перемешивает данные внутри столбцов матрицы путем умножения (в поле Галуа) на матрицу MDS

    :param a: Матрица состояния
    :type a: list
    :param MDS: Прямая или обратная матрица MDS
    :type MDS: list
    :return: Новая матрица состояния
    :rtype: list
    '''
    res = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
    for c in range(4):
        for r in range(4):
            element_sum = 0
            for k in range(4):
                element_sum ^= GF_multiply(MDS[r][k], a[k][c])
            res[r][c] = element_sum
    return res
    
def encrypt_AES(message: bytes, key: str) -> bytes:
    '''
    Основная функция шифрования AES-256. Выполняет раунды шифрования над 128-битными блоками данных

    :param message: Исходные данные для шифрования в виде объекта bytes
    :type message: bytes
    :param key: Строковый ключ шифрования длинной 32 символа
    :type key: str
    :return: Зашифрованное сообщение в формате Hex-строки, закодированной в bytes
    :rtype: bytes
    '''
    # Проверка на тип входных данных
    if not isinstance(message, bytes):
        raise TypeError('Аргумент "message" должен быть типа bytes')
    if not isinstance(key, str):
        raise TypeError('Аргумент "key" должен быть типа str')
    if not len(key) == 32:
        raise ValueError('Длина ключа должна быть ровно 32 байта')

    # Получение констант и введение переменных
    S_Box = Box_get()
    MDS = MDS_get()
    cipher_hex = ''
    # Обработка и расширение ключа
    key_o = [ord(c) for c in key]
    W = Key_Expansion(key_o, S_Box)
    b = list(message)
    # Введение безопасного дополнения
    padding_len = 16 - (len(b)%16)
    b.extend([padding_len]*padding_len)
    
    # Обрабатываем блоки по 128 символов
    for i in range(len(b)//16):
        block = b[i*16:(i+1)*16]
        # Собираем матрицу a[] 4*4
        a = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
        t = 0
        for c in range(4):
            for r in range(4):
                a[r][c] = block[t]
                t += 1
        # Обработка матрицы a[]
            
        # Начальный раунд
        a = Add_Round_Key(a, W[0:4])
        # Стандартные раунды с 1 по 13
        for q in range(1, 14):
            a = Sub_Bytes(a, S_Box)
            a = Shift_Rows(a)
            a = Mix_Columns(a, MDS)
            a = Add_Round_Key(a, W[q*4:(q+1)*4])
        # Финальный раунд
        a = Sub_Bytes(a, S_Box)
        a = Shift_Rows(a)
        a = Add_Round_Key(a, W[56:60])
            
        # Добавляем к финальной строке шифра нашу матрицу a[] в Hex-виде
        for c in range(4):
            for r in range(4):
                cipher_hex += f'{a[r][c]:02x}'
    return cipher_hex.encode('utf-8')

def decode_AES(cipther_hex: bytes, key: str) -> bytes:
    '''
    Основная функция расшифровки AES-256

    :param cipther_hex: Зашифрованное сообщение в формате Hex-строки, закодированной в тип bytes
    :type cipther_hex: bytes
    :param key: Изначальный, нерасширенный ключ - строка длинной 32 символа
    :type key: str
    :return: Расшифрованное сообщение и выводит в виде bytes
    :rtype: bytes
    '''
    # Проверка на тип входных данных
    if not isinstance(cipther_hex, bytes):
        raise TypeError('Аргумент "cipther_hex" должен быть типа bytes')
    if not isinstance(key, str):
        raise TypeError('Аргумент "key" должен быть типа str')
    if not len(key) == 32:
        raise ValueError('Длина ключа должна быть ровно 32 байта')

    cipther_hex = cipther_hex.decode('utf-8')
    # Получения констант и введение переменных
    S_Box = Box_get()
    inv_S_Box = inv_S_Box_get(S_Box)
    inv_MDS = inv_MDS_get()
    code = []
    # Обработка и расширение ключа
    key_o = [ord(c) for c in key]
    W = Key_Expansion(key_o, S_Box)
    # Обработка сообщения и сборка матрицы a[] 4*4
    for i in range(len(cipther_hex)//32):
        a = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
        block = cipther_hex[i*32:(i+1)*32]
        block_f = [int(block[j*2:(j+1)*2], 16) for j in range(len(block)//2)]
        t = 0
        for c in range(4):
            for r in range(4):
                a[r][c] = block_f[t]
                t += 1
        # Обрабока матрицы a[]
        
        # Начальный раунд
        a = Add_Round_Key(a, W[56:60])
        # Стандартные раунды с 1 по 13
        for q in range(13, 0, -1):
            a = Shift_Rows(a, 'inv')
            a = Sub_Bytes(a, inv_S_Box)
            a = Add_Round_Key(a, W[q*4:(q+1)*4])
            a = Mix_Columns(a, inv_MDS)
        # Финальный раунд
        a = Shift_Rows(a, 'inv')
        a = Sub_Bytes(a, inv_S_Box)
        a = Add_Round_Key(a, W[0:4])
        # Добавление расшифрованной матрицы а[] в единый массив
        for c in range(4):
            for r in range(4):
                code.append(a[r][c])
    # Убираем безопасное дополнение
    padding_len = code[-1]
    if 0 < padding_len <= 16: 
        if all(x == padding_len for x in code[len(code)-padding_len:len(code)]):
            code = code[:len(code)-padding_len]
    # Возвращаем bytes
    byte = bytes(code)     
    return byte