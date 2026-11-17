import pygame

# Фіксований стартовий розмір вікна (розтягується мишкою або кнопкою "Розгорнути")
DEFAULT_WINDOW_WIDTH = 960
DEFAULT_WINDOW_HEIGHT = 640
TILE_SIZE = 44
HUD_HEIGHT = 64
FOOTER_HEIGHT = 56
PADDING = 20

COLORS = {
    "bg": (14, 16, 24),
    "fog_unknown": (10, 12, 18),
    "panel": (26, 29, 40),
    "border": (55, 62, 82),
    "wall": (56, 62, 84),
    "wall_light": (78, 86, 114),
    "wall_shadow": (34, 38, 52),
    "floor": (29, 34, 48),
    "floor_visited": (36, 42, 60),
    "grid": (34, 39, 54),
    "player": (66, 198, 255),
    "player_edge": (220, 248, 255),
    "key": (245, 197, 66),
    "door": (163, 92, 42),
    "door_frame": (214, 148, 72),
    "trap": (205, 60, 75),
    "exit": (50, 200, 120),
    "portal": (178, 92, 255),
    "portal_core": (235, 195, 255),
    "cracked": (118, 98, 72),
    "ice": (115, 195, 235),
    "ice_shine": (210, 244, 255),
    "torch": (255, 165, 55),
    "freeze": (110, 225, 255),
    "stalker": (175, 72, 230),
    "stalker_eye": (255, 78, 115),
    "minotaur": (212, 72, 56),
    "minotaur_horn": (242, 220, 178),
    "enemy_frozen": (120, 212, 255),
    "enemy_frozen_edge": (225, 248, 255),
    "text": (235, 240, 248),
    "muted": (195, 206, 225),
    "notice_bg": (45, 72, 110),
}

