"""Модульні тести ігрового рушія: Player, Tile-поліморфізм, інвентар, ефекти, декоратор і збереження."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from game import (
    DIRECTIONS,
    ENDLESS_KEY_SUFFIX,
    FREEZE_DURATION,
    MAX_INVENTORY,
    STORY_LEVELS,
    TORCH_DURATION,
    TORCH_VISION_RADIUS,
    VISION_RADIUS,
    AegisShield,
    Erebus,
    Floor,
    Game,
    Maze,
    Player,
    SaveLoadError,
    Trap,
    delete_progress,
    load_progress,
    make_progress_saver,
)


def test_player_score_property_and_inventory_capacity() -> None:
    """Перевіряє @property score із валідацією та обмеження місткості рюкзака."""
    player = Player("Тезей")
    player.score = 50
    assert player.score == 50
    with pytest.raises(ValueError, match="від'ємними"):
        player.score = -1

    assert player.collect("ключ") is True
    assert player.has("ключ") is True
    assert player.items == ()  # ключ у кишені, не займає слот рюкзака

    for _ in range(MAX_INVENTORY):
        assert player.collect("факел") is True
    assert player.collect("заморозка") is False
    assert len(player.items) == MAX_INVENTORY


def test_key_door_and_win_flow(make_game: Callable[..., Game]) -> None:
    """Двері відчиняються з ключем, а вихід завершує гру перемогою."""
    game = make_game(
        [
            "#######",
            "#@K.DE#",
            "#######",
        ]
    )
    assert game.keys_left() == 1
    assert game.move(DIRECTIONS["D"]) == ["Ти підібрав ключ! +10 балів"]
    assert game.player.score == 10
    assert game.keys_left() == 0

    game.move(DIRECTIONS["D"])  # .
    game.move(DIRECTIONS["D"])  # D -> відчиняється назавжди
    game.move(DIRECTIONS["D"])  # E -> перемога
    assert game.is_over is True
    assert game.outcome == "win"
    assert game.player.score == 110


def test_door_blocks_without_key(make_game: Callable[..., Game]) -> None:
    """Без ключа гравець не може зайти на двері D і не витрачає крок."""
    game = make_game(
        [
            "#######",
            "#@D..E#",
            "#K....#",
            "#######",
        ]
    )
    messages = game.move(DIRECTIONS["D"])
    assert messages == ["Двері зачинено! Знайди ключ 'K'."]
    assert game.player.pos == (1, 1)
    assert game.player.steps == 0


def test_portal_teleports_without_infinite_loop(make_game: Callable[..., Game]) -> None:
    """Парний портал миттєво переносить гравця на другий портал без повторного спрацьовування."""
    game = make_game(
        [
            "########",
            "#@O..OE#",
            "########",
        ]
    )
    messages = game.move(DIRECTIONS["D"])
    assert messages == ["Телепортація крізь портал!"]
    assert game.player.pos == (5, 1)


def test_cracked_floor_normal_and_with_freeze(make_game: Callable[..., Game]) -> None:
    """Крихка підлога без заморозки стає пасткою X, а під заморозкою витримує гравця."""
    game = make_game(
        [
            "########",
            "#@*~~.E#",
            "########",
        ]
    )
    # Підбираємо заморозку і активуємо її
    game.move(DIRECTIONS["D"])  # *
    msg = game.use_item("заморозка")
    assert msg is not None and str(FREEZE_DURATION) in msg
    assert game.freeze_ticks == FREEZE_DURATION

    # Під заморозкою перша крихка підлога не перетворюється на пастку
    msgs_frozen = game.move(DIRECTIONS["D"])
    assert "завдяки заморозці" in msgs_frozen[0]
    assert not isinstance(game.maze[3, 1], Trap)

    # Скидаємо заморозку — наступна крихка підлога тріскає й стає пасткою X
    game.freeze_ticks = 0
    msgs_cracked = game.move(DIRECTIONS["D"])
    assert "тріснула" in msgs_cracked[0]
    assert isinstance(game.maze[4, 1], Trap)


def test_ice_slides_player_one_extra_cell(make_game: Callable[..., Game]) -> None:
    """Лід переносить гравця на 1 додаткову клітинку за напрямком руху."""
    game = make_game(
        [
            "#######",
            "#@=..E#",
            "#######",
        ]
    )
    messages = game.move(DIRECTIONS["D"])
    assert messages == ["Ковзання по льоду!"]
    assert game.player.pos == (3, 1)


def test_torch_extends_vision_and_ticks_down(make_game: Callable[..., Game]) -> None:
    """Факел збільшує радіус огляду до TORCH_VISION_RADIUS на TORCH_DURATION ходів."""
    game = make_game(
        [
            "########",
            "#@T...E#",
            "########",
        ]
    )
    assert game.player.vision_radius == VISION_RADIUS
    game.move(DIRECTIONS["D"])  # підібрали факел (+5)
    assert game.player.score == 5

    msg = game.use_item("факел")
    assert msg is not None and str(TORCH_VISION_RADIUS) in msg
    assert game.player.vision_radius == TORCH_VISION_RADIUS
    assert game.player.torch_ticks == TORCH_DURATION

    game.wait()
    assert game.player.torch_ticks == TORCH_DURATION - 1


def test_require_active_game_decorator_blocks_actions_after_lose(make_game: Callable[..., Game]) -> None:
    """Декоратор @require_active_game зупиняє move, wait і use_item після завершення партії."""
    game = make_game(
        [
            "#######",
            "#@X..E#",
            "#....E#",
            "#######",
        ]
    )
    game.move(DIRECTIONS["D"])  # пастка -> lose
    assert game.is_over is True
    assert game.outcome == "lose"
    steps_at_death = game.player.steps

    assert game.move(DIRECTIONS["A"]) == []
    assert game.wait() == []
    assert game.use_item("факел") == "Гру вже завершено."
    assert game.player.steps == steps_at_death


def test_save_load_corrupted_and_export(make_game: Callable[..., Game], tmp_path: Path) -> None:
    """Перевіряє pickle-збереження, обробку SaveLoadError на битих даних та експорт мапи."""
    game = make_game(
        [
            "#######",
            "#@K..E#",
            "#######",
        ]
    )
    save_file = tmp_path / "savegame.pkl"
    game.move(DIRECTIONS["D"])  # підібрали ключ, pos=(2, 1), score=10
    assert game.save(save_file) == "Гру збережено."

    game.move(DIRECTIONS["D"])  # pos=(3, 1)
    assert game.player.pos == (3, 1)

    assert game.load(save_file) == "Гру завантажено."
    assert game.player.pos == (2, 1)
    assert game.player.score == 10

    # Битий файл збереження -> read_saves підіймає SaveLoadError, load повертає дружнє повідомлення
    bad_file = tmp_path / "corrupt.pkl"
    bad_file.write_bytes(b"not-a-valid-pickle")
    with pytest.raises(SaveLoadError):
        Game.read_saves(bad_file)
    assert "пошкоджене" in game.load(bad_file)

    # Експорт рівня у тимчасову папку
    exported_msg = game.export_level(folder=tmp_path / "exported")
    exported_files = list((tmp_path / "exported").glob("gen_lvl*.txt"))
    assert len(exported_files) == 1
    assert exported_files[0].name in exported_msg


def test_aegis_shield_pickup_and_backpack_limit_four(make_game: Callable[..., Game]) -> None:
    """Рюкзак вміщує 4 предмети; підбір щита Егіда (A) дає +10 балів і кладе 'егіда' в рюкзак."""
    assert MAX_INVENTORY == 4
    game = make_game(
        [
            "########",
            "#@AT*.E#",
            "########",
        ]
    )
    msgs = game.move(DIRECTIONS["D"])  # A
    assert any("Егіда" in m for m in msgs)
    assert game.player.has("егіда") is True
    assert game.player.score == 10
    assert isinstance(game.maze[2, 1], Floor)

    # Заповнюємо решту 3 слоти до 4/4
    assert game.player.collect("факел") is True
    assert game.player.collect("факел") is True
    assert game.player.collect("заморозка") is True
    assert len(game.player.items) == 4
    # П'ятий предмет не вміщується і лишається на підлозі
    full_msgs = game.move(DIRECTIONS["D"])  # T
    assert any("4/4" in m for m in full_msgs)
    assert len(game.player.items) == 4


def test_restart_level_restores_same_map_and_snapshot_without_farming(make_game: Callable[..., Game]) -> None:
    """Рестарт рівня повертає гравця на старт із тією самою картою та знімком балів/рюкзака."""
    game = make_game(
        [
            "########",
            "#@KA.XE#",
            "#.....E#",
            "########",
        ]
    )
    # Збираємо ключ (+10), Егіду (+10), потім гинемо на пастці
    game.move(DIRECTIONS["D"])  # K
    game.move(DIRECTIONS["D"])  # A
    game.move(DIRECTIONS["D"])  # .
    game.move(DIRECTIONS["D"])  # X -> lose
    assert game.is_over is True
    assert game.player.score == 20

    msg = game.restart_level()
    assert "перезапущено" in msg
    assert game.is_over is False
    assert game.outcome is None
    assert game.player.pos == (1, 1)
    assert game.player.score == 0
    assert game.player.steps == 0
    assert game.player.has("ключ") is False
    assert game.player.items == ()
    # Ключ і щит Егіда знову на своїх клітинках
    assert game.keys_left() == 1
    assert isinstance(game.maze[3, 1], AegisShield)


def test_aegis_procedural_spawn_rate_and_absent_from_story_levels() -> None:
    """Сюжетні .txt рівні без Егіди, а на процедурних рівнях (лабіринти й BSP) вона з'являється рідко (~35%)."""
    for path in STORY_LEVELS.values():
        story_maze = Maze.from_file(path)
        assert story_maze.find(AegisShield) == []

    maze_hits = sum(1 for s in range(1, 61) if Maze.generate(3, seed=s, style="maze").find(AegisShield))
    dungeon_hits = sum(1 for s in range(1, 61) if Maze.generate(7, seed=s, style="dungeon").find(AegisShield))
    assert 8 <= maze_hits <= 36
    assert 8 <= dungeon_hits <= 36


