import os
import pickle
import sys
from collections import deque
from datetime import datetime

LEVEL_FILES = ["level1.txt", "level2.txt", "level3.txt"]
RESULTS_FILE = "results.txt"
PROGRESS_FILE = "progress.txt"
SAVE_FILE = "savegame.pkl"
COMPLETED_STATUS = "DONE"

# Клавіша -> напрямок (dx, dy)
DIRECTIONS = {"W": (0, -1), "S": (0, 1), "A": (-1, 0), "D": (1, 0)}


# ===================== Клітинки поля =====================

class Tile:
    """Базова клітинка. Підкласи перевизначають поведінку, движок не перевіряє тип."""

    symbol = "?"
    name = "невідомо"
    view = "??"
    walkable = False
    points = 0

    def can_enter(self, player):
        """Чи може гравець стати на клітинку."""
        return self.walkable

    def blocked_message(self):
        """Повідомлення, коли пройти не можна (None — мовчки)."""
        return None

    def on_enter(self, game, pos):
        """Реакція на гравця, що став на клітинку. Повертає повідомлення або None."""
        return None

    def passable_for_search(self, doors_open):
        """Чи може BFS пройти через клітинку."""
        return self.walkable

    def __str__(self):
        return self.view

    def __repr__(self):
        return f"{type(self).__name__}()"


class Floor(Tile):
    symbol = "."
    name = "підлога"
    view = "  "
    walkable = True


class Wall(Tile):
    symbol = "#"
    name = "стіна"
    view = "██"  # подвійний блок, щоб сітка не "пливла"


class Key(Tile):
    symbol = "K"
    name = "ключ"
    view = "🗝️ "
    walkable = True
    points = 10

    def on_enter(self, game, pos):
        game.player.collect(self.name)
        game.maze.set_tile(pos, Floor())
        return f"Ти підібрав {self.name}! +{self.points} балів"


class Door(Tile):
    symbol = "D"
    name = "двері"
    view = "🔒"

    def can_enter(self, player):
        return player.has("ключ")

    def blocked_message(self):
        return "Двері зачинено! Знайди ключ 'K'."

    def on_enter(self, game, pos):
        game.maze.set_tile(pos, Floor())  # двері відчинено назавжди
        return None

    def passable_for_search(self, doors_open):
        return doors_open


class Exit(Tile):
    symbol = "E"
    name = "вихід"
    view = "🏁"
    walkable = True
    points = 100

    def on_enter(self, game, pos):
        return game.complete_level()


class Trap(Tile):
    symbol = "X"
    name = "пастка"
    view = "☠️ "
    walkable = True

    def on_enter(self, game, pos):
        game.outcome = "lose"
        return None

    def passable_for_search(self, doors_open):
        return False  # пастка смертельна, BFS її обходить


# Символ у файлі -> клас клітинки
TILE_TYPES = {cls.symbol: cls for cls in (Floor, Wall, Key, Door, Exit, Trap)}


# ===================== Лабіринт =====================

class Maze:
    """Поле рівня: матриця об'єктів Tile, доступ grid[y][x]."""

    def __init__(self, grid, start):
        self.grid = grid
        self.start = start
        self.height = len(grid)
        self.width = len(grid[0])

    def __contains__(self, pos):
        """Дозволяє перевіряти межі поля через `pos in maze`."""
        x, y = pos
        return 0 <= y < self.height and 0 <= x < self.width

    def __len__(self):
        """Загальна кількість клітинок поля: `len(maze)`."""
        return self.width * self.height

    @classmethod
    def from_file(cls, path):
        """Завантажує рівень з файлу через `Maze.from_file(path)`."""
        return load_maze(path)

    def get_tile(self, pos):
        x, y = pos
        return self.grid[y][x]

    def set_tile(self, pos, tile):
        x, y = pos
        self.grid[y][x] = tile

    def find(self, tile_class):
        """Координати всіх клітинок заданого класу."""
        return [
            (x, y)
            for y, row in enumerate(self.grid)
            for x, tile in enumerate(row)
            if isinstance(tile, tile_class)
        ]

    def reachable(self, start, doors_open):
        """Пошук у ширину (BFS): множина клітинок, досяжних зі start.

        doors_open=False перевіряє шлях при зачинених дверях, True — при відчинених.
        """
        visited = {start}
        queue = deque([start])
        while queue:
            x, y = queue.popleft()
            for dx, dy in DIRECTIONS.values():
                nxt = (x + dx, y + dy)
                if nxt in visited or nxt not in self:
                    continue
                if self.get_tile(nxt).passable_for_search(doors_open):
                    visited.add(nxt)
                    queue.append(nxt)
        return visited

    def check_reachability(self):
        """Перевіряє, що ключі й вихід досяжні без заходження на пастки."""
        errors = []
        keys = self.find(Key)
        without_doors = self.reachable(self.start, doors_open=False)
        with_doors = self.reachable(self.start, doors_open=True)

        if self.find(Door) and not any(key in without_doors for key in keys):
            errors.append("жоден ключ не досяжний без відчинення дверей")
        for key in keys:
            if key not in with_doors:
                errors.append(f"ключ {key} недосяжний")
        if not any(cell in with_doors for cell in self.find(Exit)):
            errors.append("вихід недосяжний")
        return errors

    def __str__(self):
        return "\n".join("".join(str(tile) for tile in row) for row in self.grid)

    def __repr__(self):
        return f"Maze({self.width}x{self.height}, start={self.start})"


