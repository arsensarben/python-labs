"""Модульні тести файлового сховища (results.txt, progress.txt), замикання та CLI-аргументів."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from game import (
    COMPLETED_STATUS,
    Game,
    load_progress,
    load_records,
    make_progress_saver,
    parse_cli_args,
    save_progress,
    save_result,
)


def test_save_and_load_records_skips_corrupted_lines(tmp_path: Path) -> None:
    """Рекорди зберігаються у key=value форматі, а биті рядки безпечно ігноруються."""
    results_file = tmp_path / "results.txt"
    assert load_records(results_file) == []

    save_result(results_file, name="Тезей", result="win", steps=42, score=250, level=10)
    with results_file.open("a", encoding="utf-8") as f:
        f.write("broken line without equals\n")
    save_result(results_file, name="Аріадна", result="lose", steps=10, score=15, level=2)

    records = load_records(results_file)
    assert len(records) == 2
    assert records[0]["name"] == "Тезей"
    assert records[0]["score"] == "250"
    assert records[1]["result"] == "lose"


def test_progress_save_load_and_closure_factory(make_game: Callable[..., Game], tmp_path: Path) -> None:
    """Перевіряє збереження прогресу по ніках, статус DONE і фабрику-замикання make_progress_saver."""
    progress_file = tmp_path / "progress.txt"
    assert load_progress(progress_file) == {}

    save_progress(progress_file, "Тезей", 3, score=140, steps=55, items=("факел", "заморозка"))
    save_progress(progress_file, "Переможець", COMPLETED_STATUS)

    loaded = load_progress(progress_file)
    assert loaded["Тезей"] == (3, 140, 55, ("факел", "заморозка"))
    assert loaded["Переможець"] == COMPLETED_STATUS

    # Замикання зберігає актуальний стан гри у прив'язаний файл
    game = make_game(["#####", "#@.E#", "#####"], player_name="Арсен")
    game.player.score = 35
    game.player.steps = 7
    game.player.collect("факел")

    saver = make_progress_saver(progress_file)
    saver(game)
    updated = load_progress(progress_file)
    assert updated["Арсен"] == (0, 35, 7, ("факел",))


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], (None, False, None, None)),
        (["--gui"], (None, True, None, None)),
        (["levels/level_10_boss.txt", "--gui"], ("levels/level_10_boss.txt", True, None, None)),
        (["--seed", "42", "--gui"], (None, True, 42, None)),
        (["--seed=99", "custom.txt"], ("custom.txt", False, 99, None)),
        (["--seed", "invalid"], (None, False, None, None)),
        (["--dungeon", "--seed", "7", "--gui"], (None, True, 7, "dungeon")),
        (["--maze"], (None, False, None, "maze")),
        (["--endless", "--seed", "5", "--gui"], (None, True, 5, "endless")),
    ],
)
def test_parse_cli_args(
    argv: list[str],
    expected: tuple[str | None, bool, int | None, str | None],
) -> None:
    """Перевіряє розбір CLI-аргументів запуску гри (файл, --gui, --seed, --dungeon/--maze/--endless)."""
    assert parse_cli_args(argv) == expected
