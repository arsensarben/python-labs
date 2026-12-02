"""Спільні фікстури pytest для модульного тестування рушія Shadow Maze."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from game import Game, Maze, Player, build_maze_from_field

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEVELS_PATH = PROJECT_ROOT / "levels"


@pytest.fixture
def make_game(tmp_path: Path) -> Callable[..., Game]:
    """Фабрика ігор із текстового опису карти (без залежності від зовнішніх файлів)."""

    def _factory(lines: list[str], player_name: str = "Тезей") -> Game:
        level_file = tmp_path / "fixture_level.txt"
        level_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return Game(Player(player_name), custom_file=level_file)

    return _factory


@pytest.fixture
def simple_maze() -> Maze:
    """Компактний валідний лабіринт 7x5 із ключем, дверима та виходом."""
    field = [
        list("#######"),
        list("#@.K..#"),
        list("#.###D#"),
        list("#....E#"),
        list("#######"),
    ]
    return build_maze_from_field(field, "simple-fixture")


@pytest.fixture
def story_level_paths() -> list[Path]:
    """Шляхи до всіх сюжетних рівнів у папці levels/."""
    return [
        LEVELS_PATH / "level_01_intro.txt",
        LEVELS_PATH / "level_10_boss.txt",
    ]
