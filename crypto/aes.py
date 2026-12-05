#Следующие четыре функции - функции получения констант MDS
def MDS_get():
    #Стандартная матрица для AES
    return [ [0x02, 0x03, 0x01, 0x01], [0x01, 0x02, 0x03, 0x01], [0x01, 0x01, 0x02, 0x03], [0x03, 0x01, 0x01, 0x02] ]

def inv_MDS_get():
    #Стандартная обратная MDS
    return [ [0x0E, 0x0B, 0x0D, 0x09], [0x09, 0x0E, 0x0B, 0x0D], [0x0D, 0x09, 0x0E, 0x0B], [0x0B, 0x0D, 0x09, 0x0E] ]

#Следующие три функции - функции, обслуживающие математики поля Галуа
def affine_transformation(b): #Функция афинного преобразования, нужна для получения S_Box
    c = 0x63
    n_b = 0
    for i in range(8):
        bit = (((b >> i) & 1) ^ ((b >> ((i + 4) % 8)) & 1) ^ ((b >> ((i + 5) % 8)) & 1) ^ ((b >> ((i + 6) % 8)) & 1) ^ ((b >> ((i + 7) % 8)) & 1) ^ ((c >> i) & 1))
        n_b |= (bit << i)
    return n_b

def GF_multiply(a,b):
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

def GF2_inverse(x):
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

def Box_get(): #Функция получения констант S_Box
    S_Box = [0] * 256
    for i in range(256):
        S_Box[i] = affine_transformation(GF2_inverse(i))
    return S_Box

def inv_S_Box_get(S_Box): #Функция получения обратного массива констант inv_S_Box
    ans = [0] * 256
    for i in range(len(S_Box)):
        ans[S_Box[i]] = i
    return ans

def Rcon_get(i): #Функция получения констант Rcon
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

#Следующие три функции - служебные для функции расширения ключа
def Rot_Word(word): #Смещение байтов внутри слова
    return [word[1], word[2], word[3], word[0]]

def Sub_Word(word, S_Box): #Замена байтов слова на байты из констант S_Box
    return [S_Box[word[0]], S_Box[word[1]], S_Box[word[2]], S_Box[word[3]]]

def XoR_words(w1, w2, w3=None): #Операция XoR над байтами двух и (опционально) тех слов
    if w3 is None:
        return [b1 ^ b2 for b1, b2 in zip(w1, w2)]
    return [b1 ^ b2 ^ b3 for b1, b2, b3 in zip(w1, w2, w3)]
    
def Key_Expansion(key, S_Box): #Функция расширения ключа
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

#Следующие четыре функции служебные для encrypt_AES и decode_AES
def Add_Round_Key(a, b): #Добавление раундового ключа шифрования
    for i in range(4):
        for j in range(4):
            a[j][i] ^= b[i][j]
    return a

def Sub_Bytes(a, S_Box): #Замена байт на байты из констант S_Box
    for i in range(4):
        for j in range(4):
            a[j][i] = S_Box[a[j][i]]
    return a
        
def Shift_Rows(a, mode=None): #Смещение байт
    res = [[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]]
    for i in range(4):
        for j in range(4):
            if mode == 'inv':
                # Обратный циклический сдвиг вправо для дешифрования
                res[i][(j + i) % 4] = a[i][j]
            else:
                # Прямой циклический сдвиг влево для шифрования
                res[i][(j - i) % 4] = a[i][j]
    return res
    
def Mix_Columns(a, MDS): #Функция перемешивания байтов матрицы a[] по столбцам
    res = [[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]]
    for c in range(4):
        for r in range(4):
            element_sum = 0
            for k in range(4):
                element_sum ^= GF_multiply(MDS[r][k], a[k][c])
            res[r][c] = element_sum
    return res
    
def encrypt_AES(message, key): #Функция шифрования AES_256 с классическим Hex-выводом
    #Получение констант и введение переменных
    S_Box = Box_get()
    MDS = MDS_get()
    cipher_hex = ''
    #Обработка и расширение ключа
    key_o = [ord(c) for c in key]
    W = Key_Expansion(key_o, S_Box)
    #Кодируем сообщение с помощью utf-8
    b = list(message)
    #Введение безопасного дополнения
    padding_len = 16 - (len(b)%16)
    b.extend([padding_len]*padding_len)
    
    #Обрабатываем блоки по 128 символов
    for i in range(len(b)//16):
        block = b[i*16:(i+1)*16]
        #Собираем матрицу a[] 4*4
        a = [[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]]
        t = 0
        for c in range(4):
            for r in range(4):
                a[r][c] = block[t]
                t += 1
        #Обработка матрицы a[]
            
        #Начальный раунд
        a = Add_Round_Key(a, W[0:4])
        #Стандартные раунды с 1 по 13
        for q in range(1, 14):
            a = Sub_Bytes(a, S_Box)
            a = Shift_Rows(a)
            a = Mix_Columns(a, MDS)
            a = Add_Round_Key(a, W[q*4:(q+1)*4])
        #Финальный раунд
        a = Sub_Bytes(a, S_Box)
        a = Shift_Rows(a)
        a = Add_Round_Key(a, W[56:60])
            
        #Добавляем к финальной строке шифра нашу матрицу a[] в Hex-виде
        for c in range(4):
            for r in range(4):
                cipher_hex += f'{a[r][c]:02x}'
    return cipher_hex.encode('utf-8')

def decode_AES(cipther_hex, key): #Функция расшифровки AES-256
    cipther_hex = cipther_hex.decode('utf-8')
    #Получения констант и введение переменных
    S_Box = Box_get()
    inv_S_Box = inv_S_Box_get(S_Box)
    inv_MDS = inv_MDS_get()
    code = []
    #Обработка и расширение ключа
    key_o = [ord(c) for c in key]
    W = Key_Expansion(key_o, S_Box)
    #Обработка сообщения и сборка матрицы a[] 4*4
    for i in range(len(cipther_hex)//32):
        a = [[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]]
        block = cipther_hex[i*32:(i+1)*32]
        block_f = [int(block[j*2:(j+1)*2], 16) for j in range(len(block)//2)]
        t = 0
        for c in range(4):
            for r in range(4):
                a[r][c] = block_f[t]
                t += 1
        #Обрабока матрицы a[]
        
        #Начальный раунд
        a = Add_Round_Key(a, W[56:60])
        #Стандартные раунды с 1 по 13
        for q in range(13,0, -1):
            a = Shift_Rows(a, 'inv')
            a = Sub_Bytes(a, inv_S_Box)
            a = Add_Round_Key(a, W[q*4:(q+1)*4])
            a = Mix_Columns(a, inv_MDS)
        #Финальный раунд
        a = Shift_Rows(a, 'inv')
        a = Sub_Bytes(a, inv_S_Box)
        a = Add_Round_Key(a, W[0:4])
        #Добавление расшифрованной матрицы а[] в единый массив
        for c in range(4):
            for r in range(4):
                code.append(a[r][c])
    #Убираем безопасное дополнение
    padding_len = code[-1]
    if 0 < padding_len <= 16: 
        if all(x == padding_len for x in code[len(code)-padding_len:len(code)]):
            code = code[:len(code)-padding_len]
    #Раскодируем и выводим текст
    byte = bytes(code)     
    return byte