"""Графічний інтерфейс гри Shadow Maze на pygame-ce: меню, пауза, туман війни та ефекти."""

from __future__ import annotations

import ctypes
import math
import os
import random
import sys
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pygame

from .config import COMPLETED_STATUS, ENDLESS_KEY_SUFFIX, MAX_INVENTORY, Direction, Position
from .storage import completed_campaign_names, top_win_records

if TYPE_CHECKING:
    from .enemies import Enemy
    from .engine import Game

Color = tuple[int, int, int]

# Фіксований стартовий розмір вікна (розтягується мишкою або кнопкою "Розгорнути")
DEFAULT_WINDOW_WIDTH: int = 960
DEFAULT_WINDOW_HEIGHT: int = 640
TILE_SIZE: int = 44
HUD_HEIGHT: int = 64
FOOTER_HEIGHT: int = 56
PADDING: int = 20

_ASSETS_DIR: Path = Path(__file__).resolve().parent.parent / "assets"
MENU_BG_PATH: Path = _ASSETS_DIR / "menu_bg.png"
BANNER_PATH: Path = _ASSETS_DIR / "banner.png"

COLORS: dict[str, Color] = {
    "bg": (14, 16, 24),
    "fog_unknown": (10, 12, 18),
    "panel": (26, 29, 40),
    "border": (55, 62, 82),
    "wall": (52, 58, 78),
    "wall_light": (82, 92, 122),
    "wall_shadow": (30, 34, 48),
    "wall_mortar": (36, 40, 56),
    "floor": (27, 32, 46),
    "floor_visited": (34, 40, 58),
    "grid": (35, 41, 56),
    "player": (46, 152, 232),
    "player_armor": (196, 234, 255),
    "player_edge": (232, 248, 255),
    "player_crest": (250, 198, 64),
    "key": (245, 197, 66),
    "key_shine": (255, 242, 175),
    "door": (142, 78, 36),
    "door_frame": (205, 142, 68),
    "trap": (195, 48, 66),
    "trap_shine": (248, 138, 148),
    "exit": (50, 205, 125),
    "exit_glow": (145, 250, 190),
    "portal": (178, 92, 255),
    "portal_core": (235, 195, 255),
    "cracked_tile": (58, 52, 50),
    "cracked_light": (96, 86, 78),
    "cracked_abyss": (12, 11, 16),
    "cracked_edge": (185, 152, 108),
    "ice": (96, 182, 228),
    "ice_deep": (64, 140, 194),
    "ice_shine": (218, 246, 255),
    "torch": (255, 155, 45),
    "freeze": (98, 215, 255),
    "freeze_dark": (54, 155, 215),
    "aegis": (235, 188, 72),
    "aegis_inner": (168, 42, 50),
    "aegis_shine": (255, 242, 182),
    "erebus": (168, 86, 245),
    "erebus_eye": (255, 62, 126),
    "minotaur": (212, 72, 56),
    "minotaur_horn": (242, 220, 178),
    "enemy_frozen": (120, 212, 255),
    "enemy_frozen_edge": (225, 248, 255),
    "text": (235, 240, 248),
    "muted": (195, 206, 225),
    "notice_bg": (45, 72, 110),
    "gold": (224, 178, 86),
    "gold_bright": (252, 222, 138),
    "gold_dim": (132, 106, 58),
    "btn_bg": (22, 27, 40),
    "btn_hover": (38, 48, 72),
    "btn_primary": (64, 48, 24),
    "btn_primary_hover": (98, 74, 34),
}

# Клавіша Pygame -> напрямок із конфігурації ("W", "S", "A", "D")
KEY_TO_ACTION: dict[int, str] = {
    pygame.K_w: "W",
    pygame.K_UP: "W",
    pygame.K_s: "S",
    pygame.K_DOWN: "S",
    pygame.K_a: "A",
    pygame.K_LEFT: "A",
    pygame.K_d: "D",
    pygame.K_RIGHT: "D",
}


@dataclass(frozen=True)
class MenuSelection:
    """Результат вибору користувача в головному меню Pygame."""

    action: str  # "continue", "new_campaign", "endless", "boss", "quit"
    player_name: str


@dataclass
class _Particle:
    """Легка візуальна частинка (іскра факела, кам'яний пил або спалах Егіди)."""

    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    radius: float
    color: Color
    gravity: float = 0.0


def _pick_default_name(progress: Mapping[str, Any], preferred: str | None = None) -> str:
    """Підбирає зручне стартове ім'я героя, яке ще не заблоковане статусом DONE."""
    if preferred and not preferred.endswith(ENDLESS_KEY_SUFFIX) and progress.get(preferred) != COMPLETED_STATUS:
        return preferred
    for name, status in progress.items():
        if not name.endswith(ENDLESS_KEY_SUFFIX) and isinstance(status, tuple) and status[0] > 0:
            return name
    for name, status in progress.items():
        if name.endswith(ENDLESS_KEY_SUFFIX) and isinstance(status, tuple) and status[0] > 0:
            base = name[: -len(ENDLESS_KEY_SUFFIX)]
            if base and progress.get(base) != COMPLETED_STATUS:
                return base
    for candidate in ("Тезей", "Герой", "Спартанець"):
        if progress.get(candidate) != COMPLETED_STATUS:
            return candidate
    suffix = 2
    while progress.get(f"Тезей-{suffix}") == COMPLETED_STATUS:
        suffix += 1
    return f"Тезей-{suffix}"


def _sanitize_name(raw: str) -> str:
    """Очищує ім'я гравця від службових роздільників файлів (`;`, `=`, `:`) і обмежує довжину до 18 символів."""
    cleaned = "".join(ch for ch in raw if ch not in ";=:").strip()
    return cleaned[:18] or "Тезей"


# 2D-навігація клавішами для сітки головного меню 1 + 2x2:
#   [     0     ]
#   [ 1 ] | [ 2 ]
#   [ 3 ] | [ 4 ]
_MENU_NAV_5: dict[str, dict[int, int]] = {
    "up": {0: 3, 1: 0, 2: 0, 3: 1, 4: 2},
    "down": {0: 1, 1: 3, 2: 4, 3: 0, 4: 0},
    "left": {0: 0, 1: 2, 2: 1, 3: 4, 4: 3},
    "right": {0: 0, 1: 2, 2: 1, 3: 4, 4: 3},
}


def _enable_dpi_awareness() -> None:
    """Вмикає чіткий High-DPI рендер у Windows без системного розмиття вікна при розгортанні."""
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


_RESIZE_EVENTS: tuple[int, ...] = tuple(
    getattr(pygame, name)
    for name in ("VIDEORESIZE", "WINDOWRESIZED", "WINDOWSIZECHANGED", "WINDOWMAXIMIZED", "WINDOWRESTORED")
    if hasattr(pygame, name)
)


