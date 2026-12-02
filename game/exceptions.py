"""Власні класи винятків гри Shadow Maze."""

from __future__ import annotations

from collections.abc import Sequence


class MazeError(Exception):
    """Базовий виняток для всіх доменних помилок гри."""


class LevelLoadError(MazeError):
    """Помилка відкриття або читання файлу рівня з диска."""


class InvalidMapError(MazeError):
    """Помилка формату або розмітки карти рівня."""

    def __init__(self, source: str, errors: Sequence[str]) -> None:
        self.source = source
        self.errors = tuple(errors)
        super().__init__(f"{source}: {'; '.join(self.errors)}")


class UnreachableGoalError(MazeError):
    """Помилка прохідності: ключ або вихід недосяжні (BFS)."""

    def __init__(self, source: str, errors: Sequence[str]) -> None:
        self.source = source
        self.errors = tuple(errors)
        super().__init__(f"{source}: {'; '.join(self.errors)}")


class SaveLoadError(MazeError):
    """Помилка читання або розпакування файлу збереження."""
