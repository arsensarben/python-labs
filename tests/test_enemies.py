"""Модульні тести ворогів: Ереб (BFS), Мінотавр (таран і оглушення), туман війни та пастки."""

from __future__ import annotations

from collections.abc import Callable

from game import AEGIS_STUN_TURNS, ENEMY_KILL_BONUS, MINOTAUR_STUN_TURNS, Erebus, Floor, Game, Minotaur


def test_erebus_uses_bfs_around_trap(make_game: Callable[..., Game]) -> None:
    """Ереб знаходить найкоротший безпечний шлях BFS в обхід пастки X."""
    game = make_game(
        [
            "#########",
            "#@.X.S.E#",
            "#.......#",
            "#########",
        ]
    )
    erebus = game.maze.enemies[0]
    assert isinstance(erebus, Erebus)
    assert erebus.pos == (5, 1)

    # Гравець чекає: Ереб у зоні видимості (відстань 4 <= 4) має обійти X через ряд нижче або ліворуч
    game.wait()
    assert erebus.alive is True
    assert erebus.pos in {(4, 1), (5, 2)}

    # Наступного ходу Ереб точно не заходить у пастку (3, 1)
    game.wait()
    assert erebus.alive is True
    assert erebus.pos != (3, 1)


def test_minotaur_charges_wall_and_gets_stunned(make_game: Callable[..., Game]) -> None:
    """Мінотавр на прямій лінії таранить 2 кроки, врізається у стіну й оглушується на 2 ходи."""
    game = make_game(
        [
            "########",
            "#@..M.E#",
            "#......#",
            "########",
        ]
    )
    minotaur = game.maze.enemies[0]
    assert isinstance(minotaur, Minotaur)

    # Гравець відходить вниз (1, 2), але Мінотавр бачив попередню лінію (1, 1) і таранить ліворуч у стіну!
    messages = game.move((0, 1))
    assert minotaur.pos == (2, 1)  # пробіг 2 клітинки: (4,1) -> (3,1) -> (2,1)
    assert minotaur.charge_dir == (-1, 0)

    # Наступний хід: Мінотавр добиває до (1,1) і б'ється в стіну (0,1) -> оглушення
    messages = game.wait()
    assert minotaur.pos == (1, 1)
    assert minotaur.stun_ticks == MINOTAUR_STUN_TURNS
    assert any("оглушений" in msg for msg in messages)

    # Поки Мінотавр оглушений, гравець може безпечно пройти крізь його клітинку!
    game.move((0, -1))
    assert game.is_over is False
    assert game.player.pos == (1, 1)


def test_enemy_dies_on_trap_and_grants_bonus(make_game: Callable[..., Game]) -> None:
    """Мінотавр, що наступає на пастку X, гине, очищує клітинку й дає гравцю +ENEMY_KILL_BONUS."""
    game = make_game(
        [
            "########",
            "#@.XM.E#",
            "#......#",
            "########",
        ]
    )
    minotaur = game.maze.enemies[0]
    messages = game.wait()

    assert minotaur.alive is False
    assert game.player.score == ENEMY_KILL_BONUS
    assert isinstance(game.maze[3, 1], Floor)
    assert any("потрапив у пастку" in msg for msg in messages)


def test_freeze_stops_enemies_and_allows_passing_through(make_game: Callable[..., Game]) -> None:
    """Під дією заморозки ворог не рухається й не завдає шкоди при проходженні крізь нього."""
    game = make_game(
        [
            "########",
            "#@*S..E#",
            "########",
        ]
    )
    erebus = game.maze.enemies[0]
    game.player.collect("заморозка")
    game.use_item("заморозка")

    start_enemy_pos = erebus.pos
    game.move((1, 0))  # підбираємо *
    assert erebus.pos == start_enemy_pos

    game.move((1, 0))  # стаємо просто на клітинку замороженого Ереба
    assert game.is_over is False
    assert game.player.pos == start_enemy_pos


def test_aegis_absorbs_enemy_attack_stuns_and_pushes_back(make_game: Callable[..., Game]) -> None:
    """Щит Егіда рятує від 1 смертельного контакту з ворогом, оглушує його на 3 ходи й витрачається."""
    game = make_game(
        [
            "########",
            "#@A.M.E#",
            "#......#",
            "########",
        ]
    )
    minotaur = game.maze.enemies[0]
    # Підбираємо Егіду на (2, 1) — Мінотавр на (4, 1) бачить пряму лінію та таранить (3,1)->(2,1)
    messages = game.move((1, 0))
    assert game.is_over is False
    assert game.player.has("егіда") is False
    assert minotaur.stun_ticks == AEGIS_STUN_TURNS
    assert minotaur.charge_dir is None
    assert minotaur.pos != game.player.pos
    assert any("Егіда врятував" in msg for msg in messages)

    # Поки Мінотавр оглушений (3 ходи), гравець живий; після закінчення оглушення повторна атака смертельна
    for _ in range(AEGIS_STUN_TURNS):
        game.wait()
        assert game.is_over is False
    game.wait()
    assert game.is_over is True
    assert game.outcome == "lose"


def test_aegis_saves_player_walking_into_erebus(make_game: Callable[..., Game]) -> None:
    """Навіть якщо гравець сам заходить на активного Ереба з Егідою, щит відбиває удар і оглушує на 3 ходи."""
    game = make_game(
        [
            "########",
            "#@S...E#",
            "#......#",
            "########",
        ]
    )
    erebus = game.maze.enemies[0]
    assert game.player.collect("егіда") is True

    messages = game.move((1, 0))  # заходимо просто на Ереба (2, 1)
    assert game.is_over is False
    assert game.player.pos == (2, 1)
    assert game.player.has("егіда") is False
    assert erebus.pos != game.player.pos
    assert erebus.stun_ticks == AEGIS_STUN_TURNS
    assert any("Егіда врятував" in msg for msg in messages)