# Клавіша Pygame -> напрямок із main.py ("W", "S", "A", "D")
KEY_TO_ACTION = {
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

    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Shadow Maze: Лабіринт Тезея")
        self.font = pygame.font.SysFont("segoeui,arial,dejavusans", 18)
        self.font_bold = pygame.font.SysFont("segoeui,arial,dejavusans", 20, bold=True)
        self.font_big = pygame.font.SysFont("segoeui,arial,dejavusans", 34, bold=True)
        self.font_small = pygame.font.SysFont("segoeui,arial,dejavusans", 16)
        self.clock = pygame.time.Clock()
        self.tile_size = TILE_SIZE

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
    def _make_glow(glow_r):
        surf = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        for radius, alpha in ((glow_r, 10), (int(glow_r * 0.72), 16), (int(glow_r * 0.42), 22)):
            pygame.draw.circle(surf, (255, 210, 120, alpha), (glow_r, glow_r), radius)
        return surf

    def _camera_offset(self, game, view_w, view_h):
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

    def _draw_tile(self, symbol, rect, in_memory):
        """Малює одну клітинку лабіринту відповідно до її символу."""
        s = self.tile_size

        if symbol == "#":
            pygame.draw.rect(self.screen, COLORS["wall"], rect)
            pygame.draw.line(self.screen, COLORS["wall_light"], rect.topleft, rect.topright, 2)
            pygame.draw.line(self.screen, COLORS["wall_light"], rect.topleft, rect.bottomleft, 2)
            pygame.draw.line(self.screen, COLORS["wall_shadow"], rect.bottomleft, rect.bottomright, 2)
        else:
            floor_color = COLORS["floor_visited"] if in_memory else COLORS["floor"]
            pygame.draw.rect(self.screen, floor_color, rect)
            pygame.draw.rect(self.screen, COLORS["grid"], rect, 1)

            cx, cy = rect.center
            if symbol == "K":
                r = max(4, s // 6)
                pygame.draw.circle(self.screen, COLORS["key"], (cx - s // 6, cy), r, 3)
                pygame.draw.line(self.screen, COLORS["key"], (cx - s // 6 + r, cy), (cx + s // 4, cy), 3)
                pygame.draw.line(self.screen, COLORS["key"], (cx + s // 6, cy), (cx + s // 6, cy + s // 6), 3)
                pygame.draw.line(self.screen, COLORS["key"], (cx + s // 4, cy), (cx + s // 4, cy + s // 6), 3)
            elif symbol == "D":
                inner = rect.inflate(-s // 6, -s // 6)
                pygame.draw.rect(self.screen, COLORS["door"], inner, border_radius=4)
                pygame.draw.rect(self.screen, COLORS["door_frame"], inner, 2, border_radius=4)
                pygame.draw.circle(self.screen, COLORS["key"], (cx, cy - 2), max(3, s // 10))
                pygame.draw.rect(self.screen, COLORS["key"], (cx - 2, cy, 4, max(4, s // 6)))
            elif symbol == "X":
                m = max(6, s // 4)
                pygame.draw.line(self.screen, COLORS["trap"], (rect.left + m, rect.top + m), (rect.right - m, rect.bottom - m), 3)
                pygame.draw.line(self.screen, COLORS["trap"], (rect.right - m, rect.top + m), (rect.left + m, rect.bottom - m), 3)
            elif symbol == "E":
                inner = rect.inflate(-s // 5, -s // 5)
                pygame.draw.rect(self.screen, COLORS["exit"], inner, 3, border_radius=6)
                core = rect.inflate(-s // 2, -s // 2)
                pygame.draw.rect(self.screen, COLORS["exit"], core, border_radius=4)
            elif symbol == "O":
                # Портал: фіолетові концентричні кільця
                pygame.draw.circle(self.screen, COLORS["portal"], (cx, cy), max(6, s // 3), 3)
                pygame.draw.circle(self.screen, COLORS["portal_core"], (cx, cy), max(3, s // 6), 2)
            elif symbol == "~":
                # Крихка підлога: тріщини на плитці
                m = max(4, s // 6)
                pygame.draw.line(self.screen, COLORS["cracked"], (rect.left + m, rect.top + m), (cx, cy), 2)
                pygame.draw.line(self.screen, COLORS["cracked"], (cx, cy), (rect.right - m, cy + m), 2)
                pygame.draw.line(self.screen, COLORS["cracked"], (cx, cy), (rect.left + m, rect.bottom - m), 2)
            elif symbol == "=":
                # Лід: блакитна поверхня з білими відблисками
                inner = rect.inflate(-4, -4)
                pygame.draw.rect(self.screen, COLORS["ice"], inner, border_radius=4)
                pygame.draw.line(self.screen, COLORS["ice_shine"], (inner.left + 5, inner.top + 8), (inner.left + s // 3, inner.top + 5), 2)
                pygame.draw.line(self.screen, COLORS["ice_shine"], (cx, cy + 4), (inner.right - 6, inner.bottom - 7), 2)
            elif symbol == "T":
                # Факел: руків'я + полум'я
                pygame.draw.line(self.screen, COLORS["door_frame"], (cx, cy), (cx, cy + s // 4), 4)
                pygame.draw.circle(self.screen, COLORS["torch"], (cx, cy - s // 10), max(4, s // 6))
                pygame.draw.circle(self.screen, COLORS["key"], (cx, cy - s // 10), max(2, s // 11))
            elif symbol == "*":
                # Кристал заморозки: ромб + сніжинка
                r = max(5, s // 4)
                pts = [(cx, cy - r), (cx + r - 2, cy), (cx, cy + r), (cx - r + 2, cy)]
                pygame.draw.polygon(self.screen, COLORS["freeze"], pts)
                pygame.draw.polygon(self.screen, COLORS["ice_shine"], pts, 2)

        if in_memory:
            self.screen.blit(self.fog_mask, rect.topleft)

    def _draw_player(self, rect, torch_active=False):
        """Малює аватар гравця в межах клітинки."""
        r = max(6, self.tile_size // 3)
        cx, cy = rect.center
        glow = self.torch_glow_big if torch_active else self.torch_glow
        glow_half = glow.get_width() // 2
        self.screen.blit(glow, (cx - glow_half, cy - glow_half))
        pygame.draw.circle(self.screen, COLORS["player"], (cx, cy), r)
        pygame.draw.circle(self.screen, COLORS["player_edge"], (cx, cy), r, 2)
        eye_dx = max(3, r // 3)
        eye_dy = max(2, r // 5)
        eye_r = max(2, r // 5)
        pygame.draw.circle(self.screen, COLORS["bg"], (cx - eye_dx, cy - eye_dy), eye_r)
        pygame.draw.circle(self.screen, COLORS["bg"], (cx + eye_dx, cy - eye_dy), eye_r)

    def _draw_enemy(self, enemy, rect, frozen=False):
        """Малює ворога (Переслідувача або Мінотавра), з крижаним відтінком під заморозкою."""
        cx, cy = rect.center
        r = max(6, self.tile_size // 3)
        edge_color = COLORS["enemy_frozen_edge"]

        if enemy.symbol == "S":
            hood = COLORS["enemy_frozen"] if frozen else (38, 42, 64)
            hood_edge = edge_color if frozen else (165, 95, 245)
            band = edge_color if frozen else (220, 62, 78)
            eye_color = (240, 250, 255) if frozen else (255, 95, 130)

            # Капюшон ніндзя/сталкера
            pygame.draw.circle(self.screen, hood, (cx, cy + 1), r)
            pygame.draw.circle(self.screen, hood_edge, (cx, cy + 1), r, 2)

            # Червона пов'язка на лобі з хвостиком збоку
            band_y = cy - r // 3
            pygame.draw.rect(
                self.screen,
                band,
                (cx - r + 2, band_y - 2, r * 2 - 4, max(3, r // 4)),
                border_radius=2,
            )
            pygame.draw.polygon(
                self.screen,
                band,
                [
                    (cx + r - 2, band_y - 1),
                    (cx + r + max(4, r // 3), band_y - 4),
                    (cx + r + max(3, r // 4), band_y + 3),
                ],
            )

            # Темний проріз маски та два вузьких ока всередині
            slit = pygame.Rect(cx - r + 4, cy - 2, (r - 4) * 2, max(5, r // 2))
            pygame.draw.rect(self.screen, (16, 18, 28), slit, border_radius=3)
            eye_dx = max(3, r // 3)
            eye_r = max(2, r // 6)
            pygame.draw.circle(self.screen, eye_color, (cx - eye_dx, slit.centery), eye_r)
            pygame.draw.circle(self.screen, eye_color, (cx + eye_dx, slit.centery), eye_r)
        else:
            body = COLORS["enemy_frozen"] if frozen else COLORS["minotaur"]
            horn = edge_color if frozen else COLORS["minotaur_horn"]
            # Роги мінотавра
            pygame.draw.polygon(self.screen, horn, [
                (cx - r // 2, cy - r // 2),
                (cx - r - 2, cy - r - 2),
                (cx - r + 2, cy - r // 5),
            ])
            pygame.draw.polygon(self.screen, horn, [
                (cx + r // 2, cy - r // 2),
                (cx + r + 2, cy - r - 2),
                (cx + r - 2, cy - r // 5),
            ])
            pygame.draw.circle(self.screen, body, (cx, cy + 1), r)
            pygame.draw.circle(self.screen, edge_color if frozen else (255, 168, 140), (cx, cy + 1), r, 2)
            eye_dx = max(3, r // 3)
            charging = getattr(enemy, "charge_dir", None) is not None and not frozen
            eye_color = (255, 80, 60) if charging else (255, 245, 225)
            pygame.draw.circle(self.screen, eye_color, (cx - eye_dx, cy - 1), max(2, r // 5))
            pygame.draw.circle(self.screen, eye_color, (cx + eye_dx, cy - 1), max(2, r // 5))
            ring_color = edge_color if frozen else COLORS["key"]
            pygame.draw.circle(self.screen, ring_color, (cx, cy + r // 2), max(2, r // 4), 2)

            if getattr(enemy, "stun_ticks", 0) > 0 and not frozen:
                # 3 жовті іскри/зірочки оглушення над головою Мінотавра
                spark_y = cy - r - 2
                for dx_off, dy_off in ((-6, 1), (0, -2), (6, 1)):
                    pygame.draw.circle(self.screen, COLORS["key"], (cx + dx_off, spark_y + dy_off), 2)

        if frozen:
            # Крижана рамка навколо замороженого ворога
            fr = r + 3
            pts = [(cx, cy - fr), (cx + fr, cy), (cx, cy + fr), (cx - fr, cy)]
            pygame.draw.polygon(self.screen, edge_color, pts, 1)

    def _draw_frame(self, game, notice=None):
        """Повне перемалювання вікна: HUD + видима частина карти + підказка/повідомлення."""
        width, height = self.screen.get_size()
        self.screen.fill(COLORS["fog_unknown"])

        view_h = max(1, height - HUD_HEIGHT - FOOTER_HEIGHT)
        cam_x, cam_y = self._camera_offset(game, width, view_h)
        player = game.player

        # Малюємо лише клітинки, які поміщаються у вікно камери
        self.screen.set_clip(pygame.Rect(0, HUD_HEIGHT, width, view_h))
        player_rect = None
        for y, row in enumerate(game.maze.grid):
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
            self._draw_player(player_rect, torch_active=player.torch_ticks > 0)
        self.screen.set_clip(None)

        # Верхня панель статусу (HUD)
        pygame.draw.rect(self.screen, COLORS["panel"], (0, 0, width, HUD_HEIGHT))
        pygame.draw.line(self.screen, COLORS["border"], (0, HUD_HEIGHT - 1), (width, HUD_HEIGHT - 1), 2)

        key_state = "Є" if player.has("ключ") else "-"
        explored_pct = len(player.visited) * 100 // len(game.maze)
        alive_enemies = sum(1 for enemy in game.maze.enemies if enemy.alive)
        torches = player.count_item("факел")
        freezes = player.count_item("заморозка")
        bag_info = f"Ф:{torches} З:{freezes} ({len(player.items)}/3)"
        effects = []
        if player.torch_ticks > 0:
            effects.append(f"Світ:{player.torch_ticks}")
        if game.freeze_ticks > 0:
            effects.append(f"Лід:{game.freeze_ticks}")
        fx_str = f"  |  {' '.join(effects)}" if effects else ""

        top_text = (
            f"{player.name}  |  Рів:{game.level_index + 1}/{game.total_levels} ({game.maze.width}x{game.maze.height})"
            f"  |  Кроки:{player.steps}  |  Відкр:{explored_pct}%  |  Бали:{player.score}"
            f"  |  Ключ:{key_state}  |  Вороги:{alive_enemies}  |  {bag_info}{fx_str}"
        )
        hud_surf = self.font.render(top_text, True, COLORS["text"])
        self.screen.blit(hud_surf, (PADDING, (HUD_HEIGHT - hud_surf.get_height()) // 2))

        # Нижня панель: або останнє повідомлення, або підказка клавіш
        footer_y = height - FOOTER_HEIGHT
        pygame.draw.rect(self.screen, COLORS["panel"], (0, footer_y, width, FOOTER_HEIGHT))
        pygame.draw.line(self.screen, COLORS["border"], (0, footer_y), (width, footer_y), 2)

        if notice:
            banner = pygame.Rect(PADDING, footer_y + 8, width - PADDING * 2, FOOTER_HEIGHT - 16)
            pygame.draw.rect(self.screen, COLORS["notice_bg"], banner, border_radius=6)
            msg_surf = self.font.render(notice, True, COLORS["text"])
            self.screen.blit(msg_surf, (banner.x + 12, banner.y + (banner.height - msg_surf.get_height()) // 2))
        else:
            hint = "WASD/Стрілки — хід  |  Пробіл — чекати  |  1/F — факел  |  2/Z — заморозка  |  P/L — сейв  |  C — експорт  |  M — консоль  |  Q — вихід"
            hint_surf = self.font_small.render(hint, True, COLORS["muted"])
            self.screen.blit(hint_surf, ((width - hint_surf.get_width()) // 2, footer_y + (FOOTER_HEIGHT - hint_surf.get_height()) // 2))

        pygame.display.flip()

    def run(self, game, directions, save_file, on_level_change=None):
        """Головний покроковий цикл у Pygame.

        Один клік клавіші = один крок гри; цикл 60 FPS лише підтримує чуйність вікна.
        Повертає "over" (перемога/поразка), "switch" (перехід у консоль) або "quit".
        """
        notice = None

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

    def show_end(self, game, records):
        """Показує підсумок партії і топ-3 рекордів поверх лабіринту."""
        self._draw_frame(game)
        width, height = self.screen.get_size()

        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((10, 12, 18, 200))
        self.screen.blit(overlay, (0, 0))

        is_win = game.outcome == "win"
        lose_reason = getattr(game, "lose_reason", None)
        title_text = "ПЕРЕМОГА!" if is_win else (lose_reason.upper() if lose_reason else "ПАСТКА! ТИ ПРОГРАВ")
        title_color = COLORS["exit"] if is_win else COLORS["trap"]

        lines = [
            (self.font_big, title_text, title_color),
            (self.font_bold, f"Гравець: {game.player.name}   |   Бали: {game.player.score}   |   Кроків: {game.player.steps}", COLORS["text"]),
            (self.font_small, "", COLORS["muted"]),
            (self.font_bold, "Топ рекордів:", COLORS["key"]),
        ]

        wins = [rec for rec in records if rec.get("result") == "win"]
        wins.sort(key=lambda rec: int(rec.get("score", 0)), reverse=True)
        if wins:
            for place, rec in enumerate(wins[:3], start=1):
                lines.append((
                    self.font,
                    f"{place}. {rec.get('name', '?')} — {rec['score']} балів за {rec['steps']} кроків ({rec['date']})",
                    COLORS["text"],
                ))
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

        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE, pygame.K_q):
                    return
            self.clock.tick(30)

    def close(self):
        pygame.quit()


if __name__ == "__main__":
    from main import main
    main(start_gui=True)
