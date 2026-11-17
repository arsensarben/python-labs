import os
import pickle
import random
import sys
from collections import deque
from datetime import datetime

TOTAL_LEVELS = 10
VISION_RADIUS = 4
TORCH_VISION_RADIUS = 7
TORCH_DURATION = 15
FREEZE_DURATION = 6
MAX_INVENTORY = 3
LEVELS_DIR = "levels"
STORY_LEVELS = {
    0: os.path.join(LEVELS_DIR, "level_01_intro.txt"),
    9: os.path.join(LEVELS_DIR, "level_10_boss.txt"),
}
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


class Portal(Tile):
    symbol = "O"
    name = "портал"
    view = "🌀"
    walkable = True

    def on_enter(self, game, pos):
        # Знаходимо парний портал на карті та переносимо гравця без повторного спрацьовування
        targets = [p for p in game.maze.find(Portal) if p != pos]
        if not targets:
            return None
        dest = targets[0]
        game.player.pos = dest
        game.player.visited.add(dest)
        game.player.reveal_around(game.maze)
        return "Телепортація крізь портал!"


class CrackedFloor(Tile):
    symbol = "~"
    name = "крихка підлога"
    view = "≈≈"
    walkable = True

    def on_enter(self, game, pos):
        if game.freeze_ticks > 0:
            return "Крихка підлога втримала тебе завдяки заморозці!"
        game.maze.set_tile(pos, Trap())
        return "Підлога під ногами тріснула — позаду пастка!"


class Ice(Tile):
    symbol = "="
    name = "лід"
    view = "=="
    walkable = True

    def on_enter(self, game, pos):
        # Ковзання на 1 клітинку далі за напрямком ходу, якщо там безпечно і немає іншого льоду/порталу
        dx, dy = game.last_direction
        slide_pos = (pos[0] + dx, pos[1] + dy)
        if slide_pos not in game.maze:
            return None
        next_tile = game.maze.get_tile(slide_pos)
        if not next_tile.can_enter(game.player) or isinstance(next_tile, Trap):
            return None
        game.player.pos = slide_pos
        game.player.visited.add(slide_pos)
        game.player.reveal_around(game.maze)
        game.player.score += next_tile.points
        if not isinstance(next_tile, Ice):
            extra = next_tile.on_enter(game, slide_pos)
            return extra or "Ковзання по льоду!"
        return "Ковзання по льоду!"


class Torch(Tile):
    symbol = "T"
    name = "факел"
    view = "🔦"
    walkable = True
    reward = 5

    def on_enter(self, game, pos):
        if not game.player.collect(self.name):
            return f"Рюкзак заповнений ({MAX_INVENTORY}/{MAX_INVENTORY})! Використай 1 або 2."
        game.player.score += self.reward
        game.maze.set_tile(pos, Floor())
        return f"Підібрано факел! +{self.reward} балів (клавіша 1/F)"


class FreezeCrystal(Tile):
    symbol = "*"
    name = "заморозка"
    view = "❄️ "
    walkable = True
    reward = 5

    def on_enter(self, game, pos):
        if not game.player.collect(self.name):
            return f"Рюкзак заповнений ({MAX_INVENTORY}/{MAX_INVENTORY})! Використай 1 або 2."
        game.player.score += self.reward
        game.maze.set_tile(pos, Floor())
        return f"Підібрано кристал заморозки! +{self.reward} балів (клавіша 2/Z)"


# Символ у файлі -> клас клітинки
TILE_TYPES = {
    cls.symbol: cls
    for cls in (Floor, Wall, Key, Door, Exit, Trap, Portal, CrackedFloor, Ice, Torch, FreezeCrystal)
}


# ===================== Лабіринт =====================

class Maze:
    """Поле рівня: матриця об'єктів Tile, доступ grid[y][x]."""

    def __init__(self, grid, start, raw_field=None):
        self.grid = grid
        self.start = start
        self.height = len(grid)
        self.width = len(grid[0])
        self.raw_field = raw_field  # початкова символьна матриця для експорту рівня у .txt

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

    @classmethod
    def generate(cls, level_num):
        """Генерує великий прохідний рівень під номером level_num (1..10)."""
        width = 21 + round((level_num - 1) * 7 / 9) * 2   # від 21 до 35 (непарне для DFS)
        height = 13 + round((level_num - 1) * 4 / 9) * 2  # від 13 до 21
        traps = 2 + level_num
        field = generate_level_field(width, height, traps)
        return build_maze_from_field(field, f"generated-{level_num}")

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