def find_cells(field, symbol):
    """Координати (x, y) усіх символів symbol у текстовій матриці."""
    return [
        (x, y)
        for y, row in enumerate(field)
        for x, cell in enumerate(row)
        if cell == symbol
    ]


def validate_layout(field):
    """Перевіряє текстову розмітку рівня. Повертає список помилок."""
    if not field:
        return ["рівень порожній"]

    errors = []

    width = len(field[0])
    if any(len(row) != width for row in field):
        errors.append("рядки різної довжини (поле не прямокутне)")

    known = set(TILE_TYPES) | {"@"}
    unknown = {cell for row in field for cell in row} - known
    if unknown:
        errors.append(f"невідомі символи: {', '.join(sorted(unknown))}")

    border = field[0] + field[-1] + [row[0] for row in field] + [row[-1] for row in field]
    if any(cell != "#" for cell in border):
        errors.append("периметр має бути з одних стін")

    if len(find_cells(field, "@")) != 1:
        errors.append("має бути рівно один гравець '@'")
    if not find_cells(field, "E"):
        errors.append("немає виходу 'E'")
    if find_cells(field, "D") and not find_cells(field, "K"):
        errors.append("є двері 'D', але немає жодного ключа 'K'")

    return errors


def load_maze(path):
    """Читає рівень з файлу, перевіряє його і повертає об'єкт Maze."""
    with open(path, "r", encoding="utf-8-sig") as f:  # utf-8-sig ігнорує BOM від Блокнота
        lines = [line.strip() for line in f.read().splitlines() if line.strip()]

    field = [list(line) for line in lines]
    errors = validate_layout(field)
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))

    start = find_cells(field, "@")[0]
    grid = [
        [TILE_TYPES["." if cell == "@" else cell]() for cell in row]  # під гравцем — підлога
        for row in field
    ]
    maze = Maze(grid, start)

    errors = maze.check_reachability()
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))
    return maze


# ===================== Гравець =====================

class Player:
    """Стан гравця: позиція, інвентар, бали, кроки."""

    def __init__(self, name, pos=(0, 0)):
        self.name = name
        self.pos = pos
        self.__inventory = set()  # __private (name mangling): захист від прямої зміни ззовні
        self.visited = {pos}
        self._score = 0           # _protected: керуємо через @property score
        self.steps = 0

    @property
    def score(self):
        return self._score

    @score.setter
    def score(self, value):
        if value < 0:
            raise ValueError("бали не можуть бути від'ємними")
        self._score = value

    def move_to(self, pos):
        self.pos = pos
        self.visited.add(pos)
        self.steps += 1

    def collect(self, item):
        self.__inventory.add(item)

    def has(self, item):
        return item in self.__inventory

    def start_level(self, pos):
        """Новий рівень: інвентар і відвідані клітинки скидаються, бали й кроки — ні."""
        self.pos = pos
        self.__inventory.clear()
        self.visited = {pos}

    def __str__(self):
        return f"{self.name}: {self._score} балів, {self.steps} кроків"

    def __repr__(self):
        return f"Player(name={self.name!r}, pos={self.pos}, score={self._score})"


# ===================== Гра (движок) =====================

