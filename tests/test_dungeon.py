"""Модульні тести генератора підземель (BSP + остовне дерево Пріма + петлі в Зоні А)."""

from __future__ import annotations

import pytest

from game import Exit, Game, Key, Maze, Player, build_maze_from_field, generate_dungeon_layout


@pytest.mark.parametrize(
    ("width", "height", "seed"),
    [
        (21, 13, 1),
        (21, 13, 42),
        (29, 17, 10),
        (29, 17, 77),
        (31, 19, 123),
        (33, 21, 999),
    ],
)
def test_dungeon_has_at_least_five_non_overlapping_connected_rooms(width: int, height: int, seed: int) -> None:
    """Підземелля завжди має >= 5 неперетинних кімнат, усі кімнати зв'язні, а двері справді охороняють вихід."""
    field, rooms = generate_dungeon_layout(width, height, traps=6, enemy_symbols=("S", "M"), seed=seed)

    assert len(rooms) >= 5
    # Перевіряємо попарну відсутність перетинів із мінімальним проміжком стіни >= 1
    for i, room_a in enumerate(rooms):
        assert room_a.w >= 3 and room_a.h >= 3
        for room_b in rooms[i + 1 :]:
            assert not room_a.overlaps(room_b, padding=1), f"Кімнати перетинаються: {room_a} та {room_b}"

    maze = build_maze_from_field(field, f"dungeon-{seed}")
    assert maze.check_reachability() == []

    # Двері D реально ізолюють вихід до підбору ключа, а при відчинених дверях усі кімнати досяжні
    without_doors = maze.reachable(maze.start, doors_open=False)
    with_doors = maze.reachable(maze.start, doors_open=True)

    keys = maze.find(Key)
    exits = maze.find(Exit)
    assert any(k in without_doors for k in keys)
    assert all(e not in without_doors for e in exits)
    assert all(e in with_doors for e in exits)
    for room in rooms:
        assert any(cell in with_doors for cell in room.cells())


@pytest.mark.parametrize("seed", range(1, 21))
def test_dungeon_levels_6_to_9_stress_valid(seed: int) -> None:
    """Стрес-тест 20 різних seed на рівнях підземель 6..9: валідація, досяжність і склад ворогів."""
    level_num = 6 + (seed % 4)  # рівні 6, 7, 8, 9
    maze = Maze.generate(level_num, seed=seed)
    assert maze.check_reachability() == []
    assert len(maze.enemies) == len(Maze.enemy_plan_for_level(level_num))

    # Вороги не повинні з'являтися впритул до старту
    sx, sy = maze.start
    for enemy in maze.enemies:
        dist = abs(enemy.pos[0] - sx) + abs(enemy.pos[1] - sy)
        assert dist >= 6


def test_dungeon_reproducible_and_distinct_from_corridor_maze() -> None:
    """Один і той самий seed дає ідентичне підземелля; style='maze' і style='dungeon' будують різні карти."""
    d1 = Maze.generate(7, seed=42, style="dungeon")
    d2 = Maze.generate(7, seed=42, style="dungeon")
    m1 = Maze.generate(7, seed=42, style="maze")

    assert d1.raw_field == d2.raw_field
    assert d1.raw_field != m1.raw_field


def test_game_dungeon_style_starts_with_dungeon_immediately() -> None:
    """Режим level_style='dungeon' (прапор --dungeon) одразу запускає згенероване підземелля."""
    game = Game(Player("Тезей"), level_index=0, seed=42, level_style="dungeon")
    assert game.maze.check_reachability() == []
    assert game.maze.width == 21 and game.maze.height == 13
