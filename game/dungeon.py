"""Процедурний генератор підземель (BSP-розбиття кімнат + остовне дерево Пріма + петльові коридори)."""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import NamedTuple

from .config import AEGIS_SPAWN_CHANCE, DIRECTIONS, ENEMY_MIN_SPAWN_DIST, Position


@dataclass(frozen=True)
class Room:
    """Прямокутна кімната підземелля (координати внутрішньої підлоги, без стін)."""

    x: int
    y: int
    w: int
    h: int

    @property
    def x2(self) -> int:
        """Права межа кімнати (включно)."""
        return self.x + self.w - 1

    @property
    def y2(self) -> int:
        """Нижня межа кімнати (включно)."""
        return self.y + self.h - 1

    @property
    def center(self) -> Position:
        """Центральна клітинка кімнати (орієнтир для з'єднання коридорами MST)."""
        return (self.x + self.w // 2, self.y + self.h // 2)

    def cells(self) -> list[Position]:
        """Усі клітинки підлоги всередині кімнати."""
        return [(cx, cy) for cy in range(self.y, self.y + self.h) for cx in range(self.x, self.x + self.w)]

    def overlaps(self, other: Room, padding: int = 1) -> bool:
        """True, якщо кімнати перетинаються або ближчі ніж на `padding` клітинок стіни."""
        return not (
            self.x2 + padding < other.x
            or other.x2 + padding < self.x
            or self.y2 + padding < other.y
            or other.y2 + padding < self.y
        )

    def contains_with_padding(self, pos: Position, padding: int = 1) -> bool:
        """True, якщо точка потрапляє у кімнату або її охоронну рамку товщиною `padding`."""
        px, py = pos
        return (self.x - padding) <= px <= (self.x2 + padding) and (self.y - padding) <= py <= (self.y2 + padding)


@dataclass
class _BSPNode:
    """Вузол бінарного дерева розбиття простору (BSP)."""

    x: int
    y: int
    w: int
    h: int
    left: _BSPNode | None = None
    right: _BSPNode | None = None

    @property
    def is_leaf(self) -> bool:
        return self.left is None and self.right is None


class _SplittableLeaf(NamedTuple):
    """Листок BSP, придатний до подальшого розбиття, разом з індексом і допустимими напрямками."""

    idx: int
    node: _BSPNode
    dirs: list[str]


def _bsp_leaves(width: int, height: int, rng: random.Random, min_rooms: int = 5) -> list[_BSPNode]:
    """Рекурсивно ділить внутрішню область карти на неперетинні прямокутні листки BSP.

    Кожен листок має мінімальний розмір, достатній для кімнати >= 3x3 із проміжком стіни >= 1.
    """
    min_leaf_w = 5  # кімната >= 3 + 1 клітинка відступу/стіни між листками (справа/зліва)
    min_leaf_h = 5
    root = _BSPNode(1, 1, width - 2, height - 2)
    leaves: list[_BSPNode] = [root]

    target_rooms = max(min_rooms, min(9, (width * height) // 70))

    while len(leaves) < target_rooms:
        splittable: list[_SplittableLeaf] = []
        for idx, leaf in enumerate(leaves):
            dirs: list[str] = []
            # Залишаємо 1 клітинку стіни між лівою і правою (або верхньою й нижньою) частинами
            if leaf.w >= min_leaf_w * 2 + 1:
                dirs.append("V")
            if leaf.h >= min_leaf_h * 2 + 1:
                dirs.append("H")
            if dirs:
                splittable.append(_SplittableLeaf(idx, leaf, dirs))

        if not splittable:
            break

        # Частіше ділимо найбільший листок, щоб кімнати були збалансовані за площею
        splittable.sort(key=lambda item: item.node.w * item.node.h, reverse=True)
        pick_pool = splittable[: max(1, min(3, len(splittable)))]
        idx, node, dirs = rng.choice(pick_pool)

        if len(dirs) == 2:
            if node.w > node.h * 1.35:
                orientation = "V"
            elif node.h > node.w * 1.35:
                orientation = "H"
            else:
                orientation = rng.choice(dirs)
        else:
            orientation = dirs[0]

        if orientation == "V":
            split_min = min_leaf_w
            split_max = node.w - min_leaf_w - 1
            split = rng.randint(split_min, split_max)
            node.left = _BSPNode(node.x, node.y, split, node.h)
            node.right = _BSPNode(node.x + split + 1, node.y, node.w - split - 1, node.h)
        else:
            split_min = min_leaf_h
            split_max = node.h - min_leaf_h - 1
            split = rng.randint(split_min, split_max)
            node.left = _BSPNode(node.x, node.y, node.w, split)
            node.right = _BSPNode(node.x, node.y + split + 1, node.w, node.h - split - 1)

        leaves.pop(idx)
        leaves.extend([node.left, node.right])

    return leaves


def _carve_rooms_in_leaves(leaves: Sequence[_BSPNode], rng: random.Random) -> list[Room]:
    """Створює по одній прямокутній кімнаті всередині кожного листка BSP."""
    rooms: list[Room] = []
    for leaf in leaves:
        max_w = min(7, leaf.w)
        max_h = min(5, leaf.h)
        min_w = min(4, max_w) if max_w >= 4 else max_w
        min_h = min(3, max_h)
        rw = rng.randint(min_w, max_w)
        rh = rng.randint(min_h, max_h)
        rx = leaf.x + rng.randint(0, leaf.w - rw)
        ry = leaf.y + rng.randint(0, leaf.h - rh)
        rooms.append(Room(rx, ry, rw, rh))
    return rooms


def _fallback_grid_rooms(width: int, height: int, rng: random.Random) -> list[Room]:
    """Резервна розкладка 3x2 неперетинних кімнат для малих карт (гарантія >= 5 кімнат)."""
    inner_w = width - 2
    inner_h = height - 2
    cols = 3
    rows = 2
    cell_w = (inner_w - (cols - 1)) // cols
    cell_h = (inner_h - (rows - 1)) // rows
    rooms: list[Room] = []
    for r in range(rows):
        for c in range(cols):
            bx = 1 + c * (cell_w + 1)
            by = 1 + r * (cell_h + 1)
            rw = max(3, min(cell_w, rng.randint(max(3, cell_w - 1), cell_w)))
            rh = max(3, min(cell_h, rng.randint(max(3, cell_h - 1), cell_h)))
            rx = bx + rng.randint(0, max(0, cell_w - rw))
            ry = by + rng.randint(0, max(0, cell_h - rh))
            rooms.append(Room(rx, ry, rw, rh))
    return rooms


def _prim_mst(rooms: Sequence[Room]) -> list[tuple[int, int]]:
    """Мінімальне остовне дерево (алгоритм Пріма) по манхеттенських відстанях між центрами кімнат."""
    n = len(rooms)
    if n <= 1:
        return []

    # На кожному кроці додаємо найкоротше ребро від уже підключеної кімнати до ще непідключеної
    in_tree = {0}
    edges: list[tuple[int, int]] = []
    while len(in_tree) < n:
        best_edge: tuple[int, int] | None = None
        best_dist = 10**9
        for u in in_tree:
            ux, uy = rooms[u].center
            for v in range(n):
                if v in in_tree:
                    continue
                vx, vy = rooms[v].center
                d = abs(ux - vx) + abs(uy - vy)
                if d < best_dist:
                    best_dist = d
                    best_edge = (u, v)
        if best_edge is None:
            raise RuntimeError("Не вдалося побудувати мінімальне остовне дерево кімнат.")
        edges.append(best_edge)
        in_tree.add(best_edge[1])
    return edges


def _l_corridor_points(a: Position, b: Position, horiz_first: bool) -> list[Position]:
    """Повертає впорядкований список клітинок Г-подібного коридору від a до b."""
    ax, ay = a
    bx, by = b
    points: list[Position] = [(ax, ay)]
    cx, cy = ax, ay
    if horiz_first:
        step_x = 1 if bx > cx else -1
        while cx != bx:
            cx += step_x
            points.append((cx, cy))
        step_y = 1 if by > cy else -1
        while cy != by:
            cy += step_y
            points.append((cx, cy))
    else:
        step_y = 1 if by > cy else -1
        while cy != by:
            cy += step_y
            points.append((cx, cy))
        step_x = 1 if bx > cx else -1
        while cx != bx:
            cx += step_x
            points.append((cx, cy))
    return points


def _bfs_path_avoiding(
    width: int,
    height: int,
    start: Position,
    goal: Position,
    forbidden: set[Position],
) -> list[Position] | None:
    """Найкоротший шлях на сітці 1..w-2 x 1..h-2, який оминає заборонені клітинки."""
    queue: deque[Position] = deque([start])
    parent: dict[Position, Position | None] = {start: None}
    while queue:
        cur = queue.popleft()
        if cur == goal:
            path: list[Position] = []
            node: Position | None = goal
            while node is not None:
                path.append(node)
                node = parent[node]
            path.reverse()
            return path
        cx, cy = cur
        for dx, dy in DIRECTIONS.values():
            nx, ny = cx + dx, cy + dy
            nxt = (nx, ny)
            if nxt in parent or not (1 <= nx < width - 1 and 1 <= ny < height - 1):
                continue
            if nxt != goal and nxt in forbidden:
                continue
            parent[nxt] = cur
            queue.append(nxt)
    return None


def _creates_wide_corridor(
    field: list[list[str]],
    points: Sequence[Position],
    room_cells: set[Position],
) -> int:
    """Рахує, скільки клітинок коридору поза кімнатами утворять 2x2 широкі коридори."""
    new_pts = set(points)
    bad = 0
    height, width = len(field), len(field[0])
    # Перевіряємо всі чотири 2x2 квадрати навколо кожної клітинки коридору поза кімнатами:
    # якщо квадрат повністю стане підлогою, коридор «злипнеться» у подвійну ширину
    for px, py in points:
        if (px, py) in room_cells:
            continue
        for ox, oy in ((0, 0), (-1, 0), (0, -1), (-1, -1)):
            sq = [(px + ox + dx, py + oy + dy) for dx in (0, 1) for dy in (0, 1)]
            if not all(0 <= sx < width and 0 <= sy < height for sx, sy in sq):
                continue
            if all((sx, sy) in new_pts or field[sy][sx] != "#" for sx, sy in sq):
                if any((sx, sy) not in room_cells for sx, sy in sq):
                    bad += 1
                    break
    return bad


def _carve_corridor_avoiding(
    field: list[list[str]],
    start: Position,
    goal: Position,
    forbidden: set[Position],
    rng: random.Random,
    room_cells: set[Position],
    strict_narrow: bool = False,
) -> bool:
    """Прорізає коридор між двома кімнатами, уникаючи охоронної зони виходу й злипання коридорів."""
    order = [True, False] if rng.random() < 0.5 else [False, True]
    valid_options: list[tuple[int, list[Position]]] = []
    for horiz_first in order:
        pts = _l_corridor_points(start, goal, horiz_first=horiz_first)
        if any(pt in forbidden for pt in pts):
            continue
        wide_penalty = _creates_wide_corridor(field, pts, room_cells)
        if strict_narrow and wide_penalty > 0:
            continue
        valid_options.append((wide_penalty, pts))

    if valid_options:
        valid_options.sort(key=lambda item: item[0])
        chosen = valid_options[0][1]
        for px, py in chosen:
            field[py][px] = "."
        return True

    if strict_narrow:
        return False

    fallback = _bfs_path_avoiding(len(field[0]), len(field), start, goal, forbidden)
    if fallback is None:
        return False
    for px, py in fallback:
        field[py][px] = "."
    return True


def _bfs_distances(
    field: list[list[str]],
    start: Position,
    blocked: Collection[str],
) -> tuple[dict[Position, int], dict[Position, Position | None]]:
    """BFS по символьній матриці підземелля."""
    height, width = len(field), len(field[0])
    dist: dict[Position, int] = {start: 0}
    parent: dict[Position, Position | None] = {start: None}
    queue: deque[Position] = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in DIRECTIONS.values():
            nx, ny = x + dx, y + dy
            if (nx, ny) in dist or not (0 <= ny < height and 0 <= nx < width):
                continue
            if field[ny][nx] in blocked:
                continue
            dist[(nx, ny)] = dist[(x, y)] + 1
            parent[(nx, ny)] = (x, y)
            queue.append((nx, ny))
    return dist, parent


def _safe_connected(
    field: list[list[str]],
    start: Position,
    zone_a: set[Position],
    all_walkable: set[Position],
    extra_blocked: Collection[str] = (),
) -> bool:
    """Перевіряє, що всі безпечні клітинки лишаються зв'язними після додавання небезпек."""
    blocked_base = {"#", "X", "~"} | set(extra_blocked)
    reach_a = set(_bfs_distances(field, start, blocked_base | {"D"})[0])
    safe_a = {pos for pos in zone_a if field[pos[1]][pos[0]] not in blocked_base}
    if not safe_a <= reach_a:
        return False

    reach_all = set(_bfs_distances(field, start, blocked_base)[0])
    safe_all = {pos for pos in all_walkable if field[pos[1]][pos[0]] not in blocked_base}
    return safe_all <= reach_all


def _is_room_interior_hazard_ok(field: list[list[str]], x: int, y: int) -> bool:
    """Не ставимо пастки/крихку підлогу впритул до іншої небезпеки або у вузькому дверному проході."""
    if any(field[y + dy][x + dx] in ("X", "~") for dx, dy in DIRECTIONS.values()):
        return False
    # У вузькому коридорі (прохід лише по вертикалі або лише по горизонталі) пастки не ставимо
    horiz_open = field[y][x - 1] != "#" and field[y][x + 1] != "#"
    vert_open = field[y - 1][x] != "#" and field[y + 1][x] != "#"
    return horiz_open and vert_open


def generate_dungeon_layout(
    width: int,
    height: int,
    traps: int,
    enemy_symbols: Sequence[str] = (),
    seed: int | None = None,
) -> tuple[list[list[str]], list[Room]]:
    """Генерує підземелля (BSP-кімнати + остовне дерево Пріма + петлі в Зоні А) і повертає (матриця, кімнати)."""
    rng = random.Random(seed)
    field: list[list[str]] = [["#"] * width for _ in range(height)]

    # 1. Будуємо >= 5 неперетинних прямокутних кімнат через BSP (з резервною сіткою для дуже малих карт)
    leaves = _bsp_leaves(width, height, rng, min_rooms=5)
    rooms = _carve_rooms_in_leaves(leaves, rng)
    if len(rooms) < 5:
        rooms = _fallback_grid_rooms(width, height, rng)

    for room in rooms:
        for rx, ry in room.cells():
            field[ry][rx] = "."

    # 2. Будуємо мінімальне остовне дерево (Prim) між кімнатами
    mst_edges = _prim_mst(rooms)
    adj: dict[int, list[int]] = {i: [] for i in range(len(rooms))}
    for u, v in mst_edges:
        adj[u].append(v)
        adj[v].append(u)

    # 3. Обираємо стартову кімнату (найближчу до (1, 1)) та найвіддаленішу листкову кімнату під вихід (Зона Б)
    start_idx = min(range(len(rooms)), key=lambda i: rooms[i].center[0] + rooms[i].center[1])
    room_dist: dict[int, int] = {start_idx: 0}
    q_rooms: deque[int] = deque([start_idx])
    while q_rooms:
        cur = q_rooms.popleft()
        for nb in adj[cur]:
            if nb not in room_dist:
                room_dist[nb] = room_dist[cur] + 1
                q_rooms.append(nb)

    mst_leaves = [i for i in range(len(rooms)) if i != start_idx and len(adj[i]) == 1]
    exit_idx = max(mst_leaves or [i for i in range(len(rooms)) if i != start_idx], key=lambda i: room_dist[i])
    exit_room = rooms[exit_idx]
    exit_parent_idx = adj[exit_idx][0]

    # Охоронна рамка кімнати виходу — жоден коридор Зони А не може її зачепити
    exit_halo: set[Position] = {
        (x, y)
        for y in range(max(1, exit_room.y - 1), min(height - 1, exit_room.y2 + 2))
        for x in range(max(1, exit_room.x - 1), min(width - 1, exit_room.x2 + 2))
    }

    # 4. Прорізаємо MST-коридори Зони А (всі ребра, що не ведуть у кімнату виходу)
    all_room_cells: set[Position] = {cell for room in rooms for cell in room.cells()}
    mst_edge_set = {(min(u, v), max(u, v)) for u, v in mst_edges}
    for u, v in mst_edges:
        if u == exit_idx or v == exit_idx:
            continue
        _carve_corridor_avoiding(field, rooms[u].center, rooms[v].center, exit_halo, rng, all_room_cells)

    # 5. Додаємо петльові коридори в Зоні А (спершу закриваємо глухі кімнати ступеня 1, щоб легко мансити від ворогів)
    zone_a_indices = [i for i in range(len(rooms)) if i != exit_idx]
    zone_a_deg: dict[int, int] = {i: 0 for i in zone_a_indices}
    for u, v in mst_edges:
        if u != exit_idx and v != exit_idx:
            zone_a_deg[u] += 1
            zone_a_deg[v] += 1

    extra_pairs: list[tuple[int, int, int]] = []
    for i_pos, u in enumerate(zone_a_indices):
        for v in zone_a_indices[i_pos + 1 :]:
            pair = (min(u, v), max(u, v))
            if pair in mst_edge_set:
                continue
            ux, uy = rooms[u].center
            vx, vy = rooms[v].center
            extra_pairs.append((abs(ux - vx) + abs(uy - vy), u, v))

    loops_added = 0
    max_loops = min(3, max(2, len(zone_a_indices) // 2))
    used_pairs: set[tuple[int, int]] = set()
    while loops_added < max_loops:
        candidates_now = [
            (
                0 if (zone_a_deg[u] <= 1 and zone_a_deg[v] <= 1) else (1 if (zone_a_deg[u] <= 1 or zone_a_deg[v] <= 1) else 2),
                dist_uv,
                u,
                v,
            )
            for dist_uv, u, v in extra_pairs
            if (min(u, v), max(u, v)) not in used_pairs
        ]
        if not candidates_now:
            break
        candidates_now.sort()
        picked = False
        for _, _, u, v in candidates_now:
            key_pair = (min(u, v), max(u, v))
            used_pairs.add(key_pair)
            if _carve_corridor_avoiding(
                field, rooms[u].center, rooms[v].center, exit_halo, rng, all_room_cells, strict_narrow=True
            ):
                zone_a_deg[u] += 1
                zone_a_deg[v] += 1
                loops_added += 1
                picked = True
                break
        if not picked:
            break

    # 6. Прорізаємо єдиний вхідний коридор у кімнату виходу та ставимо двері D точно на 1-клітинному порозі
    zone_a_walkable = set(_bfs_distances(field, rooms[start_idx].center, {"#"})[0])
    exit_room_cells = set(exit_room.cells())
    exit_border: set[Position] = {
        (ex + dx, ey + dy)
        for ex, ey in exit_room_cells
        for dx, dy in DIRECTIONS.values()
        if (ex + dx, ey + dy) not in exit_room_cells
        and 1 <= ex + dx < width - 1
        and 1 <= ey + dy < height - 1
    }

    bridge_path: list[Position] | None = None
    best_bridge_len = 10**9
    for horiz_first in (True, False):
        cand = _l_corridor_points(rooms[exit_parent_idx].center, exit_room.center, horiz_first=horiz_first)
        # Зупиняємось на ПЕРШІЙ клітинці, ортогонально сусідній із кімнатою виходу — саме там стоятимуть двері D
        trimmed: list[Position] = []
        for pt in cand:
            trimmed.append(pt)
            if pt in exit_border:
                break
        if not trimmed or trimmed[-1] not in exit_border:
            continue
        last_a = max((i for i, pt in enumerate(trimmed) if pt in zone_a_walkable), default=0)
        segment = trimmed[last_a:]
        if len(segment) < best_bridge_len:
            best_bridge_len = len(segment)
            bridge_path = segment

    if bridge_path is None:
        raw_path = _bfs_path_avoiding(width, height, rooms[exit_parent_idx].center, exit_room.center, set())
        if raw_path is not None:
            trimmed_fb: list[Position] = []
            for pt in raw_path:
                trimmed_fb.append(pt)
                if pt in exit_border:
                    break
            if trimmed_fb and trimmed_fb[-1] in exit_border:
                last_a_fb = max((i for i, pt in enumerate(trimmed_fb) if pt in zone_a_walkable), default=0)
                bridge_path = trimmed_fb[last_a_fb:]
    if bridge_path is None:
        raise RuntimeError("Не вдалося прокласти вхідний коридор до кімнати виходу.")
    door_pos = bridge_path[-1]
    for px, py in bridge_path[:-1]:
        field[py][px] = "."
    field[door_pos[1]][door_pos[0]] = "D"

    # 7. Розставляємо старт @, вихід E та ключ K (ключ — у найвіддаленішій кімнаті Зони А)
    start_pos = rooms[start_idx].center
    exit_pos = exit_room.center

    dist_a, _ = _bfs_distances(field, start_pos, {"#", "D"})
    side_a = set(dist_a)

    # Обираємо ключ у кімнаті Зони А, найдальшій від старту
    key_room_candidates = [pos for i in zone_a_indices if i != start_idx for pos in rooms[i].cells() if pos in dist_a]
    if not key_room_candidates:
        key_room_candidates = [pos for pos in side_a if pos != start_pos]
    key_pos = max(key_room_candidates, key=lambda pos: dist_a[pos])

    field[start_pos[1]][start_pos[0]] = "@"
    field[exit_pos[1]][exit_pos[0]] = "E"
    field[key_pos[1]][key_pos[0]] = "K"

    # 8. Парні портали O у двох далеких кімнатах Зони А — зручний шлях відступу від погоні
    room_cells_a = [
        pos
        for i in zone_a_indices
        for pos in rooms[i].cells()
        if field[pos[1]][pos[0]] == "." and abs(pos[0] - start_pos[0]) + abs(pos[1] - start_pos[1]) > 3
    ]
    rng.shuffle(room_cells_a)
    if len(room_cells_a) >= 2:
        p1 = room_cells_a[0]
        far_p = [p for p in room_cells_a[1:] if abs(p[0] - p1[0]) + abs(p[1] - p1[1]) >= 8]
        if far_p:
            p2 = far_p[0]
            field[p1[1]][p1[0]] = "O"
            field[p2[1]][p2[0]] = "O"

    # 9. Безпечно розставляємо пастки X, крихку підлогу ~, лід =, факели T і кристали заморозки *
    all_walkable = set(_bfs_distances(field, start_pos, {"#"})[0])
    hazard_candidates = [
        pos
        for i, room in enumerate(rooms)
        for pos in room.cells()
        if field[pos[1]][pos[0]] == "."
        and i != start_idx
        and abs(pos[0] - start_pos[0]) + abs(pos[1] - start_pos[1]) > 3
        and abs(pos[0] - door_pos[0]) + abs(pos[1] - door_pos[1]) > 1
        and abs(pos[0] - exit_pos[0]) + abs(pos[1] - exit_pos[1]) > 1
    ]
    rng.shuffle(hazard_candidates)

    trap_limit = min(traps, max(4, len(rooms)))
    placed_traps = 0
    for tx, ty in hazard_candidates:
        if placed_traps >= trap_limit:
            break
        if not _is_room_interior_hazard_ok(field, tx, ty):
            continue
        field[ty][tx] = "X"
        if _safe_connected(field, start_pos, side_a, all_walkable):
            placed_traps += 1
        else:
            field[ty][tx] = "."

    for symbol, limit in (("~", 3), ("=", 3)):
        added = 0
        for px, py in hazard_candidates:
            if added >= limit or field[py][px] != ".":
                continue
            if not _is_room_interior_hazard_ok(field, px, py):
                continue
            field[py][px] = symbol
            if _safe_connected(field, start_pos, side_a, all_walkable, extra_blocked=("=",)):
                added += 1
            else:
                field[py][px] = "."

    item_candidates = [
        pos
        for i in zone_a_indices
        for pos in rooms[i].cells()
        if field[pos[1]][pos[0]] == "." and abs(pos[0] - start_pos[0]) + abs(pos[1] - start_pos[1]) > 2
    ]
    rng.shuffle(item_candidates)
    for symbol, limit in (("T", 2), ("*", 2)):
        for _ in range(min(limit, len(item_candidates))):
            px, py = item_candidates.pop()
            field[py][px] = symbol
    if item_candidates and rng.random() < AEGIS_SPAWN_CHANCE:
        px, py = item_candidates.pop()
        field[py][px] = "A"

    # 10. Розставляємо ворогів у далеких кімнатах (ніколи в стартовій кімнаті й не ближче ENEMY_MIN_SPAWN_DIST)
    if enemy_symbols:
        far_rooms_a = [
            pos
            for i in zone_a_indices
            if i != start_idx
            for pos in rooms[i].cells()
            if field[pos[1]][pos[0]] == "."
            and abs(pos[0] - start_pos[0]) + abs(pos[1] - start_pos[1]) >= ENEMY_MIN_SPAWN_DIST
        ]
        far_all = [
            pos
            for i, room in enumerate(rooms)
            if i != start_idx
            for pos in room.cells()
            if field[pos[1]][pos[0]] == "."
            and abs(pos[0] - start_pos[0]) + abs(pos[1] - start_pos[1]) >= ENEMY_MIN_SPAWN_DIST
        ]
        rng.shuffle(far_rooms_a)
        rng.shuffle(far_all)

        for idx, enemy_sym in enumerate(enemy_symbols):
            pool = (far_rooms_a or far_all) if idx == 0 else far_all
            chosen = next((p for p in pool if field[p[1]][p[0]] == "."), None)
            if chosen is None:
                fallback = sorted(
                    [
                        pos
                        for i, room in enumerate(rooms)
                        if i != start_idx
                        for pos in room.cells()
                        if field[pos[1]][pos[0]] == "."
                    ],
                    key=lambda p: abs(p[0] - start_pos[0]) + abs(p[1] - start_pos[1]),
                    reverse=True,
                )
                chosen = fallback[0] if fallback else None
            if chosen is not None:
                field[chosen[1]][chosen[0]] = enemy_sym

    return field, rooms


def generate_dungeon_field(
    width: int,
    height: int,
    traps: int,
    enemy_symbols: Sequence[str] = (),
    seed: int | None = None,
) -> list[list[str]]:
    """Повертає символьну матрицю підземелля (обгортка над generate_dungeon_layout)."""
    field, _ = generate_dungeon_layout(width, height, traps, enemy_symbols=enemy_symbols, seed=seed)
    return field