class Game:
    """Правила гри. Нічого не друкує: повертає повідомлення для рендера."""

    def __init__(self, player, level_files, level_index=0):
        self.player = player
        self.level_files = level_files
        self.level_index = level_index
        self.outcome = None  # None, "win" або "lose"
        self.maze = None
        self._load_level()

    def _load_level(self):
        self.maze = Maze.from_file(self.level_files[self.level_index])
        self.player.start_level(self.maze.start)

    @property
    def is_over(self):
        """Чи завершилась гра (обчислювана властивість, не потребує дужок)."""
        return self.outcome is not None

    def move(self, direction):
        """Один хід гравця. Повертає список повідомлень."""
        dx, dy = direction
        x, y = self.player.pos
        new_pos = (x + dx, y + dy)

        if new_pos not in self.maze:
            return []

        tile = self.maze.get_tile(new_pos)
        if not tile.can_enter(self.player):
            message = tile.blocked_message()
            return [message] if message else []

        self.player.move_to(new_pos)
        self.player.score += tile.points
        message = tile.on_enter(self, new_pos)
        return [message] if message else []

    def complete_level(self):
        """Гравець дійшов до виходу: наступний рівень або перемога."""
        if self.level_index + 1 < len(self.level_files):
            self.level_index += 1
            self._load_level()
            return f"Рівень пройдено! Далі — рівень {self.level_index + 1}."
        self.outcome = "win"
        return None

    def keys_left(self):
        return len(self.maze.find(Key))

    @staticmethod
    def _load_all_saves(path):
        """Читає словник збережень {ім'я: стан} із файлу."""
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "rb") as f:
                data = pickle.load(f)
            if not isinstance(data, dict):
                return {}
            return {
                name: state
                for name, state in data.items()
                if isinstance(state, dict) and {"player", "maze", "level_index"} <= set(state)
            }
        except Exception:  # pickle на битих даних кидає різні винятки
            return {}

    def save(self, path):
        """Зберігає стан поточного гравця у двійковий файл (pickle)."""
        saves = self._load_all_saves(path)
        saves[self.player.name] = {
            "player": self.player,
            "maze": self.maze,
            "level_index": self.level_index,
        }
        with open(path, "wb") as f:
            pickle.dump(saves, f)
        return "Гру збережено."

    def load(self, path):
        """Завантажує збереження поточного гравця. Повертає повідомлення."""
        saves = self._load_all_saves(path)
        state = saves.get(self.player.name)
        if not state:
            return f"Збереження для '{self.player.name}' не знайдено або пошкоджене."

        player, maze, level_index = state["player"], state["maze"], state["level_index"]
        if not isinstance(player, Player) or not isinstance(maze, Maze):
            return f"Збереження для '{self.player.name}' не знайдено або пошкоджене."

        self.player, self.maze, self.level_index = player, maze, level_index
        self.outcome = None
        return "Гру завантажено."

    def delete_save(self, path):
        """Видаляє збереження поточного гравця після завершення гри."""
        if not os.path.exists(path):
            return
        saves = self._load_all_saves(path)
        if self.player.name not in saves:
            return
        del saves[self.player.name]
        if saves:
            with open(path, "wb") as f:
                pickle.dump(saves, f)
        else:
            os.remove(path)

    def __repr__(self):
        return f"Game(level={self.level_index + 1}/{len(self.level_files)}, outcome={self.outcome!r})"


# ===================== Рекорди та прогрес (файли) =====================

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


def load_progress(path):
    """Читає прогрес: словник {ім'я: індекс рівня або 'DONE'}."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    progress = {}
    for line in lines:
        name, status = line.split("=", 1)
        progress[name] = COMPLETED_STATUS if status == COMPLETED_STATUS else int(status)
    return progress


def save_progress(path, name, status):
    """Оновлює прогрес гравця (індекс рівня або 'DONE') і перезаписує файл."""
    progress = load_progress(path)
    progress[name] = status
    with open(path, "w", encoding="utf-8") as f:
        for player, value in progress.items():
            f.write(f"{player}={value}\n")


# ===================== Консольний вивід =====================

class ConsoleRenderer:
    """Усе, що стосується консолі: малювання поля і ввід. Можна замінити на GUI."""

    PLAYER_VIEW = "😎"
    END_MESSAGES = {"win": "Перемога! 🏁", "lose": "Пастка! Ти програв 💀"}
    ACTIONS = set(DIRECTIONS) | {"Q", "P", "L", "M"}

    def draw(self, game, last_action=None):
        os.system("cls" if os.name == "nt" else "clear")
        player = game.player

        labels = ("Рівень", "Кроків", "Клітинок", "Бали", "Ключів на карті", "Хід")
        values = (
            f"{game.level_index + 1}/{len(game.level_files)}",
            player.steps,
            len(player.visited),
            player.score,
            game.keys_left(),
            last_action or "-",
        )
        print(" | ".join(f"{label}: {value}" for label, value in zip(labels, values)))

        for y, row in enumerate(game.maze.grid):
            print("".join(
                self.PLAYER_VIEW if (x, y) == player.pos else str(tile)
                for x, tile in enumerate(row)
            ))

    def ask_action(self):
        while True:
            action = input("Куди йдемо? (W/A/S/D), P — зберегти, L — завантажити, M — вікно GUI, Q — вихід: ").strip().upper()
            if action in self.ACTIONS:
                return action
            print("Помилка! Тільки W, A, S, D, P, L, M (GUI) або Q.")

    def ask_mode(self):
        """Вибір інтерфейсу на старті: консоль або вікно Pygame."""
        choice = input("Режим гри (1 — Консоль, 2 — Вікно Pygame): ").strip()
        return "gui" if choice == "2" else "console"

    def ask_name(self, reserved_names=()):
        """Питає ім'я гравця; зарезервовані ніки переможців заборонені."""
        while True:
            raw = input("Ім'я гравця: ").strip()
            name = "".join(ch for ch in raw if ch not in ";=") or "Гравець"
            if name in reserved_names:
                print("Цей нік вже пройшов гру і зарезервований! Введи інше ім'я.")
                continue
            return name

    def ask_yes(self, question):
        return input(f"{question} (Y — так, інше — ні): ").strip().upper() == "Y"

    def notify(self, messages):
        """Показує повідомлення і чекає Enter (якщо є що показати)."""
        if messages:
            print(*messages, sep="\n")
            input("(Натисни Enter)")

    def show_text(self, text):
        print(text)

    def show_end(self, outcome):
        print(self.END_MESSAGES.get(outcome, "Гру завершено."))

    def show_top(self, records, count=3):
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


