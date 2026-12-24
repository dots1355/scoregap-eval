"""Load the benchmark roster independently of submitted scores."""
import csv
from collections.abc import Iterator
from pathlib import Path


def records(path: Path, fields: tuple[str, ...], *,
            require_trimmed: bool = False) -> Iterator[tuple[int, list[str]]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        header = next(reader, None)
        if header is None or len(header) != len(fields) or set(header) != set(fields):
            raise ValueError(f"{path}: expected CSV columns {', '.join(fields)}")
        order = [header.index(field) for field in fields]
        for row in reader:
            if not row:
                continue
            if len(row) != len(fields) or not all(value.strip() for value in row):
                raise ValueError(f"{path}:{reader.line_num}: empty field or wrong number of columns")
            if require_trimmed and any(value != value.strip() for value in row):
                raise ValueError(f"{path}:{reader.line_num}: leading or trailing whitespace in field")
            yield reader.line_num, [row[i].strip() for i in order]


def load_roster(path: Path) -> set[str]:
    roster: set[str] = set()
    for line, (task,) in records(path, ("task_id",)):
        if task in roster:
            raise ValueError(f"{path}:{line}: duplicate task {task!r}")
        roster.add(task)
    if not roster:
        raise ValueError(f"{path}: roster must contain at least one task")
    return roster


def load_results(path: Path, roster: set[str]) -> dict[str, dict[str, str]]:
    runs: dict[str, dict[str, str]] = {}
    for line, (run, task, outcome) in records(path, ("run", "task_id", "outcome")):
        if task not in roster:
            raise ValueError(f"{path}:{line}: task {task!r} is outside the roster")
        if outcome not in {"pass", "fail", "unknown"}:
            raise ValueError(f"{path}:{line}: outcome must be pass, fail or unknown")
        cases = runs.setdefault(run, {})
        if task in cases:
            raise ValueError(f"{path}:{line}: duplicate task {task!r} for run {run!r}")
        cases[task] = outcome
    if not runs:
        raise ValueError(f"{path}: no runs found")
    return runs
