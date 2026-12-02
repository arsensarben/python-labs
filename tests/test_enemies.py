"""Модульні тести ворогів: Сталкер (BFS), Мінотавр (таран і оглушення), туман війни та пастки."""

from __future__ import annotations

from collections.abc import Callable

from game import ENEMY_KILL_BONUS, MINOTAUR_STUN_TURNS, Floor, Game, Minotaur, Stalker


def test_stalker_uses_bfs_around_trap(make_game: Callable[..., Game]) -> None:
    """Сталкер знаходить найкоротший безпечний шлях BFS в обхід пастки X."""
    game = make_game(
        [
            "#########",
            "#@.X.S.E#",
            "#.......#",
            "#########",
        ]
    )
    stalker = game.maze.enemies[0]
    assert isinstance(stalker, Stalker)
    assert stalker.pos == (5, 1)

    # Гравець чекає: Сталкер у зоні видимості (відстань 4 <= 4) має обійти X через ряд нижче або ліворуч
    game.wait()
    assert stalker.alive is True
    assert stalker.pos in {(4, 1), (5, 2)}

    # Наступного ходу Сталкер точно не заходить у пастку (3, 1)
    game.wait()
    assert stalker.alive is True
    assert stalker.pos != (3, 1)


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
    stalker = game.maze.enemies[0]
    game.player.collect("заморозка")
    game.use_item("заморозка")

    start_enemy_pos = stalker.pos
    game.move((1, 0))  # підбираємо *
    assert stalker.pos == start_enemy_pos

    game.move((1, 0))  # стаємо просто на клітинку замороженого Сталкера
    assert game.is_over is False
    assert game.player.pos == start_enemy_pos
