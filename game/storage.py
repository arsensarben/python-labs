"""Робота з текстовими файлами рекордів (results.txt) та прогресу гравців (progress.txt)."""

import os
from datetime import datetime

from .config import COMPLETED_STATUS


# ===================== Рекорди та прогрес (файли) =====================

def save_result(path, **stats):
    """Дописує рядок виду key=value;key=value у текстовий файл результатів."""
    record = {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), **stats}
    line = ";".join(f"{key}={value}" for key, value in record.items())
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_records(path):
    """Читає файл результатів у список словників, ігноруючи пошкоджені рядки."""
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    records = []
    for line in lines:
        parts = line.split(";")
        if any("=" not in part for part in parts):
            continue
        records.append(dict(part.split("=", 1) for part in parts))
    return records


def load_progress(path):
    """Читає прогрес: {ім'я: 'DONE' або (рівень, бали, кроки, предмети)}."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    progress = {}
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


def save_progress(path, name, status, score=0, steps=0, items=()):
    """Оновлює прогрес гравця ('DONE' або 'рівень,бали,кроки,предмети') і перезаписує файл."""
    progress = load_progress(path)
    if status == COMPLETED_STATUS:
        progress[name] = COMPLETED_STATUS
    else:
        progress[name] = (status, score, steps, tuple(items))
    with open(path, "w", encoding="utf-8") as f:
        for player, value in progress.items():
            if value == COMPLETED_STATUS:
                text = COMPLETED_STATUS
            else:
                lvl, sc, st, it = value
                text = f"{lvl},{sc},{st},{'|'.join(it)}"
            f.write(f"{player}={text}\n")
