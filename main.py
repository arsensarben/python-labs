# Демонстрация global (Область видимости)
TOTAL_STEPS = 0  

def main():
    global TOTAL_STEPS
    
    # Демонстрація базових типов: float, bool
    score_multiplier = 1.5 
    is_playing = True
    has_key = False
    
    # Демонстрація NoneType 
    last_action = None 
    
    # # - стіна, . - пусто, K - ключ, D - двері, E - вихід, X - ловушка
    board = [
        list("#######"),
        list("#..K#E#"),
        list("###.#D#"),
        list("#X....#"),
        list("#######")
    ]
    
    # Координати гравця (int)
    player_x, player_y = 1, 1

    # 1. Вложена функція
    def print_board():
        print(f"\n--- Кроків: {TOTAL_STEPS} ---")
        # Демонстрація вложеній функції len(), циклів for и генератора range
        for y in range(len(board)):
            row_str = ""
            for x in range(len(board[y])):
                if x == player_x and y == player_y:
                    row_str += "@@" # Гравець
                else:
                    # Двійні символи роблять сітку ідеально квадратною
                    cell = board[y][x]
                    if cell == "#": row_str += "##"
                    elif cell == ".": row_str += "  "
                    elif cell == "K": row_str += "K "
                    elif cell == "D": row_str += "[]"
                    elif cell == "E": row_str += "->"
                    elif cell == "X": row_str += "XX"
            print(row_str)

    # 2. Функція с positional-only параметром '/' 
    def get_input(prompt_msg: str, /) -> str:
        while True:
            move = input(prompt_msg).upper()
            if move == "W" or move == "A" or move == "S" or move == "D" or move == "Q":
                return move
            else:
                print("Помилка! Тільки W, A, S, D або Q.")
                continue 

    # 3. Функція с необов'язковим параметром keyword arg 
    def try_move(dx: int, dy: int, step_size: int = 1) -> None:
        nonlocal player_x, player_y, has_key, is_playing 
        global TOTAL_STEPS
        
        calc_pos = lambda p, d, s: p + d * s
        
        new_x = calc_pos(player_x, dx, step_size)
        new_y = calc_pos(player_y, dy, step_size)
        
        if not (0 <= new_y < len(board) and 0 <= new_x < len(board[0])):
            return
            
        cell = board[new_y][new_x]
        
        if cell == "#":
            return # Уперлись в стіну
        elif cell == "D":
            if has_key:
                board[new_y][new_x] = "." # Відкриваємо двері
            else:
                print("Двері заперті! Знайди ключ 'K'.")
                return
                
        # Робимо крок
        player_x, player_y = new_x, new_y
        TOTAL_STEPS += 1
        
        # Перевіряємо клітинку ПОСЛЕ кроку
        current = board[player_y][player_x]
        if current == "K":
            has_key = True
            board[player_y][player_x] = "."
            print("Ти підібрав ключ!")
        elif current == "E":
            print(f"Перемога! Твои очки: {int(TOTAL_STEPS * score_multiplier)}")
            is_playing = False
        elif current == "X":
            print("Ловушка! Ти проиграв 💀")
            is_playing = False

    # ІГРОВИЙ ЦИКЛ 
    while is_playing:
        print_board()
        action = get_input("Куди ідемо? (W/A/S/D) или Q для вихіда: ")
        
        if action == "W": try_move(0, -1)
        elif action == "S": try_move(0, 1)
        elif action == "A": try_move(-1, 0)
        elif action == "D": try_move(1, 0)
        elif action == "Q":
            print("Вихід з гри...")
            # Демонстрація break
            break 
    else:
        print("Ігровий цикл закінчився по правилам.")
        
    # Демонстрація вбудованої функції sum
    empty_cells = sum(row.count(".") for row in board)
    print(f"На полі залишилось вільних клітинок: {empty_cells}")

if __name__ == "__main__":
    main()