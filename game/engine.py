"""Ігровий рушій: стан гравця (Player) та правила гри (Game) без вводу/виводу."""

from __future__ import annotations

import os
import pickle
from collections.abc import Callable, Sequence
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any, Concatenate, ParamSpec, TypeVar

from .config import (
    AEGIS_STUN_TURNS,
    DIRECTIONS,
    ENDLESS_KEY_SUFFIX,
    ENEMY_KILL_BONUS,
    ENEMY_REST_INTERVAL,
    FREEZE_DURATION,
    LEVELS_DIR,
    MAX_INVENTORY,
    MINOTAUR_STUN_TURNS,
    STORY_LEVELS,
    TORCH_DURATION,
    TORCH_VISION_RADIUS,
    TOTAL_LEVELS,
    VISION_RADIUS,
    Direction,
    Position,
)
from .enemies import Enemy, Minotaur
from .exceptions import SaveLoadError
from .maze import Maze, build_maze_from_field
from .tiles import Floor, Key

P = ParamSpec("P")
R = TypeVar("R")


def _empty_messages() -> list[str]:
    return []


def _game_over_message() -> str | None:
    return "Гру вже завершено."


def require_active_game(
    default_factory: Callable[[], R],
) -> Callable[[Callable[Concatenate[Game, P], R]], Callable[Concatenate[Game, P], R]]:
    """Декоратор: виконує метод Game лише поки партія активна, інакше повертає default_factory()."""

    def decorator(func: Callable[Concatenate[Game, P], R]) -> Callable[Concatenate[Game, P], R]:
        @wraps(func)
        def wrapper(self: Game, *args: P.args, **kwargs: P.kwargs) -> R:
            if self.is_over:
                return default_factory()
            return func(self, *args, **kwargs)

        return wrapper

    return decorator


# ===================== Гравець =====================


class Player:
    """Стан гравця: позиція, рюкзак із лімітом місткості, бали, кроки, факел."""

    def __init__(self, name: str, pos: Position = (0, 0)) -> None:
        self.name: str = name
        self.pos: Position = pos
        self.__has_key: bool = False
        self.__inventory: list[str] = []  # __private (name mangling): рюкзак до MAX_INVENTORY предметів
        self.visited: set[Position] = {pos}
        self._score: int = 0  # _protected: керуємо через @property score
        self.steps: int = 0
        self.torch_ticks: int = 0

    @property
    def score(self) -> int:
        """Поточна кількість балів гравця (керується через валідований setter)."""
        return self._score

    @score.setter
    def score(self, value: int) -> None:
        """Забороняє від'ємний рахунок, захищаючи інваріант стану гравця."""
        if value < 0:
            raise ValueError("бали не можуть бути від'ємними")
        self._score = value

    @property
    def vision_radius(self) -> int:
        """Радіус огляду збільшується, доки горить факел."""
        return TORCH_VISION_RADIUS if self.torch_ticks > 0 else VISION_RADIUS

    @property
    def items(self) -> tuple[str, ...]:
        """Предмети в рюкзаку тільки для читання."""
        return tuple(self.__inventory)

    def can_see(self, pos: Position, radius: int | None = None) -> bool:
        """Чи потрапляє клітинка в коло огляду навколо гравця."""
        if radius is None:
            radius = self.vision_radius
        px, py = self.pos
        x, y = pos
        return (x - px) ** 2 + (y - py) ** 2 <= radius**2

    def reveal_around(self, maze: Maze, radius: int | None = None) -> None:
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

    def move_to(self, pos: Position) -> None:
        """Переносить гравця на клітинку pos, додає її у visited та збільшує лічильник кроків."""
        self.pos = pos
        self.visited.add(pos)
        self.steps += 1

    def collect(self, item: str) -> bool:
        """Кладе ключ у кишеню або активний предмет у рюкзак (до MAX_INVENTORY)."""
        if item == "ключ":
            self.__has_key = True
            return True
        if len(self.__inventory) >= MAX_INVENTORY:
            return False
        self.__inventory.append(item)
        return True

    def consume_item(self, item: str) -> bool:
        """Використовує один предмет із рюкзака. Повертає True, якщо він був."""
        if item not in self.__inventory:
            return False
        self.__inventory.remove(item)
        return True

    def count_item(self, item: str) -> int:
        """Скільки одиниць предмета `item` лежить у рюкзаку."""
        return self.__inventory.count(item)

    def restore_items(self, items: Sequence[str]) -> None:
        """Відновлює вміст рюкзака (використовується при рестарті поточного рівня)."""
        self.__inventory = list(items)[:MAX_INVENTORY]

    def tick_effects(self) -> None:
        """Зменшує таймери особистих ефектів гравця (факел) на 1 хід."""
        if self.torch_ticks > 0:
            self.torch_ticks -= 1

    def has(self, item: str) -> bool:
        """Перевіряє наявність ключа в кишені або предмета в рюкзаку."""
        return self.__has_key if item == "ключ" else item in self.__inventory

    def start_level(self, pos: Position, maze: Maze | None = None) -> None:
        """Новий рівень: ключ і відкриті клітинки скидаються; рюкзак, бали й кроки лишаються."""
        self.pos = pos
        self.__has_key = False
        self.visited = {pos}
        if maze is not None:
            self.reveal_around(maze)

    def __str__(self) -> str:
        return f"{self.name}: {self._score} балів, {self.steps} кроків"

    def __repr__(self) -> str:
        return f"Player(name={self.name!r}, pos={self.pos}, score={self._score})"