def build_maze_from_field(field, source_name):
    """Валідує символьну матрицю, створює Maze і перевіряє досяжність BFS."""
    errors = validate_layout(field)
    if errors:
        raise ValueError(f"{source_name}: " + "; ".join(errors))

    start = find_cells(field, "@")[0]
    grid = [
        [TILE_TYPES["." if cell == "@" else cell]() for cell in row]  # під гравцем — підлога
        for row in field
    ]
    raw_copy = [row[:] for row in field]
    maze = Maze(grid, start, raw_field=raw_copy)

    errors = maze.check_reachability()
    if errors:
        raise ValueError(f"{source_name}: " + "; ".join(errors))
    return maze


def load_maze(path):
    """Читає рівень з файлу, перевіряє його і повертає об'єкт Maze."""
    with open(path, "r", encoding="utf-8-sig") as f:  # utf-8-sig ігнорує BOM від Блокнота
        lines = [line.strip() for line in f.read().splitlines() if line.strip()]

    field = [list(line) for line in lines]
    return build_maze_from_field(field, path)


def _bfs_field_distances(field, start, blocked):
    """BFS по символьній матриці: повертає (відстані, батьки) від start."""
    dist = {start: 0}
    parent = {start: None}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in DIRECTIONS.values():
            nx, ny = x + dx, y + dy
            if (nx, ny) in dist or not (0 <= ny < len(field) and 0 <= nx < len(field[0])):
                continue
            if field[ny][nx] in blocked:
                continue
            dist[(nx, ny)] = dist[(x, y)] + 1
            parent[(nx, ny)] = (x, y)
            queue.append((nx, ny))
    return dist, parent


def _pick_door_cell(dist, parent, start):
    """Обирає клітинку-двері в проході між стінами так, щоб за нею була ~третина карти."""
    order = sorted(dist, key=dist.get, reverse=True)
    subtree = {pos: 1 for pos in dist}
    for pos in order:
        p = parent[pos]
        if p is not None:
            subtree[p] += subtree[pos]

    total = len(dist)
    target = total * 0.33
    # Прохід між двома стінами в DFS-сітці має рівно одну непарну координату
    doorways = [
        pos for pos in dist
        if pos != start and parent[pos] != start
        and (pos[0] % 2 != pos[1] % 2)
        and 8 <= subtree[pos] <= total - 12
    ]
    if not doorways:
        doorways = [pos for pos in dist if pos != start and parent[pos] != start and subtree[pos] >= 4]
    return min(doorways, key=lambda pos: abs(subtree[pos] - target))


def _remove_dead_ends(field, region, door_pos, ratio=0.95):
    """Прибирає майже всі тупики (~95%), перетворюючи їх на петлі без обходу дверей."""
    height, width = len(field), len(field[0])
    dead_ends = [
        pos for pos in region
        if sum(field[pos[1] + dy][pos[0] + dx] == "." for dx, dy in DIRECTIONS.values()) == 1
    ]
    random.shuffle(dead_ends)

    removed = 0
    goal = int(len(dead_ends) * ratio)
    for x, y in dead_ends:
        if removed >= goal:
            break
        if sum(field[y + dy][x + dx] == "." for dx, dy in DIRECTIONS.values()) > 1:
            continue

        # Шукаємо стіну, яка веде в інший коридор тієї ж половини карти
        wall_options = []
        for dx, dy in DIRECTIONS.values():
            wx, wy = x + dx, y + dy
            ox, oy = x + dx * 2, y + dy * 2
            if not (1 <= wx < width - 1 and 1 <= wy < height - 1):
                continue
            if field[wy][wx] != "#":
                continue
            if abs(wx - door_pos[0]) + abs(wy - door_pos[1]) <= 1:
                continue
            if region.get((ox, oy)) == region[(x, y)]:
                wall_options.append((wx, wy, ox, oy))

        if not wall_options:
            continue

        # Якщо навпроти теж тупик — з'єднуємо першочергово, це прибирає одразу два тупики
        preferred = [
            opt for opt in wall_options
            if sum(field[opt[3] + dy][opt[2] + dx] == "." for dx, dy in DIRECTIONS.values()) == 1
        ]
        wx, wy, _, _ = random.choice(preferred or wall_options)
        field[wy][wx] = "."
        region[(wx, wy)] = region[(x, y)]
        removed += 1


