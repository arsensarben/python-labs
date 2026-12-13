"""Вороги лабіринту: абстрактний Enemy (ABC), тіньова примара Erebus (BFS) та Minotaur."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Collection
from typing import TYPE_CHECKING

from .config import TORCH_VISION_RADIUS, Direction, Position

if TYPE_CHECKING:
    from .engine import Player
    from .maze import Maze


# ===================== Вороги =====================


class Enemy(ABC):
    """Абстрактний базовий ворог у лабіринті. Підкласи реалізують алгоритм вибору кроку."""

    symbol: str = "?"
    name: str = "ворог"
    view: str = "👾"
    steps_per_turn: int = 1

    def __init__(self, pos: Position) -> None:
        self.pos: Position = pos
        self.home_pos: Position = pos
        self.alive: bool = True
        self.chase_ticks: int = 0
        self.stun_ticks: int = 0
        self.charge_dir: Direction | None = None

    def is_aggro(self, player: Player) -> bool:
        """Ворог бачить гравця лише тоді, коли сам перебуває в зоні видимості (поза туманом війни)."""
        return player.can_see(self.pos)

    def _wander_step(
        self,
        maze: Maze,
        occupied: Collection[Position],
        rng: random.Random | None = None,
    ) -> Position | None:
        """Випадковий безпечний крок поблизу точки спавну, поки гравець далеко."""
        candidates: list[Position] = []
        for nxt in maze.neighbors(self.pos):
            if nxt in occupied:
                continue
            if maze.get_tile(nxt).symbol in ("#", "D", "X", "~", "="):
                continue
            if abs(nxt[0] - self.home_pos[0]) + abs(nxt[1] - self.home_pos[1]) <= 4:
                candidates.append(nxt)
        if not candidates:
            return None
        chooser = rng.choice if rng is not None else random.choice
        return chooser(candidates)

    def can_step_on(self, maze: Maze, pos: Position, occupied: Collection[Position]) -> bool:
        """Чи може ворог зайти у клітинку (стіни, двері й інші живі вороги блокують)."""
        if pos not in maze or pos in occupied:
            return False
        return maze.get_tile(pos).symbol not in ("#", "D")

    def _bfs_next_step(
        self,
        maze: Maze,
        target_pos: Position,
        occupied: Collection[Position],
        blocked_symbols: Collection[str],
    ) -> Position | None:
        """Повертає перший крок найкоротшого шляху BFS до target_pos, оминаючи blocked_symbols."""
        if self.pos == target_pos:
            return None

        queue: deque[Position] = deque([self.pos])
        parent: dict[Position, Position | None] = {self.pos: None}
        found = False

        while queue:
            cur = queue.popleft()
            if cur == target_pos:
                found = True
                break
            for nxt in maze.neighbors(cur):
                if nxt in parent:
                    continue
                if nxt != target_pos and nxt in occupied:
                    continue
                if maze.get_tile(nxt).symbol in blocked_symbols:
                    continue
                parent[nxt] = cur
                queue.append(nxt)

        if not found:
            return None

        # Відновлюємо маршрут назад від target_pos до першої клітинки після self.pos
        step = target_pos
        while True:
            prev = parent[step]
            if prev is None or prev == self.pos:
                break
            step = prev
        return step

    @abstractmethod
    def choose_step(
        self,
        maze: Maze,
        target_pos: Position,
        occupied: Collection[Position],
        in_sight: bool = True,
    ) -> Position | None:
        """Повертає наступну клітинку (x, y) або None, якщо кроку немає."""

    def __str__(self) -> str:
        return self.view

    def __repr__(self) -> str:
        return f"{type(self).__name__}(pos={self.pos}, alive={self.alive})"


class Erebus(Enemy):
    """Ереб (S): тіньова примара, шукає найкоротший безпечний шлях до гравця через BFS (обходить X)."""

    symbol = "S"
    name = "Ереб"
    view = "👻"
    steps_per_turn = 1

    def choose_step(
        self,
        maze: Maze,
        target_pos: Position,
        occupied: Collection[Position],
        in_sight: bool = True,
    ) -> Position | None:
        # У темряві поза оглядом гравця не лізе ще й на крихку підлогу (~) та лід (=)
        blocked = {"#", "D", "X"} if in_sight else {"#", "D", "X", "~", "="}
        return self._bfs_next_step(maze, target_pos, occupied, blocked)


class Minotaur(Enemy):
    """Мінотавр (M): у темряві та при наближенні йде 1 кроком, а по прямій лінії таранить (2 кроки) до удару об стіну."""

    symbol = "M"
    name = "Мінотавр"
    view = "🐂"
    steps_per_turn = 1

    def find_charge_dir(self, maze: Maze, target_pos: Position) -> Direction | None:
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

    def choose_step(
        self,
        maze: Maze,
        target_pos: Position,
        occupied: Collection[Position],
        in_sight: bool = True,
    ) -> Position | None:
        """Жадібно скорочує відстань по X або Y (у світлі не обходить пастки, у темряві йде обережніше)."""
        sx, sy = self.pos
        tx, ty = target_pos
        blocked = ("#", "D") if in_sight else ("#", "D", "X", "~", "=")

        # Пробуємо спершу горизонтальний, а потім вертикальний крок у бік гравця
        for cand in (
            (sx + (1 if tx > sx else -1), sy) if tx != sx else None,
            (sx, sy + (1 if ty > sy else -1)) if ty != sy else None,
        ):
            if cand is not None and cand in maze and cand not in occupied:
                if maze.get_tile(cand).symbol not in blocked:
                    return cand

        # Поза оглядом гравця використовуємо обхід перешкод, щоб ворог не застрягав у стіні
        if not in_sight:
            return self._bfs_next_step(maze, target_pos, occupied, {"#", "D", "X", "~", "="})

        return None


ENEMY_CLASSES: dict[str, type[Enemy]] = {cls.symbol: cls for cls in (Erebus, Minotaur)}
