"""The machine's inside: cartridges, folds, runs and the printer. Everything stays in files on this computer."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, lab, tape
from .data import DataError, guess_columns, read_table, with_time

ROOT = Path(__file__).resolve().parents[1]
STATIC, READY = Path(__file__).parent / "static", ROOT / "cartridges"
STORE = Path(os.getenv("TIMEFOLD_STORAGE", ROOT / "storage"))
MOST_MB, DOTS = 100, 3600
STORE.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="TimeFold", version=__version__)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


def own_page(x_timefold: Annotated[str | None, Header()] = None) -> None:
    """Other websites cannot send this header, so they cannot use the machine."""
    if x_timefold != "1":
        raise HTTPException(403, "This request did not come from the machine.")


Own = Depends(own_page)


@app.exception_handler(DataError)
def data_error(_: Request, e: DataError) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, 422)


# Cartridges ------------------------------------------------------------------------------------------


def info(cid: str) -> dict:
    ready = json.loads((READY / "index.json").read_text(encoding="utf-8"))
    if cid in ready:
        return {"id": cid, "ready": True, **ready[cid], "path": READY / ready[cid]["file"]}
    f = STORE / cid / "info.json"
    if not re.fullmatch(r"[0-9a-f]{12}", cid) or not f.exists():
        raise HTTPException(404, "This cartridge does not exist.")
    return {"id": cid, "ready": False, **json.loads(f.read_text(encoding="utf-8")), "path": STORE / cid / "rows.parquet"}


def public(i: dict) -> dict:
    return {k: i.get(k) for k in ("id", "ready", "name", "about", "source", "rows", "setup", "unit")}


@lru_cache(maxsize=3)
def table(cid: str, changed: float) -> lab.Table:
    i = info(cid)
    s = lab.Setup(**i["setup"])
    df = read_table(i["path"].name, i["path"].read_bytes())
    return lab.build(with_time(df, s.time), s)


def loaded(cid: str) -> tuple[dict, lab.Table]:
    i = info(cid)
    if not i.get("setup"):
        raise HTTPException(409, "Tell the machine first which column is which.")
    stamp = i["path"] if i["ready"] else STORE / cid / "info.json"
    return i, table(cid, stamp.stat().st_mtime)


@app.get("/api/cartridges")
def cartridges() -> list[dict]:
    ready = list(json.loads((READY / "index.json").read_text(encoding="utf-8")))
    mine = sorted((f.parent for f in STORE.glob("*/info.json")), key=lambda f: (f / "rows.parquet").stat().st_mtime)
    return [public(info(c)) for c in [*ready, *(f.name for f in mine)]]


@app.post("/api/cartridges", status_code=201, dependencies=[Own])
def burn(file: Annotated[UploadFile, File()]) -> dict:
    """A file becomes a cartridge. Afterwards the user says which column is which."""
    raw = file.file.read(MOST_MB * 1024 * 1024 + 1)
    if len(raw) > MOST_MB * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {MOST_MB} MB.")
    name = Path((file.filename or "table.csv").replace("\\", "/")).name
    df = read_table(name, raw)
    cid = secrets.token_hex(6)
    (STORE / cid).mkdir()
    df.to_parquet(STORE / cid / "rows.parquet", index=False)
    i = {
        "name": re.sub(r"[_\s]+", " ", Path(name).stem).strip().upper()[:14] or "MY TABLE",
        "about": name[:80],
        "source": "Your file",
        "rows": len(df),
        "setup": None,
        "unit": "groups",
    }
    _write(cid, i)
    return {**public({"id": cid, "ready": False, **i}), **guess_columns(df)}


def _write(cid: str, i: dict) -> None:
    (STORE / cid / "info.json").write_text(json.dumps(i), encoding="utf-8")


class Roles(BaseModel):
    time: str
    group: str
    target: str
    positive: str | None = None
    features: Annotated[list[str], Field(min_length=1, max_length=100)]


@app.get("/api/cartridges/{cid}/columns")
def columns(cid: str) -> dict:
    i = info(cid)
    return {**public(i), **guess_columns(read_table(i["path"].name, i["path"].read_bytes()))}


@app.post("/api/cartridges/{cid}/roles", dependencies=[Own])
def roles(cid: str, body: Roles) -> dict:
    i = info(cid)
    if i["ready"]:
        raise HTTPException(403, "The three cartridges of the machine cannot be changed.")
    df = read_table("rows.parquet", i["path"].read_bytes())
    setup = body.model_dump()
    lab.build(with_time(df, body.time), lab.Setup(**setup))  # says what is wrong, before anything is saved
    _write(cid, {**{k: i[k] for k in ("name", "about", "source", "rows", "unit")}, "setup": setup})
    return public(info(cid))


@app.delete("/api/cartridges/{cid}", status_code=204, dependencies=[Own])
def throw_away(cid: str) -> None:
    if info(cid)["ready"]:
        raise HTTPException(403, "The three cartridges of the machine cannot be deleted.")
    shutil.rmtree(STORE / cid)


# The screen ---------------------------------------------------------------------------------------------


def dots(d: lab.Table) -> tuple[np.ndarray, np.ndarray]:
    """A fair sample of the rows to draw: positions inside `old`, and inside `new`."""
    r, n = np.random.default_rng(1), len(d.old) + len(d.new)
    a = min(len(d.old), round(DOTS * len(d.old) / n))
    b = min(len(d.new), DOTS - a)
    return np.sort(r.choice(len(d.old), a, replace=False)), np.sort(r.choice(len(d.new), b, replace=False))


@app.get("/api/cartridges/{cid}/field")
def field(cid: str) -> dict:
    """All rows on one plane: time to the right, groups from top to bottom. Each group has a band of its own."""
    i, d = loaded(cid)
    used = np.concatenate([d.old, d.new])
    size = np.bincount(d.g[used], minlength=len(d.groups))
    order = np.argsort(-size, kind="stable")
    high = np.sqrt(size[order])
    top = np.concatenate([[0], np.cumsum(high)]) / high.sum()
    start, tall = np.empty(len(order)), np.empty(len(order))
    start[order], tall[order] = top[:-1], np.diff(top)
    a, b = dots(d)
    rows = np.concatenate([d.old[a], d.new[b]])
    first, last = float(d.t[used].min()), float(d.t[used].max())
    jitter = np.random.default_rng(2).random(len(rows)) * 0.8 + 0.1
    x = (d.t[rows] - first) / (last - first)
    y = start[d.g[rows]] + tall[d.g[rows]] * jitter
    span = float(d.t[d.old].max() - d.t[d.old].min())
    return {
        **public(i),
        "x": x.round(4).tolist(),
        "y": y.round(4).tolist(),
        "open": len(a),
        "seal": (d.seal - first) / (last - first),
        "ticks": ticks(d, first, last),
        "bands": [[d.groups[g], float(start[g] + tall[g] / 2), float(tall[g])] for g in order[:60] if size[g]],
        "groups": int((size > 0).sum()),
        "used": [len(d.old), len(d.new)],
        "task": d.task,
        "answer": d.answer,
        "unit_time": unit_of(i, d),
        "gaps": gaps(span, d.dated),
        "windows": [None, *(float(f"{span * f:.2g}") for f in (0.5, 0.3, 0.15))],
        "notes": d.notes,
    }


def unit_of(i: dict, d: lab.Table) -> str:
    """How the time of this table is counted."""
    name = i["setup"]["time"].upper()
    return "DAYS" if d.dated or name in ("DAY", "DAYS") else "UNITS" if len(name) > 8 else name


def gaps(span: float, dated: bool) -> list[float]:
    """Useful stops for the gap knob: nothing, up to an eighth of the open time."""
    if dated:
        nice = [0, 1, 2, 3, 5, 7, 10, 14, 21, 30, 45, 60, 90, 120, 180, 270, 365]
        fit = [float(v) for v in nice if v <= span / 8]
        return [fit[round(i)] for i in np.linspace(0, len(fit) - 1, min(7, len(fit)))]
    steps = [span * f for f in (0, 0.01, 0.02, 0.04, 0.06, 0.09, 0.12)]
    return sorted({float(round(v)) if span > 60 else float(f"{v:.2g}") for v in steps})


def ticks(d: lab.Table, first: float, last: float) -> list[list]:
    """Round dates, or round numbers, along the time axis."""
    if not d.dated:
        v = np.linspace(first, last, 7)[1:-1]
        digits = 0 if last - first > 20 else 2
        return [[round(float((k - first) / (last - first)), 4), f"{k:.{digits}f}"] for k in np.round(v, digits)]
    day = pd.Timedelta(1, "D")
    a, b = pd.Timestamp(0) + first * day, pd.Timestamp(0) + last * day
    for rule, text, most in (
        ("D", "%d %b", 8),
        ("W-MON", "%d %b", 9),
        ("MS", "%b %y", 10),
        ("QS", "%b %y", 9),
        ("YS", "%Y", 14),
        ("5YS", "%Y", 14),
        ("25YS", "%Y", 40),
    ):
        v = pd.date_range(a.ceil("D"), b, freq=rule)
        if len(v) <= most:
            break
    style = text
    return [[round((t - a) / (b - a), 4), t.strftime(style).upper()] for t in v]


class Knobs(BaseModel):
    """Where the knobs stand."""

    scheme: Literal["shuffle", "blocks", "groups", "forward", "timefold"]
    folds: Annotated[int, Field(ge=2, le=8)] = 5
    gap: Annotated[float, Field(ge=0)] = 0
    window: Annotated[float | None, Field(gt=0)] = None
    meets: Literal["known", "new"] = "new"


def made(d: lab.Table, k: Knobs, scheme: str | None = None) -> list[lab.Fold]:
    out = list(lab.folds(d, scheme or k.scheme, k.folds, k.gap, k.window, k.meets))
    if len({f[0] for f in out}) < 2:
        raise DataError("With these knobs there is nothing left to learn from. Use a smaller gap or a longer look back.")
    return out


@app.post("/api/cartridges/{cid}/split", dependencies=[Own])
def split(cid: str, k: Knobs) -> dict:
    """What every dot does in every fold: 0 rests, 1 teaches, 2 is the test, 3 teaches but knows too much."""
    _, d = loaded(cid)
    folds, (a, _) = made(d, k), dots(d)
    t, g, out = d.t[d.old], d.g[d.old], []
    for period, train, test in folds:
        role = np.zeros(len(d.old), int)
        role[train], role[test] = 1, 2
        bad = t[train] > t[test].min() - k.gap if k.gap else t[train] > t[test].min()
        if k.meets == "new":
            bad = bad | np.isin(g[train], np.unique(g[test]))
        role[train[bad]] = 3
        out.append(
            {"period": period, "dots": "".join(map(str, role[a])), "train": len(train), "test": len(test), "bad": int(bad.sum())}
        )
    return {"pairs": out, "audit": lab.inspect(d, folds, k.gap, k.meets)}


# Runs --------------------------------------------------------------------------------------------------------


work = ThreadPoolExecutor(1, thread_name_prefix="run")
runs: dict[str, dict] = {}
lock = threading.Lock()


@lru_cache(maxsize=12)
def truth(cid: str, changed: float, meets: str) -> dict:
    return lab.reality(table(cid, changed), meets)


@app.post("/api/cartridges/{cid}/run", status_code=202, dependencies=[Own])
def run(cid: str, k: Knobs, every: bool = False) -> dict:
    """Pull the lever. With `every`, all five methods run with the same knobs."""
    i, d = loaded(cid)
    stamp = (i["path"] if i["ready"] else STORE / cid / "info.json").stat().st_mtime
    plan = [(s, made(d, k, s)) for s in (lab.SCHEMES if every else [k.scheme])]
    rid = secrets.token_hex(6)
    with lock:
        for old in [r for r, v in runs.items() if time.time() - v["born"] > 1800]:
            del runs[old]
        runs[rid] = {"state": "running", "done": [], "total": sum(len({f[0] for f in p}) for _, p in plan), "born": time.time()}
    work.submit(_run, rid, i, d, k, plan, stamp)
    return {"run": rid}


def _run(rid: str, i: dict, d: lab.Table, k: Knobs, plan: list, stamp: float) -> None:
    me = runs[rid]
    try:
        out = []
        unit = unit_of(i, d)
        for scheme, folds in plan:
            guess = lab.guess(d, folds, lambda p, s=scheme: me["done"].append([s, p]))
            out.append(
                {
                    **k.model_dump(),
                    "scheme": scheme,
                    "guess": guess,
                    "audit": lab.inspect(d, folds, k.gap, k.meets),
                    "task": d.task,
                    "unit_time": unit,
                }
            )
        me["step"] = "seal"
        real = truth(i["id"], stamp, k.meets)
        for o in out:
            o["truth"] = real
            o["word"] = tape.judge(o["guess"]["score"] - real["score"], o["audit"]["valid"], real, o["guess"]["score"], d.task)
        text = tape.table(i["name"], out, lab.only_names(d)) if len(out) > 1 else tape.receipt(i["name"], out[0])
        me.update(state="done", results=out, tape=text)
    except DataError as e:
        me.update(state="failed", why=str(e))
    except Exception:
        me.update(state="failed", why="The run stopped. Try other knobs, or look at the terminal window.")
        raise


@app.get("/api/runs/{rid}")
def progress(rid: str) -> dict:
    if rid not in runs:
        raise HTTPException(404, "This run is gone. Pull the lever again.")
    return {a: b for a, b in runs[rid].items() if a != "born"}


@app.get("/api/cartridges/{cid}/timefold_cv.py")
def python_file(
    cid: str, folds: int = 5, gap: float = 0, window: float | None = None, meets: Literal["known", "new"] = "new"
) -> PlainTextResponse:
    i, d = loaded(cid)
    k = Knobs(scheme="timefold", folds=folds, gap=gap, window=window, meets=meets)
    text = tape.python_file(lab.Setup(**i["setup"]), d.dated, k.folds, k.gap, k.window, k.meets)
    return PlainTextResponse(
        text, media_type="text/x-python; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="timefold_cv.py"'}
    )


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/")
def machine() -> FileResponse:
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=STATIC), name="static")
