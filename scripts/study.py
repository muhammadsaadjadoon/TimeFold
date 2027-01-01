"""How often does each method tell the truth? Takes about five minutes and writes docs/study.json.

python scripts/study.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from make_cartridges import pumps  # noqa: E402

from timefold import lab  # noqa: E402
from timefold.data import read_table, with_time  # noqa: E402


def one(d: lab.Table, meets: str, gap: float = 0) -> dict:
    out = {"truth": lab.reality(d, meets), "meets": meets, "task": d.task, "methods": {}}
    for s in lab.SCHEMES:
        made = list(lab.folds(d, s, 5, gap, None, meets))
        out["methods"][s] = {"score": lab.guess(d, made)["score"], **lab.inspect(d, made, gap, meets)}
    return out


def load(cid: str) -> tuple[pd.DataFrame, lab.Setup]:
    i = json.loads((ROOT / "cartridges" / "index.json").read_text(encoding="utf-8"))[cid]
    f = ROOT / "cartridges" / i["file"]
    return with_time(read_table(f.name, f.read_bytes()), i["setup"]["time"]), lab.Setup(**i["setup"])


def main() -> None:
    start, out = time.time(), {}
    for cid in ("voices", "complaints", "pumps"):
        df, s = load(cid)
        d = lab.build(df, s)
        gap = 30 if cid == "complaints" else 0
        out[cid] = {m: one(d, m, gap) for m in ("new", "known")}
        out[cid].update(rows=len(df), open_rows=len(d.old), sealed_rows=len(d.new), groups=len(d.groups), names=lab.only_names(d))
        print(
            cid,
            {
                m: {k: round(v["score"], 3) for k, v in out[cid][m]["methods"].items()}
                | {"truth": round(out[cid][m]["truth"]["score"], 3)}
                for m in ("new", "known")
            },
            "only names",
            round(out[cid]["names"], 3),
        )
    df, s = load("complaints")
    out["bank_dates"] = []
    for end in ("2021-07-01", "2022-07-01", "2023-07-01", "2024-07-01", "2025-07-01", "2026-07-01"):
        d = lab.build(df[(df.date < end) & (df.date >= pd.Timestamp(end) - pd.DateOffset(years=3))], s)
        out["bank_dates"].append({"end": end, **one(d, "new", 30)})
    out["invented"] = []
    for seed in range(100, 130):
        d = pumps(seed)
        t = lab.build(d, lab.Setup("date", "pump", "wear", [c for c in d if c not in ("date", "pump", "wear")]))
        out["invented"].append(one(t, "new"))
    for k in ("bank_dates", "invented"):
        off = {m: [x["methods"][m]["score"] - x["truth"]["score"] for x in out[k]] for m in lab.SCHEMES}
        print(k, {m: (round(float(np.mean(v)), 3), round(float(np.mean(np.abs(v))), 3)) for m, v in off.items()})
    (ROOT / "docs" / "study.json").write_text(json.dumps(out, indent=1, default=float) + "\n", encoding="utf-8")
    print(f"{time.time() - start:.0f} seconds")


if __name__ == "__main__":
    main()
