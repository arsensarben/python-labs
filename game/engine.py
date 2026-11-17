"""Ігровий рушій: стан гравця (Player) та правила гри (Game) без вводу/виводу."""

import os
import pickle
from datetime import datetime

from .config import (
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
)
from .enemies import Minotaur
from .maze import Maze
from .tiles import Floor, Key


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
        self.lose_reason = None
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

    def _active_enemy_at(self, pos):
        """Повертає живого та активного (не замороженого й не оглушеного) ворога на клітинці pos."""
        if self.freeze_ticks > 0:
            return None
        for enemy in self.maze.enemies:
            if enemy.alive and enemy.pos == pos and getattr(enemy, "stun_ticks", 0) == 0:
                return enemy
        return None

    def _advance_enemy_step(self, enemy, next_pos, occupied, other_occupied, messages):
        """Виконує 1 крок ворога в next_pos: перевіряє гравця, лід і пастки. Повертає 'lose', 'dead' або 'moved'."""
        dx = next_pos[0] - enemy.pos[0]
        dy = next_pos[1] - enemy.pos[1]
        occupied.discard(enemy.pos)
        enemy.pos = next_pos
        occupied.add(enemy.pos)

        if enemy.pos == self.player.pos:
            self.outcome = "lose"
            self.lose_reason = f"Тебе наздогнав {enemy.name}!"
            messages.append(self.lose_reason)
            return "lose"

        tile = self.maze.get_tile(enemy.pos)
        # Лід змушує ворога проковзнути на 1 клітинку далі в тому ж напрямку
        if tile.symbol == "=":
            slide_pos = (enemy.pos[0] + dx, enemy.pos[1] + dy)
            if enemy.can_step_on(self.maze, slide_pos, other_occupied):
                occupied.discard(enemy.pos)
                enemy.pos = slide_pos
                occupied.add(enemy.pos)
                if enemy.pos == self.player.pos:
                    self.outcome = "lose"
                    self.lose_reason = f"Тебе наздогнав {enemy.name}!"
                    messages.append(self.lose_reason)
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

    def _move_enemies(self, prev_player_pos=None):
        """Хід усіх живих ворогів. Повертає список повідомлень."""
        if prev_player_pos is None:
            prev_player_pos = self.player.pos

        messages = []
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
                    enemy.charge_dir = (
                        enemy.find_charge_dir(self.maze, self.player.pos)
                        or enemy.find_charge_dir(self.maze, prev_player_pos)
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

            enemy.chase_ticks += 1
            if enemy.chase_ticks % ENEMY_REST_INTERVAL == 0:
                continue

            in_sight = self.player.can_see(enemy.pos)
            next_pos = enemy.choose_step(self.maze, self.player.pos, other_occupied, in_sight=in_sight)
            if next_pos is not None:
                self._advance_enemy_step(enemy, next_pos, occupied, other_occupied, messages)

        return messages

    def _finish_turn(self, messages, prev_player_pos=None):
        """Завершує хід: рухає ворогів (якщо немає заморозки), зменшує таймери ефектів."""
        if self.freeze_ticks > 0:
            self.freeze_ticks -= 1
        else:
            messages.extend(self._move_enemies(prev_player_pos))

        self.player.tick_effects()
        self.player.reveal_around(self.maze)

    def move(self, direction):
        """Один хід гравця. Повертає список повідомлень."""
        if self.is_over:
            return []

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

        messages = []
        hit_enemy = self._active_enemy_at(new_pos)
        if hit_enemy:
            self.outcome = "lose"
            self.lose_reason = f"Тебе наздогнав {hit_enemy.name}!"
            self.player.reveal_around(self.maze)
            return [self.lose_reason]

        message = tile.on_enter(self, new_pos)
        if message:
            messages.append(message)

        if self.is_over or self.level_index != level_before:
            if self.level_index == level_before:
                self.player.reveal_around(self.maze)
            return messages

        # На випадок, якщо гравця занесло на льоді чи телепортом на активного ворога
        slid_enemy = self._active_enemy_at(self.player.pos)
        if slid_enemy:
            self.outcome = "lose"
            self.lose_reason = f"Тебе наздогнав {slid_enemy.name}!"
            self.player.reveal_around(self.maze)
            return messages + [self.lose_reason]

        self._finish_turn(messages, prev_pos)
        return messages

    def wait(self):
        """Пропуск одного ходу (Пробіл / E): вороги роблять крок, час заморозки/факела спливає."""
        if self.is_over:
            return []
        self.player.steps += 1
        messages = []
        enemy = self._active_enemy_at(self.player.pos)
        if enemy:
            self.outcome = "lose"
            self.lose_reason = f"Тебе наздогнав {enemy.name}!"
            return [self.lose_reason]
        self._finish_turn(messages)
        return messages or ["Ти перечекав хід."]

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

        saved_custom = state.get("custom_file")
        norm_saved = os.path.normpath(saved_custom) if saved_custom else None
        norm_current = os.path.normpath(self.custom_file) if self.custom_file else None
        if norm_saved != norm_current:
            return "Збереження належить іншій карті або сюжетній грі."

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
        self.custom_file = state.get("custom_file", self.custom_file)
        self.total_levels = state.get("total_levels", self.total_levels)
        self.freeze_ticks = state.get("freeze_ticks", 0)
        self.outcome = None
        self.lose_reason = None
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

    @classmethod
    def delete_save_for(cls, path, player_name):
        """Видаляє збереження заданого гравця з файлу savegame.pkl."""
        if not os.path.exists(path):
            return
        saves = cls._load_all_saves(path)
        if player_name not in saves:
            return
        del saves[player_name]
        if saves:
            with open(path, "wb") as f:
                pickle.dump(saves, f)
        else:
            os.remove(path)

    def delete_save(self, path):
        """Видаляє збереження поточного гравця після завершення гри."""
        self.delete_save_for(path, self.player.name)

    def __repr__(self):
        return f"Game(level={self.level_index + 1}/{self.total_levels}, outcome={self.outcome!r})"
