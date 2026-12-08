"""Клітинки поля лабіринту та їхня поліморфна поведінка."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .config import MAX_INVENTORY, Position

if TYPE_CHECKING:
    from .engine import Game, Player


# ===================== Клітинки поля =====================


class Tile:
    """Базова клітинка. Підкласи перевизначають поведінку, движок не перевіряє тип."""

    symbol: str = "?"
    name: str = "невідомо"
    view: str = "??"
    walkable: bool = False
    points: int = 0

    def can_enter(self, player: Player) -> bool:
        """Чи може гравець стати на клітинку."""
        return self.walkable

    def blocked_message(self) -> str | None:
        """Повідомлення, коли пройти не можна (None — мовчки)."""
        return None

    def on_enter(self, game: Game, pos: Position) -> str | None:
        """Реакція на гравця, що став на клітинку. Повертає повідомлення або None."""
        return None

    def passable_for_search(self, doors_open: bool) -> bool:
        """Чи може BFS пройти через клітинку."""
        return self.walkable

    def __str__(self) -> str:
        return self.view

    def __repr__(self) -> str:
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

    def on_enter(self, game: Game, pos: Position) -> str | None:
        game.player.collect(self.name)
        game.maze.set_tile(pos, Floor())
        return f"Ти підібрав {self.name}! +{self.points} балів"


class Door(Tile):
    symbol = "D"
    name = "двері"
    view = "🔒"

    def can_enter(self, player: Player) -> bool:
        return player.has("ключ")

    def blocked_message(self) -> str | None:
        return "Двері зачинено! Знайди ключ 'K'."

    def on_enter(self, game: Game, pos: Position) -> str | None:
        game.maze.set_tile(pos, Floor())  # двері відчинено назавжди
        return None

    def passable_for_search(self, doors_open: bool) -> bool:
        return doors_open


class Exit(Tile):
    symbol = "E"
    name = "вихід"
    view = "🏁"
    walkable = True
    points = 100

    def on_enter(self, game: Game, pos: Position) -> str | None:
        return game.complete_level()


class Trap(Tile):
    symbol = "X"
    name = "пастка"
    view = "☠️ "
    walkable = True

    def on_enter(self, game: Game, pos: Position) -> str | None:
        game.outcome = "lose"
        game.lose_reason = "Пастка! Ти програв"
        return None

    def passable_for_search(self, doors_open: bool) -> bool:
        return False  # пастка смертельна, BFS її обходить


class Portal(Tile):
    symbol = "O"
    name = "портал"
    view = "🌀"
    walkable = True

    def on_enter(self, game: Game, pos: Position) -> str | None:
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

    def on_enter(self, game: Game, pos: Position) -> str | None:
        if game.freeze_ticks > 0:
            return "Крихка підлога втримала тебе завдяки заморозці!"
        game.maze.set_tile(pos, Trap())
        return "Підлога під ногами тріснула — позаду пастка!"


class Ice(Tile):
    symbol = "="
    name = "лід"
    view = "=="
    walkable = True

    def on_enter(self, game: Game, pos: Position) -> str | None:
        # Ковзання на 1 клітинку далі за напрямком ходу, якщо там безпечно і немає іншого льоду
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
    reward: int = 5

    def on_enter(self, game: Game, pos: Position) -> str | None:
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
    reward: int = 5

    def on_enter(self, game: Game, pos: Position) -> str | None:
        if not game.player.collect(self.name):
            return f"Рюкзак заповнений ({MAX_INVENTORY}/{MAX_INVENTORY})! Використай 1 або 2."
        game.player.score += self.reward
        game.maze.set_tile(pos, Floor())
        return f"Підібрано кристал заморозки! +{self.reward} балів (клавіша 2/Z)"


class AegisShield(Tile):
    symbol = "A"
    name = "егіда"
    view = "🛡️ "
    walkable = True
    reward: int = 10

    def on_enter(self, game: Game, pos: Position) -> str | None:
        if not game.player.collect(self.name):
            return f"Рюкзак заповнений ({MAX_INVENTORY}/{MAX_INVENTORY})! Використай 1 або 2."
        game.player.score += self.reward
        game.maze.set_tile(pos, Floor())
        return f"Підібрано щит Егіда! +{self.reward} балів (автозахист від 1 атаки)"


# Символ у файлі -> клас клітинки
TILE_TYPES: dict[str, type[Tile]] = {
    cls.symbol: cls
    for cls in (Floor, Wall, Key, Door, Exit, Trap, Portal, CrackedFloor, Ice, Torch, FreezeCrystal, AegisShield)
}
