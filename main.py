import os
import pickle
from collections import deque
from datetime import datetime

LEVEL_FILES = ["level1.txt", "level2.txt", "level3.txt"]
RESULTS_FILE = "results.txt"
PROGRESS_FILE = "progress.txt"
SAVE_FILE = "savegame.pkl"

# Властивості клітинок: символ -> словник
TILES = {
    "#": {"name": "стіна", "view": "██", "walkable": False, "points": 0},
    ".": {"name": "підлога", "view": "  ", "walkable": True, "points": 0},
    "K": {"name": "ключ", "view": "🗝️ ", "walkable": True, "points": 10, "pickup": True},
    "D": {"name": "двері", "view": "🔒", "walkable": False, "points": 0, "needs_key": True},
    "E": {"name": "вихід", "view": "🏁", "walkable": True, "points": 100, "finish": "win"},
    "X": {"name": "пастка", "view": "☠️ ", "walkable": True, "points": 0, "finish": "lose"},
}
UNKNOWN_TILE = {"name": "невідомо", "view": "??", "walkable": False, "points": 0}

# Символ -> те, що малюємо в консолі (стіна подвійним блоком, щоб сітка не "пливла")
TILES_CONSOLE = {symbol: props["view"] for symbol, props in TILES.items()}
TILES_CONSOLE["@"] = "😎"

# Клавіша -> напрямок (dx, dy)
DIRECTIONS = {"W": (0, -1), "S": (0, 1), "A": (-1, 0), "D": (1, 0)}

END_MESSAGES = {"win": "Перемога! 🏁", "lose": "Пастка! Ти програв 💀"}

TOTAL_STEPS = 0  # лічильник кроків (демонстрація global)


def find_cells(field, symbol):
    """Повертає список координат (x, y) усіх клітинок із символом symbol."""
    return [
        (x, y)
        for y, row in enumerate(field)
        for x, cell in enumerate(row)
        if cell == symbol
    ]

def bfs_reachable(field, start, doors_open):
    """BFS: множина клітинок, досяжних зі start. Пастки вважаємо смертельними."""
    visited = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in DIRECTIONS.values():
            nx, ny = x + dx, y + dy
            if (nx, ny) in visited or not (0 <= ny < len(field) and 0 <= nx < len(field[ny])):
                continue
            tile = TILES.get(field[ny][nx], UNKNOWN_TILE)
            passable = tile["walkable"] or (doors_open and tile.get("needs_key"))
            if passable and tile.get("finish") != "lose":
                visited.add((nx, ny))
                queue.append((nx, ny))
    return visited
def check_reachability(field):
    """Перевіряє, що ключі й вихід досяжні. Повертає список помилок."""
    errors = []
    start = find_cells(field, "@")[0]
    keys = find_cells(field, "K")
    exits = find_cells(field, "E")
    without_doors = bfs_reachable(field, start, doors_open=False)
    with_doors = bfs_reachable(field, start, doors_open=True)
    if find_cells(field, "D") and not any(key in without_doors for key in keys):
        errors.append("жоден ключ не досяжний без відчинення дверей")
    for key in keys:
        if key not in with_doors:
            errors.append(f"ключ {key} недосяжний")
    if not any(cell in with_doors for cell in exits):
        errors.append("вихід недосяжний")
    return errors

def validate_level(field):
    """Перевіряє розмітку рівня. Повертає список знайдених помилок."""
    if not field:
        return ["рівень порожній"]

    errors = []

    width = len(field[0])
    if any(len(row) != width for row in field):
        errors.append("рядки різної довжини (поле не прямокутне)")

    # Усі символи мають бути відомі
    known = set(TILES) | {"@"}
    unknown = {cell for row in field for cell in row} - known
    if unknown:
        errors.append(f"невідомі символи: {', '.join(sorted(unknown))}")

    # Периметр має складатися зі стін
    border = field[0] + field[-1] + [row[0] for row in field] + [row[-1] for row in field]
    if any(cell != "#" for cell in border):
        errors.append("периметр має бути з одних стін")

    if len(find_cells(field, "@")) != 1:
        errors.append("має бути рівно один гравець '@'")
    if not find_cells(field, "E"):
        errors.append("немає виходу 'E'")
    if find_cells(field, "D") and not find_cells(field, "K"):
        errors.append("є двері 'D', але немає жодного ключа 'K'")

    # Досяжність має сенс, лише коли розмітка коректна
    if not errors:
        errors += check_reachability(field)
        
    return errors


