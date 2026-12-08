"""Константи, псевдоніми типів та налаштування гри Shadow Maze."""

from __future__ import annotations

from pathlib import Path

Position = tuple[int, int]
Direction = tuple[int, int]

TOTAL_LEVELS: int = 10
VISION_RADIUS: int = 4
TORCH_VISION_RADIUS: int = 7
TORCH_DURATION: int = 15
FREEZE_DURATION: int = 6
MAX_INVENTORY: int = 4
AEGIS_SPAWN_CHANCE: float = 0.35
AEGIS_STUN_TURNS: int = 3
ENEMY_KILL_BONUS: int = 25
ENEMY_MIN_SPAWN_DIST: int = 10
ENEMY_REST_INTERVAL: int = 4
MINOTAUR_STUN_TURNS: int = 2

ASSETS_DIR: Path = Path("assets")
BANNER_FILE: Path = ASSETS_DIR / "banner.png"
LEVELS_DIR: Path = Path("levels")
STORY_LEVELS: dict[int, Path] = {
    0: LEVELS_DIR / "level_01_intro.txt",
    9: LEVELS_DIR / "level_10_boss.txt",
}
RESULTS_FILE: Path = Path("results.txt")
PROGRESS_FILE: Path = Path("progress.txt")
SAVE_FILE: Path = Path("savegame.pkl")
COMPLETED_STATUS: str = "DONE"
ENDLESS_KEY_SUFFIX: str = "::endless"

# Клавіша -> напрямок (dx, dy)
DIRECTIONS: dict[str, Direction] = {
    "W": (0, -1),
    "S": (0, 1),
    "A": (-1, 0),
    "D": (1, 0),
}
