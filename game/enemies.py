"""Вороги лабіринту: базовий Enemy, переслідувач Stalker (BFS) та Minotaur."""

import random
from collections import deque

from .config import DIRECTIONS, TORCH_VISION_RADIUS


# ===================== Вороги =====================

class Enemy:
    """Базовий ворог у лабіринті. Підкласи визначають алгоритм пошуку шляху."""

    symbol = "?"
    name = "ворог"
    view = "👾"
    steps_per_turn = 1

    def __init__(self, pos):
        self.pos = pos
        self.home_pos = pos
        self.alive = True
        self.chase_ticks = 0
        self.stun_ticks = 0
        self.charge_dir = None

    def is_aggro(self, player):
        """Ворог бачить гравця лише тоді, коли сам перебуває в зоні видимості (поза туманом війни)."""
        return player.can_see(self.pos)

    def _wander_step(self, maze, occupied):
        """Випадковий безпечний крок поблизу точки спавну, поки гравець далеко."""
        cx, cy = self.pos
        candidates = []
        for dx, dy in DIRECTIONS.values():
            nxt = (cx + dx, cy + dy)
            if nxt not in maze or nxt in occupied:
                continue
            if maze.get_tile(nxt).symbol in ("#", "D", "X", "~", "="):
                continue
            if abs(nxt[0] - self.home_pos[0]) + abs(nxt[1] - self.home_pos[1]) <= 4:
                candidates.append(nxt)
        return random.choice(candidates) if candidates else None

    def can_step_on(self, maze, pos, occupied):
        """Чи може ворог зайти у клітинку (стіни, двері й інші живі вороги блокують)."""
        if pos not in maze or pos in occupied:
            return False
        return maze.get_tile(pos).symbol not in ("#", "D")

    def _bfs_next_step(self, maze, target_pos, occupied, blocked_symbols):
        """Повертає перший крок найкоротшого шляху BFS до target_pos, оминаючи blocked_symbols."""
        if self.pos == target_pos:
            return None

        queue = deque([self.pos])
        parent = {self.pos: None}
        found = False

        while queue:
            cur = queue.popleft()
            if cur == target_pos:
                found = True
                break
            cx, cy = cur
            for dx, dy in DIRECTIONS.values():
                nxt = (cx + dx, cy + dy)
                if nxt in parent or nxt not in maze:
                    continue
                if nxt != target_pos and nxt in occupied:
                    continue
                if maze.get_tile(nxt).symbol in blocked_symbols:
                    continue
                parent[nxt] = cur
                queue.append(nxt)

        if not found:
            return None

        step = target_pos
        while parent[step] != self.pos:
            step = parent[step]
        return step

    def choose_step(self, maze, target_pos, occupied, in_sight=True):
        """Повертає наступну клітинку (x, y) або None, якщо кроку немає."""
        return None

    def __str__(self):
        return self.view

    def __repr__(self):
        return f"{type(self).__name__}(pos={self.pos}, alive={self.alive})"


class Stalker(Enemy):
    """Переслідувач (S): шукає найкоротший безпечний шлях до гравця через BFS (обходить X)."""

    symbol = "S"
    name = "переслідувач"
    view = "🥷"
    steps_per_turn = 1

    def choose_step(self, maze, target_pos, occupied, in_sight=True):
        # У темряві поза оглядом гравця не лізе ще й на крихку підлогу (~) та лід (=)
        blocked = {"#", "D", "X"} if in_sight else {"#", "D", "X", "~", "="}
        return self._bfs_next_step(maze, target_pos, occupied, blocked)


class Minotaur(Enemy):
    """Мінотавр (M): у темряві та при наближенні йде 1 кроком, а по прямій лінії таранить (2 кроки) до удару об стіну."""

    symbol = "M"
    name = "мінотавр"
    view = "🐂"
    steps_per_turn = 1

    def find_charge_dir(self, maze, target_pos):
        """Якщо ціль на одній прямій без стін і дверей — повертає напрямок тарана."""
        sx, sy = self.pos
        tx, ty = target_pos
        if (sx, sy) == (tx, ty) or (sx != tx and sy != ty):
            return None
        if abs(tx - sx) + abs(ty - sy) > TORCH_VISION_RADIUS:
            return None
        dx = 0 if sx == tx else (1 if tx > sx else -1)
        dy = 0 if sy == ty else (1 if ty > sy else -1)
        cx, cy = sx + dx, sy + dy
        while (cx, cy) != (tx, ty):
            if maze.get_tile((cx, cy)).symbol in ("#", "D"):
                return None
            cx += dx
            cy += dy
        return (dx, dy)

    def choose_step(self, maze, target_pos, occupied, in_sight=True):
        sx, sy = self.pos
        tx, ty = target_pos
        blocked = ("#", "D") if in_sight else ("#", "D", "X", "~", "=")

        for cand in (
            (sx + (1 if tx > sx else -1), sy) if tx != sx else None,
            (sx, sy + (1 if ty > sy else -1)) if ty != sy else None,
        ):
            if cand is not None and cand in maze and cand not in occupied:
                if maze.get_tile(cand).symbol not in blocked:
                    return cand

        if not in_sight:
            return self._bfs_next_step(maze, target_pos, occupied, {"#", "D", "X", "~", "="})

        return None


ENEMY_CLASSES = {cls.symbol: cls for cls in (Stalker, Minotaur)}