def load_level(path):
    """Читає рівень з файлу. Повертає матрицю field[y][x] і старт гравця (x, y)."""
    with open(path, "r", encoding="utf-8-sig") as f:  # utf-8-sig ігнорує BOM від Блокнота
        lines = [line.strip() for line in f.read().splitlines() if line.strip()]

    field = [list(line) for line in lines]

    errors = validate_level(field)
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))

    start = find_cells(field, "@")[0]
    x, y = start
    field[y][x] = "."  # на карті лишається підлога
    return field, start


def save_result(path, **stats):
    """Дописує рядок виду key=value;key=value у текстовий файл результатів."""
    record = {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), **stats}
    line = ";".join(f"{key}={value}" for key, value in record.items())
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_records(path):
    """Читає файл результатів у список словників."""
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    return [dict(part.split("=", 1) for part in line.split(";")) for line in lines]


def show_top(records, count=3):
    """Друкує найкращі перемоги за балами."""
    wins = [rec for rec in records if rec.get("result") == "win"]
    wins.sort(key=lambda rec: int(rec.get("score", 0)), reverse=True)
    if not wins:
        print("Рекордів ще немає.")
        return

    best, *others = wins[:count]
    print(f"Рекорд: {best.get('name', '?')} — {best['score']} балів за {best['steps']} кроків ({best['date']})")
    for place, rec in enumerate(others, start=2):
        print(f"  {place}. {rec.get('name', '?')} — {rec['score']} балів за {rec['steps']} кроків ({rec['date']})")


def ask_name():
    """Питає ім'я гравця. Символи ; і = прибираємо: вони ламають формат файлів."""
    raw = input("Ім'я гравця: ").strip()
    name = "".join(ch for ch in raw if ch not in ";=")
    return name or "Гравець"


