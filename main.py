# Демонстрация global (Область видимости)
TOTAL_STEPS = 0  

def main():
    global TOTAL_STEPS
    
    # Демонстрация базовых типов: float, bool
    score_multiplier = 1.5 
    is_playing = True
    has_key = False
    
    # Демонстрация NoneType (исправлена ошибка линтера Pylance)
    last_action = None 
    
    # Внутреннее поле теперь на ASCII, чтобы избежать проблем с кодировкой
    # # - стена, . - пусто, K - ключ, D - дверь, E - выход, X - ловушка
    board = [
        list("#######"),
        list("#..K#E#"),
        list("###.#D#"),
        list("#X....#"),
        list("#######")
    ]
    
    # Координаты игрока (int)
    player_x, player_y = 1, 1

    # 1. Вложенная функция (Функции)
    def print_board():
        print(f"\n--- Шагов: {TOTAL_STEPS} ---")
        # Демонстрация встроенной функции len(), циклов for и генератора range
        for y in range(len(board)):
            row_str = ""
            for x in range(len(board[y])):
                if x == player_x and y == player_y:
                    row_str += "@@" # Игрок
                else:
                    # Двойные символы делают сетку идеально квадратной
                    cell = board[y][x]
                    if cell == "#": row_str += "##"
                    elif cell == ".": row_str += "  "
                    elif cell == "K": row_str += "K "
                    elif cell == "D": row_str += "[]"
                    elif cell == "E": row_str += "->"
                    elif cell == "X": row_str += "XX"
            print(row_str)

    # 2. Функция с positional-only параметром '/' (Функции)
    def get_input(prompt_msg: str, /) -> str:
        # Демонстрация цикла while
        while True:
            move = input(prompt_msg).upper()
            # Демонстрация логического or
            if move == "W" or move == "A" or move == "S" or move == "D" or move == "Q":
                return move
            else:
                print("Ошибка! Только W, A, S, D или Q.")
                # Демонстрация continue
                continue 

    # 3. Функция с необязательным параметром keyword arg (Функции)
    def try_move(dx: int, dy: int, step_size: int = 1) -> None:
        # Демонстрация nonlocal (Область видимости)
        nonlocal player_x, player_y, has_key, is_playing 
        global TOTAL_STEPS
        
        # Демонстрация lambda (Функции)
        calc_pos = lambda p, d, s: p + d * s
        
        new_x = calc_pos(player_x, dx, step_size)
        new_y = calc_pos(player_y, dy, step_size)
        
        # Демонстрация выражения a < b < c, логического not и and (Условные команды)
        if not (0 <= new_y < len(board) and 0 <= new_x < len(board[0])):
            return
            
        cell = board[new_y][new_x]
        
        # Демонстрация if, elif, else
        if cell == "#":
            return # Уперлись в стену
        elif cell == "D":
            if has_key:
                board[new_y][new_x] = "." # Открываем дверь
            else:
                print("Дверь заперта! Найди ключ 'K'.")
                return
                
        # Делаем шаг
        player_x, player_y = new_x, new_y
        TOTAL_STEPS += 1
        
        # Проверка клетки ПОСЛЕ шага
        current = board[player_y][player_x]
        if current == "K":
            has_key = True
            board[player_y][player_x] = "."
            print("Ты подобрал ключ!")
        elif current == "E":
            print(f"Победа! Твои очки: {int(TOTAL_STEPS * score_multiplier)}")
            is_playing = False
        elif current == "X":
            print("Ловушка! Ты проиграл 💀")
            is_playing = False

    # ИГРОВОЙ ЦИКЛ (Обязательное задание 5)
    while is_playing:
        print_board()
        action = get_input("Куда идем? (W/A/S/D) или Q для выхода: ")
        
        if action == "W": try_move(0, -1)
        elif action == "S": try_move(0, 1)
        elif action == "A": try_move(-1, 0)
        elif action == "D": try_move(1, 0)
        elif action == "Q":
            print("Выход из игры...")
            # Демонстрация break
            break 
    else:
        # Демонстрация else для цикла (сработает при победе/проигрыше)
        print("Игровой цикл завершен по правилам.")
        
    # Демонстрация еще одной встроенной функции (sum)
    empty_cells = sum(row.count(".") for row in board)
    print(f"На поле осталось свободных клеток: {empty_cells}")

if __name__ == "__main__":
    main()