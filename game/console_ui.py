"""Консольний інтерфейс (ConsoleRenderer) та точка запуску гри."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Collection, Sequence
from pathlib import Path
from typing import Any

from .config import (
    COMPLETED_STATUS,
    DIRECTIONS,
    ENDLESS_KEY_SUFFIX,
    MAX_INVENTORY,
    PROGRESS_FILE,
    RESULTS_FILE,
    SAVE_FILE,
    STORY_LEVELS,
    TOTAL_LEVELS,
)
from .engine import Game, Player
from .exceptions import InvalidMapError, LevelLoadError, UnreachableGoalError
from .maze import Maze
from .storage import (
    completed_campaign_names,
    delete_progress,
    load_progress,
    load_records,
    make_progress_saver,
    save_progress,
    save_result,
    top_win_records,
)

# ===================== Консольний вивід =====================


class ConsoleRenderer:
    """Усе, що стосується консолі: малювання поля і ввід. Можна замінити на GUI."""

    PLAYER_VIEW: str = "😎"
    END_MESSAGES: dict[str, str] = {"win": "Перемога! 🏁", "lose": "Ти програв 💀"}
    ACTIONS: set[str] = set(DIRECTIONS) | {"E", "R", "Q", "P", "L", "M", "C", "1", "2", "F", "Z"}

    def draw(self, game: Game, last_action: str | None = None) -> None:
        """Очищує термінал та виводить HUD і карту лабіринту з туманом війни й пам'яттю карти."""
        os.system("cls" if os.name == "nt" else "clear")
        player = game.player

        explored_pct = len(player.visited) * 100 // len(game.maze)
        torches = player.count_item("факел")
        freezes = player.count_item("заморозка")
        aegis = player.count_item("егіда")
        bag_info = f"Ф:{torches} З:{freezes} Е:{aegis} ({len(player.items)}/{MAX_INVENTORY})"
        effects: list[str] = []
        if player.torch_ticks > 0:
            effects.append(f"Факел:{player.torch_ticks}")
        if game.freeze_ticks > 0:
            effects.append(f"Лід:{game.freeze_ticks}")

        enemies_by_pos = {enemy.pos: enemy for enemy in game.maze.enemies if enemy.alive}
        level_label = f"{game.level_index + 1} (∞)" if game.endless else f"{game.level_index + 1}/{game.total_levels}"
        labels = ("Поверх" if game.endless else "Рівень", "Кроків", "Відкрито", "Бали", "Вороги", "Рюкзак", "Хід")
        values: tuple[Any, ...] = (
            level_label,
            player.steps,
            f"{explored_pct}%",
            player.score,
            len(enemies_by_pos),
            bag_info + (f" [{' '.join(effects)}]" if effects else ""),
            last_action or "-",
        )
        print(" | ".join(f"{label}: {value}" for label, value in zip(labels, values, strict=True)))

        for y, row in enumerate(game.maze):
            chars: list[str] = []
            for x, tile in enumerate(row):
                pos = (x, y)
                if pos == player.pos:
                    chars.append(self.PLAYER_VIEW)
                elif player.can_see(pos):
                    if pos in enemies_by_pos:
                        chars.append(str(enemies_by_pos[pos]))
                    else:
                        chars.append(str(tile))
                elif pos in player.visited:
                    # Пам'ять карти за межами світла факела (ворогів у темряві не видно)
                    if tile.symbol in ("K", "D", "E", "X", "O", "~", "=", "T", "*", "A"):
                        chars.append(str(tile))
                    elif tile.symbol == "#":
                        chars.append("▒▒")
                    else:
                        chars.append("  ")
                else:
                    chars.append("░░")
            print("".join(chars))

    def ask_action(self) -> str:
        """Зчитує й перевіряє команду гравця в консолі, доки не буде введено допустиму клавішу."""
        while True:
            action = (
                input(
                    "Хід (W/A/S/D), E — чекати, R — рестарт, 1/F — факел, 2/Z — заморозка, "
                    "P/L — сейв, C — експорт, M — GUI, Q — вихід: "
                )
                .strip()
                .upper()
            )
            if action in self.ACTIONS:
                return action
            print("Помилка! Тільки W, A, S, D, E, R, 1/F, 2/Z, P, L, C, M або Q.")

    def ask_mode(self) -> str:
        """Вибір інтерфейсу на старті: консоль або вікно Pygame."""
        choice = input("Режим гри (1 — Консоль, 2 — Вікно Pygame): ").strip()
        return "gui" if choice == "2" else "console"

    def ask_name(self, reserved_names: Collection[str] = ()) -> str:
        """Питає ім'я гравця; зарезервовані ніки переможців заборонені."""
        while True:
            raw = input("Ім'я гравця: ").strip()
            name = "".join(ch for ch in raw if ch not in ";=:") or "Гравець"
            if name in reserved_names:
                print("Цей нік вже пройшов гру і зарезервований! Введи інше ім'я.")
                continue
            return name

    def ask_continue_or_restart(self, level_num: int, score: int, steps: int) -> bool:
        """Питає, чи почати заново з 1-го рівня, чи продовжити зі збереженого рівня."""
        while True:
            choice = input(
                f"Знайдено прогрес: рівень {level_num} (бали: {score}, кроки: {steps}). "
                f"(1 — З 1-го рівня, 2 — Продовжити з рівня {level_num}): "
            ).strip()
            if choice == "1":
                return False
            if choice == "2":
                return True
            print("Введи 1 або 2.")

    def ask_yes(self, question: str) -> bool:
        """Запитує підтвердження так/ні (Y) у консолі."""
        return input(f"{question} (Y — так, інше — ні): ").strip().upper() == "Y"

    def notify(self, messages: Sequence[str]) -> None:
        """Показує повідомлення і чекає Enter (якщо є що показати)."""
        if messages:
            print(*messages, sep="\n")
            input("(Натисни Enter)")

    def show_text(self, text: str) -> None:
        """Друкує службовий текст у консоль."""
        print(text)

    def show_end(self, outcome: str | None, lose_reason: str | None = None) -> None:
        """Виводить підсумок партії (перемога або причина поразки)."""
        if outcome == "lose" and lose_reason:
            print(f"{lose_reason} 💀")
            return
        print(self.END_MESSAGES.get(outcome or "", "Гру завершено."))

    def show_top(
        self,
        records: Sequence[dict[str, str]],
        count: int = 3,
        allowed_names: Collection[str] | None = None,
    ) -> None:
        """Друкує найкращі перемоги за балами."""
        wins = top_win_records(records, count, allowed_names=allowed_names)
        if not wins:
            print("Рекордів ще немає.")
            return

        best, *others = wins
        print(
            f"Рекорд: {best.get('name', '?')} — {best.get('score', '0')} балів "
            f"за {best.get('steps', '?')} кроків ({best.get('date', '-')})"
        )
        for place, rec in enumerate(others, start=2):
            print(
                f"  {place}. {rec.get('name', '?')} — {rec.get('score', '0')} балів "
                f"за {rec.get('steps', '?')} кроків ({rec.get('date', '-')})"
            )