# ===================== Гра (движок) =====================


class Game:
    """Правила гри. Нічого не друкує: повертає повідомлення для рендера."""

    def __init__(
        self,
        player: Player,
        custom_file: str | Path | None = None,
        level_index: int = 0,
        total_levels: int = TOTAL_LEVELS,
        seed: int | None = None,
        level_style: str | None = None,
        endless: bool = False,
    ) -> None:
        self.player: Player = player
        self.custom_file: str | None = str(custom_file) if custom_file is not None else None
        self.endless: bool = endless and self.custom_file is None
        self.total_levels: int = 1 if self.custom_file else total_levels
        self.level_index: int = level_index
        self.seed: int | None = seed
        self.level_style: str | None = "endless" if self.endless else level_style
        self.outcome: str | None = None  # None, "win" або "lose"
        self.lose_reason: str | None = None
        self.freeze_ticks: int = 0
        self.last_direction: Direction = (0, 0)
        self.maze: Maze = self._create_level_maze()
        self.player.start_level(self.maze.start, self.maze)
        self._level_snapshot: tuple[int, int, tuple[str, ...]] = (
            self.player.score,
            self.player.steps,
            self.player.items,
        )

    @property
    def save_key(self) -> str:
        """Унікальний ключ збереження: сюжет і нескінченний режим зберігаються окремо."""
        return f"{self.player.name}{ENDLESS_KEY_SUFFIX}" if self.endless else self.player.name

    def _create_level_maze(self) -> Maze:
        """Створює об'єкт Maze для поточного рівня (з файла, нескінченного або сюжетного генератора)."""
        if self.custom_file:
            return Maze.from_file(self.custom_file)
        if self.endless:
            level_seed = None if self.seed is None else self.seed + self.level_index
            return Maze.generate(self.level_index + 1, seed=level_seed, style="endless")
        if self.level_style is None and self.level_index in STORY_LEVELS:
            # 1-й (навчальний) та 10-й (фінальний) рівні беруться з папки levels/
            return Maze.from_file(STORY_LEVELS[self.level_index])
        level_seed = None if self.seed is None else self.seed + self.level_index
        return Maze.generate(self.level_index + 1, seed=level_seed, style=self.level_style)

    def _load_level(self) -> None:
        """Завантажує наступний поверх і фіксує знімок стану для чесного рестарту."""
        self.maze = self._create_level_maze()
        self.player.start_level(self.maze.start, self.maze)
        self._level_snapshot = (self.player.score, self.player.steps, self.player.items)

    def restart_level(self) -> str:
        """Перезапускає поточний рівень із тією самою картою та знімком стану на вході в рівень."""
        if self.maze.raw_field:
            source = self.custom_file or f"restart-level-{self.level_index + 1}"
            self.maze = build_maze_from_field([row[:] for row in self.maze.raw_field], source)
        else:
            self.maze = self._create_level_maze()
        saved_score, saved_steps, saved_items = self._level_snapshot
        self.player.score = saved_score
        self.player.steps = saved_steps
        self.player.restore_items(saved_items)
        self.player.torch_ticks = 0
        self.freeze_ticks = 0
        self.outcome = None
        self.lose_reason = None
        self.last_direction = (0, 0)
        self.player.start_level(self.maze.start, self.maze)
        return "Рівень перезапущено з початку."

    @property
    def is_over(self) -> bool:
        """Чи завершилась гра (обчислювана властивість, не потребує дужок)."""
        return self.outcome is not None

    def _active_enemy_at(self, pos: Position) -> Enemy | None:
        """Повертає живого та активного (не замороженого й не оглушеного) ворога на клітинці pos."""
        if self.freeze_ticks > 0:
            return None
        for enemy in self.maze.enemies:
            if enemy.alive and enemy.pos == pos and getattr(enemy, "stun_ticks", 0) == 0:
                return enemy
        return None

    def _resolve_enemy_contact(
        self,
        enemy: Enemy,
        messages: list[str],
        *,
        push_back_to: Position | None = None,
        occupied: set[Position] | None = None,
        other_occupied: set[Position] | None = None,
        before_enemy_turn: bool = False,
    ) -> bool:
        """Обробляє зіткнення з активним ворогом. Повертає True, якщо щит Егіда врятував гравця."""
        if self.player.consume_item("егіда"):
            # Якщо контакт стався у фазі ходу гравця, _move_enemies() одразу спише 1 тік, тому даємо +1
            enemy.stun_ticks = AEGIS_STUN_TURNS + (1 if before_enemy_turn else 0)
            enemy.charge_dir = None
            enemy.chase_ticks = 0

            # Відштовхуємо ворога з клітинки гравця: пріоритет — попередня позиція, напрям руху, будь-яка безпечна сусідня
            blocked_cells = (
                other_occupied
                if other_occupied is not None
                else {e.pos for e in self.maze.enemies if e.alive and e is not enemy}
            )
            candidates: list[Position] = []
            if push_back_to is not None:
                candidates.append(push_back_to)
            ldx, ldy = self.last_direction
            if (ldx, ldy) != (0, 0):
                candidates.append((enemy.pos[0] + ldx, enemy.pos[1] + ldy))
            for ddx, ddy in DIRECTIONS.values():
                candidates.append((enemy.pos[0] + ddx, enemy.pos[1] + ddy))

            for cand in candidates:
                if cand == self.player.pos or cand in blocked_cells or cand not in self.maze:
                    continue
                if self.maze.get_tile(cand).symbol in ("#", "D", "X", "~"):
                    continue
                if occupied is not None:
                    occupied.discard(enemy.pos)
                    occupied.add(cand)
                enemy.pos = cand
                break

            messages.append(
                f"Щит Егіда врятував від удару ({enemy.name}) — ворога оглушено на {AEGIS_STUN_TURNS} ходи!"
            )
            return True

        self.outcome = "lose"
        self.lose_reason = f"Тебе наздогнав {enemy.name}!"
        messages.append(self.lose_reason)
        return False

    def _advance_enemy_step(
        self,
        enemy: Enemy,
        next_pos: Position,
        occupied: set[Position],
        other_occupied: set[Position],
        messages: list[str],
    ) -> str:
        """Виконує 1 крок ворога в next_pos: перевіряє гравця, лід і пастки. Повертає 'lose', 'blocked', 'dead' або 'moved'."""
        prev_pos = enemy.pos
        dx = next_pos[0] - prev_pos[0]
        dy = next_pos[1] - prev_pos[1]
        occupied.discard(prev_pos)
        enemy.pos = next_pos
        occupied.add(enemy.pos)

        if enemy.pos == self.player.pos:
            if self._resolve_enemy_contact(
                enemy,
                messages,
                push_back_to=prev_pos,
                occupied=occupied,
                other_occupied=other_occupied,
            ):
                return "blocked"
            return "lose"

        tile = self.maze.get_tile(enemy.pos)
        # Лід змушує ворога проковзнути на 1 клітинку далі в тому ж напрямку
        if tile.symbol == "=":
            pre_slide_pos = enemy.pos
            slide_pos = (enemy.pos[0] + dx, enemy.pos[1] + dy)
            if enemy.can_step_on(self.maze, slide_pos, other_occupied):
                occupied.discard(pre_slide_pos)
                enemy.pos = slide_pos
                occupied.add(enemy.pos)
                if enemy.pos == self.player.pos:
                    if self._resolve_enemy_contact(
                        enemy,
                        messages,
                        push_back_to=pre_slide_pos,
                        occupied=occupied,
                        other_occupied=other_occupied,
                    ):
                        return "blocked"
                    return "lose"
                tile = self.maze.get_tile(enemy.pos)

        # Пастка (X) або крихка підлога (~) знищує ворога й очищує клітинку
        if tile.symbol in ("X", "~"):
            enemy.alive = False
            enemy.charge_dir = None
            occupied.discard(enemy.pos)
            self.maze.set_tile(enemy.pos, Floor())
            self.player.score += ENEMY_KILL_BONUS
            verb = "провалився під крихку підлогу" if tile.symbol == "~" else "потрапив у пастку"
            messages.append(f"{enemy.name.capitalize()} {verb}! +{ENEMY_KILL_BONUS} балів")
            return "dead"

        return "moved"

    def _move_enemies(self, prev_player_pos: Position | None = None) -> list[str]:
        """Хід усіх живих ворогів. Повертає список повідомлень."""
        if prev_player_pos is None:
            prev_player_pos = self.player.pos

        messages: list[str] = []
        occupied = {enemy.pos for enemy in self.maze.enemies if enemy.alive}

        for enemy in self.maze.enemies:
            if not enemy.alive or self.is_over:
                continue

            if enemy.stun_ticks > 0:
                enemy.stun_ticks -= 1
                enemy.charge_dir = None
                continue

            other_occupied = occupied - {enemy.pos}

            if not enemy.is_aggro(self.player):
                # Якщо ворог зник у тумані війни — скидаємо погоню/таран і патрулюємо біля поточної позиції
                if (
                    enemy.chase_ticks > 0
                    or enemy.charge_dir is not None
                    or abs(enemy.pos[0] - enemy.home_pos[0]) + abs(enemy.pos[1] - enemy.home_pos[1]) > 4
                ):
                    enemy.home_pos = enemy.pos
                enemy.chase_ticks = 0
                enemy.charge_dir = None
                next_pos = enemy._wander_step(self.maze, other_occupied)
                if next_pos is not None:
                    self._advance_enemy_step(enemy, next_pos, occupied, other_occupied, messages)
                continue

            if isinstance(enemy, Minotaur):
                if enemy.charge_dir is None:
                    enemy.charge_dir = enemy.find_charge_dir(self.maze, self.player.pos) or enemy.find_charge_dir(
                        self.maze, prev_player_pos
                    )
                if enemy.charge_dir is not None:
                    dx, dy = enemy.charge_dir
                    for _ in range(2):
                        if not enemy.alive or self.is_over or enemy.charge_dir is None:
                            break
                        next_pos = (enemy.pos[0] + dx, enemy.pos[1] + dy)
                        if next_pos not in self.maze or self.maze.get_tile(next_pos).symbol in ("#", "D"):
                            enemy.charge_dir = None
                            enemy.stun_ticks = MINOTAUR_STUN_TURNS
                            enemy.chase_ticks = 0
                            if self.player.can_see(enemy.pos):
                                messages.append("Мінотавр врізався у стіну й оглушений на 2 ходи!")
                            break
                        if next_pos in other_occupied:
                            enemy.charge_dir = None
                            break
                        if self._advance_enemy_step(enemy, next_pos, occupied, other_occupied, messages) != "moved":
                            break
                    continue

            # Кожен ENEMY_REST_INTERVAL-й крок погоні ворог робить паузу, щоб гравець міг відірватися
            enemy.chase_ticks += 1
            if enemy.chase_ticks % ENEMY_REST_INTERVAL == 0:
                continue

            in_sight = self.player.can_see(enemy.pos)
            next_pos = enemy.choose_step(self.maze, self.player.pos, other_occupied, in_sight=in_sight)
            if next_pos is not None:
                self._advance_enemy_step(enemy, next_pos, occupied, other_occupied, messages)

        return messages

    def _finish_turn(self, messages: list[str], prev_player_pos: Position | None = None) -> None:
        """Завершує хід: рухає ворогів (якщо немає заморозки), зменшує таймери ефектів."""
        if self.freeze_ticks > 0:
            self.freeze_ticks -= 1
        else:
            messages.extend(self._move_enemies(prev_player_pos))

        self.player.tick_effects()
        self.player.reveal_around(self.maze)

    @require_active_game(_empty_messages)
    def move(self, direction: Direction) -> list[str]:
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

        level_before = self.level_index
        prev_pos = self.player.pos
        self.player.move_to(new_pos)
        self.player.score += tile.points

        messages: list[str] = []
        hit_enemy = self._active_enemy_at(new_pos)
        if hit_enemy and not self._resolve_enemy_contact(hit_enemy, messages, before_enemy_turn=True):
            self.player.reveal_around(self.maze)
            return messages

        message = tile.on_enter(self, new_pos)
        if message:
            messages.append(message)

        if self.is_over or self.level_index != level_before:
            if self.level_index == level_before:
                self.player.reveal_around(self.maze)
            return messages

        # На випадок, якщо гравця занесло на льоді чи телепортом на активного ворога
        slid_enemy = self._active_enemy_at(self.player.pos)
        if slid_enemy and not self._resolve_enemy_contact(slid_enemy, messages, before_enemy_turn=True):
            self.player.reveal_around(self.maze)
            return messages

        self._finish_turn(messages, prev_pos)
        return messages

    @require_active_game(_empty_messages)
    def wait(self) -> list[str]:
        """Пропуск одного ходу (Пробіл / E): вороги роблять крок, час заморозки/факела спливає."""
        self.player.steps += 1
        messages: list[str] = []
        enemy = self._active_enemy_at(self.player.pos)
        if enemy and not self._resolve_enemy_contact(enemy, messages, before_enemy_turn=True):
            return messages
        self._finish_turn(messages)
        return messages or ["Ти перечекав хід."]

    @require_active_game(_game_over_message)
    def use_item(self, item_name: str) -> str | None:
        """Застосовує активний предмет із рюкзака: 'факел' або 'заморозка'."""
        if item_name not in ("факел", "заморозка"):
            return f"Предмет «{item_name}» не активується вручну."
        if not self.player.consume_item(item_name):
            return f"У рюкзаку немає предмета «{item_name}»."

        if item_name == "факел":
            self.player.torch_ticks += TORCH_DURATION
            self.player.reveal_around(self.maze)
            return f"Факел запалено! Огляд {TORCH_VISION_RADIUS} на {self.player.torch_ticks} кроків."
        self.freeze_ticks += FREEZE_DURATION
        return f"Заморозку активовано на {self.freeze_ticks} кроків!"

    def complete_level(self) -> str | None:
        """Гравець дійшов до виходу: наступний рівень або перемога."""
        if self.endless:
            self.level_index += 1
            self._load_level()
            return f"Поверх пройдено! Далі — поверх {self.level_index + 1} (∞)."
        if self.level_index + 1 < self.total_levels:
            self.level_index += 1
            self._load_level()
            return f"Рівень пройдено! Далі — рівень {self.level_index + 1}."
        self.outcome = "win"
        return None

    def keys_left(self) -> int:
        """Кількість незібраних ключів K, що залишилися на поточному рівні."""
        return len(self.maze.find(Key))

    @staticmethod
    def read_saves(path: str | Path) -> dict[str, dict[str, Any]]:
        """Читає словник збережень {ім'я: стан} із файлу. Кидає SaveLoadError на битих даних."""
        file_path = Path(path)
        if not file_path.exists():
            return {}
        try:
            with file_path.open("rb") as f:
                data = pickle.load(f)
        except (OSError, pickle.UnpicklingError, EOFError, AttributeError, ValueError, TypeError) as err:
            raise SaveLoadError(f"Пошкоджений файл збереження: {file_path}") from err
        if not isinstance(data, dict):
            raise SaveLoadError(f"Некоректний формат файлу збереження: {file_path}")
        return {
            name: state
            for name, state in data.items()
            if isinstance(name, str) and isinstance(state, dict) and {"player", "maze", "level_index"} <= set(state)
        }

    @classmethod
    def _load_all_saves(cls, path: str | Path) -> dict[str, dict[str, Any]]:
        """Безпечне читання збережень для запису/видалення (ігнорує пошкоджений файл)."""
        try:
            return cls.read_saves(path)
        except SaveLoadError:
            return {}

    def save(self, path: str | Path) -> str:
        """Зберігає стан поточного гравця у двійковий файл (pickle)."""
        file_path = Path(path)
        saves = self._load_all_saves(file_path)
        saves[self.save_key] = {
            "player": self.player,
            "maze": self.maze,
            "level_index": self.level_index,
            "custom_file": self.custom_file,
            "total_levels": self.total_levels,
            "freeze_ticks": self.freeze_ticks,
            "level_style": self.level_style,
            "endless": self.endless,
            "level_snapshot": self._level_snapshot,
        }
        with file_path.open("wb") as f:
            pickle.dump(saves, f)
        return "Гру збережено."

    def load(self, path: str | Path) -> str:
        """Завантажує збереження поточного гравця. Повертає повідомлення."""
        try:
            saves = self.read_saves(path)
        except SaveLoadError:
            return f"Збереження для '{self.player.name}' не знайдено або пошкоджене."

        state = saves.get(self.save_key)
        if not state:
            return f"Збереження для '{self.player.name}' не знайдено або пошкоджене."

        player, maze, level_index = state["player"], state["maze"], state["level_index"]
        if not isinstance(player, Player) or not isinstance(maze, Maze) or not isinstance(level_index, int):
            return f"Збереження для '{self.player.name}' не знайдено або пошкоджене."

        saved_custom = state.get("custom_file")
        norm_saved = os.path.normpath(str(saved_custom)) if saved_custom else None
        norm_current = os.path.normpath(self.custom_file) if self.custom_file else None
        if norm_saved != norm_current or bool(state.get("endless", False)) != self.endless:
            return "Збереження належить іншій карті або іншому режиму гри."

        if not hasattr(maze, "enemies"):
            maze.enemies = []
        for enemy in maze.enemies:
            if not hasattr(enemy, "home_pos"):
                enemy.home_pos = enemy.pos
            if not hasattr(enemy, "chase_ticks"):
                enemy.chase_ticks = 0
            if not hasattr(enemy, "stun_ticks"):
                enemy.stun_ticks = 0
            if not hasattr(enemy, "charge_dir"):
                enemy.charge_dir = None
        self.player, self.maze, self.level_index = player, maze, level_index
        self.custom_file = str(saved_custom) if saved_custom else self.custom_file
        self.total_levels = int(state.get("total_levels", self.total_levels))
        self.freeze_ticks = int(state.get("freeze_ticks", 0))
        self.level_style = state.get("level_style", self.level_style)
        raw_snapshot = state.get("level_snapshot")
        if (
            isinstance(raw_snapshot, tuple)
            and len(raw_snapshot) == 3
            and isinstance(raw_snapshot[0], int)
            and isinstance(raw_snapshot[1], int)
            and isinstance(raw_snapshot[2], tuple)
        ):
            self._level_snapshot = (raw_snapshot[0], raw_snapshot[1], tuple(str(i) for i in raw_snapshot[2]))
        else:
            self._level_snapshot = (player.score, player.steps, player.items)
        self.outcome = None
        self.lose_reason = None
        return "Гру завантажено."

    def export_level(self, folder: str | Path = LEVELS_DIR) -> str:
        """Зберігає поточну карту в levels/gen_*.txt (префікс gen_ відрізняє від сюжетних)."""
        folder_path = Path(folder)
        folder_path.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"gen_lvl{self.level_index + 1:02d}_{stamp}.txt"
        path = folder_path / filename

        if self.maze.raw_field:
            lines = ["".join(row) for row in self.maze.raw_field]
        else:
            lines = []
            for y, row in enumerate(self.maze.grid):
                lines.append(
                    "".join("@" if (x, y) == self.maze.start else tile.symbol for x, tile in enumerate(row))
                )

        with path.open("w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return f"Карту збережено у {path}"

    @classmethod
    def delete_save_for(cls, path: str | Path, player_name: str) -> None:
        """Видаляє збереження заданого гравця з файлу savegame.pkl."""
        file_path = Path(path)
        if not file_path.exists():
            return
        saves = cls._load_all_saves(file_path)
        if player_name not in saves:
            return
        del saves[player_name]
        if saves:
            with file_path.open("wb") as f:
                pickle.dump(saves, f)
        else:
            file_path.unlink()

    def delete_save(self, path: str | Path) -> None:
        """Видаляє збереження поточного гравця після завершення гри."""
        self.delete_save_for(path, self.save_key)

    def __repr__(self) -> str:
        return f"Game(level={self.level_index + 1}/{self.total_levels}, outcome={self.outcome!r})"
