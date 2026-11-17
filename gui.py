import pygame

# Налаштування вікна та кольорова палітра темного підземелля
MIN_WINDOW_WIDTH = 640
HUD_HEIGHT = 64
FOOTER_HEIGHT = 56
PADDING = 20

COLORS = {
    "bg": (18, 20, 28),
    "panel": (26, 29, 40),
    "border": (55, 62, 82),
    "wall": (52, 58, 78),
    "wall_light": (72, 80, 106),
    "wall_shadow": (34, 38, 52),
    "floor": (27, 31, 43),
    "floor_visited": (35, 41, 58),
    "grid": (33, 38, 52),
    "player": (66, 198, 255),
    "player_edge": (220, 248, 255),
    "key": (245, 197, 66),
    "door": (163, 92, 42),
    "door_frame": (214, 148, 72),
    "trap": (205, 60, 75),
    "exit": (50, 200, 120),
    "text": (235, 240, 248),
    "muted": (155, 165, 185),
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
    """Графічний інтерфейс гри на pygame-ce. Працює поверх готового об'єкта Game."""

    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Shadow Maze: Лабіринт Тезея")
        self.font = pygame.font.SysFont("segoeui,arial,dejavusans", 18)
        self.font_bold = pygame.font.SysFont("segoeui,arial,dejavusans", 20, bold=True)
        self.font_big = pygame.font.SysFont("segoeui,arial,dejavusans", 34, bold=True)
        self.font_small = pygame.font.SysFont("segoeui,arial,dejavusans", 15)
        self.clock = pygame.time.Clock()
        self.screen = None
        self.tile_size = 44
        self.board_size = None

    def _ensure_window(self, maze):
        """Підбирає розмір клітинок і вікна під поточний лабіринт."""
        size = (maze.width, maze.height)
        if self.screen is not None and self.board_size == size:
            return
        self.board_size = size
        self.tile_size = max(24, min(48, 860 // maze.width, 520 // maze.height))
        width = max(MIN_WINDOW_WIDTH, maze.width * self.tile_size + PADDING * 2)
        height = HUD_HEIGHT + maze.height * self.tile_size + FOOTER_HEIGHT + PADDING
        self.screen = pygame.display.set_mode((width, height))

    def _draw_tile(self, symbol, rect, is_visited):
        """Малює одну клітинку лабіринту відповідно до її символу."""
        s = self.tile_size

        if symbol == "#":
            pygame.draw.rect(self.screen, COLORS["wall"], rect)
            pygame.draw.line(self.screen, COLORS["wall_light"], rect.topleft, rect.topright, 2)
            pygame.draw.line(self.screen, COLORS["wall_light"], rect.topleft, rect.bottomleft, 2)
            pygame.draw.line(self.screen, COLORS["wall_shadow"], rect.bottomleft, rect.bottomright, 2)
            return

        # Базова підлога (відвідані клітинки злегка підсвічені)
        floor_color = COLORS["floor_visited"] if is_visited else COLORS["floor"]
        pygame.draw.rect(self.screen, floor_color, rect)
        pygame.draw.rect(self.screen, COLORS["grid"], rect, 1)

        cx, cy = rect.center
        if symbol == "K":
            # Ключ: кільце + стрижень + зубці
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

    def _draw_player(self, rect):
        """Малює аватар гравця в межах клітинки."""
        r = max(6, self.tile_size // 3)
        cx, cy = rect.center
        pygame.draw.circle(self.screen, COLORS["player"], (cx, cy), r)
        pygame.draw.circle(self.screen, COLORS["player_edge"], (cx, cy), r, 2)
        eye_dx = max(3, r // 3)
        eye_dy = max(2, r // 5)
        eye_r = max(2, r // 5)
        pygame.draw.circle(self.screen, COLORS["bg"], (cx - eye_dx, cy - eye_dy), eye_r)
        pygame.draw.circle(self.screen, COLORS["bg"], (cx + eye_dx, cy - eye_dy), eye_r)

    def _draw_frame(self, game, notice=None):
        """Повне перемалювання вікна: HUD + поле + підказка/повідомлення."""
        self._ensure_window(game.maze)
        width, height = self.screen.get_size()
        self.screen.fill(COLORS["bg"])

        # Верхня панель статусу (HUD)
        pygame.draw.rect(self.screen, COLORS["panel"], (0, 0, width, HUD_HEIGHT))
        pygame.draw.line(self.screen, COLORS["border"], (0, HUD_HEIGHT - 1), (width, HUD_HEIGHT - 1), 2)

        player = game.player
        key_state = "Є" if player.has("ключ") else "Немає"
        top_text = (
            f"{player.name}  |  Рівень: {game.level_index + 1}/{len(game.level_files)}"
            f"  |  Кроків: {player.steps}  |  Бали: {player.score}  |  Ключ: {key_state}"
        )
        hud_surf = self.font_bold.render(top_text, True, COLORS["text"])
        self.screen.blit(hud_surf, (PADDING, (HUD_HEIGHT - hud_surf.get_height()) // 2))

        # Центруємо лабіринт по горизонталі
        board_w = game.maze.width * self.tile_size
        offset_x = (width - board_w) // 2
        offset_y = HUD_HEIGHT + PADDING // 2

        for y, row in enumerate(game.maze.grid):
            for x, tile in enumerate(row):
                rect = pygame.Rect(
                    offset_x + x * self.tile_size,
                    offset_y + y * self.tile_size,
                    self.tile_size,
                    self.tile_size,
                )
                self._draw_tile(tile.symbol, rect, (x, y) in player.visited)
                if (x, y) == player.pos:
                    self._draw_player(rect)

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
            hint = "WASD / Стрілки — хід   |   P — зберегти   |   L — завантажити   |   M — консоль   |   Q / Esc — вихід"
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
        title_text = "ПЕРЕМОГА!" if is_win else "ПАСТКА! ТИ ПРОГРАВ"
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
