"""The experiment behind the machine.

The newest fifth of the rows is sealed. Five schemes guess, from the older rows only, how well a model will do. Then
the seal is broken, and the same model meets the sealed rows. A good scheme is one whose guess was true.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

from .data import DataError, is_number, show
from .splitter import TimeFold, blocks, deal, grouped, shuffled

SEED, SEALED, MOST_ROWS, MOST_TEST = 7, 0.2, 12_000, 8_000
SCHEMES = {
    "shuffle": "Shuffled K-fold",
    "blocks": "Blocks of time",
    "groups": "Group K-fold",
    "forward": "Forward in time",
    "timefold": "TimeFold",
}
Fold = tuple[int, np.ndarray, np.ndarray]


@dataclass
class Setup:
    """What the user decided about the table."""

    time: str
    group: str
    target: str
    features: list[str]
    positive: str | None = None


@dataclass
class Table:
    """The rows in order of time. `old` are open, the rest is sealed."""

    task: str
    answer: str | None
    X: pd.DataFrame
    y: np.ndarray
    t: np.ndarray  # days, or the unit of the time column
    g: np.ndarray  # number of the group
    groups: list[str]
    dated: bool
    seal: float  # the first sealed moment
    old: np.ndarray = field(default_factory=lambda: np.empty(0, int))
    new: np.ndarray = field(default_factory=lambda: np.empty(0, int))
    notes: list[str] = field(default_factory=list)


def build(df: pd.DataFrame, s: Setup) -> Table:
    for c in (s.time, s.group, s.target, *s.features):
        if c not in df:
            raise DataError(f"The column '{c}' is not in this file.")
    if len({s.time, s.group, s.target}) < 3:
        raise DataError("Time, group and answer must be three different columns.")
    features = [c for c in dict.fromkeys(s.features) if c not in (s.target, s.time)]
    if not features:
        raise DataError("Choose at least one column to learn from.")
    notes, before = [], len(df)
    d = df.dropna(subset=[s.time, s.group, s.target])
    if len(d) < before:
        notes.append(f"{before - len(d):,} rows without time, group or answer were left out.")
    t = d[s.time]
    dated = pd.api.types.is_datetime64_any_dtype(t)
    if not dated and not is_number(t):
        raise DataError(f"'{s.time}' is not a date or a number.")
    moment = t.to_numpy("datetime64[s]").astype(float) / 86400 if dated else t.to_numpy(float)
    order = np.argsort(moment, kind="stable")
    d, moment = d.iloc[order], moment[order]
    if len(d) < 300:
        raise DataError("The machine needs at least 300 complete rows.")
    if moment[0] == moment[-1]:
        raise DataError("All rows have the same time.")
    goal, answer = d[s.target], None
    if s.positive is not None or goal.nunique() == 2:
        names = sorted(goal.unique(), key=str)
        answer = s.positive if s.positive is not None else _yes(names)
        y = np.array([show(v) == answer for v in goal], float)
        task = "binary"
        if min(y.sum(), len(y) - y.sum()) < 40:
            raise DataError(f"'{answer}' has too few rows on one side. At least 40 are needed.")
    elif is_number(goal):
        y, task = goal.to_numpy(float), "regression"
    else:
        raise DataError("The answer has several classes. Choose the one you are interested in.")
    g, names = pd.factorize(d[s.group].map(show))
    if len(names) < 6:
        raise DataError(f"'{s.group}' has only {len(names)} groups. At least 6 are needed.")
    if len(names) > 0.9 * len(d):
        raise DataError(f"'{s.group}' is different in almost every row, so nothing belongs together.")
    seal = float(moment[int(len(moment) * (1 - SEALED))])
    if seal == moment[0]:
        raise DataError("Too many rows share the first moment, so the future cannot be sealed.")
    old, new = np.flatnonzero(moment < seal), np.flatnonzero(moment >= seal)
    r = np.random.default_rng(SEED)
    for name, most in (("open", MOST_ROWS), ("sealed", MOST_TEST)):
        v = old if name == "open" else new
        if len(v) > most:
            v = np.sort(r.choice(v, most, replace=False))
            notes.append(f"A random {most:,} of the {name} rows are used, to keep the machine fast.")
        old, new = (v, new) if name == "open" else (old, v)
    X = d[features].reset_index(drop=True)
    return Table(task, answer, X, y, moment, g, [str(n) for n in names], dated, seal, old, new, notes)


def _yes(names: list) -> str:
    good = [n for n in names if show(n).lower() in {"1", "yes", "true", "y", "t", "positive"}]
    return show(good[0] if good else names[-1])


# One model, always the same ------------------------------------------------------------------------


class Model:
    """Boosted trees. Everything, also the list of known names, is learned from the training rows only."""

    def __init__(self, task: str) -> None:
        self.task = task

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> Model:
        self.names = {c: list(X[c].value_counts().index[:250]) for c in X if not is_number(X[c])}
        kind = HistGradientBoostingClassifier if self.task == "binary" else HistGradientBoostingRegressor
        self.only = float(y.mean()) if y.min() == y.max() else None
        if self.only is None:
            text = [c in self.names for c in X]
            self.model = kind(
                max_iter=120, learning_rate=0.08, max_leaf_nodes=24, min_samples_leaf=15, categorical_features=text,
                early_stopping=False, random_state=SEED,
            ).fit(self._numbers(X), y)  # fmt: skip
        return self

    def _numbers(self, X: pd.DataFrame) -> np.ndarray:
        out = np.empty((len(X), X.shape[1]))
        for j, c in enumerate(X):
            if c in self.names:
                out[:, j] = X[c].map({v: i for i, v in enumerate(self.names[c])}).to_numpy(float)
            else:
                out[:, j] = X[c].to_numpy(float)
        return out

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if self.only is not None:
            return np.full(len(X), self.only)
        Z = self._numbers(X)
        return self.model.predict_proba(Z)[:, 1] if self.task == "binary" else self.model.predict(Z)


def score(task: str, y: np.ndarray, p: np.ndarray) -> float:
    """AUC for yes or no, R² for numbers."""
    if task == "binary":
        n = y.sum()
        if n in (0, len(y)):
            return float("nan")
        return float((rankdata(p)[y == 1].sum() - n * (n + 1) / 2) / (n * (len(y) - n)))
    return float(1 - ((y - p) ** 2).sum() / max(((y - y.mean()) ** 2).sum(), 1e-12))


# Folds and what is wrong with them --------------------------------------------------------------------


def folds(d: Table, scheme: str, k: int, gap: float, window: float | None, meets: str) -> Iterator[Fold]:
    """Positions inside `d.old`. `meets` is what the model will meet later: 'known' or 'new' groups."""
    t, g = d.t[d.old], d.g[d.old]
    if scheme == "shuffle":
        return shuffled(len(t), k, SEED)
    if scheme == "blocks":
        return blocks(t, k)
    if scheme == "groups":
        return grouped(g, k, SEED)
    if scheme == "forward":
        return TimeFold(k, gap, window, "known").at(t).folds(g)
    if scheme == "timefold":
        return TimeFold(k, gap, window, meets, seed=SEED).at(t).folds(g)
    raise DataError("This scheme does not exist.")


def inspect(d: Table, made: list[Fold], gap: float, meets: str) -> dict:
    """Count by hand, for every test row, what its training rows should not have known."""
    t, g = d.t[d.old], d.g[d.old]
    tests = future = known = near = 0
    for _, train, test in made:
        last = t[train].max()
        newest = np.full(len(d.groups), -np.inf)
        np.maximum.at(newest, g[train], t[train])
        tests += len(test)
        future += int((t[test] < last).sum())
        known += int(np.isfinite(newest[g[test]]).sum())
        # Older training rows that are so close that their result was not in yet.
        v = np.sort(t[train])
        near += int((np.searchsorted(v, t[test], "left") > np.searchsorted(v, t[test] - gap, "left")).sum()) if gap else 0
    share = {k: v / max(tests, 1) for k, v in {"future": future, "known": known, "near": near}.items()}
    return {**share, "tests": tests, "valid": not (future or near or (meets == "new" and known))}


def reality(d: Table, meets: str) -> dict:
    """Break the seal: train once on all open rows, and answer the sealed ones.

    For new groups, the groups are dealt into five parts. Each part is answered by a model that never saw its groups.
    """
    old, new = d.old, d.new
    said = np.full(len(new), np.nan)
    if meets == "new":
        part = deal(np.bincount(d.g, minlength=len(d.groups)), 5, SEED)
        for p in range(5):
            a, b = old[part[d.g[old]] != p], part[d.g[new]] == p
            if len(a) and b.any():
                said[b] = Model(d.task).fit(d.X.iloc[a], d.y[a]).predict(d.X.iloc[new[b]])
    else:
        b = np.isin(d.g[new], np.unique(d.g[old]))
        if b.any():
            said[b] = Model(d.task).fit(d.X.iloc[old], d.y[old]).predict(d.X.iloc[new[b]])
    ok = ~np.isnan(said)
    if ok.sum() < 50:
        raise DataError("Too few sealed rows for this question. Turn the switch to the other side.")
    y, p, g = d.y[new][ok], said[ok], d.g[new][ok]
    low, high = spread(d.task, y, p, g)
    return {"score": score(d.task, y, p), "low": low, "high": high, "rows": int(ok.sum()), "groups": len(np.unique(g))}


def spread(task: str, y: np.ndarray, p: np.ndarray, g: np.ndarray, times: int = 200) -> tuple[float, float]:
    """95% range. Whole groups are drawn, because rows of one group are not independent."""
    r, names = np.random.default_rng(SEED), np.unique(g)
    rows = [np.flatnonzero(g == n) for n in names]
    out = []
    for _ in range(times):
        i = np.concatenate([rows[j] for j in r.integers(0, len(names), len(names))])
        out.append(score(task, y[i], p[i]))
    return float(np.nanquantile(out, 0.025)), float(np.nanquantile(out, 0.975))


def guess(d: Table, made: list[Fold], tick: Callable[[int], None] = lambda k: None) -> dict:
    """Cross-validate. The score of a period uses all its test rows together."""
    y, old = d.y[d.old], d.old
    said: dict[int, list] = {}
    for n, (k, train, test) in enumerate(made):
        p = Model(d.task).fit(d.X.iloc[old[train]], y[train]).predict(d.X.iloc[old[test]])
        said.setdefault(k, []).append((y[test], p))
        if n + 1 == len(made) or made[n + 1][0] != k:
            tick(k)
    each = {k: score(d.task, *(np.concatenate(v) for v in zip(*rows))) for k, rows in said.items()}
    return {"score": float(np.nanmean(list(each.values()))), "folds": {str(k): v for k, v in each.items()}}


def only_names(d: Table) -> float:
    """Shuffled K-fold for a model that may look at nothing but the name of the group and the time.

    It cannot understand anything, it can only remember. If it still gets a good score, the score is worth nothing.
    """
    blank = pd.DataFrame({"name": [d.groups[g] for g in d.g], "time": d.t})
    return guess(replace(d, X=blank), list(shuffled(len(d.old), 5, SEED)))["score"]
