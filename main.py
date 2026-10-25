import os

# Словник для консольного рендеру (фіксує проблему "поплившої" сітки)
TILES_CONSOLE = {
    "#": "██",       # Надійний подвійний блок замість емодзі-стіни
    ".": "  ",       # Рівно два пробіли для ідеальної ширини
    "@": "😎",
    "K": "🗝️ ",
    "D": "🔒",
    "E": "🏁",
    "X": "☠️ "       # Пастка
}

# Демонстрація global (Область видимості)
TOTAL_STEPS = 0  

def main():
    global TOTAL_STEPS
    
    # Демонстрація базових типів (float, bool, NoneType)
    score_multiplier = 1.5 
    is_playing = True
    has_key = False
    last_action = None 
    
    # Стан гри (Рівень із txt-файла + Стан гри як дані)
    board = []
    player_x, player_y = 0, 0

    # Завантажуємо рівень з файлу
    try:
        with open("level1.txt", "r", encoding="utf-8") as f:
            for y, line in enumerate(f.readlines()):
                row = list(line.strip())
                # Знаходимо стартову позицію гравця
                if "@" in row:
                    player_x = row.index("@")
                    player_y = y
                    row[player_x] = "." # Затираємо гравця на самій карті звичайною підлогою
                board.append(row)
    except FileNotFoundError:
        print("Помилка: Файл level1.txt не знайдено!")
        return

    # 1. Вкладена функція (Функції)
    def print_board():
        # Очищення консолі перед кожним кадром
        os.system('cls' if os.name == 'nt' else 'clear')
        print(f"--- Кроків: {TOTAL_STEPS} | Ключ: {'Є' if has_key else 'Немає'} ---")
        
        # Демонстрація функцій len(), циклів for та генератора range
        for y in range(len(board)):
            row_str = ""
            for x in range(len(board[y])):
                if x == player_x and y == player_y:
                    row_str += TILES_CONSOLE["@"]
                else:
                    cell = board[y][x]
                    row_str += TILES_CONSOLE.get(cell, "??")
            print(row_str)

    # 2. Функція з positional-only параметром '/' 
    def get_input(prompt_msg: str, /) -> str:

        while True:
            move = input(prompt_msg).upper()

            if move == "W" or move == "A" or move == "S" or move == "D" or move == "Q":
                return move
            else:
                print("Помилка! Тільки W, A, S, D або Q.")

                continue 

    # 3. Функція з необов'язковим параметром keyword arg 
    def try_move(dx: int, dy: int, step_size: int = 1) -> None:
        # Демонстрація nonlocal (Область видимості)
        nonlocal player_x, player_y, has_key, is_playing 
        global TOTAL_STEPS
        
        # Демонстрація lambda 
        calc_pos = lambda p, d, s: p + d * s
        
        new_x = calc_pos(player_x, dx, step_size)
        new_y = calc_pos(player_y, dy, step_size)
        
        if not (0 <= new_y < len(board) and 0 <= new_x < len(board[0])):
            return
            
        cell = board[new_y][new_x]
        

        if cell == "#":
            return # Уперлися в стіну
        elif cell == "D":
            if has_key:
                board[new_y][new_x] = "." # Відкриваємо двері
            else:
                input("Двері зачинено! Знайди ключ 'K'. (Натисни Enter)")
                return
                
        # Робимо крок
        player_x, player_y = new_x, new_y
        TOTAL_STEPS += 1
        
        # Перевірка клітинки ПІСЛЯ кроку (виграш/програш/приз)
        current = board[player_y][player_x]
        if current == "K":
            has_key = True
            board[player_y][player_x] = "."
            input("Ти підібрав ключ! (Натисни Enter)")
        elif current == "E":
            # Демонстрація вбудованої функції int()
            print(f"Перемога! Твої бали: {int(TOTAL_STEPS * score_multiplier)}")
            is_playing = False
        elif current == "X":
            print("Пастка! Ти програв 💀")
            is_playing = False

    # ІГРОВИЙ ЦИКЛ 
    while is_playing:
        print_board()
        action = get_input("Куди йдемо? (W/A/S/D) або Q: ")
        
        if action == "W": try_move(0, -1)
        elif action == "S": try_move(0, 1)
        elif action == "A": try_move(-1, 0)
        elif action == "D": try_move(1, 0)
        elif action == "Q":
            print("Вихід з гри...")

            break 
    else:

        print("Ігровий цикл завершено.")
        
    # Демонстрація функції sum
    empty_cells = sum(row.count(".") for row in board)
    print(f"На карті залишилось вільних клітинок підлоги: {empty_cells}")

# Точка входу
if __name__ == "__main__":
    main()