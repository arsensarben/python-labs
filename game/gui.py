"""Графічний інтерфейс гри Shadow Maze на pygame-ce."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import pygame

from .config import Direction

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
    "erebus": (168, 86, 245),
    "erebus_eye": (255, 62, 126),
    "minotaur": (212, 72, 56),
    "minotaur_horn": (242, 220, 178),
    "enemy_frozen": (120, 212, 255),
    "enemy_frozen_edge": (225, 248, 255),
    "text": (235, 240, 248),
    "muted": (195, 206, 225),
    "notice_bg": (45, 72, 110),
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


class PygameRenderer:
    """Графічний інтерфейс гри на pygame-ce з камерою та туманом війни."""

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Shadow Maze: Лабіринт Тезея")
        self.font = pygame.font.SysFont("segoeui,arial,dejavusans", 18)
        self.font_bold = pygame.font.SysFont("segoeui,arial,dejavusans", 20, bold=True)
        self.font_big = pygame.font.SysFont("segoeui,arial,dejavusans", 34, bold=True)
        self.font_small = pygame.font.SysFont("segoeui,arial,dejavusans", 16)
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

    @staticmethod
    def _make_glow(glow_r: int) -> pygame.Surface:
        surf = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        for radius, alpha in ((glow_r, 10), (int(glow_r * 0.72), 16), (int(glow_r * 0.42), 22)):
            pygame.draw.circle(surf, (255, 210, 120, alpha), (glow_r, glow_r), radius)
        return surf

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
                    pygame.draw.rect(self.screen, step_col, (rect.left + inset_x, step_y, step_w, step_h), border_radius=2)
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
                    self.screen, COLORS["cracked_abyss"], (slab.left, slab.bottom - 1), (slab.right - 1, slab.bottom - 1), 2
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
                    self.screen, COLORS["ice_shine"], (inner.left + 5, inner.top + 7), (inner.left + s // 3 + 2, inner.top + 4), 2
                )
                pygame.draw.line(
                    self.screen, COLORS["ice_shine"], (cx - 3, cy + 2), (inner.right - 5, inner.bottom - 6), 2
                )
                pygame.draw.line(
                    self.screen, COLORS["ice_shine"], (inner.right - 10, inner.top + 6), (inner.right - 6, inner.top + 10), 2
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

        if in_memory:
            self.screen.blit(self.fog_mask, rect.topleft)

    def _draw_player(self, rect: pygame.Rect, torch_active: bool = False, direction: Direction = (0, 0)) -> None:
        """Малює аватар Тезея-спартанця: бронзовий коринфський шолом, червоний плащ, спис і факел."""
        cx, cy = rect.center
        dx, dy = direction
        u = self.tile_size / 44.0

        def pt(x: float, y: float) -> tuple[int, int]:
            return (int(cx + x * u), int(cy + y * u))

        glow = self.torch_glow_big if torch_active else self.torch_glow
        glow_half = glow.get_width() // 2
        self.screen.blit(glow, (cx - glow_half, cy - glow_half))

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
        pygame.draw.circle(self.screen, (125, 245, 255), (int(cx + (-3.2 + look_x) * u), int(hy + (-0.3 + look_y) * u)), eye_r)
        pygame.draw.circle(self.screen, (125, 245, 255), (int(cx + (3.2 + look_x) * u), int(hy + (-0.3 + look_y) * u)), eye_r)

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
            cloak_fill = COLORS["enemy_frozen"] if frozen else (26, 22, 46)
            cloak_edge = edge_color if frozen else COLORS["erebus"]
            eye_color = (240, 250, 255) if frozen else COLORS["erebus_eye"]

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
            pygame.draw.ellipse(self.screen, snout_fill, pygame.Rect(int(cx - 5 * u), int(cy + 2 * u), int(10 * u), int(7 * u)))
            ring_color = edge_color if frozen else COLORS["key"]
            pygame.draw.circle(self.screen, ring_color, pt(0, 8), max(2, int(3.5 * u)), max(1, int(1.8 * u)))

            if stunned:
                # 3 жовті іскри/зірочки оглушення над головою Мінотавра
                spark_y = int(cy - 15 * u)
                for dx_off, dy_off in ((-7, 1), (0, -2), (7, 1)):
                    pygame.draw.circle(self.screen, COLORS["key"], (int(cx + dx_off * u), int(spark_y + dy_off * u)), max(2, int(2.2 * u)))

        if frozen:
            fr = r + 3
            pts = [(cx, cy - fr), (cx + fr, cy), (cx, cy + fr), (cx - fr, cy)]
            pygame.draw.polygon(self.screen, edge_color, pts, 1)

    def _draw_frame(self, game: Game, notice: str | None = None) -> None:
        """Повне перемалювання вікна: HUD + видима частина карти + підказка/повідомлення."""
        width, height = self.screen.get_size()
        self.screen.fill(COLORS["fog_unknown"])

        view_h = max(1, height - HUD_HEIGHT - FOOTER_HEIGHT)
        cam_x, cam_y = self._camera_offset(game, width, view_h)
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
            )
        self.screen.set_clip(None)

        pygame.draw.rect(self.screen, COLORS["panel"], (0, 0, width, HUD_HEIGHT))
        pygame.draw.line(self.screen, COLORS["border"], (0, HUD_HEIGHT - 1), (width, HUD_HEIGHT - 1), 2)

        key_state = "Є" if player.has("ключ") else "-"
        explored_pct = len(player.visited) * 100 // len(game.maze)
        alive_enemies = sum(1 for enemy in game.maze.enemies if enemy.alive)
        torches = player.count_item("факел")
        freezes = player.count_item("заморозка")
        bag_info = f"Ф:{torches} З:{freezes} ({len(player.items)}/3)"
        effects: list[str] = []
        if player.torch_ticks > 0:
            effects.append(f"Світ:{player.torch_ticks}")
        if game.freeze_ticks > 0:
            effects.append(f"Лід:{game.freeze_ticks}")
        fx_str = f" | {' '.join(effects)}" if effects else ""

        top_text = (
            f"{player.name} | Рів:{game.level_index + 1}/{game.total_levels} ({game.maze.width}x{game.maze.height})"
            f" | Кроки:{player.steps} | Відкр:{explored_pct}% | Бали:{player.score}"
            f" | Ключ:{key_state} | Вороги:{alive_enemies} | {bag_info}{fx_str}"
        )
        hud_surf = self.font.render(top_text, True, COLORS["text"])
        self.screen.blit(hud_surf, (PADDING, (HUD_HEIGHT - hud_surf.get_height()) // 2))

        footer_y = height - FOOTER_HEIGHT
        pygame.draw.rect(self.screen, COLORS["panel"], (0, footer_y, width, FOOTER_HEIGHT))
        pygame.draw.line(self.screen, COLORS["border"], (0, footer_y), (width, footer_y), 2)

        if notice:
            banner = pygame.Rect(PADDING, footer_y + 8, width - PADDING * 2, FOOTER_HEIGHT - 16)
            pygame.draw.rect(self.screen, COLORS["notice_bg"], banner, border_radius=6)
            msg_surf = self.font.render(notice, True, COLORS["text"])
            self.screen.blit(msg_surf, (banner.x + 12, banner.y + (banner.height - msg_surf.get_height()) // 2))
        else:
            hint = (
                "WASD/Стрілки — хід  |  Пробіл — чекати  |  1/F — факел  |  2/Z — заморозка  |  "
                "P/L — сейв  |  C — експорт  |  M — консоль  |  Q — вихід"
            )
            hint_surf = self.font_small.render(hint, True, COLORS["muted"])
            self.screen.blit(
                hint_surf,
                ((width - hint_surf.get_width()) // 2, footer_y + (FOOTER_HEIGHT - hint_surf.get_height()) // 2),
            )

        pygame.display.flip()

    def run(
        self,
        game: Game,
        directions: Mapping[str, Direction],
        save_file: str | Path,
        on_level_change: Callable[[Game], None] | None = None,
    ) -> str:
        """Головний покроковий цикл у Pygame.

        Один клік клавіші = один крок гри; цикл 60 FPS лише підтримує чуйність вікна.
        Повертає "over" (перемога/поразка), "switch" (перехід у консоль) або "quit".
        """
        notice: str | None = None

        while not game.is_over:
            self._draw_frame(game, notice)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return "quit"
                if event.type == pygame.VIDEORESIZE:
                    continue
                if event.type != pygame.KEYDOWN:
                    continue

                if event.key in (pygame.K_q, pygame.K_ESCAPE):
                    return "quit"
                if event.key == pygame.K_m:
                    return "switch"

                notice = None
                if event.key == pygame.K_p:
                    notice = game.save(save_file)
                elif event.key == pygame.K_l:
                    notice = game.load(save_file)
                elif event.key == pygame.K_c:
                    notice = game.export_level()
                elif event.key in (pygame.K_1, pygame.K_f):
                    notice = game.use_item("факел")
                elif event.key in (pygame.K_2, pygame.K_z):
                    notice = game.use_item("заморозка")
                elif event.key == pygame.K_SPACE:
                    messages = game.wait()
                    if messages:
                        notice = " | ".join(messages)
                    if game.is_over:
                        return "over"
                elif event.key in KEY_TO_ACTION:
                    action = KEY_TO_ACTION[event.key]
                    level_before = game.level_index
                    messages = game.move(directions[action])
                    if messages:
                        notice = " | ".join(messages)
                    if game.level_index != level_before and on_level_change:
                        on_level_change(game)
                    if game.is_over:
                        return "over"

            self.clock.tick(60)

        return "over"

    def render_end_overlay(self, game: Game, records: Sequence[dict[str, str]]) -> None:
        """Малює підсумок партії і топ-3 рекордів поверх лабіринту."""
        self._draw_frame(game)
        width, height = self.screen.get_size()

        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((10, 12, 18, 200))
        self.screen.blit(overlay, (0, 0))

        is_win = game.outcome == "win"
        lose_reason = getattr(game, "lose_reason", None)
        title_text = "ПЕРЕМОГА!" if is_win else (lose_reason.upper() if lose_reason else "ПАСТКА! ТИ ПРОГРАВ")
        title_color = COLORS["exit"] if is_win else COLORS["trap"]

        lines: list[tuple[pygame.font.Font, str, Color]] = [
            (self.font_big, title_text, title_color),
            (
                self.font_bold,
                f"Гравець: {game.player.name}   |   Бали: {game.player.score}   |   Кроків: {game.player.steps}",
                COLORS["text"],
            ),
            (self.font_small, "", COLORS["muted"]),
            (self.font_bold, "Топ рекордів:", COLORS["key"]),
        ]

        wins = [rec for rec in records if rec.get("result") == "win"]
        wins.sort(key=lambda rec: int(rec.get("score", 0)), reverse=True)
        if wins:
            for place, rec in enumerate(wins[:3], start=1):
                lines.append(
                    (
                        self.font,
                        f"{place}. {rec.get('name', '?')} — {rec['score']} балів за {rec['steps']} кроків ({rec['date']})",
                        COLORS["text"],
                    )
                )
        else:
            lines.append((self.font, "Рекордів ще немає.", COLORS["muted"]))

        lines.append((self.font_small, "", COLORS["muted"]))
        lines.append((self.font_small, "Натисни Enter або Esc для виходу...", COLORS["muted"]))

        total_h = sum(font.get_height() + 10 for font, _, _ in lines)
        y = max(30, (height - total_h) // 2)
        for font, text, color in lines:
            if text:
                surf = font.render(text, True, color)
                self.screen.blit(surf, ((width - surf.get_width()) // 2, y))
            y += font.get_height() + 10

        pygame.display.flip()

    def show_end(self, game: Game, records: Sequence[dict[str, str]]) -> None:
        """Показує підсумок партії і топ-3 рекордів поверх лабіринту до натискання клавіші."""
        self.render_end_overlay(game, records)

        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if event.type == pygame.KEYDOWN and event.key in (
                    pygame.K_RETURN,
                    pygame.K_SPACE,
                    pygame.K_ESCAPE,
                    pygame.K_q,
                ):
                    return
            self.clock.tick(30)

    def close(self) -> None:
        pygame.quit()


if __name__ == "__main__":
    from .console_ui import main

    main(start_gui=True)
