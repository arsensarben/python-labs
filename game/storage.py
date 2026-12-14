"""Робота з текстовими файлами рекордів (results.txt) та прогресу гравців (progress.txt)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .config import COMPLETED_STATUS, ENDLESS_KEY_SUFFIX

if TYPE_CHECKING:
    from .engine import Game

ProgressValue = str | tuple[int, int, int, tuple[str, ...]]


# ===================== Рекорди та прогрес (файли) =====================


def save_result(path: str | Path, **stats: Any) -> None:
    """Дописує рядок виду key=value;key=value у текстовий файл результатів."""
    file_path = Path(path)
    record = {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), **stats}
    line = ";".join(f"{key}={value}" for key, value in record.items())
    with file_path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def safe_int(value: Any, default: int = 0) -> int:
    """Безпечно перетворює значення на int (не кидає ValueError/TypeError на битих рядках)."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def completed_campaign_names(progress: Mapping[str, Any]) -> set[str]:
    """Повертає множину ніків, які повністю пройшли сюжетну кампанію (статус DONE)."""
    return {
        name
        for name, status in progress.items()
        if status == COMPLETED_STATUS and not name.endswith(ENDLESS_KEY_SUFFIX)
    }


def top_win_records(
    records: Sequence[Mapping[str, str]],
    limit: int = 3,
    allowed_names: Collection[str] | None = None,
) -> list[Mapping[str, str]]:
    """Повертає до `limit` найкращих переможних записів (без нескінченного режиму), відсортованих за балами."""
    wins = [
        rec
        for rec in records
        if rec.get("result") == "win"
        and rec.get("mode") != "endless"
        and (allowed_names is None or rec.get("name") in allowed_names)
    ]
    wins.sort(key=lambda rec: safe_int(rec.get("score")), reverse=True)
    return wins[:limit]


def load_records(path: str | Path) -> list[dict[str, str]]:
    """Читає файл результатів у список словників, ігноруючи пошкоджені рядки."""
    file_path = Path(path)
    if not file_path.exists():
        return []
    with file_path.open("r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    records: list[dict[str, str]] = []
    for line in lines:
        parts = line.split(";")
        if any("=" not in part for part in parts):
            continue
        records.append(dict(part.split("=", 1) for part in parts))
    return records


def load_progress(path: str | Path) -> dict[str, ProgressValue]:
    """Читає прогрес: {ім'я: 'DONE' або (рівень, бали, кроки, предмети)}."""
    file_path = Path(path)
    if not file_path.exists():
        return {}
    with file_path.open("r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    progress: dict[str, ProgressValue] = {}
    for line in lines:
        if "=" not in line:
            continue
        name, status = line.split("=", 1)
        if status == COMPLETED_STATUS:
            progress[name] = COMPLETED_STATUS
        else:
            parts = status.split(",")
            try:
                lvl = int(parts[0])
                score = int(parts[1]) if len(parts) > 1 else 0
                steps = int(parts[2]) if len(parts) > 2 else 0
            except ValueError:
                continue
            items = tuple(i for i in parts[3].split("|") if i) if len(parts) > 3 and parts[3] else ()
            progress[name] = (lvl, score, steps, items)
    return progress


def save_progress(
    path: str | Path,
    name: str,
    status: str | int,
    score: int = 0,
    steps: int = 0,
    items: Sequence[str] = (),
) -> None:
    """Оновлює прогрес гравця ('DONE' або 'рівень,бали,кроки,предмети') і перезаписує файл."""
    file_path = Path(path)
    progress = load_progress(file_path)
    if status == COMPLETED_STATUS:
        progress[name] = COMPLETED_STATUS
    else:
        progress[name] = (int(status), score, steps, tuple(items))
    with file_path.open("w", encoding="utf-8") as f:
        for player, value in progress.items():
            if isinstance(value, str):
                text = value
            else:
                lvl, sc, st, it = value
                text = f"{lvl},{sc},{st},{'|'.join(it)}"
            f.write(f"{player}={text}\n")


def delete_progress(path: str | Path, name: str) -> None:
    """Видаляє запис прогресу для заданого ключа (наприклад, завершеного нескінченного забігу)."""
    file_path = Path(path)
    if not file_path.exists():
        return
    progress = load_progress(file_path)
    if name not in progress:
        return
    del progress[name]
    with file_path.open("w", encoding="utf-8") as f:
        for player, value in progress.items():
            if isinstance(value, str):
                text = value
            else:
                lvl, sc, st, it = value
                text = f"{lvl},{sc},{st},{'|'.join(it)}"
            f.write(f"{player}={text}\n")


def make_progress_saver(path: str | Path) -> Callable[[Game], None]:
    """Фабрика-замикання: повертає колбек, що захоплює шлях `target` і зберігає прогрес гри."""
    target = Path(path)

    def save_on_level_change(game: Game) -> None:
        # Замикання використовує змінну target із зовнішньої функції без глобального стану
        save_progress(
            target,
            game.save_key,
            game.level_index,
            game.player.score,
            game.player.steps,
            game.player.items,
        )

    return save_on_level_change