def load_progress(path):
    """Читає прогрес: словник {ім'я: номер рівня, з якого продовжити (з 0)}."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    return {name: int(level) for name, level in (line.split("=", 1) for line in lines)}


def save_progress(path, name, level_index):
    """Оновлює прогрес гравця і перезаписує файл."""
    progress = load_progress(path)
    progress[name] = level_index
    with open(path, "w", encoding="utf-8") as f:
        for player, level in progress.items():
            f.write(f"{player}={level}\n")


def notify(*messages):
    """Показує повідомлення і чекає Enter."""
    print(*messages, sep="\n")
    input("(Натисни Enter)")


def main():
    global TOTAL_STEPS

    is_playing = True
    outcome = None       # None, "win" або "lose"
    last_action = None
    score = 0

    level_index = 0      # номер поточного рівня в LEVEL_FILES

    try:
        for path in LEVEL_FILES:        # перевіряємо всі рівні ще до старту
            load_level(path)
        board, player_pos = load_level(LEVEL_FILES[level_index])
    except FileNotFoundError as error:
        print(f"Помилка: не знайдено файл рівня ({error.filename})!")
        return
    except ValueError as error:
        print(f"Помилка рівня: {error}")
        return

    name = ask_name()
    saved_level = min(load_progress(PROGRESS_FILE).get(name, 0), len(LEVEL_FILES) - 1)
    if saved_level > 0:
        answer = input(f"Продовжити з рівня {saved_level + 1}? (Y — так, інше — з початку): ")
        if answer.strip().upper() == "Y":
            level_index = saved_level
            board, player_pos = load_level(LEVEL_FILES[level_index])

    collected = set()            # назви зібраних предметів
    visited = {player_pos}       # унікальні клітинки, де побував гравець

    def print_board():
        os.system("cls" if os.name == "nt" else "clear")

        keys_left = sum(row.count("K") for row in board)
        labels = ("Рівень", "Кроків", "Клітинок", "Бали", "Ключів на карті", "Хід")
        values = (
            f"{level_index + 1}/{len(LEVEL_FILES)}",
            TOTAL_STEPS,
            len(visited),
            score,
            keys_left,
            last_action or "-",
        )
        print(" | ".join(f"{label}: {value}" for label, value in zip(labels, values)))

        for y, row in enumerate(board):
            print("".join(
                TILES_CONSOLE["@"] if (x, y) == player_pos else TILES_CONSOLE.get(cell, "??")
                for x, cell in enumerate(row)
            ))

    def get_input(prompt_msg: str, /) -> str:
        while True:
            move = input(prompt_msg).upper()

            if move in DIRECTIONS or move in ("Q", "P", "L"):
                return move
            print("Помилка! Тільки W, A, S, D, P (зберегти), L (завантажити) або Q.")

    def try_move(direction: tuple, step_size: int = 1) -> None:
        nonlocal board, player_pos, outcome, is_playing, score, level_index
        global TOTAL_STEPS

        dx, dy = direction
        x, y = player_pos

        calc_pos = lambda p, d, s: p + d * s
        new_x = calc_pos(x, dx, step_size)
        new_y = calc_pos(y, dy, step_size)

        # Вихід за межі поля
        if not (0 <= new_y < len(board) and 0 <= new_x < len(board[0])):
            return

        cell = board[new_y][new_x]
        tile = TILES.get(cell, UNKNOWN_TILE)

        if tile.get("needs_key"):
            if "ключ" not in collected:
                notify("Двері зачинено! Знайди ключ 'K'.")
                return
            board[new_y][new_x] = "."  # відчиняємо двері
        elif not tile["walkable"]:
            return

        player_pos = (new_x, new_y)
        visited.add(player_pos)
        TOTAL_STEPS += 1
        score += tile["points"]

        if tile.get("pickup"):
            collected.add(tile["name"])
            board[new_y][new_x] = "."
            notify(f"Ти підібрав {tile['name']}! +{tile['points']} балів")

        outcome = tile.get("finish")
        if outcome == "win" and level_index + 1 < len(LEVEL_FILES):
            # Перемога, але рівні ще є: вантажимо наступний
            level_index += 1
            save_progress(PROGRESS_FILE, name, level_index)
            notify(f"Рівень пройдено! Далі — рівень {level_index + 1}.")
            board, player_pos = load_level(LEVEL_FILES[level_index])
            collected.clear()
            visited.clear()
            visited.add(player_pos)
            outcome = None
        elif outcome:
            is_playing = False

    def save_game() -> None:
        """Зберігає поточний стан гри у двійковий файл (pickle)."""
        state = {
            "name": name,
            "level_index": level_index,
            "board": board,
            "player_pos": player_pos,
            "collected": collected,
            "visited": visited,
            "steps": TOTAL_STEPS,
            "score": score,
        }
        with open(SAVE_FILE, "wb") as f:
            pickle.dump(state, f)
        notify("Гру збережено.")

    def load_game() -> bool:
        """Завантажує стан з файлу збереження. Повертає True, якщо вдалось."""
        nonlocal name, level_index, board, player_pos, collected, visited, score
        global TOTAL_STEPS

        try:
            with open(SAVE_FILE, "rb") as f:
                state = pickle.load(f)
            loaded = (
                state["name"], state["level_index"], state["board"],
                state["player_pos"], state["collected"], state["visited"],
                state["score"], state["steps"],
            )
        except Exception:  # pickle на биттих даних кидає різні винятки
            notify("Збереження не знайдено або пошкоджене.")
            return False

        name, level_index, board, player_pos, collected, visited, score, TOTAL_STEPS = loaded
        notify("Гру завантажено.")
        return True

    if os.path.exists(SAVE_FILE):
        if input("Знайдено збереження. Завантажити? (Y — так, інше — ні): ").strip().upper() == "Y":
            load_game()

    # Ігровий цикл
    while is_playing:
        print_board()
        action = get_input("Куди йдемо? (W/A/S/D), P — зберегти, L — завантажити, Q — вихід: ")
        last_action = action

        if action == "Q":
            print("Вихід з гри...")
            break
        if action == "P":
            save_game()
            continue
        if action == "L":
            load_game()
            continue
        try_move(DIRECTIONS[action])
    else:
        print_board()
        print(END_MESSAGES.get(outcome, "Гру завершено."))
        save_result(
            RESULTS_FILE,
            name=name,
            result=outcome,
            steps=TOTAL_STEPS,
            score=score,
            level=level_index + 1,
        )
        if outcome == "win":
            save_progress(PROGRESS_FILE, name, 0)  # гру пройдено: наступного разу з першого рівня
        show_top(load_records(RESULTS_FILE))


if __name__ == "__main__":
    main()