def _has_short_path(field, start, target, max_steps):
    """Перевіряє обмеженим BFS, чи можна дійти від start до target не більше ніж за max_steps."""
    visited = {start}
    queue = deque([(start, 0)])
    while queue:
        (x, y), steps = queue.popleft()
        if steps >= max_steps:
            continue
        for dx, dy in DIRECTIONS.values():
            nx, ny = x + dx, y + dy
            if (nx, ny) == target:
                return True
            if (nx, ny) in visited or not (0 <= ny < len(field) and 0 <= nx < len(field[0])):
                continue
            if field[ny][nx] == ".":
                visited.add((nx, ny))
                queue.append(((nx, ny), steps + 1))
    return False


def _break_long_corridors(field, region, door_pos, min_detour=12):
    """Розрізає довгі односторонні коридори, якщо обхід стіни довший за min_detour кроків."""
    height, width = len(field), len(field[0])
    candidates = []
    for wy in range(1, height - 1):
        for wx in range(1, width - 1):
            if field[wy][wx] != "#" or wx % 2 == wy % 2:
                continue
            if abs(wx - door_pos[0]) + abs(wy - door_pos[1]) <= 1:
                continue
            a, b = ((wx - 1, wy), (wx + 1, wy)) if wx % 2 == 0 else ((wx, wy - 1), (wx, wy + 1))
            if a in region and b in region and region[a] == region[b]:
                candidates.append(((wx, wy), a, b))

    random.shuffle(candidates)
    for (wx, wy), a, b in candidates:
        if not _has_short_path(field, a, b, min_detour - 1):
            field[wy][wx] = "."
            region[(wx, wy)] = region[a]


def _all_safe_connected(field, start, zone_a, all_walkable, extra_blocked=()):
    """Перевіряє, що всі безпечні клітинки лишаються зв'язними навіть при зруйнованій крихкій підлозі."""
    blocked_base = {"#", "X", "~"} | set(extra_blocked)
    reach_a = set(_bfs_field_distances(field, start, blocked_base | {"D"})[0])
    safe_a = {pos for pos in zone_a if field[pos[1]][pos[0]] not in blocked_base}
    if not safe_a <= reach_a:
        return False

    reach_all = set(_bfs_field_distances(field, start, blocked_base)[0])
    safe_all = {pos for pos in all_walkable if field[pos[1]][pos[0]] not in blocked_base}
    return safe_all <= reach_all


def _has_neighbor_hazard(field, x, y):
    """True, якщо поруч уже стоїть пастка 'X' або крихка підлога '~'."""
    return any(field[y + dy][x + dx] in ("X", "~") for dx, dy in DIRECTIONS.values())


