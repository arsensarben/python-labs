"""Константи, псевдоніми типів та налаштування гри Shadow Maze."""

from __future__ import annotations

from pathlib import Path

# Базові псевдоніми типів для анотацій координат (x, y) та векторів зміщення (dx, dy)
Position = tuple[int, int]
Direction = tuple[int, int]

# Параметри балансу кампанії, туману війни, предметів і ворогів
TOTAL_LEVELS: int = 10  # кількість поверхів сюжетної кампанії (1 та 10 — з файлів)
VISION_RADIUS: int = 4  # базовий радіус огляду Тезея в тумані війни (у клітинках)
TORCH_VISION_RADIUS: int = 7  # збільшений радіус огляду під час дії факела
TORCH_DURATION: int = 15  # тривалість горіння факела (ходів)
FREEZE_DURATION: int = 6  # тривалість заморозки ворогів та крихкої підлоги (ходів)
MAX_INVENTORY: int = 4  # максимальна місткість рюкзака (ключ зберігається окремо)
AEGIS_SPAWN_CHANCE: float = 0.35  # шанс появи рідкісного щита Егіда на процедурних рівнях
AEGIS_STUN_TURNS: int = 3  # на скільки ходів Егіда оглушує ворога після відбиття удару
ENEMY_KILL_BONUS: int = 25  # бонусні бали за знищення ворога пасткою або крихкою підлогою
ENEMY_MIN_SPAWN_DIST: int = 10  # мінімальна манхеттенська дистанція спавну ворога від старту
ENEMY_REST_INTERVAL: int = 4  # кожен N-й хід погоні ворог перепочиває, даючи шанс відірватись
MINOTAUR_STUN_TURNS: int = 2  # тривалість оглушення Мінотавра після удару об стіну

# Шляхи до ресурсів, рівнів і файлів збережень (через pathlib.Path)
ASSETS_DIR: Path = Path("assets")
BANNER_FILE: Path = ASSETS_DIR / "banner.png"
LEVELS_DIR: Path = Path("levels")
STORY_LEVELS: dict[int, Path] = {
    0: LEVELS_DIR / "level_01_intro.txt",  # 1-й (навчальний) рівень
    9: LEVELS_DIR / "level_10_boss.txt",  # 10-й (фінальний гібридний бос-рівень)
}
RESULTS_FILE: Path = Path("results.txt")  # текстова історія партій і таблиця рекордів
PROGRESS_FILE: Path = Path("progress.txt")  # текстовий прогрес по ніках і статус DONE
SAVE_FILE: Path = Path("savegame.pkl")  # двійкове збереження поточної партії (pickle)
COMPLETED_STATUS: str = "DONE"  # позначка пройденої кампанії (резервує нік для сюжету)
ENDLESS_KEY_SUFFIX: str = "::endless"  # суфікс ключа для ізоляції сейвів нескінченного режиму

# Клавіша -> напрямок (dx, dy)
DIRECTIONS: dict[str, Direction] = {
    "W": (0, -1),
    "S": (0, 1),
    "A": (-1, 0),
    "D": (1, 0),
}