# ===================== Запуск =====================


def setup_console() -> None:
    """Налаштовує UTF-8 у терміналі Windows для українського тексту та емодзі."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    for stream in (sys.stdout, sys.stdin, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def parse_cli_args(argv: Sequence[str]) -> tuple[str | None, bool, int | None, str | None]:
    """Розбирає аргументи запуску: `<карта.txt>`, `--gui`, `--seed <число>`, `--dungeon` / `--maze` / `--endless`."""
    custom_file: str | None = None
    force_gui = False
    seed: int | None = None
    level_style: str | None = None

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--gui":
            force_gui = True
        elif arg == "--dungeon":
            level_style = "dungeon"
        elif arg == "--maze":
            level_style = "maze"
        elif arg == "--endless":
            level_style = "endless"
        elif arg == "--seed" and i + 1 < len(argv):
            try:
                seed = int(argv[i + 1])
            except ValueError:
                seed = None
            i += 1
        elif arg.startswith("--seed="):
            try:
                seed = int(arg.split("=", 1)[1])
            except ValueError:
                seed = None
        elif not arg.startswith("--") and custom_file is None:
            custom_file = arg
        i += 1

    return custom_file, force_gui, seed, level_style


def run_console_session(
    game: Game,
    ui: ConsoleRenderer,
    on_level_change: Callable[[Game], None] | None = None,
) -> str:
    """Ігровий цикл у консолі. Повертає 'over', 'switch' (перехід у GUI) або 'quit'."""
    last_action: str | None = None
    while not game.is_over:
        ui.draw(game, last_action)
        action = ui.ask_action()
        last_action = action

        if action == "Q":
            ui.show_text("Вихід з гри...")
            return "quit"
        if action == "M":
            return "switch"
        if action == "P":
            messages = [game.save(SAVE_FILE)]
        elif action == "L":
            messages = [game.load(SAVE_FILE)]
        elif action == "C":
            messages = [game.export_level()]
        elif action in ("1", "F"):
            used = game.use_item("факел")
            messages = [used] if used else []
        elif action in ("2", "Z"):
            used = game.use_item("заморозка")
            messages = [used] if used else []
        elif action == "E":
            messages = game.wait()
        elif action == "R":
            messages = [game.restart_level()]
        else:
            level_before = game.level_index
            messages = game.move(DIRECTIONS[action])
            if game.level_index != level_before and on_level_change is not None:
                on_level_change(game)
        ui.notify(messages)
    return "over"


def _run_game_session(
    game: Game,
    ui: ConsoleRenderer,
    *,
    mode: str,
    gui_ui: Any = None,
    track_campaign: bool = True,
) -> tuple[str, Any]:
    """Веде одну ігрову сесію з перемиканням GUI <-> Консоль та підсумком партії."""
    on_level_change = make_progress_saver(PROGRESS_FILE) if track_campaign else None

    while True:
        result = "quit"
        while not game.is_over:
            if mode == "gui":
                try:
                    from .gui import PygameRenderer
                except ImportError:
                    ui.notify(["Для GUI встановіть бібліотеку: python -m pip install pygame-ce"])
                    mode = "console"
                    continue

                if gui_ui is None:
                    gui_ui = PygameRenderer()
                result = gui_ui.run(
                    game,
                    DIRECTIONS,
                    SAVE_FILE,
                    on_level_change=on_level_change,
                )
                if result == "switch":
                    gui_ui.close()
                    gui_ui = None
                    mode = "console"
                    continue
                if result == "menu":
                    return "menu", gui_ui
                break

            result = run_console_session(game, ui, on_level_change=on_level_change)
            if result == "switch":
                mode = "gui"
                continue
            break

        if result != "over" and not game.is_over:
            return result, gui_ui

        is_campaign_run = track_campaign and not game.endless and not game.custom_file
        if is_campaign_run:
            save_result(
                RESULTS_FILE,
                name=game.player.name,
                result=game.outcome,
                steps=game.player.steps,
                score=game.player.score,
                level=game.level_index + 1,
            )
            if game.outcome == "win":
                save_progress(PROGRESS_FILE, game.player.name, COMPLETED_STATUS)
                game.delete_save(SAVE_FILE)

        if game.endless and game.outcome == "lose":
            delete_progress(PROGRESS_FILE, game.save_key)
            game.delete_save(SAVE_FILE)

        records = load_records(RESULTS_FILE)
        completed_names = completed_campaign_names(load_progress(PROGRESS_FILE))
        if gui_ui is not None:
            end_action = gui_ui.show_end(game, records, allowed_names=completed_names)
            if end_action == "restart" and not game.endless:
                game.restart_level()
                continue
            return str(end_action), gui_ui

        ui.draw(game)
        ui.show_end(game.outcome, game.lose_reason)
        if not game.endless:
            ui.show_top(records, allowed_names=completed_names)
        return "quit", gui_ui


def _build_game_from_menu(
    action: str,
    name: str,
    progress: dict[str, Any],
    *,
    seed: int | None,
    level_style: str | None,
) -> tuple[Game, bool]:
    """Створює об'єкт Game за вибором у головному меню Pygame."""
    player = Player(name)
    if action == "boss":
        return Game(player, custom_file=STORY_LEVELS[TOTAL_LEVELS - 1]), False
    if action == "endless":
        endless_key = f"{name}{ENDLESS_KEY_SUFFIX}"
        endless_level = 0
        saved_endless = progress.get(endless_key)
        if isinstance(saved_endless, tuple) and saved_endless[0] > 0:
            endless_level = saved_endless[0]
            player.score = saved_endless[1]
            player.steps = saved_endless[2]
            for item in saved_endless[3]:
                player.collect(item)
        return (
            Game(
                player,
                level_index=endless_level,
                total_levels=TOTAL_LEVELS,
                seed=seed,
                level_style="endless",
                endless=True,
            ),
            True,
        )

    level_index = 0
    if action == "continue":
        saved_status = progress.get(name)
        if isinstance(saved_status, tuple) and saved_status[0] > 0:
            level_index = min(saved_status[0], TOTAL_LEVELS - 1)
            player.score = saved_status[1]
            player.steps = saved_status[2]
            for item in saved_status[3]:
                player.collect(item)
    else:
        save_progress(PROGRESS_FILE, name, 0, 0, 0, ())
        Game.delete_save_for(SAVE_FILE, name)

    campaign_style = None if level_style == "endless" else level_style
    return (
        Game(
            player,
            level_index=level_index,
            total_levels=TOTAL_LEVELS,
            seed=seed,
            level_style=campaign_style,
        ),
        True,
    )


