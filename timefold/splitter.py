"""TimeFold: cross-validation for rows that belong to groups and come in an order of time.

Written by hand with NumPy only. It works wherever scikit-learn accepts a splitter:

    cv = TimeFold(n_splits=5, gap=30, groups="new")
    cross_val_score(model, X, y, groups=company, cv=cv.at(day))

The rules for every pair of training and test rows:
  1. Every training row is older than every test row.
  2. At least `gap` units of time lie between them, because real results arrive late.
  3. With groups="new", no group is on both sides. With groups="known", every test group is already known.

© 2027 Muhammad Saad Jadoon. All rights reserved.
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np

Pair = tuple[np.ndarray, np.ndarray]


class TimeFold:
    """Walk forward through time, and keep groups apart if the model will meet new ones.

    n_splits  how many test periods follow each other
    gap       time that is thrown away before each test period, in units of `time`
    window    how far back the training rows may reach (None: to the beginning)
    groups    "new": test only on groups the model has never seen; "known": only on groups it has seen
    parts     with "new", the groups are dealt into this many parts, and each one is tested once per period
    """

    def __init__(
        self,
        n_splits: int = 5,
        gap: float = 0,
        window: float | None = None,
        groups: str = "new",
        parts: int = 3,
        seed: int = 0,
    ) -> None:
        if n_splits < 2 or parts < 2:
            raise ValueError("Use at least two splits and two parts.")
        if gap < 0 or (window is not None and window <= 0):
            raise ValueError("The gap cannot be negative, and the window must be longer than zero.")
        if groups not in ("new", "known"):
            raise ValueError("groups must be 'new' or 'known'.")
        self.n_splits, self.gap, self.window, self.groups, self.parts, self.seed = n_splits, gap, window, groups, parts, seed
        self.time: np.ndarray | None = None

    def at(self, time: np.ndarray) -> TimeFold:
        """Remember when each row happened."""
        t = np.asarray(time)
        if np.issubdtype(t.dtype, np.datetime64):
            t = t.astype("datetime64[s]").astype(float) / 86400  # days
        self.time = t.astype(float)
        if not np.isfinite(self.time).all():
            raise ValueError("Every row needs a time.")
        return self

    def periods(self) -> list[tuple[float, float]]:
        """Start and end of each test period. All hold about the same number of rows, and one moment is never cut in two."""
        t = np.sort(self.time)
        cuts = [t[len(t) * i // (self.n_splits + 1)] for i in range(1, self.n_splits + 1)]
        edges = np.unique([*cuts, np.inf])
        return [(float(a), float(b)) for a, b in zip(edges[:-1], edges[1:])]

    def split(self, X: object = None, y: object = None, groups: np.ndarray | None = None) -> Iterator[Pair]:
        for _, train, test in self.folds(groups):
            yield train, test

    def folds(self, groups: np.ndarray) -> Iterator[tuple[int, np.ndarray, np.ndarray]]:
        """Like split, but it also tells which period a pair belongs to."""
        if self.time is None or groups is None:
            raise ValueError("Call .at(time) first, and give the groups.")
        t, (names, g) = self.time, np.unique(np.asarray(groups), return_inverse=True)
        part = deal(np.bincount(g, minlength=len(names)), self.parts, self.seed)[g]
        for k, (start, end) in enumerate(self.periods()):
            past = t < start - self.gap if self.gap else t < start
            if self.window is not None:
                past &= t >= start - self.gap - self.window
            now = (t >= start) & (t < end)
            if self.groups == "known":
                seen = np.zeros(len(names), bool)
                seen[g[past]] = True
                pairs = [(past, now & seen[g])]
            else:
                pairs = [(past & (part != p), now & (part == p)) for p in range(self.parts)]
            for train, test in pairs:
                if train.any() and test.any():
                    yield k, np.flatnonzero(train), np.flatnonzero(test)

    def get_n_splits(self, X: object = None, y: object = None, groups: np.ndarray | None = None) -> int:
        return sum(1 for _ in self.folds(groups))


def deal(sizes: np.ndarray, parts: int, seed: int = 0) -> np.ndarray:
    """Deal groups into parts of about the same number of rows: the largest first, always to the smallest part."""
    luck = np.random.default_rng(seed).random(len(sizes))
    out, load = np.zeros(len(sizes), int), np.zeros(parts)
    for i in np.lexsort((luck, -sizes)):
        p = int(load.argmin())
        out[i], load[p] = p, load[p] + sizes[i]
    return out


# The usual schemes, also by hand, to compare with ---------------------------------------------------


def shuffled(n: int, k: int, seed: int = 0) -> Iterator[tuple[int, np.ndarray, np.ndarray]]:
    """Standard K-fold: rows are dealt at random."""
    where = np.random.default_rng(seed).permutation(n) % k
    for i in range(k):
        yield i, np.flatnonzero(where != i), np.flatnonzero(where == i)


def blocks(time: np.ndarray, k: int) -> Iterator[tuple[int, np.ndarray, np.ndarray]]:
    """K-fold without shuffling: one piece of time is tested, everything before and after it is used to learn."""
    where = np.empty(len(time), int)
    where[np.argsort(time, kind="stable")] = np.arange(len(time)) * k // len(time)
    for i in range(k):
        yield i, np.flatnonzero(where != i), np.flatnonzero(where == i)


def grouped(groups: np.ndarray, k: int, seed: int = 0) -> Iterator[tuple[int, np.ndarray, np.ndarray]]:
    """Group K-fold: groups stay together, but time is ignored."""
    names, g = np.unique(groups, return_inverse=True)
    where = deal(np.bincount(g), min(k, len(names)), seed)[g]
    for i in range(min(k, len(names))):
        yield i, np.flatnonzero(where != i), np.flatnonzero(where == i)
