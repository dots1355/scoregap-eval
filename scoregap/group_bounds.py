"""Sharp count of mixed binary reward groups on a fixed planned slot roster.

These are identification bounds, not probabilities or a learning guarantee.
An optional exact total must refer to the same planned slots and scoring rules.
"""
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class GroupCounts:
    slots: int
    passed: int
    failed: int

    def __post_init__(self):
        if (any(type(v) is not int for v in (self.slots, self.passed, self.failed))
                or self.slots < 1 or min(self.passed, self.failed) < 0
                or self.passed + self.failed > self.slots):
            raise ValueError("invalid group counts")

    @property
    def unknown(self) -> int:
        return self.slots - self.passed - self.failed

    @property
    def mixed_bounds(self) -> tuple[int, int]:
        return (
            int(self.passed > 0 and self.failed > 0),
            int(self.slots > 1 and self.passed + self.unknown > 0
                and self.failed + self.unknown > 0),
        )


def _segments(group: GroupCounts) -> list[tuple[int, int, int]]:
    """Contiguous ranges of extra passes with the same mixed indicator."""
    p, m, n = group.passed, group.unknown, group.slots
    segments = []
    if p == 0:
        segments.append((0, 0, 0))
    lo, hi = max(0, 1 - p), min(m, n - 1 - p)
    if lo <= hi:
        segments.append((lo, hi, 1))
    if p + m == n:
        segments.append((m, m, 0))
    return segments


def _transition(old_low: list[int], old_high: list[int],
                size: int, segments: list[tuple[int, int, int]]) -> tuple[list[int], list[int]]:
    """Relax each interval of attainable allocations with running extrema."""
    lower = [max(old_low) + 2] * size
    upper = [-1] * size
    # The previous prefix contains every allocation count 0 .. len(old_low)-1.
    # For new count t and interval [lo, hi], previous counts t-hi .. t-lo qualify.
    for lo, hi, gain in segments:
        minima, maxima = deque(), deque()
        for t in range(size):
            i = t - lo
            if 0 <= i < len(old_low):
                while minima and old_low[minima[-1]] >= old_low[i]:
                    minima.pop()
                while maxima and old_high[maxima[-1]] <= old_high[i]:
                    maxima.pop()
                minima.append(i)
                maxima.append(i)
            while minima and minima[0] < t - hi:
                minima.popleft()
            while maxima and maxima[0] < t - hi:
                maxima.popleft()
            if minima:
                lower[t] = min(lower[t], old_low[minima[0]] + gain)
                upper[t] = max(upper[t], old_high[maxima[0]] + gain)
    return lower, upper


def mixed_group_bounds(groups: list[GroupCounts], total_passes: int | None = None) -> tuple[int, int]:
    """Return attainable minimum and maximum mixed-group counts.

    Unconstrained case: O(groups). Constrained case: O(variable_groups * B)
    time plus O(groups) preprocessing, O(groups + B) auxiliary memory,
    where B is the smaller unknown pass/fail budget.
    Constant-status groups are pooled because every allocation within them
    has the same contribution. Intermediate mixed counts may be unattainable.
    """
    if not groups:
        raise ValueError("expected at least one planned group")
    if total_passes is None:
        low = high = 0
        for group in groups:
            lo, hi = group.mixed_bounds
            low += lo
            high += hi
        return low, high

    known = sum(g.passed for g in groups)
    unknown = sum(g.unknown for g in groups)
    if type(total_passes) is not int or not known <= total_passes <= known + unknown:
        raise ValueError("exact pass total is incompatible with observed outcomes")
    budget = total_passes - known
    if budget > unknown - budget:
        # Complementing all rewards preserves the mixed indicator and reduces work.
        budget = unknown - budget
        groups = [GroupCounts(g.slots, g.failed, g.passed) for g in groups]
    fixed, free = 0, 0
    variable = []
    for g in groups:
        lo, hi = g.mixed_bounds
        if lo == hi:
            fixed += lo
            free += g.unknown
        else:
            variable.append(g)

    # The exact constraint can be expensive for large incomplete manifests.
    limit = min(budget, sum(g.unknown for g in variable))
    if limit + 1 > 250_000 or len(variable) * (limit + 1) > 20_000_000:
        raise ValueError("exact aggregate constraint exceeds work limit; omit it for unconstrained bounds")
    lows, highs = [0], [0]
    for group in variable:
        size = min(budget + 1, len(lows) + group.unknown)
        lows, highs = _transition(lows, highs, size, _segments(group))
    start = max(0, budget - free)
    stop = min(budget + 1, len(lows))
    return fixed + min(lows[start:stop]), fixed + max(highs[start:stop])