def main(start_gui: bool = False) -> None:
    """Головна точка входу: валідує сюжетні карти, запускає GUI-меню або консольний режим і керує сесіями."""
    setup_console()
    ui = ConsoleRenderer()

    custom_file, force_gui, seed, level_style = parse_cli_args(sys.argv[1:])

    # Перевіряємо сюжетні рівні (та передану карту, якщо є) на старті
    files_to_check: list[str | Path] = [custom_file] if custom_file else list(STORY_LEVELS.values())
    try:
        for path in files_to_check:
            _ = Maze.from_file(path)
    except LevelLoadError as error:
        ui.show_text(f"Помилка завантаження рівня: {error}")
        return
    except (InvalidMapError, UnreachableGoalError) as error:
        ui.show_text(f"Помилка рівня: {error}")
        return

    gui_ui: Any = None
    last_name: str | None = None
    initial_menu_idx = 1 if level_style == "endless" else 0

    try:
        mode = "gui" if (start_gui or force_gui) else ui.ask_mode()
        if mode == "gui" and custom_file is None:
            try:
                from .gui import PygameRenderer
            except ImportError:
                ui.notify(["Для GUI встановіть бібліотеку: python -m pip install pygame-ce"])
                mode = "console"
            else:
                gui_ui = PygameRenderer()

        if mode == "gui" and gui_ui is not None and custom_file is None:
            while True:
                progress = load_progress(PROGRESS_FILE)
                records = load_records(RESULTS_FILE)
                selection = gui_ui.show_main_menu(
                    progress=progress,
                    records=records,
                    default_name=last_name,
                    initial_selected=initial_menu_idx,
                )
                initial_menu_idx = 0
                if selection is None or selection.action == "quit":
                    return
                last_name = selection.player_name
                game, track_campaign = _build_game_from_menu(
                    selection.action,
                    selection.player_name,
                    progress,
                    seed=seed,
                    level_style=level_style,
                )
                session_end, gui_ui = _run_game_session(
                    game,
                    ui,
                    mode="gui",
                    gui_ui=gui_ui,
                    track_campaign=track_campaign,
                )
                if session_end == "menu":
                    if gui_ui is None:
                        from .gui import PygameRenderer

                        gui_ui = PygameRenderer()
                    continue
                return

        progress = load_progress(PROGRESS_FILE)
        is_endless = custom_file is None and level_style == "endless"
        reserved = set() if (custom_file or is_endless) else completed_campaign_names(progress)
        name = ui.ask_name(reserved)
        last_name = name

        total_levels = 1 if custom_file else TOTAL_LEVELS
        level_index = 0
        player = Player(name)
        if not custom_file:
            prog_key = f"{name}{ENDLESS_KEY_SUFFIX}" if is_endless else name
            saved_status = progress.get(prog_key)
            if isinstance(saved_status, tuple) and saved_status[0] > 0:
                saved_level = saved_status[0] if is_endless else min(saved_status[0], total_levels - 1)
                if ui.ask_continue_or_restart(saved_level + 1, saved_status[1], saved_status[2]):
                    level_index = saved_level
                    player.score = saved_status[1]
                    player.steps = saved_status[2]
                    for item in saved_status[3]:
                        player.collect(item)
                else:
                    save_progress(PROGRESS_FILE, prog_key, 0, 0, 0, ())
                    Game.delete_save_for(SAVE_FILE, prog_key)

        game = Game(
            player,
            custom_file=custom_file,
            level_index=level_index,
            total_levels=total_levels,
            seed=seed,
            level_style=level_style,
            endless=is_endless,
        )
        session_end, gui_ui = _run_game_session(
            game,
            ui,
            mode=mode,
            gui_ui=gui_ui,
            track_campaign=custom_file is None,
        )
        if session_end == "menu":
            if gui_ui is None:
                from .gui import PygameRenderer

                gui_ui = PygameRenderer()
            while True:
                progress = load_progress(PROGRESS_FILE)
                records = load_records(RESULTS_FILE)
                selection = gui_ui.show_main_menu(progress=progress, records=records, default_name=last_name)
                if selection is None or selection.action == "quit":
                    return
                last_name = selection.player_name
                game, track_campaign = _build_game_from_menu(
                    selection.action,
                    selection.player_name,
                    progress,
                    seed=seed,
                    level_style=level_style,
                )
                session_end, gui_ui = _run_game_session(
                    game,
                    ui,
                    mode="gui",
                    gui_ui=gui_ui,
                    track_campaign=track_campaign,
                )
                if session_end != "menu":
                    return
    except (KeyboardInterrupt, EOFError):
        ui.show_text("\nВихід з гри...")
    finally:
        if gui_ui is not None:
            gui_ui.close()