def test_endless_mode_random_scale_and_infinite_progression() -> None:
    """У нескінченному режимі поверхи не завершуються на 10-му й мають випадковий масштаб і тип карти."""
    game = Game(Player("Тезей"), level_index=9, seed=100, endless=True)
    msg = game.complete_level()
    assert game.is_over is False
    assert game.outcome is None
    assert game.level_index == 10
    assert msg is not None and "11" in msg

    # Навіть на 1-му поверсі випадають різні розміри карт (від малих до великих)
    sizes = {(Maze.generate(1, seed=s, style="endless").width, Maze.generate(1, seed=s, style="endless").height) for s in range(1, 25)}
    assert len(sizes) >= 4


def test_endless_saves_and_progress_isolated_from_campaign(tmp_path: Path) -> None:
    """Збереження та прогрес сюжету і нескінченного режиму для одного ніку повністю ізольовані."""
    save_file = tmp_path / "savegame.pkl"
    progress_file = tmp_path / "progress.txt"

    campaign = Game(Player("Одіссей"), level_index=2, seed=10, endless=False)
    campaign.player.score = 150
    endless = Game(Player("Одіссей"), level_index=14, seed=20, endless=True)
    endless.player.score = 990

    assert campaign.save_key == "Одіссей"
    assert endless.save_key == f"Одіссей{ENDLESS_KEY_SUFFIX}"

    assert campaign.save(save_file) == "Гру збережено."
    assert endless.save(save_file) == "Гру збережено."

    campaign.player.score = 0
    endless.player.score = 0
    assert campaign.load(save_file) == "Гру завантажено."
    assert endless.load(save_file) == "Гру завантажено."
    assert campaign.player.score == 150
    assert campaign.level_index == 2
    assert endless.player.score == 990
    assert endless.level_index == 14

    saver = make_progress_saver(progress_file)
    saver(campaign)
    saver(endless)
    loaded = load_progress(progress_file)
    assert loaded["Одіссей"][0] == 2  # type: ignore[index]
    assert loaded[endless.save_key][0] == 14  # type: ignore[index]

    delete_progress(progress_file, endless.save_key)
    after_del = load_progress(progress_file)
    assert "Одіссей" in after_del
    assert endless.save_key not in after_del


def test_use_item_does_not_consume_passive_aegis_or_unknown_item(make_game: Callable[..., Game]) -> None:
    """Ручний виклик use_item('егіда') не витрачає пасивний щит із рюкзака."""
    game = make_game(["######", "#@A.E#", "######"])
    game.move(DIRECTIONS["D"])  # підбираємо щит Егіда
    assert game.player.has("егіда") is True

    msg = game.use_item("егіда")
    assert msg is not None and "не активується" in msg
    assert game.player.has("егіда") is True


def test_ice_slide_onto_enemy_on_portal_still_triggers_collision(make_game: Callable[..., Game]) -> None:
    """Ковзання по льоду на портал, де стоїть активний ворог, не дозволяє пролетіти крізь ворога."""
    game = make_game(
        [
            "#########",
            "#@=O..OE#",
            "#########",
        ]
    )
    erebus = Erebus((3, 1))
    game.maze.enemies = [erebus]
    game.move(DIRECTIONS["D"])  # стаємо на лід (2,1) -> ковзаємо на портал (3,1), де стоїть Ереб
    assert game.is_over is True
    assert game.outcome == "lose"
    assert game.player.pos == (3, 1)