def generate_level_field(width, height, traps):
    """Процедурно будує символьну матрицю лабіринту (Growing Tree + короткі петлі + двері посеред карти)."""
    field = [["#"] * width for _ in range(height)]
    start = (1, 1)
    field[1][1] = "."
    active = [start]

    # 1. Вирізаємо дерево алгоритмом Growing Tree (50% DFS, 50% випадкова гілка) — менше довгих змійок
    while active:
        idx = len(active) - 1 if random.random() < 0.5 else random.randrange(len(active))
        x, y = active[idx]
        neighbors = [
            (x + dx * 2, y + dy * 2)
            for dx, dy in DIRECTIONS.values()
            if 1 <= x + dx * 2 < width - 1 and 1 <= y + dy * 2 < height - 1
            and field[y + dy * 2][x + dx * 2] == "#"
        ]
        if neighbors:
            nx, ny = random.choice(neighbors)
            field[(y + ny) // 2][(x + nx) // 2] = "."
            field[ny][nx] = "."
            active.append((nx, ny))
        else:
            active.pop(idx)

    # 2. Знаходимо перешийок для дверей D, який ділить карту на Зону А (до дверей) і Зону Б (за дверима)
    dist_all, parent = _bfs_field_distances(field, start, {"#"})
    door_pos = _pick_door_cell(dist_all, parent, start)
    field[door_pos[1]][door_pos[0]] = "D"

    dist_a, _ = _bfs_field_distances(field, start, {"#", "D"})
    side_a = set(dist_a)
    side_b = {pos for pos in dist_all if pos not in side_a and pos != door_pos}
    region = {pos: "A" for pos in side_a} | {pos: "B" for pos in side_b}

    # 3. Прибираємо ~95% тупиків і розрізаємо довгі односторонні проходи в обох зонах
    _remove_dead_ends(field, region, door_pos, ratio=0.95)
    _break_long_corridors(field, region, door_pos, min_detour=12)

    # 4. Ставимо вихід E у найвіддаленішому кутку за дверима, а ключ K — у найвіддаленішій точці до дверей
    dist_b, _ = _bfs_field_distances(field, door_pos, {"#"} | side_a)
    exit_candidates = [pos for pos in side_b if pos in dist_b]
    far_exits = [pos for pos in exit_candidates if abs(pos[0] - door_pos[0]) + abs(pos[1] - door_pos[1]) > 1]
    exit_pos = max(
        far_exits or exit_candidates,
        key=lambda pos: dist_b[pos] + (abs(pos[0] - start[0]) + abs(pos[1] - start[1])) * 2,
    )

    dist_before_door, _ = _bfs_field_distances(field, start, {"#", "D"})
    key_candidates = [pos for pos in dist_before_door if pos != start]
    key_pos = max(key_candidates, key=dist_before_door.get)

    field[start[1]][start[0]] = "@"
    field[exit_pos[1]][exit_pos[0]] = "E"
    field[key_pos[1]][key_pos[0]] = "K"

    # 5. Додаємо пару порталів у Зоні А, лід, крихку підлогу та предмети для рюкзака
    free_a = [
        pos for pos in side_a
        if field[pos[1]][pos[0]] == "." and abs(pos[0] - start[0]) + abs(pos[1] - start[1]) > 2
    ]
    random.shuffle(free_a)
    if len(free_a) >= 2:
        p1 = free_a[0]
        far_p = [p for p in free_a[1:] if abs(p[0] - p1[0]) + abs(p[1] - p1[1]) >= 6]
        if far_p:
            p2 = far_p[0]
            field[p1[1]][p1[0]] = "O"
            field[p2[1]][p2[0]] = "O"

    # 6. Розставляємо пастки так, щоб жодна клітинка карти не опинилась в ізольованій кишені
    zone_a = {pos for pos, r in region.items() if r == "A"}
    all_walkable = set(region) | {door_pos}

    trap_candidates = [
        (x, y)
        for y in range(1, height - 1)
        for x in range(1, width - 1)
        if field[y][x] == "."
        and abs(x - start[0]) + abs(y - start[1]) > 2
        and abs(x - door_pos[0]) + abs(y - door_pos[1]) > 1
    ]
    random.shuffle(trap_candidates)

    placed = 0
    for tx, ty in trap_candidates:
        if placed >= traps:
            break
        if _has_neighbor_hazard(field, tx, ty):
            continue
        field[ty][tx] = "X"
        if _all_safe_connected(field, start, zone_a, all_walkable):
            placed += 1
        else:
            field[ty][tx] = "."

    # 7. Додаємо крихку підлогу (~), лід (=), факели (T) та кристали заморозки (*)
    extras = [
        (x, y)
        for y in range(1, height - 1)
        for x in range(1, width - 1)
        if field[y][x] == "."
        and abs(x - start[0]) + abs(y - start[1]) > 2
        and abs(x - door_pos[0]) + abs(y - door_pos[1]) > 1
    ]
    random.shuffle(extras)

    # Крихку підлогу (~) і лід (=) ставимо тільки там, де всі сусідні проходи лишаються зв'язними
    for symbol, limit in (("~", 3), ("=", 3)):
        added = 0
        for px, py in extras:
            if added >= limit or field[py][px] != ".":
                continue
            if symbol == "~" and _has_neighbor_hazard(field, px, py):
                continue
            field[py][px] = symbol
            if _all_safe_connected(field, start, zone_a, all_walkable, extra_blocked=("=",)):
                added += 1
            else:
                field[py][px] = "."

    leftover = [p for p in extras if field[p[1]][p[0]] == "."]
    for symbol, limit in (("T", 2), ("*", 2)):
        for _ in range(min(limit, len(leftover))):
            px, py = leftover.pop()
            field[py][px] = symbol

    return field


# ===================== Гравець =====================

class Player:
    """Стан гравця: позиція, рюкзак із лімітом місткості, бали, кроки, факел."""

    def __init__(self, name, pos=(0, 0)):
        self.name = name
        self.pos = pos
        self.__has_key = False
        self.__inventory = []     # __private (name mangling): рюкзак до MAX_INVENTORY предметів
        self.visited = {pos}
        self._score = 0           # _protected: керуємо через @property score
        self.steps = 0
        self.torch_ticks = 0

    @property
    def score(self):
        return self._score

    @score.setter
    def score(self, value):
        if value < 0:
            raise ValueError("бали не можуть бути від'ємними")
        self._score = value

    @property
    def vision_radius(self):
        """Радіус огляду збільшується, доки горить факел."""
        return TORCH_VISION_RADIUS if self.torch_ticks > 0 else VISION_RADIUS

    @property
    def items(self):
        """Предмети в рюкзаку тільки для читання."""
        return tuple(self.__inventory)

    def can_see(self, pos, radius=None):
        """Чи потрапляє клітинка в коло огляду навколо гравця."""
        if radius is None:
            radius = self.vision_radius
        px, py = self.pos
        x, y = pos
        return (x - px) ** 2 + (y - py) ** 2 <= radius ** 2

    def reveal_around(self, maze, radius=None):
        """Відкриває клітинки в радіусі огляду та зберігає їх у visited."""
        if radius is None:
            radius = self.vision_radius
        px, py = self.pos
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if dx * dx + dy * dy <= radius * radius:
                    cell = (px + dx, py + dy)
                    if cell in maze:
                        self.visited.add(cell)

    def move_to(self, pos):
        self.pos = pos
        self.visited.add(pos)
        self.steps += 1

    def collect(self, item):
        """Кладе ключ у кишеню або активний предмет у рюкзак (до MAX_INVENTORY)."""
        if item == "ключ":
            self.__has_key = True
            return True
        if len(self.__inventory) >= MAX_INVENTORY:
            return False
        self.__inventory.append(item)
        return True

    def consume_item(self, item):
        """Використовує один предмет із рюкзака. Повертає True, якщо він був."""
        if item not in self.__inventory:
            return False
        self.__inventory.remove(item)
        return True

    def count_item(self, item):
        return self.__inventory.count(item)

    def tick_effects(self):
        if self.torch_ticks > 0:
            self.torch_ticks -= 1

    def has(self, item):
        return self.__has_key if item == "ключ" else item in self.__inventory

    def start_level(self, pos, maze=None):
        """Новий рівень: ключ і відкриті клітинки скидаються; рюкзак, бали й кроки лишаються."""
        self.pos = pos
        self.__has_key = False
        self.visited = {pos}
        if maze is not None:
            self.reveal_around(maze)

    def __str__(self):
        return f"{self.name}: {self._score} балів, {self.steps} кроків"

    def __repr__(self):
        return f"Player(name={self.name!r}, pos={self.pos}, score={self._score})"


# ===================== Гра (движок) =====================

class Game:
    """Правила гри. Нічого не друкує: повертає повідомлення для рендера."""

    def __init__(self, player, custom_file=None, level_index=0, total_levels=TOTAL_LEVELS):
        self.player = player
        self.custom_file = custom_file
        self.total_levels = 1 if custom_file else total_levels
        self.level_index = level_index
        self.outcome = None  # None, "win" або "lose"
        self.freeze_ticks = 0
        self.last_direction = (0, 0)
        self.maze = None
        self._load_level()

    def _load_level(self):
        if self.custom_file:
            self.maze = Maze.from_file(self.custom_file)
        elif self.level_index in STORY_LEVELS:
            # 1-й (навчальний) та 10-й (фінальний) рівні беруться з папки levels/
            self.maze = Maze.from_file(STORY_LEVELS[self.level_index])
        else:
            self.maze = Maze.generate(self.level_index + 1)
        self.player.start_level(self.maze.start, self.maze)

    @property
    def is_over(self):
        """Чи завершилась гра (обчислювана властивість, не потребує дужок)."""
        return self.outcome is not None

    def move(self, direction):
        """Один хід гравця. Повертає список повідомлень."""
        dx, dy = direction
        self.last_direction = direction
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

        # Після кроку зменшуємо час дії активних ефектів і оновлюємо туман війни
        self.player.tick_effects()
        if self.freeze_ticks > 0:
            self.freeze_ticks -= 1
        self.player.reveal_around(self.maze)

        return [message] if message else []

    def use_item(self, item_name):
        """Застосовує активний предмет із рюкзака: 'факел' або 'заморозка'."""
        if not self.player.consume_item(item_name):
            return f"У рюкзаку немає предмета «{item_name}»."

        if item_name == "факел":
            self.player.torch_ticks += TORCH_DURATION
            self.player.reveal_around(self.maze)
            return f"Факел запалено! Огляд {TORCH_VISION_RADIUS} на {self.player.torch_ticks} кроків."
        if item_name == "заморозка":
            self.freeze_ticks += FREEZE_DURATION
            return f"Заморозку активовано на {self.freeze_ticks} кроків!"
        return None

    def complete_level(self):
        """Гравець дійшов до виходу: наступний рівень або перемога."""
        if self.level_index + 1 < self.total_levels:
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
            "custom_file": self.custom_file,
            "total_levels": self.total_levels,
            "freeze_ticks": self.freeze_ticks,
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
        self.custom_file = state.get("custom_file", self.custom_file)
        self.total_levels = state.get("total_levels", self.total_levels)
        self.freeze_ticks = state.get("freeze_ticks", 0)
        self.outcome = None
        return "Гру завантажено."

    def export_level(self, folder=LEVELS_DIR):
        """Зберігає поточну карту в levels/gen_*.txt (префікс gen_ відрізняє від сюжетних)."""
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"gen_lvl{self.level_index + 1:02d}_{stamp}.txt"
        path = os.path.join(folder, filename)

        if self.maze.raw_field:
            lines = ["".join(row) for row in self.maze.raw_field]
        else:
            lines = []
            for y, row in enumerate(self.maze.grid):
                lines.append("".join(
                    "@" if (x, y) == self.maze.start else tile.symbol
                    for x, tile in enumerate(row)
                ))

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return f"Карту збережено у {path}"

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
        return f"Game(level={self.level_index + 1}/{self.total_levels}, outcome={self.outcome!r})"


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
    """Читає прогрес: {ім'я: 'DONE' або (рівень, бали, кроки, предмети)}."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    progress = {}
    for line in lines:
        name, status = line.split("=", 1)
        if status == COMPLETED_STATUS:
            progress[name] = COMPLETED_STATUS
        else:
            parts = status.split(",")
            lvl = int(parts[0])
            score = int(parts[1]) if len(parts) > 1 else 0
            steps = int(parts[2]) if len(parts) > 2 else 0
            items = tuple(i for i in parts[3].split("|") if i) if len(parts) > 3 and parts[3] else ()
            progress[name] = (lvl, score, steps, items)
    return progress


def save_progress(path, name, status, score=0, steps=0, items=()):
    """Оновлює прогрес гравця ('DONE' або 'рівень,бали,кроки,предмети') і перезаписує файл."""
    progress = load_progress(path)
    if status == COMPLETED_STATUS:
        progress[name] = COMPLETED_STATUS
    else:
        progress[name] = (status, score, steps, tuple(items))
    with open(path, "w", encoding="utf-8") as f:
        for player, value in progress.items():
            if value == COMPLETED_STATUS:
                text = COMPLETED_STATUS
            else:
                lvl, sc, st, it = value
                text = f"{lvl},{sc},{st},{'|'.join(it)}"
            f.write(f"{player}={text}\n")


# ===================== Консольний вивід =====================

class ConsoleRenderer:
    """Усе, що стосується консолі: малювання поля і ввід. Можна замінити на GUI."""

    PLAYER_VIEW = "😎"
    END_MESSAGES = {"win": "Перемога! 🏁", "lose": "Пастка! Ти програв 💀"}
    ACTIONS = set(DIRECTIONS) | {"Q", "P", "L", "M", "C", "1", "2", "F", "Z"}

    def draw(self, game, last_action=None):
        os.system("cls" if os.name == "nt" else "clear")
        player = game.player

        explored_pct = len(player.visited) * 100 // len(game.maze)
        torches = player.count_item("факел")
        freezes = player.count_item("заморозка")
        bag_info = f"Ф:{torches} З:{freezes} ({len(player.items)}/{MAX_INVENTORY})"
        effects = []
        if player.torch_ticks > 0:
            effects.append(f"Факел:{player.torch_ticks}")
        if game.freeze_ticks > 0:
            effects.append(f"Лід:{game.freeze_ticks}")

        labels = ("Рівень", "Кроків", "Відкрито", "Бали", "Рюкзак", "Хід")
        values = (
            f"{game.level_index + 1}/{game.total_levels}",
            player.steps,
            f"{explored_pct}%",
            player.score,
            bag_info + (f" [{' '.join(effects)}]" if effects else ""),
            last_action or "-",
        )
        print(" | ".join(f"{label}: {value}" for label, value in zip(labels, values)))

        for y, row in enumerate(game.maze.grid):
            chars = []
            for x, tile in enumerate(row):
                pos = (x, y)
                if pos == player.pos:
                    chars.append(self.PLAYER_VIEW)
                elif player.can_see(pos):
                    chars.append(str(tile))
                elif pos in player.visited:
                    # Пам'ять карти за межами світла факела
                    if tile.symbol in ("K", "D", "E", "X", "O", "T", "*"):
                        chars.append(str(tile))
                    elif tile.symbol == "#":
                        chars.append("▒▒")
                    else:
                        chars.append("  ")
                else:
                    chars.append("░░")
            print("".join(chars))

    def ask_action(self):
        while True:
            action = input("Хід (W/A/S/D), 1/F — факел, 2/Z — заморозка, P/L — сейв, C — експорт, M — GUI, Q — вихід: ").strip().upper()
            if action in self.ACTIONS:
                return action
            print("Помилка! Тільки W, A, S, D, 1/F, 2/Z, P, L, C, M або Q.")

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

    def ask_continue_or_restart(self, level_num, score, steps):
        """Питає, чи почати заново з 1-го рівня, чи продовжити зі збереженого рівня."""
        while True:
            choice = input(
                f"Знайдено прогрес: рівень {level_num} (бали: {score}, кроки: {steps}). "
                f"(1 — З 1-го рівня, 2 — Продовжити з рівня {level_num}): "
            ).strip()
            if choice == "1":
                return False
            if choice == "2":
                return True
            print("Введи 1 або 2.")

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
        elif action == "C":
            messages = [game.export_level()]
        elif action in ("1", "F"):
            messages = [game.use_item("факел")]
        elif action in ("2", "Z"):
            messages = [game.use_item("заморозка")]
        else:
            level_before = game.level_index
            messages = game.move(DIRECTIONS[action])
            if game.level_index != level_before:
                save_progress(
                    PROGRESS_FILE,
                    game.player.name,
                    game.level_index,
                    game.player.score,
                    game.player.steps,
                    game.player.items,
                )
        ui.notify(messages)
    return "over"


def main(start_gui=False):
    setup_console()
    ui = ConsoleRenderer()

    # Якщо передано шлях до .txt карти (наприклад levels/gen_....txt) — запускаємо саме її
    args = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    custom_file = args[0] if args else None

    # Перевіряємо сюжетні рівні (та передану карту, якщо є) на старті
    files_to_check = [custom_file] if custom_file else list(STORY_LEVELS.values())
    try:
        for path in files_to_check:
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

    total_levels = 1 if custom_file else TOTAL_LEVELS
    level_index = 0
    player = Player(name)
    if not custom_file:
        saved_status = progress.get(name)
        if isinstance(saved_status, tuple) and saved_status[0] > 0:
            saved_level = min(saved_status[0], total_levels - 1)
            if ui.ask_continue_or_restart(saved_level + 1, saved_status[1], saved_status[2]):
                level_index = saved_level
                player.score = saved_status[1]
                player.steps = saved_status[2]
                for item in saved_status[3]:
                    player.collect(item)
            else:
                save_progress(PROGRESS_FILE, name, 0, 0, 0, ())

    game = Game(player, custom_file=custom_file, level_index=level_index, total_levels=total_levels)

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
                on_level_change=lambda g: save_progress(
                    PROGRESS_FILE, g.player.name, g.level_index, g.player.score, g.player.steps, g.player.items
                ),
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
        if game.outcome == "win" and not game.custom_file:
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
