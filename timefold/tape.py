"""What the printer writes, and the Python file it gives away."""

from __future__ import annotations

import textwrap
from datetime import datetime
from pathlib import Path

from .lab import SCHEMES, Setup

WIDE = 38
RULE = "-" * WIDE


def line(left: str, right: str = "") -> str:
    return f"{left[: WIDE - len(right) - 1]:<{WIDE - len(right)}}{right}"


def wrap(text: str) -> list[str]:
    return textwrap.wrap(text, WIDE)


def num(v: float, sign: bool = False) -> str:
    return f"{v:+.3f}" if sign else f"{v:.3f}"


def unit(task: str) -> str:
    return "AUC" if task == "binary" else "R2"


def judge(gap: float, valid: bool, truth: dict, guess: float, task: str) -> str:
    """One word for how true the guess was."""
    close = 0.02 if task == "binary" else 0.1
    if truth["low"] <= guess <= truth["high"] or abs(gap) <= close:
        return "TRUE" if valid else "TRUE BY LUCK"
    return "TOO GOOD" if gap > 0 else "TOO STRICT"


def settings(run: dict) -> list[str]:
    out = [line("METHOD", SCHEMES[run["scheme"]].upper()), line("FOLDS", str(run["folds"]))]
    if run["scheme"] in ("forward", "timefold"):
        out += [line("GAP", f"{run['gap']:g} {run['unit_time']}" if run["gap"] else "NONE")]
        out += [line("LOOKS BACK", "TO THE START" if run["window"] is None else f"{run['window']:g} {run['unit_time']}")]
    return [*out, line("WILL MEET", "NEW GROUPS" if run["meets"] == "new" else "KNOWN GROUPS")]


def receipt(name: str, run: dict) -> str:
    """The result of one run, 38 characters wide."""
    u, a, truth = unit(run["task"]), run["audit"], run["truth"]
    gap = run["guess"]["score"] - truth["score"]
    faults = []
    if a["future"]:
        faults += wrap(f"{a['future']:.0%} of the test rows had training rows from their own future.")
    if run["meets"] == "new" and a["known"]:
        faults += wrap(f"{a['known']:.0%} of the test rows came from groups the model already knew.")
    if a["near"] and not a["future"]:
        faults += wrap(f"{a['near']:.0%} of the test rows had training rows inside the gap.")
    return "\n".join(
        [
            "TIMEFOLD".center(WIDE).rstrip(),
            name.center(WIDE).rstrip(),
            datetime.now().strftime("%d.%m.%Y  %H:%M").center(WIDE).rstrip(),
            RULE,
            *settings(run),
            RULE,
            *[line(f"TEST {int(k) + 1}", num(v)) for k, v in run["guess"]["folds"].items()],
            RULE,
            line("THE TEST SAYS", f"{num(run['guess']['score'])} {u}"),
            line("THE FUTURE SAID", f"{num(truth['score'])} {u}"),
            line("  95% RANGE", f"{num(truth['low'])} TO {num(truth['high'])}"),
            line("DIFFERENCE", num(gap, True)),
            RULE,
            f"*** {judge(gap, a['valid'], truth, run['guess']['score'], run['task'])} ***".center(WIDE).rstrip(),
            *(faults or wrap("No training row knew anything it should not know.")),
            "",
        ]
    )


def table(name: str, runs: list[dict], names: float) -> str:
    """All five methods on one strip."""
    r = runs[0]
    truth = r["truth"]
    rows = [
        line(
            SCHEMES[x["scheme"]],
            f"{num(x['guess']['score'])} {num(x['guess']['score'] - truth['score'], True):>7} "
            + ("OK" if x["audit"]["valid"] else "--"),
        )
        for x in runs
    ]
    best = min(runs, key=lambda x: abs(x["guess"]["score"] - truth["score"]))
    return "\n".join(
        [
            "TIMEFOLD".center(WIDE).rstrip(),
            f"{name}, ALL METHODS".center(WIDE).rstrip(),
            datetime.now().strftime("%d.%m.%Y  %H:%M").center(WIDE).rstrip(),
            RULE,
            line("WILL MEET", "NEW GROUPS" if r["meets"] == "new" else "KNOWN GROUPS"),
            line("THE FUTURE SAID", f"{num(truth['score'])} {unit(r['task'])}"),
            line("  95% RANGE", f"{num(truth['low'])} TO {num(truth['high'])}"),
            RULE,
            line("METHOD", "SAYS    DIFF  VALID"),
            *rows,
            RULE,
            line("CLOSEST", SCHEMES[best["scheme"]].upper()),
            RULE,
            line("SHUFFLED, NAME AND TIME ONLY", num(names)),
            *wrap("A model that sees only the group and the time can remember, but not understand."),
            RULE,
            *wrap("VALID means: no training row knew its test rows' future or, for new groups, the group itself."),
            "",
        ]
    )


USE = '''

# Your table -----------------------------------------------------------------------------------------

TIME, GROUP, TARGET = {time!r}, {group!r}, {target!r}
FEATURES = {features}


def make_cv(table):
    """The same rules as in the machine, for all rows of the table. `table` is a pandas DataFrame."""
    time = table[TIME]{dates}
    return TimeFold(n_splits={k}, gap={gap}, window={window}, groups={meets!r}, seed=7).at(time.to_numpy())


if __name__ == "__main__":
    import sys

    import pandas as pd

    if len(sys.argv) != 2:
        sys.exit("Usage: python {file} your_table.csv")
    name = sys.argv[1]
    table = pd.read_parquet(name) if name.endswith(".parquet") else pd.read_csv(name)
    table = table.dropna(subset=[TIME, GROUP, TARGET])
    for period, train, test in make_cv(table).folds(table[GROUP].astype(str).to_numpy()):
        when = table[TIME]
        print(
            f"period {{period + 1}}: learn from {{len(train):,}} rows until {{when.iloc[train].max()}}, "
            f"test on {{len(test):,}} rows from {{when.iloc[test].min()}} on"
        )

# With scikit-learn:
#   from sklearn.model_selection import cross_val_score
#   cross_val_score(model, table[FEATURES], table[TARGET], groups=table[GROUP].astype(str), cv=make_cv(table))
'''


def python_file(setup: Setup, dated: bool, k: int, gap: float, window: float | None, meets: str) -> str:
    code = (Path(__file__).parent / "splitter.py").read_text(encoding="utf-8")
    use = USE.format(
        time=setup.time, group=setup.group, target=setup.target, features=setup.features, k=k, gap=gap, window=window,
        meets=meets, file="timefold_cv.py", dates=".pipe(__import__(\"pandas\").to_datetime, format=\"mixed\")" if dated else "",
    )  # fmt: skip
    return code + use
