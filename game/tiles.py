"""Клітинки поля лабіринту та їхня поведінка."""

from .config import MAX_INVENTORY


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
        game.lose_reason = "Пастка! Ти програв"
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
