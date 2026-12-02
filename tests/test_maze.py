"""Модульні тести лабіринту: валідація, BFS-досяжність, контейнер/зрізи, генератор із seed і сюжетні фікстури."""

from __future__ import annotations

from pathlib import Path

import pytest

from game import (
    InvalidMapError,
    Key,
    LevelLoadError,
    Maze,
    UnreachableGoalError,
    Wall,
    build_maze_from_field,
    load_maze,
    validate_layout,
)


def test_maze_container_protocol_and_slices(simple_maze: Maze) -> None:
    """Перевіряє протокол послідовності/контейнера: len, in, індекси, зрізи та ітерацію."""
    assert len(simple_maze) == 7 * 5
    assert (0, 0) in simple_maze
    assert (6, 4) in simple_maze
    assert (-1, 0) not in simple_maze
    assert (7, 0) not in simple_maze
    assert "invalid" not in simple_maze

    # Доступ по координатах, по рядку та зрізом рядків
    assert isinstance(simple_maze[0, 0], Wall)
    assert isinstance(simple_maze[3, 1], Key)
    assert len(simple_maze[1]) == 7

    middle_rows = simple_maze[1:4]
    assert len(middle_rows) == 3
    assert all(len(row) == 7 for row in middle_rows)

    # Ітерація по рядках та генератори iter_tiles / neighbors
    assert len(list(simple_maze)) == 5
    tiles = list(simple_maze.iter_tiles())
    assert len(tiles) == 35
    assert set(simple_maze.neighbors((0, 0))) == {(1, 0), (0, 1)}
    assert set(simple_maze.neighbors((1, 1))) == {(0, 1), (2, 1), (1, 0), (1, 2)}


@pytest.mark.parametrize(
    ("lines", "expected_fragment"),
    [
        ([], "порожній"),
        (["#####", "#@E#", "#####"], "різної довжини"),
        (["#####", "#@?E#", "#####"], "невідомі символи"),
        (["##.##", "#@.E#", "#####"], "периметр"),
        (["#####", "#..E#", "#####"], "рівно один гравець"),
        (["#####", "#@@E#", "#####"], "рівно один гравець"),
        (["#####", "#@..#", "#####"], "немає виходу"),
        (["#####", "#@DE#", "#####"], "немає жодного ключа"),
    ],
)
def test_validate_layout_rejects_broken_maps(lines: list[str], expected_fragment: str) -> None:
    """Валідатор відловлює всі типи зламаної розмітки та кидає InvalidMapError."""
    field = [list(line) for line in lines]
    errors = validate_layout(field)
    assert any(expected_fragment in msg for msg in errors)

    with pytest.raises(InvalidMapError) as exc_info:
        build_maze_from_field(field, "broken")
    assert exc_info.value.source == "broken"
    assert exc_info.value.errors


@pytest.mark.parametrize(
    ("lines", "expected_fragment"),
    [
        (
            [
                "#######",
                "#@#..E#",
                "#######",
            ],
            "вихід недосяжний",
        ),
        (
            [
                "#######",
                "#@DKE.#",
                "#######",
            ],
            "жоден ключ не досяжний",
        ),
        (
            [
                "#######",
                "#@X..E#",
                "#######",
            ],
            "вихід недосяжний",
        ),
    ],
)
def test_unreachable_goals_raise_custom_exception(lines: list[str], expected_fragment: str) -> None:
    """BFS-перевірка блокує карти з недосяжним виходом, ключем за дверима або суцільною пасткою."""
    field = [list(line) for line in lines]
    with pytest.raises(UnreachableGoalError) as exc_info:
        build_maze_from_field(field, "unreachable")
    assert any(expected_fragment in msg for msg in exc_info.value.errors)


def test_load_maze_missing_file_chains_oserror(tmp_path: Path) -> None:
    """Відсутній файл рівня підіймає LevelLoadError з першопричиною OSError (`raise ... from ...`)."""
    missing = tmp_path / "does_not_exist.txt"
    with pytest.raises(LevelLoadError) as exc_info:
        load_maze(missing)
    assert isinstance(exc_info.value.__cause__, OSError)


def test_story_level_fixtures_are_valid_and_solvable(story_level_paths: list[Path]) -> None:
    """Усі сюжетні рівні-фікстури з папки levels/ проходять валідацію та BFS-досяжність."""
    for path in story_level_paths:
        maze = Maze.from_file(path)
        assert maze.check_reachability() == []
        assert len(maze.find(Key)) >= 1


@pytest.mark.parametrize("level_num", [1, 2, 5, 10])
def test_generate_maze_is_reproducible_with_seed(level_num: int) -> None:
    """Генератор із фіксованим seed видає ідентичні й гарантовано прохідні лабіринти."""
    maze_a = Maze.generate(level_num, seed=1337)
    maze_b = Maze.generate(level_num, seed=1337)

    assert maze_a.raw_field == maze_b.raw_field
    assert maze_a.check_reachability() == []
    assert len(maze_a.enemies) == len(Maze.enemy_plan_for_level(level_num))
