"""The rules of the splitter, checked row by row and without trusting the splitter itself."""

import numpy as np
import pytest
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold, KFold, cross_val_score

from timefold.splitter import TimeFold, blocks, deal, grouped, shuffled


@pytest.fixture(params=range(6))
def rows(request):
    """Messy tables: very different group sizes, many rows at the same moment, groups that come and go."""
    r = np.random.default_rng(request.param)
    n = int(r.integers(400, 1500))
    g = np.minimum(r.geometric(0.06, n), 60)
    t = np.round(np.sort(r.gamma(2, 30, n)), int(r.integers(0, 2)))
    return t, g, r.permutation(n)


@pytest.mark.parametrize("gap", [0, 7.5])
@pytest.mark.parametrize("window", [None, 40])
def test_rules_for_new_groups(rows, gap, window):
    t, g, mix = rows
    t, g = t[mix], g[mix]  # the order of the rows must not matter
    seen = np.zeros(len(t), int)
    for _, train, test in TimeFold(5, gap, window, "new").at(t).folds(g):
        assert all(t[a] + gap < t[test].min() + 1e-9 or (gap == 0 and t[a] < t[test].min()) for a in train)
        assert not set(g[train]) & set(g[test])
        if window:
            assert t[test].min() - t[train].min() <= window + gap + (t.max() - t.min()) / 5
        seen[test] += 1
    assert seen.max() == 1  # no row is tested twice


def test_rules_for_known_groups(rows):
    t, g, _ = rows
    for _, train, test in TimeFold(4, 3, None, "known").at(t).folds(g):
        assert t[train].max() < t[test].min() - 3
        assert set(g[test]) <= set(g[train])


def test_every_later_row_is_tested_once(rows):
    """With new groups and no gap, each row after the first period is a test row exactly once, if anything can teach it."""
    t, g, _ = rows
    cv = TimeFold(5, groups="new").at(t)
    tested = np.concatenate([b for _, _, b in cv.folds(g)])
    assert sorted(tested) == list(np.flatnonzero(t >= cv.periods()[0][0]))


def test_one_moment_is_never_cut():
    t = np.repeat(np.arange(12.0), 50)
    for _, train, test in TimeFold(5).at(t).folds(np.tile(np.arange(50), 12)):
        assert not set(t[train]) & set(t[test])


def test_dates_are_days():
    day = np.datetime64("2026-01-01") + np.arange(300)
    cv = TimeFold(3, gap=10, groups="known").at(day)
    for train, test in cv.split(groups=np.arange(300) % 7):
        assert (day[test].min() - day[train].max()).astype(int) == 11


def test_usual_schemes_cover_everything(rows):
    t, g, _ = rows
    for scheme in (shuffled(len(t), 5), blocks(t, 5), grouped(g, 5)):
        made = list(scheme)
        assert sorted(np.concatenate([b for _, _, b in made])) == list(range(len(t)))
        assert all(len(a) + len(b) == len(t) and not set(a) & set(b) for _, a, b in made)
    for _, a, b in grouped(g, 5):
        assert not set(g[a]) & set(g[b])


def test_same_balance_as_scikit_learn(rows):
    _, g, _ = rows
    ours = sorted(len(b) for _, _, b in grouped(g, 5))
    theirs = sorted(len(b) for _, b in GroupKFold(5).split(g, groups=g))
    assert ours == theirs
    assert sorted(len(b) for _, _, b in shuffled(len(g), 5)) == sorted(len(b) for _, b in KFold(5).split(g))


def test_deal_is_fair():
    part = deal(np.array([50, 30, 30, 20, 10, 10]), 3)
    load = np.bincount(part, [50, 30, 30, 20, 10, 10])
    assert load.max() - load.min() <= 10


def test_works_inside_scikit_learn():
    r = np.random.default_rng(0)
    X, g, t = r.normal(size=(600, 3)), r.integers(0, 20, 600), np.sort(r.random(600))
    cv = TimeFold(4).at(t)
    s = cross_val_score(LinearRegression(), X, X @ [1, 2, 3], groups=g, cv=cv)
    assert len(s) == cv.get_n_splits(groups=g) == 12 and s.min() > 0.99


@pytest.mark.parametrize("bad", [{"n_splits": 1}, {"gap": -1}, {"window": 0}, {"groups": "both"}])
def test_wrong_knobs(bad):
    with pytest.raises(ValueError):
        TimeFold(**bad)
