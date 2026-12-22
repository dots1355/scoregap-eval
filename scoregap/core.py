"""Exact finite-roster bounds; no inference about future observations."""
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations


@dataclass(frozen=True)
class Run:
    name: str
    passed: int
    failed: int
    total: int

    @property
    def observed(self) -> int:
        return self.passed + self.failed

    @property
    def missing(self) -> int:
        return self.total - self.observed

    @property
    def observed_rate(self) -> Fraction | None:
        return Fraction(self.passed, self.observed) if self.observed else None

    @property
    def low(self) -> Fraction:
        return Fraction(self.passed, self.total)

    @property
    def high(self) -> Fraction:
        return Fraction(self.passed + self.missing, self.total)


@dataclass(frozen=True)
class Comparison:
    a: Run
    b: Run

    @property
    def low(self) -> Fraction:
        return self.a.low - self.b.high

    @property
    def high(self) -> Fraction:
        return self.a.high - self.b.low

    @property
    def verdict(self) -> str:
        if self.low > 0:
            return "A wins"
        if self.high < 0:
            return "B wins"
        if self.low == self.high == 0:
            return "Tie"
        if self.low == 0:
            return "A wins or ties"
        if self.high == 0:
            return "B wins or ties"
        return "Either can win"

    @property
    def can_reverse(self) -> bool:
        a, b = self.a.observed_rate, self.b.observed_rate
        if a is None or b is None or a == b:
            return False
        return self.low < 0 if a > b else self.high > 0


def summarize(roster: set[str], rows: dict[str, dict[str, str]]) -> tuple[Run, ...]:
    runs = (
        Run(name, sum(s == "pass" for s in cases.values()),
            sum(s == "fail" for s in cases.values()), len(roster))
        for name, cases in rows.items()
    )
    return tuple(sorted(runs, key=lambda run: (-run.low, run.name)))


def compare(runs: tuple[Run, ...]) -> tuple[Comparison, ...]:
    return tuple(Comparison(a, b) for a, b in combinations(runs, 2))