# ===================== Запуск =====================

def setup_console():
    """Налаштовує UTF-8 у терміналі Windows для українського тексту та емодзі."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    for stream in (sys.stdout, sys.stdin, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def run_console_session(game, ui):
    """Ігровий цикл у консолі. Повертає 'over', 'switch' (перехід у GUI) або 'quit'."""
    last_action = None
    while not game.is_over:
        ui.draw(game, last_action)
        action = ui.ask_action()
        last_action = action

        if action == "Q":
            ui.show_text("Вихід з гри...")
            return "quit"
        if action == "M":
            return "switch"
        if action == "P":
            messages = [game.save(SAVE_FILE)]
        elif action == "L":
            messages = [game.load(SAVE_FILE)]
        else:
            level_before = game.level_index
            messages = game.move(DIRECTIONS[action])
            if game.level_index != level_before:
                save_progress(PROGRESS_FILE, game.player.name, game.level_index)
        ui.notify(messages)
    return "over"


def main(start_gui=False):
    setup_console()
    ui = ConsoleRenderer()

    # Перевіряємо всі рівні до старту; об'єкт Maze тут не потрібен, тому `_`
    try:
        for path in LEVEL_FILES:
            _ = Maze.from_file(path)
    except FileNotFoundError as error:
        ui.show_text(f"Помилка: не знайдено файл рівня ({error.filename})!")
        return
    except ValueError as error:
        ui.show_text(f"Помилка рівня: {error}")
        return

    progress = load_progress(PROGRESS_FILE)
    reserved = {player for player, status in progress.items() if status == COMPLETED_STATUS}
    name = ui.ask_name(reserved)

    level_index = 0
    saved_status = progress.get(name, 0)
    if isinstance(saved_status, int) and saved_status > 0:
        saved_level = min(saved_status, len(LEVEL_FILES) - 1)
        if ui.ask_yes(f"Продовжити з рівня {saved_level + 1}?"):
            level_index = saved_level

    game = Game(Player(name), LEVEL_FILES, level_index)

    # Перемикання між консоллю та GUI на одному й тому ж об'єкті Game
    mode = "gui" if (start_gui or "--gui" in sys.argv) else ui.ask_mode()
    result = "quit"
    gui_ui = None

    while not game.is_over:
        if mode == "gui":
            try:
                from gui import PygameRenderer
            except ImportError:
                ui.notify(["Для GUI встановіть бібліотеку: python -m pip install pygame-ce"])
                mode = "console"
                continue

            gui_ui = PygameRenderer()
            result = gui_ui.run(
                game,
                DIRECTIONS,
                SAVE_FILE,
                on_level_change=lambda g: save_progress(PROGRESS_FILE, g.player.name, g.level_index),
            )
            if result == "switch":
                gui_ui.close()
                gui_ui = None
                mode = "console"
                continue
            break

        result = run_console_session(game, ui)
        if result == "switch":
            mode = "gui"
            continue
        break

    if result == "over" or game.is_over:
        save_result(
            RESULTS_FILE,
            name=game.player.name,
            result=game.outcome,
            steps=game.player.steps,
            score=game.player.score,
            level=game.level_index + 1,
        )
        if game.outcome == "win":
            save_progress(PROGRESS_FILE, game.player.name, COMPLETED_STATUS)  # нік резервується після повної перемоги
            game.delete_save(SAVE_FILE)

        records = load_records(RESULTS_FILE)
        if gui_ui is not None:
            gui_ui.show_end(game, records)
        else:
            ui.draw(game)
            ui.show_end(game.outcome)
            ui.show_top(records)

    if gui_ui is not None:
        gui_ui.close()


if __name__ == "__main__":
    main()
