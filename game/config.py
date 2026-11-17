"""Константи та налаштування гри Shadow Maze."""

import os

TOTAL_LEVELS = 10
VISION_RADIUS = 4
TORCH_VISION_RADIUS = 7
TORCH_DURATION = 15
FREEZE_DURATION = 6
MAX_INVENTORY = 3
ENEMY_KILL_BONUS = 25
ENEMY_MIN_SPAWN_DIST = 10
ENEMY_REST_INTERVAL = 4
MINOTAUR_STUN_TURNS = 2
LEVELS_DIR = "levels"
STORY_LEVELS = {
    0: os.path.join(LEVELS_DIR, "level_01_intro.txt"),
    9: os.path.join(LEVELS_DIR, "level_10_boss.txt"),
}
RESULTS_FILE = "results.txt"
PROGRESS_FILE = "progress.txt"
SAVE_FILE = "savegame.pkl"
COMPLETED_STATUS = "DONE"

# Клавіша -> напрямок (dx, dy)
DIRECTIONS = {"W": (0, -1), "S": (0, 1), "A": (-1, 0), "D": (1, 0)}