class PygameRenderer:
    """Графічний інтерфейс гри на pygame-ce з меню, паузою, камерою, туманом війни та ефектами."""

    def __init__(self) -> None:
        _enable_dpi_awareness()
        pygame.init()
        pygame.display.set_caption("Shadow Maze: Лабіринт Тезея")
        self.font = pygame.font.SysFont("segoeui,arial,dejavusans", 18)
        self.font_bold = pygame.font.SysFont("segoeui,arial,dejavusans", 20, bold=True)
        self.font_big = pygame.font.SysFont("segoeui,arial,dejavusans", 34, bold=True)
        self.font_small = pygame.font.SysFont("segoeui,arial,dejavusans", 15)
        self._scaled_fonts_cache: dict[
            int, tuple[pygame.font.Font, pygame.font.Font, pygame.font.Font, pygame.font.Font]
        ] = {}
        self.clock = pygame.time.Clock()
        self.tile_size: int = TILE_SIZE

        # Вікно створюється один раз із pygame.RESIZABLE — не стрибає між рівнями
        self.screen = pygame.display.set_mode(
            (DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT),
            pygame.RESIZABLE,
        )

        # Напівпрозора маска для клітинок у "пам'яті карти" (поза світлом факела)
        self.fog_mask = pygame.Surface((self.tile_size, self.tile_size), pygame.SRCALPHA)
        self.fog_mask.fill((10, 12, 18, 155))

        # М'яке світіння факела навколо гравця (звичайне 4 клітинки та посилене 7 клітинок)
        self.torch_glow = self._make_glow(self.tile_size * 4)
        self.torch_glow_big = self._make_glow(self.tile_size * 7)

        # Фонове зображення для головного меню (розширений банер)
        self._menu_bg_raw: pygame.Surface | None = self._load_menu_background()
        self._menu_bg_cache: tuple[tuple[int, int], pygame.Surface] | None = None

        # Стан візуальних ефектів (не впливає на покрокову логіку Game)
        self._particles: list[_Particle] = []
        self._menu_sparks: list[_Particle] = []
        self._shake_frames: int = 0
        self._shake_max_frames: int = 1
        self._shake_strength: float = 0.0
        self._spark_tick: int = 0
        self._fx_rng: random.Random = random.Random()

    @staticmethod
    def _load_menu_background() -> pygame.Surface | None:
        """Завантажує розширений фон меню або базовий банер, якщо файл існує."""
        for candidate in (MENU_BG_PATH, BANNER_PATH, Path("assets/menu_bg.png"), Path("assets/banner.png")):
            if candidate.exists():
                try:
                    return pygame.image.load(str(candidate)).convert()
                except pygame.error:
                    continue
        return None

    def _get_scaled_menu_bg(self, width: int, height: int) -> pygame.Surface | None:
        """Масштабує фон меню з покриттям вікна (aspect-fill) та кешує для поточного розміру."""
        if self._menu_bg_raw is None:
            return None
        if self._menu_bg_cache is not None and self._menu_bg_cache[0] == (width, height):
            return self._menu_bg_cache[1]

        src_w, src_h = self._menu_bg_raw.get_size()
        scale = max(width / src_w, height / src_h)
        new_w = max(width, int(round(src_w * scale)))
        new_h = max(height, int(round(src_h * scale)))
        scaled = pygame.transform.smoothscale(self._menu_bg_raw, (new_w, new_h))

        surf = pygame.Surface((width, height))
        offset_x = (width - new_w) // 2
        # Фіксуємо верхній край, щоб роги Мінотавра й вінок не обрізалися на широкоформатному екрані
        surf.blit(scaled, (offset_x, 0))

        # М'яке затемнення нижньої частини для високої читабельності кнопок меню
        grad = pygame.Surface((width, height), pygame.SRCALPHA)
        fade_start = int(height * 0.48)
        span = max(1, height - fade_start)
        for y in range(fade_start, height):
            t = (y - fade_start) / span
            alpha = int(min(220, 20 + 200 * (t**1.25)))
            pygame.draw.line(grad, (10, 13, 22, alpha), (0, y), (width, y))
        surf.blit(grad, (0, 0))

        self._menu_bg_cache = ((width, height), surf)
        return surf

    def _menu_ui_scale(self, width: int, height: int) -> float:
        """Коефіцієнт масштабування інтерфейсу меню на великих / повноекранних вікнах."""
        return max(1.0, min(1.38, min(width / DEFAULT_WINDOW_WIDTH, height / DEFAULT_WINDOW_HEIGHT)))

    def _get_scaled_fonts(
        self, ui_scale: float
    ) -> tuple[pygame.font.Font, pygame.font.Font, pygame.font.Font, pygame.font.Font]:
        """Повертає (font, font_bold, font_big, font_small) для поточного масштабу меню."""
        key = int(round(ui_scale * 100))
        if key <= 102:
            return self.font, self.font_bold, self.font_big, self.font_small
        cached = self._scaled_fonts_cache.get(key)
        if cached is None:
            cached = (
                pygame.font.SysFont("segoeui,arial,dejavusans", max(18, int(round(18 * ui_scale)))),
                pygame.font.SysFont("segoeui,arial,dejavusans", max(20, int(round(20 * ui_scale))), bold=True),
                pygame.font.SysFont("segoeui,arial,dejavusans", max(34, int(round(34 * ui_scale))), bold=True),
                pygame.font.SysFont("segoeui,arial,dejavusans", max(15, int(round(15 * ui_scale)))),
            )
            self._scaled_fonts_cache[key] = cached
        return cached

    @staticmethod
    def _make_glow(glow_r: int) -> pygame.Surface:
        """Створює м'яку багатошарову напівпрозору ауру світла факела навколо Тезея."""
        surf = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        for radius, alpha in ((glow_r, 10), (int(glow_r * 0.72), 16), (int(glow_r * 0.42), 22)):
            pygame.draw.circle(surf, (255, 210, 120, alpha), (glow_r, glow_r), radius)
        return surf

    # ===================== Візуальні ефекти =====================

    def trigger_shake(self, frames: int = 12, strength: float = 6.0) -> None:
        """Запускає коротке тремтіння ігрової камери."""
        self._shake_frames = max(self._shake_frames, frames)
        self._shake_max_frames = max(self._shake_frames, 1)
        self._shake_strength = max(self._shake_strength, strength)

    def _spawn_dust_burst(self, tile_pos: Position, count: int = 18, heavy: bool = True) -> None:
        """Створює хмару кам'яного пилу й уламків у світових координатах клітинки."""
        cx = tile_pos[0] * self.tile_size + self.tile_size * 0.5
        cy = tile_pos[1] * self.tile_size + self.tile_size * 0.5
        palette: tuple[Color, ...] = (
            (188, 178, 164),
            (152, 144, 136),
            (215, 202, 182),
            (122, 118, 128),
        )
        for _ in range(count):
            angle = self._fx_rng.uniform(0.0, math.tau)
            speed = self._fx_rng.uniform(0.9, 3.2 if heavy else 2.0)
            life = self._fx_rng.uniform(22.0, 42.0 if heavy else 30.0)
            self._particles.append(
                _Particle(
                    x=cx + self._fx_rng.uniform(-6.0, 6.0),
                    y=cy + self._fx_rng.uniform(-6.0, 6.0),
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed - (0.35 if heavy else 0.15),
                    life=life,
                    max_life=life,
                    radius=self._fx_rng.uniform(2.2, 5.2 if heavy else 3.6),
                    color=self._fx_rng.choice(palette),
                    gravity=0.04,
                )
            )

    def _spawn_aegis_burst(self, tile_pos: Position, count: int = 24) -> None:
        """Створює золоте захисне кільце іскор при спрацьовуванні щита Егіда."""
        cx = tile_pos[0] * self.tile_size + self.tile_size * 0.5
        cy = tile_pos[1] * self.tile_size + self.tile_size * 0.5
        palette: tuple[Color, ...] = (
            (255, 232, 128),
            (255, 250, 205),
            (242, 184, 62),
            (255, 198, 92),
        )
        for i in range(count):
            angle = (math.tau * i / count) + self._fx_rng.uniform(-0.12, 0.12)
            speed = self._fx_rng.uniform(1.6, 3.4)
            life = self._fx_rng.uniform(20.0, 34.0)
            self._particles.append(
                _Particle(
                    x=cx,
                    y=cy,
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed,
                    life=life,
                    max_life=life,
                    radius=self._fx_rng.uniform(2.0, 4.0),
                    color=self._fx_rng.choice(palette),
                    gravity=0.0,
                )
            )

    def _spawn_torch_spark(self, player_pos: Position, torch_active: bool) -> None:
        """Випускає теплу іскру з факела в правій руці Тезея."""
        u = self.tile_size / 44.0
        tx = player_pos[0] * self.tile_size + self.tile_size * 0.5 + 12.0 * u
        ty = player_pos[1] * self.tile_size + self.tile_size * 0.5 - 3.5 * u
        palette: tuple[Color, ...] = (
            (255, 224, 118),
            (255, 166, 52),
            (255, 118, 36),
            (255, 245, 190),
        )
        life = self._fx_rng.uniform(22.0, 40.0 if torch_active else 32.0)
        self._particles.append(
            _Particle(
                x=tx + self._fx_rng.uniform(-2.5, 2.5),
                y=ty + self._fx_rng.uniform(-2.0, 1.5),
                vx=self._fx_rng.uniform(-0.28, 0.28),
                vy=self._fx_rng.uniform(-1.05 if torch_active else -0.8, -0.4),
                life=life,
                max_life=life,
                radius=self._fx_rng.uniform(1.4, 2.8 if torch_active else 2.2),
                color=self._fx_rng.choice(palette),
                gravity=-0.008,
            )
        )

    def _trigger_event_effects(self, game: Game, messages: Sequence[str]) -> None:
        """Запускає візуальні ефекти на основі подій ходу (удар Мінотавра, Егіда, тріщини)."""
        for msg in messages:
            if "врізався у стіну" in msg:
                self.trigger_shake(frames=14, strength=6.5)
                stunned_minotaurs = [
                    e.pos for e in game.maze.enemies if e.alive and e.symbol == "M" and e.stun_ticks > 0
                ]
                targets = stunned_minotaurs or [game.player.pos]
                for target in targets:
                    self._spawn_dust_burst(target, count=22, heavy=True)
            elif "Егіда врятував" in msg:
                self.trigger_shake(frames=10, strength=4.5)
                self._spawn_aegis_burst(game.player.pos, count=24)
            elif "тріснула" in msg:
                self.trigger_shake(frames=5, strength=2.2)
                self._spawn_dust_burst(game.player.pos, count=10, heavy=False)
            elif "провалився" in msg or "потрапив у пастку" in msg:
                self.trigger_shake(frames=6, strength=2.6)
                self._spawn_dust_burst(game.player.pos, count=12, heavy=False)

    def _update_effects(self, game: Game, emit_torch: bool = True) -> None:
        """Оновлює активні частинки й затухання тремтіння камери (60 FPS)."""
        if self._shake_frames > 0:
            self._shake_frames -= 1
            if self._shake_frames == 0:
                self._shake_strength = 0.0

        self._spark_tick += 1
        if emit_torch:
            torch_active = game.player.torch_ticks > 0
            interval = 3 if torch_active else 6
            if self._spark_tick % interval == 0:
                self._spawn_torch_spark(game.player.pos, torch_active)

        alive_particles: list[_Particle] = []
        for p in self._particles:
            p.life -= 1.0
            if p.life <= 0.0:
                continue
            p.x += p.vx
            p.y += p.vy
            p.vx *= 0.96
            p.vy = p.vy * 0.96 + p.gravity
            alive_particles.append(p)
        self._particles = alive_particles

    def _draw_particles(self, cam_x: int, cam_y: int) -> None:
        """Малює активні частинки поверх карти у світових координатах."""
        if not self._particles:
            return
        for p in self._particles:
            sx = int(round(p.x - cam_x))
            sy = int(round(HUD_HEIGHT + p.y - cam_y))
            ratio = max(0.0, min(1.0, p.life / p.max_life))
            rad = max(1, int(round(p.radius * (0.45 + 0.55 * ratio))))
            alpha = int(235 * ratio)
            dot = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(dot, (*p.color, alpha), (rad + 1, rad + 1), rad)
            self.screen.blit(dot, (sx - rad - 1, sy - rad - 1))

    def _update_menu_sparks(self, width: int, height: int) -> None:
        """Легкі іскри факела на фоні головного меню."""
        if len(self._menu_sparks) < 28 and self._fx_rng.random() < 0.35:
            # Ліворуч — теплі іскри факела, праворуч — холодні іскри кристала
            is_left = self._fx_rng.random() < 0.6
            sx = self._fx_rng.uniform(width * (0.08 if is_left else 0.62), width * (0.38 if is_left else 0.92))
            sy = self._fx_rng.uniform(height * 0.36, height * 0.62)
            color = (
                self._fx_rng.choice(((255, 198, 92), (255, 152, 56), (255, 232, 150)))
                if is_left
                else self._fx_rng.choice(((118, 224, 255), (178, 240, 255), (96, 186, 242)))
            )
            life = self._fx_rng.uniform(55.0, 110.0)
            self._menu_sparks.append(
                _Particle(
                    x=sx,
                    y=sy,
                    vx=self._fx_rng.uniform(-0.22, 0.22),
                    vy=self._fx_rng.uniform(-0.75, -0.28),
                    life=life,
                    max_life=life,
                    radius=self._fx_rng.uniform(1.3, 2.6),
                    color=color,
                )
            )
        alive: list[_Particle] = []
        for p in self._menu_sparks:
            p.life -= 1.0
            if p.life <= 0.0:
                continue
            p.x += p.vx
            p.y += p.vy
            alive.append(p)
        self._menu_sparks = alive

    def _draw_menu_sparks(self) -> None:
        """Малює фонові іскри в головному меню з плавною появою та згасанням по синусоїді."""
        for p in self._menu_sparks:
            ratio = max(0.0, min(1.0, p.life / p.max_life))
            alpha = int(175 * math.sin(ratio * math.pi))
            if alpha <= 4:
                continue
            rad = max(1, int(round(p.radius)))
            dot = pygame.Surface((rad * 2 + 2, rad * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(dot, (*p.color, alpha), (rad + 1, rad + 1), rad)
            self.screen.blit(dot, (int(p.x) - rad - 1, int(p.y) - rad - 1))

    # ===================== Камера та малювання карти =====================

    def _camera_offset(self, game: Game, view_w: int, view_h: int) -> tuple[int, int]:
        """Рахує зсув камери, щоб гравець тримався в центрі вікна."""
        board_w = game.maze.width * self.tile_size
        board_h = game.maze.height * self.tile_size
        px, py = game.player.pos

        if board_w <= view_w:
            cam_x = (board_w - view_w) // 2
        else:
            target_x = px * self.tile_size + self.tile_size // 2 - view_w // 2
            cam_x = max(0, min(target_x, board_w - view_w))

        if board_h <= view_h:
            cam_y = (board_h - view_h) // 2
        else:
            target_y = py * self.tile_size + self.tile_size // 2 - view_h // 2
            cam_y = max(0, min(target_y, board_h - view_h))

        return cam_x, cam_y

    def _draw_tile(self, symbol: str, rect: pygame.Rect, in_memory: bool) -> None:
        """Малює одну клітинку лабіринту відповідно до її символу."""
        s = self.tile_size

        if symbol == "#":
            # Кам'яна цегляна кладка: два ряди блоків зі швами, світлим верхом і тінню
            pygame.draw.rect(self.screen, COLORS["wall"], rect)
            mid_y = rect.centery
            pygame.draw.line(self.screen, COLORS["wall_light"], rect.topleft, (rect.right - 1, rect.top), 2)
            pygame.draw.line(self.screen, COLORS["wall_light"], rect.topleft, (rect.left, rect.bottom - 1), 2)
            pygame.draw.line(
                self.screen, COLORS["wall_shadow"], (rect.left, rect.bottom - 2), (rect.right - 1, rect.bottom - 2), 2
            )
            pygame.draw.line(self.screen, COLORS["wall_mortar"], (rect.left + 2, mid_y), (rect.right - 2, mid_y), 2)
            pygame.draw.line(
                self.screen, COLORS["wall_light"], (rect.left + 2, mid_y + 2), (rect.right - 2, mid_y + 2), 1
            )
            pygame.draw.line(self.screen, COLORS["wall_mortar"], (rect.centerx, rect.top + 2), (rect.centerx, mid_y), 2)
            pygame.draw.line(
                self.screen,
                COLORS["wall_mortar"],
                (rect.left + s // 4, mid_y),
                (rect.left + s // 4, rect.bottom - 2),
                2,
            )
            pygame.draw.line(
                self.screen,
                COLORS["wall_mortar"],
                (rect.right - s // 4, mid_y),
                (rect.right - s // 4, rect.bottom - 2),
                2,
            )
        else:
            floor_color = COLORS["floor_visited"] if in_memory else COLORS["floor"]
            pygame.draw.rect(self.screen, floor_color, rect)
            pygame.draw.rect(self.screen, COLORS["grid"], rect, 1)

            cx, cy = rect.center
            if symbol == ".":
                dot_c = COLORS["grid"]
                for dx_c, dy_c in ((4, 4), (s - 5, s - 5)):
                    pygame.draw.circle(self.screen, dot_c, (rect.left + dx_c, rect.top + dy_c), 1)
            elif symbol == "K":
                pygame.draw.circle(self.screen, (72, 58, 28), (cx, cy), max(8, s // 3))
                r = max(5, s // 6)
                bow = (cx - s // 6, cy)
                pygame.draw.circle(self.screen, COLORS["key"], bow, r, 3)
                pygame.draw.circle(self.screen, COLORS["key_shine"], (bow[0] - 1, bow[1] - 1), max(2, r - 3), 1)
                pygame.draw.line(self.screen, COLORS["key"], (bow[0] + r - 1, cy), (cx + s // 4 + 2, cy), 3)
                pygame.draw.line(self.screen, COLORS["key_shine"], (bow[0] + r, cy - 1), (cx + s // 4, cy - 1), 1)
                pygame.draw.line(self.screen, COLORS["key"], (cx + s // 7, cy), (cx + s // 7, cy + s // 6), 3)
                pygame.draw.line(self.screen, COLORS["key"], (cx + s // 4, cy), (cx + s // 4, cy + s // 5), 3)
            elif symbol == "D":
                inner = rect.inflate(-s // 6, -s // 6)
                pygame.draw.rect(self.screen, COLORS["door"], inner, border_radius=4)
                pygame.draw.line(
                    self.screen,
                    (95, 48, 20),
                    (inner.left + 3, inner.top + inner.height // 3),
                    (inner.right - 3, inner.top + inner.height // 3),
                    2,
                )
                pygame.draw.line(
                    self.screen,
                    (95, 48, 20),
                    (inner.left + 3, inner.bottom - inner.height // 3),
                    (inner.right - 3, inner.bottom - inner.height // 3),
                    2,
                )
                pygame.draw.rect(self.screen, COLORS["door_frame"], inner, 2, border_radius=4)
                pygame.draw.circle(self.screen, COLORS["panel"], (cx, cy), max(5, s // 7))
                pygame.draw.circle(self.screen, COLORS["key"], (cx, cy - 2), max(3, s // 11))
                pygame.draw.rect(self.screen, COLORS["key"], (cx - 2, cy, 4, max(4, s // 6)))
            elif symbol == "X":
                # Механічний люк із 4 об'ємними сталевими шипами
                u = s / 44.0
                plate = rect.inflate(-max(6, int(8 * u)), -max(6, int(8 * u)))
                pygame.draw.rect(self.screen, (22, 16, 24), plate, border_radius=4)
                pygame.draw.rect(self.screen, (128, 40, 52), plate, max(1, int(1.5 * u)), border_radius=4)
                for dx_sp, dy_sp in ((-7, -7), (7, -7), (-7, 7), (7, 7)):
                    sx_p, sy_p = int(cx + dx_sp * u), int(cy + dy_sp * u)
                    spike_pts = [
                        (sx_p, int(sy_p - 5 * u)),
                        (int(sx_p + 4 * u), int(sy_p + 4 * u)),
                        (int(sx_p - 4 * u), int(sy_p + 4 * u)),
                    ]
                    pygame.draw.polygon(self.screen, COLORS["trap"], spike_pts)
                    pygame.draw.polygon(self.screen, COLORS["trap_shine"], spike_pts, 1)
            elif symbol == "E":
                # Античний кам'яний спуск зі світними смарагдовими сходинками
                u = s / 44.0
                outer = rect.inflate(-max(5, int(6 * u)), -max(5, int(6 * u)))
                pygame.draw.rect(self.screen, (20, 56, 44), outer, border_radius=6)
                pygame.draw.rect(self.screen, COLORS["exit"], outer, max(1, int(2 * u)), border_radius=6)
                for step in range(4):
                    inset_x = int((10 + step * 3) * u)
                    step_y = int(outer.top + (6 + step * 6) * u)
                    step_h = max(2, int(4 * u))
                    step_w = max(4, s - inset_x * 2)
                    step_col = (
                        min(255, 42 + step * 35),
                        min(255, 175 + step * 20),
                        min(255, 108 + step * 24),
                    )
                    pygame.draw.rect(
                        self.screen, step_col, (rect.left + inset_x, step_y, step_w, step_h), border_radius=2
                    )
            elif symbol == "O":
                pygame.draw.circle(self.screen, (52, 28, 78), (cx, cy), max(7, s // 3))
                pygame.draw.circle(self.screen, COLORS["portal"], (cx, cy), max(7, s // 3), 3)
                r_in = max(4, s // 5)
                pygame.draw.polygon(
                    self.screen,
                    COLORS["portal_core"],
                    [(cx, cy - r_in), (cx + r_in, cy), (cx, cy + r_in), (cx - r_in, cy)],
                    2,
                )
                pygame.draw.circle(self.screen, (250, 232, 255), (cx, cy), max(2, s // 11))
                for dx_s, dy_s in ((-r_in - 3, -r_in), (r_in + 3, r_in)):
                    pygame.draw.circle(self.screen, COLORS["portal_core"], (cx + dx_s, cy + dy_s), 2)
            elif symbol == "~":
                slab = rect.inflate(-5, -5)
                pygame.draw.rect(self.screen, COLORS["cracked_tile"], slab, border_radius=3)
                pygame.draw.line(self.screen, COLORS["cracked_light"], slab.topleft, (slab.right - 1, slab.top), 2)
                pygame.draw.line(self.screen, COLORS["cracked_light"], slab.topleft, (slab.left, slab.bottom - 1), 2)
                pygame.draw.line(
                    self.screen,
                    COLORS["cracked_abyss"],
                    (slab.left, slab.bottom - 1),
                    (slab.right - 1, slab.bottom - 1),
                    2,
                )
                cracks = [
                    (
                        (slab.left + 3, slab.top + 6),
                        (cx - 4, cy - 3),
                        (cx + 1, cy - 1),
                        (cx - 1, cy + 4),
                        (slab.right - 4, slab.bottom - 5),
                    ),
                    ((cx - 4, cy - 3), (cx + 4, slab.top + 3)),
                    ((cx + 1, cy - 1), (slab.right - 3, cy - 4)),
                    ((cx - 1, cy + 4), (slab.left + 5, slab.bottom - 3)),
                ]
                for path in cracks:
                    shifted = [(px, py - 1) for px, py in path]
                    pygame.draw.lines(self.screen, COLORS["cracked_edge"], False, shifted, 2)
                    pygame.draw.lines(self.screen, COLORS["cracked_abyss"], False, path, 3)
            elif symbol == "=":
                inner = rect.inflate(-4, -4)
                pygame.draw.rect(self.screen, COLORS["ice"], inner, border_radius=4)
                pygame.draw.rect(self.screen, COLORS["ice_deep"], inner, 2, border_radius=4)
                pygame.draw.line(
                    self.screen,
                    COLORS["ice_shine"],
                    (inner.left + 5, inner.top + 7),
                    (inner.left + s // 3 + 2, inner.top + 4),
                    2,
                )
                pygame.draw.line(
                    self.screen, COLORS["ice_shine"], (cx - 3, cy + 2), (inner.right - 5, inner.bottom - 6), 2
                )
                pygame.draw.line(
                    self.screen,
                    COLORS["ice_shine"],
                    (inner.right - 10, inner.top + 6),
                    (inner.right - 6, inner.top + 10),
                    2,
                )
            elif symbol == "T":
                pygame.draw.line(self.screen, COLORS["door_frame"], (cx, cy + 1), (cx, cy + s // 3), 4)
                pygame.draw.line(self.screen, COLORS["wall_light"], (cx - 5, cy + 1), (cx + 5, cy + 1), 3)
                pygame.draw.circle(self.screen, (228, 78, 38), (cx, cy - s // 9), max(5, s // 5))
                pygame.draw.circle(self.screen, COLORS["torch"], (cx, cy - s // 10), max(4, s // 6))
                pygame.draw.circle(self.screen, COLORS["key_shine"], (cx, cy - s // 12), max(2, s // 11))
            elif symbol == "*":
                r = max(6, s // 3 - 1)
                pts = [(cx, cy - r), (cx + r - 3, cy), (cx, cy + r), (cx - r + 3, cy)]
                pygame.draw.polygon(self.screen, COLORS["freeze"], pts)
                right_half = [(cx, cy - r), (cx + r - 3, cy), (cx, cy + r)]
                pygame.draw.polygon(self.screen, COLORS["freeze_dark"], right_half)
                pygame.draw.polygon(self.screen, COLORS["ice_shine"], pts, 2)
                pygame.draw.line(self.screen, COLORS["ice_shine"], (cx, cy - r + 3), (cx, cy + r - 3), 1)
                pygame.draw.circle(self.screen, (255, 255, 255), (cx - 2, cy - 3), 2)
            elif symbol == "A":
                # Античний спартанський щит Егіда: бронзово-золотий обід, багряне поле та золотий знак Λ
                u = s / 44.0
                r_outer = max(8, int(14 * u))
                r_inner = max(5, int(10 * u))
                pygame.draw.circle(self.screen, (76, 60, 26), (cx, cy), max(9, int(16 * u)))
                pygame.draw.circle(self.screen, COLORS["aegis"], (cx, cy), r_outer)
                pygame.draw.circle(self.screen, COLORS["aegis_inner"], (cx, cy), r_inner)
                pygame.draw.circle(self.screen, COLORS["aegis_shine"], (cx, cy), r_outer, max(1, int(1.6 * u)))
                # Золота грецька лямбда (Λ) і центральний умбон
                lam = [
                    (int(cx - 5 * u), int(cy + 6 * u)),
                    (cx, int(cy - 6 * u)),
                    (int(cx + 5 * u), int(cy + 6 * u)),
                ]
                pygame.draw.lines(self.screen, COLORS["aegis_shine"], False, lam, max(2, int(2.2 * u)))
                pygame.draw.circle(self.screen, COLORS["aegis_shine"], (cx, int(cy + 1 * u)), max(2, int(2.4 * u)))

        if in_memory:
            self.screen.blit(self.fog_mask, rect.topleft)

    def _draw_player(
        self,
        rect: pygame.Rect,
        torch_active: bool = False,
        direction: Direction = (0, 0),
        has_aegis: bool = False,
    ) -> None:
        """Малює аватар Тезея-спартанця: бронзовий коринфський шолом, червоний плащ, спис, факел і ауру Егіди."""
        cx, cy = rect.center
        dx, dy = direction
        u = self.tile_size / 44.0

        def pt(x: float, y: float) -> tuple[int, int]:
            return (int(cx + x * u), int(cy + y * u))

        glow = self.torch_glow_big if torch_active else self.torch_glow
        glow_half = glow.get_width() // 2
        self.screen.blit(glow, (cx - glow_half, cy - glow_half))

        if has_aegis:
            # Золота захисна аура щита Егіда навколо Тезея
            aura_r = max(14, int(20 * u))
            aura = pygame.Surface((aura_r * 2 + 4, aura_r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(aura, (245, 200, 82, 34), (aura_r + 2, aura_r + 2), aura_r)
            pygame.draw.circle(
                aura, (255, 224, 118, 175), (aura_r + 2, aura_r + 2), aura_r, max(1, int(2.0 * u))
            )
            self.screen.blit(aura, (cx - aura_r - 2, cy - aura_r - 2))

        # Червоний античний плащ позаду
        cloak = [pt(-10, -2), pt(10, -2), pt(13, 14), pt(0, 17), pt(-13, 14)]
        pygame.draw.polygon(self.screen, (148, 32, 44), cloak)
        pygame.draw.polygon(self.screen, (205, 62, 74), cloak, max(1, int(1.5 * u)))

        # Бронзовий нагрудник і наплічники
        armor_rect = pygame.Rect(int(cx - 11 * u), int(cy + 1 * u), int(22 * u), int(12 * u))
        pygame.draw.ellipse(self.screen, (186, 134, 52), armor_rect)
        pygame.draw.ellipse(self.screen, (242, 196, 98), armor_rect, max(1, int(1.5 * u)))

        # Античний спис у лівій руці
        pygame.draw.line(self.screen, (130, 82, 42), pt(-13, 14), pt(-13, -7), max(2, int(2.2 * u)))
        pygame.draw.polygon(self.screen, (215, 232, 248), [pt(-13, -15), pt(-16, -6), pt(-10, -6)])

        # Високий червоний гребінь (плюмаж) шолома
        crest = [pt(-3, -17), pt(2, -19), pt(6, -15), pt(4, -8), pt(-5, -9)]
        pygame.draw.polygon(self.screen, (214, 48, 58), crest)
        pygame.draw.polygon(self.screen, (255, 132, 118), crest, max(1, int(1.2 * u)))

        # Бронзовий коринфський шолом із T-подібним візором
        helm_r = max(4, int(9.5 * u))
        hy = int(cy - 3 * u)
        pygame.draw.circle(self.screen, (212, 158, 62), (cx, hy), helm_r)
        pygame.draw.circle(self.screen, (255, 224, 135), (cx, hy), helm_r, max(1, int(1.5 * u)))

        look_x = max(-1.5, min(1.5, dx * 1.2))
        look_y = max(-0.8, min(0.8, dy * 0.7))
        pygame.draw.rect(
            self.screen,
            (18, 16, 22),
            pygame.Rect(int(cx - 6 * u), int(hy - 2 * u), int(12 * u), int(3.5 * u)),
            border_radius=1,
        )
        pygame.draw.rect(
            self.screen,
            (18, 16, 22),
            pygame.Rect(int(cx - 1.5 * u), int(hy - 2 * u), int(3 * u), int(8 * u)),
        )
        eye_r = max(1, int(1.4 * u))
        pygame.draw.circle(
            self.screen, (125, 245, 255), (int(cx + (-3.2 + look_x) * u), int(hy + (-0.3 + look_y) * u)), eye_r
        )
        pygame.draw.circle(
            self.screen, (125, 245, 255), (int(cx + (3.2 + look_x) * u), int(hy + (-0.3 + look_y) * u)), eye_r
        )

        # Факел у правій руці (горить яскравіше під час активного предмета Факел)
        pygame.draw.line(self.screen, (150, 92, 44), pt(12, 11), pt(12, 0), max(2, int(2.2 * u)))
        flame_outer = max(3, int((5.4 if torch_active else 4.0) * u))
        flame_inner = max(1, int((2.8 if torch_active else 2.0) * u))
        pygame.draw.circle(self.screen, (255, 120, 30), pt(12, -3), flame_outer)
        pygame.draw.circle(self.screen, COLORS["key_shine"], pt(12, -3), flame_inner)

    def _draw_enemy(self, enemy: Enemy, rect: pygame.Rect, frozen: bool = False) -> None:
        """Малює ворога (тіньову примару Ереба або Мінотавра), з ефектами тарану, оглушення й заморозки."""
        cx, cy = rect.center
        r = max(6, self.tile_size // 3)
        u = self.tile_size / 44.0
        edge_color = COLORS["enemy_frozen_edge"]

        def pt(x: float, y: float) -> tuple[int, int]:
            return (int(cx + x * u), int(cy + y * u))

        if enemy.symbol == "S":
            # Ереб: тіньова примара Лабіринту в рваній мантії з палаючими очима-щілинами
            stunned = getattr(enemy, "stun_ticks", 0) > 0 and not frozen
            cloak_fill = COLORS["enemy_frozen"] if frozen else (26, 22, 46)
            cloak_edge = edge_color if frozen else COLORS["erebus"]
            eye_color = (240, 250, 255) if frozen else (COLORS["key"] if stunned else COLORS["erebus_eye"])

            cloak = [
                pt(0, -17),
                pt(10, -5),
                pt(13, 12),
                pt(7, 8),
                pt(3, 16),
                pt(0, 10),
                pt(-4, 16),
                pt(-7, 8),
                pt(-13, 12),
                pt(-10, -5),
            ]
            pygame.draw.polygon(self.screen, cloak_fill, cloak)
            pygame.draw.polygon(self.screen, cloak_edge, cloak, max(1, int(1.5 * u)))

            face = [pt(-5, -8), pt(5, -8), pt(4, 1), pt(0, 4), pt(-4, 1)]
            pygame.draw.polygon(self.screen, (10, 10, 18), face)
            pygame.draw.line(self.screen, eye_color, pt(-4, -4), pt(-1.5, -2.5), max(2, int(2 * u)))
            pygame.draw.line(self.screen, eye_color, pt(4, -4), pt(1.5, -2.5), max(2, int(2 * u)))
            if stunned:
                spark_y = int(cy - 17 * u)
                for dx_off, dy_off in ((-6, 1), (0, -2), (6, 1)):
                    pygame.draw.circle(
                        self.screen, COLORS["key"], (int(cx + dx_off * u), int(spark_y + dy_off * u)), max(2, int(2 * u))
                    )
        else:
            # Мінотавр: масивні хутряні плечі, вигнуті роги, насуплена морда й золоте кільце
            charging = getattr(enemy, "charge_dir", None) is not None and not frozen
            stunned = getattr(enemy, "stun_ticks", 0) > 0 and not frozen

            shoulder_fill = (76, 150, 196) if frozen else (96, 34, 28)
            shoulder_edge = edge_color if frozen else ((255, 118, 62) if charging else (158, 56, 44))
            shoulders = pygame.Rect(int(cx - 15 * u), int(cy - 1 * u), int(30 * u), int(15 * u))
            pygame.draw.ellipse(self.screen, shoulder_fill, shoulders)
            pygame.draw.ellipse(self.screen, shoulder_edge, shoulders, max(1, int(1.4 * u)))

            horn_color = edge_color if frozen else COLORS["minotaur_horn"]
            left_horn = [pt(-6, -6), pt(-14, -10), pt(-17, -17), pt(-11, -13), pt(-4, -10)]
            right_horn = [pt(6, -6), pt(14, -10), pt(17, -17), pt(11, -13), pt(4, -10)]
            pygame.draw.polygon(self.screen, horn_color, left_horn)
            pygame.draw.polygon(self.screen, horn_color, right_horn)

            head_fill = COLORS["enemy_frozen"] if frozen else ((218, 52, 40) if charging else (176, 46, 38))
            head_edge = edge_color if frozen else ((255, 178, 72) if charging else (235, 112, 86))
            head = [pt(-8, -10), pt(8, -10), pt(10, 0), pt(6, 11), pt(-6, 11), pt(-10, 0)]
            pygame.draw.polygon(self.screen, head_fill, head)
            pygame.draw.polygon(self.screen, head_edge, head, max(1, int(1.6 * u)))

            brow_color = edge_color if frozen else ((255, 240, 140) if charging else (255, 210, 115))
            pygame.draw.line(self.screen, brow_color, pt(-6, -5), pt(-2, -3), max(2, int(2 * u)))
            pygame.draw.line(self.screen, brow_color, pt(6, -5), pt(2, -3), max(2, int(2 * u)))

            if frozen:
                eye_color = (240, 250, 255)
            elif charging:
                eye_color = (255, 58, 38)
            elif stunned:
                eye_color = (255, 224, 120)
            else:
                eye_color = (255, 245, 225)
            eye_r = max(1, int((2.2 if charging else 1.8) * u))
            pygame.draw.circle(self.screen, eye_color, pt(-4, -2), eye_r)
            pygame.draw.circle(self.screen, eye_color, pt(4, -2), eye_r)

            snout_fill = (68, 136, 182) if frozen else (118, 28, 24)
            pygame.draw.ellipse(
                self.screen, snout_fill, pygame.Rect(int(cx - 5 * u), int(cy + 2 * u), int(10 * u), int(7 * u))
            )
            ring_color = edge_color if frozen else COLORS["key"]
            pygame.draw.circle(self.screen, ring_color, pt(0, 8), max(2, int(3.5 * u)), max(1, int(1.8 * u)))

            if stunned:
                # 3 жовті іскри/зірочки оглушення над головою Мінотавра
                spark_y = int(cy - 15 * u)
                for dx_off, dy_off in ((-7, 1), (0, -2), (7, 1)):
                    pygame.draw.circle(
                        self.screen,
                        COLORS["key"],
                        (int(cx + dx_off * u), int(spark_y + dy_off * u)),
                        max(2, int(2.2 * u)),
                    )

        if frozen:
            fr = r + 3
            pts = [(cx, cy - fr), (cx + fr, cy), (cx, cy + fr), (cx - fr, cy)]
            pygame.draw.polygon(self.screen, edge_color, pts, 1)

    def _draw_frame(self, game: Game, notice: str | None = None, *, flip: bool = True) -> None:
        """Повне перемалювання вікна: HUD + видима частина карти + частинки + підказка."""
        width, height = self.screen.get_size()
        self.screen.fill(COLORS["fog_unknown"])

        view_h = max(1, height - HUD_HEIGHT - FOOTER_HEIGHT)
        cam_x, cam_y = self._camera_offset(game, width, view_h)

        # Застосовуємо легке тремтіння камери лише до ігрового поля (HUD лишається стабільним)
        if self._shake_frames > 0 and self._shake_strength > 0.0:
            mag = self._shake_strength * (self._shake_frames / max(1, self._shake_max_frames))
            cam_x += int(round(self._fx_rng.uniform(-mag, mag)))
            cam_y += int(round(self._fx_rng.uniform(-mag, mag)))

        player = game.player

        self.screen.set_clip(pygame.Rect(0, HUD_HEIGHT, width, view_h))
        player_rect: pygame.Rect | None = None
        for y, row in enumerate(game.maze):
            sy = HUD_HEIGHT + y * self.tile_size - cam_y
            if sy + self.tile_size < HUD_HEIGHT or sy > HUD_HEIGHT + view_h:
                continue
            for x, tile in enumerate(row):
                sx = x * self.tile_size - cam_x
                if sx + self.tile_size < 0 or sx > width:
                    continue
                pos = (x, y)
                if pos not in player.visited:
                    continue
                rect = pygame.Rect(sx, sy, self.tile_size, self.tile_size)
                in_sight = player.can_see(pos)
                self._draw_tile(tile.symbol, rect, in_memory=not in_sight)
                if pos == player.pos:
                    player_rect = rect

        frozen = game.freeze_ticks > 0
        for enemy in game.maze.enemies:
            if enemy.alive and enemy.pos in player.visited and player.can_see(enemy.pos):
                ex = enemy.pos[0] * self.tile_size - cam_x
                ey = HUD_HEIGHT + enemy.pos[1] * self.tile_size - cam_y
                enemy_rect = pygame.Rect(ex, ey, self.tile_size, self.tile_size)
                self._draw_enemy(enemy, enemy_rect, frozen=frozen)

        if player_rect is not None:
            self._draw_player(
                player_rect,
                torch_active=player.torch_ticks > 0,
                direction=getattr(game, "last_direction", (0, 0)),
                has_aegis=player.has("егіда"),
            )

        self._draw_particles(cam_x, cam_y)
        self.screen.set_clip(None)

        pygame.draw.rect(self.screen, COLORS["panel"], (0, 0, width, HUD_HEIGHT))
        pygame.draw.line(self.screen, COLORS["border"], (0, HUD_HEIGHT - 1), (width, HUD_HEIGHT - 1), 2)

        key_state = "Є" if player.has("ключ") else "-"
        explored_pct = len(player.visited) * 100 // len(game.maze)
        alive_enemies = sum(1 for enemy in game.maze.enemies if enemy.alive)
        torches = player.count_item("факел")
        freezes = player.count_item("заморозка")
        aegis = player.count_item("егіда")
        bag_info = f"Ф:{torches} З:{freezes} Е:{aegis} ({len(player.items)}/{MAX_INVENTORY})"
        effects: list[str] = []
        if player.torch_ticks > 0:
            effects.append(f"Світ:{player.torch_ticks}")
        if game.freeze_ticks > 0:
            effects.append(f"Лід:{game.freeze_ticks}")
        fx_str = f" | {' '.join(effects)}" if effects else ""

        level_tag = (
            f"Поверх:{game.level_index + 1} (∞)" if game.endless else f"Рів:{game.level_index + 1}/{game.total_levels}"
        )
        top_text = (
            f"{player.name} | {level_tag} ({game.maze.width}x{game.maze.height})"
            f" | Кроки:{player.steps} | Відкр:{explored_pct}% | Бали:{player.score}"
            f" | Ключ:{key_state} | Вороги:{alive_enemies} | {bag_info}{fx_str}"
        )
        hud_surf = self.font.render(top_text, True, COLORS["text"])
        if hud_surf.get_width() > width - PADDING * 2:
            hud_surf = self.font_small.render(top_text, True, COLORS["text"])
        self.screen.blit(hud_surf, (PADDING, (HUD_HEIGHT - hud_surf.get_height()) // 2))

        footer_y = height - FOOTER_HEIGHT
        pygame.draw.rect(self.screen, COLORS["panel"], (0, footer_y, width, FOOTER_HEIGHT))
        pygame.draw.line(self.screen, COLORS["border"], (0, footer_y), (width, footer_y), 2)

        if notice:
            banner = pygame.Rect(PADDING, footer_y + 8, width - PADDING * 2, FOOTER_HEIGHT - 16)
            pygame.draw.rect(self.screen, COLORS["notice_bg"], banner, border_radius=6)
            msg_surf = self.font.render(notice, True, COLORS["text"])
            if msg_surf.get_width() > banner.width - 24:
                msg_surf = self.font_small.render(notice, True, COLORS["text"])
            self.screen.blit(msg_surf, (banner.x + 12, banner.y + (banner.height - msg_surf.get_height()) // 2))
        else:
            hint = (
                "WASD/Стрілки — хід  |  Пробіл — чекати  |  1/F — факел  |  2/Z — заморозка  |  "
                "R — рестарт  |  Esc — пауза"
            )
            hint_surf = self.font_small.render(hint, True, COLORS["muted"])
            self.screen.blit(
                hint_surf,
                ((width - hint_surf.get_width()) // 2, footer_y + (FOOTER_HEIGHT - hint_surf.get_height()) // 2),
            )

        if flip:
            pygame.display.flip()

    # ===================== Елементи інтерфейсу (кнопки) =====================

    def _draw_button(
        self,
        rect: pygame.Rect,
        label: str,
        *,
        selected: bool = False,
        primary: bool = False,
        disabled: bool = False,
        font_regular: pygame.font.Font | None = None,
        font_bold: pygame.font.Font | None = None,
        font_small: pygame.font.Font | None = None,
    ) -> None:
        """Малює античну кнопку з бронзово-золотим обрамленням для меню та паузи."""
        if disabled:
            bg = (22, 24, 34)
            border = (56, 60, 74)
            text_col = (120, 128, 146)
        elif primary:
            bg = COLORS["btn_primary_hover"] if selected else COLORS["btn_primary"]
            border = COLORS["gold_bright"] if selected else COLORS["gold"]
            text_col = COLORS["key_shine"] if selected else COLORS["text"]
        else:
            bg = COLORS["btn_hover"] if selected else COLORS["btn_bg"]
            border = COLORS["gold"] if selected else COLORS["border"]
            text_col = COLORS["text"]

        radius = max(8, min(12, rect.height // 5))
        btn_surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        pygame.draw.rect(btn_surf, (*bg, 228), (0, 0, rect.width, rect.height), border_radius=radius)
        self.screen.blit(btn_surf, rect.topleft)
        pygame.draw.rect(self.screen, border, rect, 2 if selected or primary else 1, border_radius=radius)

        if selected and not disabled:
            # Невеликий золотий ромб-вказівник ліворуч від активного пункту
            ix = rect.left + max(16, int(rect.height * 0.38))
            iy = rect.centery
            d = max(4, rect.height // 10)
            pygame.draw.polygon(
                self.screen,
                COLORS["gold_bright"],
                [(ix, iy - d), (ix + d + 1, iy), (ix, iy + d), (ix - d + 1, iy)],
            )

        f_reg = font_regular or self.font
        f_bld = font_bold or self.font_bold
        f_sml = font_small or self.font_small
        font_to_use = f_bld if primary else f_reg
        lbl_surf = font_to_use.render(label, True, text_col)
        if lbl_surf.get_width() > rect.width - 36:
            lbl_surf = f_sml.render(label, True, text_col)
        self.screen.blit(
            lbl_surf,
            (rect.centerx - lbl_surf.get_width() // 2, rect.centery - lbl_surf.get_height() // 2),
        )

    # ===================== Головне меню =====================

    def _build_main_menu_items(
        self,
        name: str,
        progress: Mapping[str, Any],
    ) -> tuple[list[tuple[str, str, bool, bool]], str, Color]:
        """Формує кнопки головного меню та рядок статусу для поточного імені гравця."""
        status = progress.get(name)
        is_reserved = status == COMPLETED_STATUS
        saved_tuple: tuple[Any, ...] | None = (
            status if isinstance(status, tuple) and len(status) >= 3 and status[0] > 0 else None
        )
        endless_raw = progress.get(f"{name}{ENDLESS_KEY_SUFFIX}")
        endless_tuple: tuple[Any, ...] | None = (
            endless_raw if isinstance(endless_raw, tuple) and len(endless_raw) >= 3 and endless_raw[0] > 0 else None
        )

        if is_reserved and endless_tuple is not None:
            status_text = (
                f"Сюжет пройдено  •  Забіг (∞): поверх {int(endless_tuple[0]) + 1} ({endless_tuple[1]} балів)"
            )
            status_color = COLORS["exit_glow"]
        elif is_reserved:
            status_text = "Сюжет пройдено (для нової кампанії інший нік; Нескінченний доступний)"
            status_color = COLORS["trap_shine"]
        elif saved_tuple is not None and endless_tuple is not None:
            status_text = (
                f"Сюжет: рівень {int(saved_tuple[0]) + 1} ({saved_tuple[1]} б.)  •  "
                f"Забіг (∞): поверх {int(endless_tuple[0]) + 1} ({endless_tuple[1]} б.)"
            )
            status_color = COLORS["exit_glow"]
        elif saved_tuple is not None:
            saved_level = int(saved_tuple[0]) + 1
            status_text = (
                f"Збережено сюжет: рівень {saved_level}  •  {saved_tuple[1]} балів"
                f"  •  {saved_tuple[2]} кроків  (нова гра — інший нік)"
            )
            status_color = COLORS["exit_glow"]
        elif endless_tuple is not None:
            endless_floor = int(endless_tuple[0]) + 1
            status_text = (
                f"Збережено забіг (∞): поверх {endless_floor}  •  {endless_tuple[1]} балів"
                f"  •  {endless_tuple[2]} кроків"
            )
            status_color = COLORS["exit_glow"]
        else:
            status_text = "Кампанія: 10 рівнів  •  Нескінченний (∞): випадковий лабіринт або підземелля"
            status_color = COLORS["muted"]

        items: list[tuple[str, str, bool, bool]] = []  # (action, label, is_primary, is_disabled)
        if saved_tuple is not None:
            items.append(("continue", f"Продовжити сюжет (Рівень {int(saved_tuple[0]) + 1})", True, False))
        elif is_reserved:
            items.append(("new_campaign", "Сюжет пройдено (обери інший нік)", True, True))
        else:
            items.append(("new_campaign", "Почати кампанію (10 рівнів)", True, False))

        if endless_tuple is not None:
            items.append(("endless", f"Продовжити забіг (Поверх {int(endless_tuple[0]) + 1})", False, False))
        else:
            items.append(("endless", "Нескінченний режим (∞)", False, False))

        items.append(("boss", "Фінальний бос (Рівень 10)", False, False))
        items.append(("records", "Рекорди", False, False))
        items.append(("quit", "Вихід", False, False))
        return items, status_text, status_color

    def _layout_main_menu(
        self,
        width: int,
        height: int,
        items: Sequence[tuple[str, str, bool, bool]],
        ui_scale: float = 1.0,
    ) -> tuple[pygame.Rect, pygame.Rect, list[pygame.Rect]]:
        """Рахує геометрію картки меню, поля імені та сітки кнопок у нижній частині вікна."""
        pad = int(round(22 * ui_scale))
        panel_w = min(int(round(680 * ui_scale)), width - 48)
        btn_h = int(round(42 * ui_scale))
        gap_x = int(round(14 * ui_scale))
        gap_y = int(round(10 * ui_scale))
        name_h = int(round(36 * ui_scale))
        top_pad = int(round(16 * ui_scale))
        btn_top = int(round(84 * ui_scale))
        panel_h = btn_top + 3 * btn_h + 2 * gap_y + top_pad
        panel_x = (width - panel_w) // 2
        bottom_margin = int(round(40 * ui_scale))
        panel_y = max(int(height * 0.52), height - panel_h - bottom_margin)
        panel_rect = pygame.Rect(panel_x, panel_y, panel_w, panel_h)

        inner_x = panel_x + pad
        inner_w = panel_w - pad * 2
        label_w = int(round(114 * ui_scale))
        name_rect = pygame.Rect(inner_x + label_w, panel_y + top_pad, inner_w - label_w, name_h)

        col_w = (inner_w - gap_x) // 2
        start_y = panel_y + btn_top

        rects: list[pygame.Rect] = []
        if len(items) == 5:
            # 1 широка головна кнопка + сітка 2x2
            rects.append(pygame.Rect(inner_x, start_y, inner_w, btn_h))
            for idx in range(4):
                row = 1 + idx // 2
                col = idx % 2
                rects.append(pygame.Rect(inner_x + col * (col_w + gap_x), start_y + row * (btn_h + gap_y), col_w, btn_h))
        else:
            for idx in range(len(items)):
                row = idx // 2
                col = idx % 2
                rects.append(pygame.Rect(inner_x + col * (col_w + gap_x), start_y + row * (btn_h + gap_y), col_w, btn_h))

        return panel_rect, name_rect, rects

    def render_main_menu_frame(
        self,
        *,
        player_name: str,
        progress: Mapping[str, Any],
        records: Sequence[Mapping[str, str]],
        selected_idx: int = 0,
        editing_name: bool = False,
        show_records: bool = False,
        notice: str | None = None,
        flip: bool = True,
    ) -> tuple[pygame.Rect, list[pygame.Rect], list[tuple[str, str, bool, bool]]]:
        """Малює один кадр головного меню Pygame (також використовується для експорту скріншоту)."""
        width, height = self.screen.get_size()
        ui_scale = self._menu_ui_scale(width, height)
        m_font, m_bold, m_big, m_small = self._get_scaled_fonts(ui_scale)
        self.screen.fill((10, 14, 23))

        bg = self._get_scaled_menu_bg(width, height)
        if bg is not None:
            self.screen.blit(bg, (0, 0))
        else:
            title = m_big.render("SHADOW MAZE: ЛАБІРИНТ ТЕЗЕЯ", True, COLORS["gold_bright"])
            self.screen.blit(title, ((width - title.get_width()) // 2, 70))

        self._draw_menu_sparks()

        effective_name = _sanitize_name(player_name)
        items, status_text, status_color = self._build_main_menu_items(effective_name, progress)
        panel_rect, name_rect, btn_rects = self._layout_main_menu(width, height, items, ui_scale=ui_scale)
        pad = int(round(22 * ui_scale))

        # Напівпрозора обсидіанова картка меню з тонким золотим обрамленням
        card = pygame.Surface((panel_rect.width, panel_rect.height), pygame.SRCALPHA)
        pygame.draw.rect(card, (12, 16, 26, 212), (0, 0, panel_rect.width, panel_rect.height), border_radius=12)
        self.screen.blit(card, panel_rect.topleft)
        pygame.draw.rect(self.screen, COLORS["gold_dim"], panel_rect, 2, border_radius=12)

        # Поле імені гравця
        lbl_name = m_bold.render("Ім'я героя:", True, COLORS["gold_bright"])
        self.screen.blit(lbl_name, (panel_rect.left + pad, name_rect.centery - lbl_name.get_height() // 2))

        input_bg = (30, 38, 56) if editing_name else (18, 23, 35)
        input_border = COLORS["gold_bright"] if editing_name else COLORS["border"]
        pygame.draw.rect(self.screen, input_bg, name_rect, border_radius=6)
        pygame.draw.rect(self.screen, input_border, name_rect, 2 if editing_name else 1, border_radius=6)

        cursor = "|" if editing_name and (pygame.time.get_ticks() // 450) % 2 == 0 else ""
        shown_name = f"{player_name}{cursor}" if editing_name else (player_name or "Тезей")
        name_surf = m_font.render(shown_name, True, COLORS["text"])
        self.screen.blit(name_surf, (name_rect.left + 12, name_rect.centery - name_surf.get_height() // 2))

        edit_hint_txt = "Enter — готово" if editing_name else "Клік / Tab — змінити"
        edit_hint = m_small.render(edit_hint_txt, True, COLORS["muted"])
        if name_rect.width - name_surf.get_width() > edit_hint.get_width() + 28:
            self.screen.blit(
                edit_hint,
                (name_rect.right - edit_hint.get_width() - 10, name_rect.centery - edit_hint.get_height() // 2),
            )

        # Статус прогресу або повідомлення
        info_str = notice or status_text
        info_col = COLORS["trap_shine"] if notice else status_color
        info_surf = m_small.render(info_str, True, info_col)
        if info_surf.get_width() > panel_rect.width - pad * 2:
            info_surf = self.font_small.render(info_str, True, info_col)
        self.screen.blit(info_surf, (panel_rect.left + pad, name_rect.bottom + max(6, int(round(7 * ui_scale)))))

        # Кнопки меню
        for idx, (rect, (_, label, is_primary, is_disabled)) in enumerate(zip(btn_rects, items, strict=True)):
            self._draw_button(
                rect,
                label,
                selected=(idx == selected_idx and not editing_name and not show_records),
                primary=is_primary,
                disabled=is_disabled,
                font_regular=m_font,
                font_bold=m_bold,
                font_small=m_small,
            )

        # Нижня стрічка керування
        footer_hint = "↑↓←→ або мишка — вибір   •   Enter / клік — старт   •   Tab — ім'я   •   Esc — вихід"
        f_surf = m_small.render(footer_hint, True, COLORS["muted"])
        self.screen.blit(f_surf, ((width - f_surf.get_width()) // 2, height - f_surf.get_height() - 12))

        if show_records:
            self._draw_records_modal(records, ui_scale=ui_scale, allowed_names=completed_campaign_names(progress))

        if flip:
            pygame.display.flip()

        return name_rect, btn_rects, items

    def _draw_records_modal(
        self,
        records: Sequence[Mapping[str, str]],
        ui_scale: float = 1.0,
        allowed_names: Collection[str] | None = None,
    ) -> pygame.Rect:
        """Малює вікно таблиці рекордів поверх головного меню (лише пройдені кампанії)."""
        width, height = self.screen.get_size()
        m_font, _, m_big, m_small = self._get_scaled_fonts(ui_scale)
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((8, 10, 16, 195))
        self.screen.blit(shade, (0, 0))

        box_w = min(int(round(600 * ui_scale)), width - 64)
        box_h = min(int(round(370 * ui_scale)), height - 64)
        box = pygame.Rect((width - box_w) // 2, (height - box_h) // 2, box_w, box_h)
        pygame.draw.rect(self.screen, (18, 22, 34), box, border_radius=12)
        pygame.draw.rect(self.screen, COLORS["gold"], box, 2, border_radius=12)

        title = m_big.render("ТОП РЕКОРДІВ", True, COLORS["gold_bright"])
        self.screen.blit(title, (box.centerx - title.get_width() // 2, box.top + 20))

        wins = top_win_records(records, 7, allowed_names=allowed_names)

        y = box.top + int(round(78 * ui_scale))
        if wins:
            for place, rec in enumerate(wins, start=1):
                color = COLORS["gold_bright"] if place == 1 else (COLORS["text"] if place <= 3 else COLORS["muted"])
                line = (
                    f"{place}. {rec.get('name', '?')} — {rec.get('score', '0')} балів  "
                    f"({rec.get('steps', '?')} кроків, {rec.get('date', '-')})"
                )
                surf = m_font.render(line, True, color)
                if surf.get_width() > box.width - 44:
                    surf = m_small.render(line, True, color)
                self.screen.blit(surf, (box.left + 26, y))
                y += int(round(32 * ui_scale))
        else:
            empty = m_font.render("Переможних рекордів ще немає. Стань першим!", True, COLORS["muted"])
            self.screen.blit(empty, (box.centerx - empty.get_width() // 2, box.centery - 16))

        back_rect = pygame.Rect(box.centerx - int(round(105 * ui_scale)), box.bottom - int(round(58 * ui_scale)), int(round(210 * ui_scale)), int(round(40 * ui_scale)))
        self._draw_button(
            back_rect,
            "Назад (Esc)",
            selected=True,
            primary=True,
            font_regular=m_font,
            font_small=m_small,
        )
        return back_rect

    def show_main_menu(
        self,
        *,
        progress: Mapping[str, Any],
        records: Sequence[Mapping[str, str]],
        default_name: str | None = None,
        initial_selected: int = 0,
    ) -> MenuSelection:
        """Інтерактивне головне меню з підтримкою мишки, клавіатури та введення імені."""
        player_name = _pick_default_name(progress, preferred=default_name)
        selected_idx = initial_selected
        editing_name = False
        show_records = False
        notice: str | None = None

        while True:
            width, height = self.screen.get_size()
            self._update_menu_sparks(width, height)
            name_rect, btn_rects, items = self.render_main_menu_frame(
                player_name=player_name,
                progress=progress,
                records=records,
                selected_idx=selected_idx,
                editing_name=editing_name,
                show_records=show_records,
                notice=notice,
                flip=True,
            )
            selected_idx = min(selected_idx, len(items) - 1)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return MenuSelection("quit", _sanitize_name(player_name))
                if event.type in _RESIZE_EVENTS:
                    self._menu_bg_cache = None
                    continue

                if show_records:
                    if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                        show_records = False
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        show_records = False
                    continue

                if event.type == pygame.MOUSEMOTION and not editing_name:
                    for idx, rect in enumerate(btn_rects):
                        if rect.collidepoint(event.pos):
                            selected_idx = idx
                            break
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if name_rect.collidepoint(event.pos):
                        editing_name = True
                        notice = None
                        continue
                    if editing_name:
                        player_name = _sanitize_name(player_name)
                        editing_name = False
                    for idx, rect in enumerate(btn_rects):
                        if rect.collidepoint(event.pos):
                            selected_idx = idx
                            action, _, _, is_disabled = items[idx]
                            if is_disabled:
                                notice = "Цей нік вже пройшов кампанію — обери інше ім'я."
                                break
                            if action == "records":
                                show_records = True
                                break
                            return MenuSelection(action, _sanitize_name(player_name))
                elif event.type == pygame.KEYDOWN:
                    if editing_name:
                        if event.key in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_TAB):
                            player_name = _sanitize_name(player_name)
                            editing_name = False
                        elif event.key == pygame.K_BACKSPACE:
                            player_name = player_name[:-1]
                            notice = None
                        elif event.unicode and event.unicode.isprintable() and event.unicode not in ";=:":
                            if len(player_name) < 18:
                                player_name += event.unicode
                                notice = None
                        continue

                    if event.key == pygame.K_TAB:
                        editing_name = True
                        notice = None
                    elif event.key == pygame.K_ESCAPE:
                        return MenuSelection("quit", _sanitize_name(player_name))
                    elif event.key in (pygame.K_UP, pygame.K_w):
                        selected_idx = (
                            _MENU_NAV_5["up"][selected_idx]
                            if len(items) == 5
                            else (selected_idx - 1) % len(items)
                        )
                        notice = None
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        selected_idx = (
                            _MENU_NAV_5["down"][selected_idx]
                            if len(items) == 5
                            else (selected_idx + 1) % len(items)
                        )
                        notice = None
                    elif event.key in (pygame.K_LEFT, pygame.K_a):
                        selected_idx = (
                            _MENU_NAV_5["left"][selected_idx]
                            if len(items) == 5
                            else (selected_idx - 1) % len(items)
                        )
                        notice = None
                    elif event.key in (pygame.K_RIGHT, pygame.K_d):
                        selected_idx = (
                            _MENU_NAV_5["right"][selected_idx]
                            if len(items) == 5
                            else (selected_idx + 1) % len(items)
                        )
                        notice = None
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        action, _, _, is_disabled = items[selected_idx]
                        if is_disabled:
                            notice = "Цей нік вже пройшов кампанію — обери інше ім'я."
                        elif action == "records":
                            show_records = True
                        else:
                            return MenuSelection(action, _sanitize_name(player_name))

            self.clock.tick(60)

    # ===================== Пауза-меню =====================

    PAUSE_OPTIONS: tuple[tuple[str, str], ...] = (
        ("resume", "Продовжити гру"),
        ("restart", "Рестарт рівня"),
        ("save", "Зберегти гру (P)"),
        ("load", "Завантажити (L)"),
        ("switch", "Перейти в консоль (M)"),
        ("menu", "Головне меню"),
        ("quit", "Вихід"),
    )

    def render_pause_overlay(
        self,
        game: Game,
        selected_idx: int = 0,
        status_msg: str | None = None,
        *,
        flip: bool = True,
    ) -> list[pygame.Rect]:
        """Малює напівпрозоре пауза-меню поверх поточного стану гри."""
        self._draw_frame(game, flip=False)
        width, height = self.screen.get_size()

        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((8, 10, 18, 192))
        self.screen.blit(shade, (0, 0))

        box_w = min(390, width - 48)
        btn_h = 40
        btn_gap = 10
        header_h = 88 if status_msg else 74
        box_h = header_h + len(self.PAUSE_OPTIONS) * (btn_h + btn_gap) + 22
        box = pygame.Rect((width - box_w) // 2, max(24, (height - box_h) // 2), box_w, box_h)

        pygame.draw.rect(self.screen, (18, 22, 34), box, border_radius=12)
        pygame.draw.rect(self.screen, COLORS["gold"], box, 2, border_radius=12)

        title = self.font_big.render("ПАУЗА", True, COLORS["gold_bright"])
        self.screen.blit(title, (box.centerx - title.get_width() // 2, box.top + 14))

        level_sub = (
            f"Поверх {game.level_index + 1} (∞)" if game.endless else f"Рівень {game.level_index + 1}/{game.total_levels}"
        )
        sub = self.font_small.render(
            f"{level_sub}  •  Бали: {game.player.score}  •  Кроки: {game.player.steps}",
            True,
            COLORS["muted"],
        )
        self.screen.blit(sub, (box.centerx - sub.get_width() // 2, box.top + 52))

        if status_msg:
            st = self.font_small.render(status_msg, True, COLORS["exit_glow"])
            self.screen.blit(st, (box.centerx - st.get_width() // 2, box.top + 72))

        btn_rects: list[pygame.Rect] = []
        bx = box.left + 28
        bw = box.width - 56
        by = box.top + header_h + 6
        for idx, (_, label) in enumerate(self.PAUSE_OPTIONS):
            rect = pygame.Rect(bx, by + idx * (btn_h + btn_gap), bw, btn_h)
            btn_rects.append(rect)
            self._draw_button(rect, label, selected=(idx == selected_idx), primary=(idx == 0))

        if flip:
            pygame.display.flip()
        return btn_rects

    def _show_pause_menu(self, game: Game, save_file: str | Path) -> tuple[str, str | None]:
        """Інтерактивне меню паузи на Esc (клавіатура + мишка). Повертає (команду, повідомлення)."""
        selected_idx = 0
        status_msg: str | None = None

        while True:
            btn_rects = self.render_pause_overlay(game, selected_idx=selected_idx, status_msg=status_msg, flip=True)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit", None
                if event.type in _RESIZE_EVENTS:
                    self._menu_bg_cache = None
                    continue
                if event.type == pygame.MOUSEMOTION:
                    for idx, rect in enumerate(btn_rects):
                        if rect.collidepoint(event.pos):
                            selected_idx = idx
                            break
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for idx, rect in enumerate(btn_rects):
                        if rect.collidepoint(event.pos):
                            action = self.PAUSE_OPTIONS[idx][0]
                            if action == "save":
                                status_msg = game.save(save_file)
                                break
                            if action == "load":
                                status_msg = game.load(save_file)
                                break
                            return action, status_msg
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        return "resume", status_msg
                    if event.key in (pygame.K_UP, pygame.K_w):
                        selected_idx = (selected_idx - 1) % len(self.PAUSE_OPTIONS)
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        selected_idx = (selected_idx + 1) % len(self.PAUSE_OPTIONS)
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        action = self.PAUSE_OPTIONS[selected_idx][0]
                        if action == "save":
                            status_msg = game.save(save_file)
                        elif action == "load":
                            status_msg = game.load(save_file)
                        else:
                            return action, status_msg

            self.clock.tick(60)

    # ===================== Ігровий цикл =====================

    def run(
        self,
        game: Game,
        directions: Mapping[str, Direction],
        save_file: str | Path,
        on_level_change: Callable[[Game], None] | None = None,
    ) -> str:
        """Головний покроковий цикл у Pygame.

        Один клік клавіші = один крок гри; цикл 60 FPS підтримує чуйність вікна, іскри та тремтіння камери.
        Повертає "over" (перемога/поразка), "switch" (перехід у консоль), "menu" або "quit".
        """
        notice: str | None = None
        self._particles.clear()
        self._shake_frames = 0

        while not game.is_over:
            # Візуальні частинки й затухання тремтіння камери оновлюються на 60 FPS,
            # тоді як ігрова логіка Game лишається строго покроковою (реагує лише на KEYDOWN)
            self._update_effects(game, emit_torch=True)
            self._draw_frame(game, notice)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type in _RESIZE_EVENTS:
                    self._menu_bg_cache = None
                    continue
                if event.type != pygame.KEYDOWN:
                    continue

                if event.key == pygame.K_ESCAPE:
                    pause_action, pause_msg = self._show_pause_menu(game, save_file)
                    if pause_action == "resume":
                        notice = pause_msg
                        continue
                    if pause_action == "restart":
                        notice = game.restart_level()
                        self._particles.clear()
                        self._shake_frames = 0
                        continue
                    return pause_action

                if event.key == pygame.K_q:
                    return "quit"
                if event.key == pygame.K_m:
                    return "switch"

                notice = None
                if event.key == pygame.K_r:
                    notice = game.restart_level()
                    self._particles.clear()
                    self._shake_frames = 0
                elif event.key == pygame.K_p:
                    notice = game.save(save_file)
                elif event.key == pygame.K_l:
                    notice = game.load(save_file)
                    self._particles.clear()
                elif event.key == pygame.K_c:
                    notice = game.export_level()
                elif event.key in (pygame.K_1, pygame.K_f):
                    notice = game.use_item("факел")
                elif event.key in (pygame.K_2, pygame.K_z):
                    notice = game.use_item("заморозка")
                elif event.key == pygame.K_SPACE:
                    messages = game.wait()
                    self._trigger_event_effects(game, messages)
                    if messages:
                        notice = " | ".join(messages)
                    if game.is_over:
                        return "over"
                elif event.key in KEY_TO_ACTION:
                    action = KEY_TO_ACTION[event.key]
                    level_before = game.level_index
                    messages = game.move(directions[action])
                    self._trigger_event_effects(game, messages)
                    if messages:
                        notice = " | ".join(messages)
                    if game.level_index != level_before:
                        self._particles.clear()
                        if on_level_change:
                            on_level_change(game)
                    if game.is_over:
                        return "over"

            self.clock.tick(60)

        return "over"

    # ===================== Екран завершення партії =====================

    def render_end_overlay(
        self,
        game: Game,
        records: Sequence[dict[str, str]],
        selected_idx: int = 0,
        *,
        allowed_names: Collection[str] | None = None,
        flip: bool = True,
    ) -> list[tuple[str, pygame.Rect]]:
        """Малює підсумок партії, топ-3 рекордів (крім нескінченного режиму) і кнопки дій поверх лабіринту."""
        self._draw_frame(game, flip=False)
        width, height = self.screen.get_size()

        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((10, 12, 18, 205))
        self.screen.blit(overlay, (0, 0))

        is_win = game.outcome == "win"
        lose_reason = getattr(game, "lose_reason", None)
        title_text = "ПЕРЕМОГА!" if is_win else (lose_reason.upper() if lose_reason else "ПАСТКА! ТИ ПРОГРАВ")
        title_color = COLORS["exit"] if is_win else COLORS["trap"]

        stats_line = (
            f"Гравець: {game.player.name}   |   Поверх: {game.level_index + 1} (∞)   |   "
            f"Бали: {game.player.score}   |   Кроків: {game.player.steps}"
            if game.endless
            else f"Гравець: {game.player.name}   |   Бали: {game.player.score}   |   Кроків: {game.player.steps}"
        )
        lines: list[tuple[pygame.font.Font, str, Color]] = [
            (self.font_big, title_text, title_color),
            (self.font_bold, stats_line, COLORS["text"]),
        ]

        if not game.endless:
            lines.extend(
                [
                    (self.font_small, "", COLORS["muted"]),
                    (self.font_bold, "Топ рекордів:", COLORS["key"]),
                ]
            )
            wins = top_win_records(records, 3, allowed_names=allowed_names)
            if wins:
                for place, rec in enumerate(wins, start=1):
                    lines.append(
                        (
                            self.font,
                            f"{place}. {rec.get('name', '?')} — {rec.get('score', '0')} балів "
                            f"за {rec.get('steps', '?')} кроків ({rec.get('date', '-')})",
                            COLORS["text"],
                        )
                    )
            else:
                lines.append((self.font, "Рекордів ще немає.", COLORS["muted"]))

        buttons: list[tuple[str, str, bool]] = (
            [("menu", "Головне меню", True), ("quit", "Вихід", False)]
            if (is_win or game.endless)
            else [("restart", "Повторити рівень", True), ("menu", "Головне меню", False), ("quit", "Вихід", False)]
        )

        total_h = sum(font.get_height() + 10 for font, _, _ in lines) + 76
        y = max(36, (height - total_h) // 2)
        for font, text, color in lines:
            if text:
                surf = font.render(text, True, color)
                self.screen.blit(surf, ((width - surf.get_width()) // 2, y))
            y += font.get_height() + 10

        y += 18
        btn_w = 196
        btn_h = 42
        gap = 14
        row_w = len(buttons) * btn_w + (len(buttons) - 1) * gap
        start_x = (width - row_w) // 2

        action_rects: list[tuple[str, pygame.Rect]] = []
        for idx, (action, label, is_primary) in enumerate(buttons):
            rect = pygame.Rect(start_x + idx * (btn_w + gap), y, btn_w, btn_h)
            action_rects.append((action, rect))
            self._draw_button(rect, label, selected=(idx == selected_idx), primary=is_primary)

        if flip:
            pygame.display.flip()
        return action_rects

    def show_end(
        self,
        game: Game,
        records: Sequence[dict[str, str]],
        allowed_names: Collection[str] | None = None,
    ) -> str:
        """Показує підсумок партії з вибором дії (мишка або клавіатура). Повертає 'restart', 'menu' або 'quit'."""
        selected_idx = 0

        while True:
            action_rects = self.render_end_overlay(
                game,
                records,
                selected_idx=selected_idx,
                allowed_names=allowed_names,
                flip=True,
            )
            selected_idx = min(selected_idx, len(action_rects) - 1)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type in _RESIZE_EVENTS:
                    self._menu_bg_cache = None
                    continue
                if event.type == pygame.MOUSEMOTION:
                    for idx, (_, rect) in enumerate(action_rects):
                        if rect.collidepoint(event.pos):
                            selected_idx = idx
                            break
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for _, (action, rect) in enumerate(action_rects):
                        if rect.collidepoint(event.pos):
                            return action
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_q):
                        return "quit"
                    if event.key in (pygame.K_LEFT, pygame.K_a):
                        selected_idx = (selected_idx - 1) % len(action_rects)
                    elif event.key in (pygame.K_RIGHT, pygame.K_d):
                        selected_idx = (selected_idx + 1) % len(action_rects)
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        return action_rects[selected_idx][0]

            self.clock.tick(30)

    def close(self) -> None:
        """Коректно завершує підсистеми Pygame та закриває вікно."""
        pygame.quit()


if __name__ == "__main__":
    from .console_ui import main

    main(start_gui=True)
