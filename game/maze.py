"""Поле лабіринту, валідатор карт, перевірка досяжності BFS та процедурний генератор."""

import random
from collections import deque

from .config import DIRECTIONS, ENEMY_MIN_SPAWN_DIST
from .enemies import ENEMY_CLASSES
from .tiles import Door, Exit, Key, TILE_TYPES


# ===================== Лабіринт =====================

class Maze:
    """Поле рівня: матриця об'єктів Tile, доступ grid[y][x]."""

    def __init__(self, grid, start, raw_field=None, enemies=None):
        self.grid = grid
        self.start = start
        self.height = len(grid)
        self.width = len(grid[0])
        self.raw_field = raw_field  # початкова символьна матриця для експорту рівня у .txt
        self.enemies = list(enemies) if enemies else []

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

    @staticmethod
    def enemy_plan_for_level(level_num):
        """Склад ворогів залежно від номера рівня (1 — без ворогів, 2..10 — за наростанням)."""
        if level_num <= 1:
            return ()
        if level_num <= 3:
            return ("M",)
        if level_num <= 6:
            return ("S",)
        if level_num <= 9:
            return ("S", "M")
        return ("S", "M", "M")

    @classmethod
    def generate(cls, level_num):
        """Генерує великий прохідний рівень під номером level_num (1..10)."""
        width = 21 + round((level_num - 1) * 7 / 9) * 2   # від 21 до 35 (непарне для DFS)
        height = 13 + round((level_num - 1) * 4 / 9) * 2  # від 13 до 21
        traps = 2 + level_num
        enemy_symbols = cls.enemy_plan_for_level(level_num)
        field = generate_level_field(width, height, traps, enemy_symbols=enemy_symbols)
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

    known = set(TILE_TYPES) | {"@"} | set(ENEMY_CLASSES)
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
    enemies = [
        ENEMY_CLASSES[cell]((x, y))
        for y, row in enumerate(field)
        for x, cell in enumerate(row)
        if cell in ENEMY_CLASSES
    ]
    grid = [
        # Під гравцем та початковими точками ворогів лежить звичайна підлога
        [TILE_TYPES["." if (cell == "@" or cell in ENEMY_CLASSES) else cell]() for cell in row]
        for row in field
    ]
    raw_copy = [row[:] for row in field]
    maze = Maze(grid, start, raw_field=raw_copy, enemies=enemies)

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


def generate_level_field(width, height, traps, enemy_symbols=()):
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

    # 8. Розставляємо ворогів на безпечній відстані від старту (>= ENEMY_MIN_SPAWN_DIST)
    if enemy_symbols:
        _, safe_parent = _bfs_field_distances(field, start, {"#", "D", "X", "~", "="})
        route_cells = set()
        for target in [key_pos] + [
            (door_pos[0] + dx, door_pos[1] + dy)
            for dx, dy in DIRECTIONS.values()
        ]:
            cur = target
            while cur is not None and cur in safe_parent:
                route_cells.add(cur)
                cur = safe_parent[cur]

        near_route = set(route_cells)
        for rx, ry in route_cells:
            for dx, dy in DIRECTIONS.values():
                near_route.add((rx + dx, ry + dy))

        free_far_a = [
            pos for pos in side_a
            if field[pos[1]][pos[0]] == "."
            and abs(pos[0] - start[0]) + abs(pos[1] - start[1]) >= ENEMY_MIN_SPAWN_DIST
        ]
        route_far_a = [pos for pos in free_far_a if pos in near_route]
        free_far_all = [
            (x, y)
            for y in range(1, height - 1)
            for x in range(1, width - 1)
            if field[y][x] == "."
            and abs(x - start[0]) + abs(y - start[1]) >= ENEMY_MIN_SPAWN_DIST
        ]
        random.shuffle(route_far_a)
        random.shuffle(free_far_a)
        random.shuffle(free_far_all)

        for idx, enemy_sym in enumerate(enemy_symbols):
            if idx == 0:
                pool = route_far_a or free_far_a or free_far_all
            else:
                pool = free_far_all
            chosen = next((p for p in pool if field[p[1]][p[0]] == "."), None)
            if chosen is None:
                fallback = sorted(
                    [
                        (x, y)
                        for y in range(1, height - 1)
                        for x in range(1, width - 1)
                        if field[y][x] == "."
                    ],
                    key=lambda p: abs(p[0] - start[0]) + abs(p[1] - start[1]),
                    reverse=True,
                )
                chosen = fallback[0] if fallback else None
            if chosen is not None:
                field[chosen[1]][chosen[0]] = enemy_sym

    return field
