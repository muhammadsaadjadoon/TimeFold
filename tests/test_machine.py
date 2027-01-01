import io
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.metrics import r2_score, roc_auc_score

from timefold import lab, server

sys.path.insert(0, str(server.ROOT / "scripts"))
from make_cartridges import pumps  # noqa: E402

H = {"X-TimeFold": "1"}


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path)


@pytest.fixture
def web():
    with TestClient(server.app, headers=H) as c:
        yield c


def finish(c, r):
    assert r.status_code == 202, r.text
    for _ in range(1200):
        v = c.get(f"/api/runs/{r.json()['run']}").json()
        if v["state"] != "running":
            return v
        time.sleep(0.05)
    raise AssertionError("the run did not finish")


def invented(seed):
    d = pumps(seed)
    return lab.build(d, lab.Setup("date", "pump", "wear", [c for c in d if c not in ("date", "pump", "wear")]))


def test_scores_match_scikit_learn():
    r = np.random.default_rng(0)
    y, p = r.integers(0, 2, 500).astype(float), r.normal(size=500).round(1)
    assert lab.score("binary", y, p) == pytest.approx(roc_auc_score(y, p))
    assert lab.score("regression", p, y) == pytest.approx(r2_score(p, y))


def test_sealed_rows_are_never_used_before_the_end():
    """Destroy every sealed answer. No guess may change."""
    d = invented(5)
    clean = {s: lab.guess(d, list(lab.folds(d, s, 3, 2, None, "new")))["score"] for s in lab.SCHEMES}
    d.y = d.y.copy()
    d.y[d.new] = -999
    for s, v in clean.items():
        assert lab.guess(d, list(lab.folds(d, s, 3, 2, None, "new")))["score"] == v
    assert d.t[d.old].max() < d.seal <= d.t[d.new].min()


def test_only_timefold_tells_the_truth():
    """Invented pumps with hidden pump and day effects. The truth is known, and each leak must show up."""
    off = {s: [] for s in lab.SCHEMES}
    for seed in range(4):
        d = invented(seed)
        real = lab.reality(d, "new")["score"]
        for s in lab.SCHEMES:
            off[s].append(lab.guess(d, list(lab.folds(d, s, 5, 0, None, "new")))["score"] - real)
    mean = {s: float(np.mean(v)) for s, v in off.items()}
    assert abs(mean["timefold"]) < 0.12
    assert mean["shuffle"] > 0.5 and mean["blocks"] > 0.25 and mean["groups"] > 0.2 and mean["forward"] > 0.2


def test_a_memory_gets_a_good_score_from_shuffled_folds():
    """The proof in one number: 42 patients, no voice at all, and shuffled K-fold is still delighted."""
    i, d = server.loaded("voices")
    assert lab.only_names(d) > 0.99 and lab.reality(d, "new")["score"] < 0


def test_inspection_counts():
    d = invented(5)
    see = {s: lab.inspect(d, list(lab.folds(d, s, 5, 3, None, "new")), 3, "new") for s in lab.SCHEMES}
    assert see["timefold"]["valid"] and not any(see["timefold"][k] for k in ("future", "known", "near"))
    assert see["shuffle"]["future"] > 0.95 and see["shuffle"]["known"] == 1
    assert see["blocks"]["future"] == pytest.approx(0.8, abs=0.02)
    assert see["groups"]["known"] == 0 and see["groups"]["future"] > 0.95
    assert see["forward"]["future"] == 0 and see["forward"]["known"] == 1 and not see["forward"]["valid"]
    assert lab.inspect(d, list(lab.folds(d, "forward", 5, 3, None, "known")), 3, "known")["valid"]


@pytest.mark.parametrize("cid", ["voices", "complaints", "pumps"])
def test_ready_cartridges(web, cid):
    f = web.get(f"/api/cartridges/{cid}/field").json()
    assert len(f["x"]) == len(f["y"]) and 0 < f["open"] < len(f["x"]) and 0.3 < f["seal"] < 1
    assert min(f["x"] + f["y"]) >= 0 and max(f["x"] + f["y"]) <= 1 and 3 <= len(f["ticks"]) <= 14
    for scheme in lab.SCHEMES:
        for meets in ("known", "new"):
            s = web.post(f"/api/cartridges/{cid}/split", json={"scheme": scheme, "meets": meets, "gap": f["gaps"][-1]}).json()
            bad = sum(p["bad"] for p in s["pairs"])
            assert all(len(p["dots"]) == f["open"] for p in s["pairs"])
            assert (bad == 0) == s["audit"]["valid"], (scheme, meets)


def test_run_and_print(web):
    v = finish(web, web.post("/api/cartridges/pumps/run", json={"scheme": "timefold", "folds": 3, "gap": 2}))
    assert v["state"] == "done" and len(v["done"]) == 3 and v["results"][0]["word"] == "TRUE"
    assert "THE FUTURE SAID" in v["tape"] and max(map(len, v["tape"].split("\n"))) <= 38
    v = finish(web, web.post("/api/cartridges/pumps/run?every=true", json={"scheme": "timefold", "folds": 3}))
    words = {r["scheme"]: r["word"] for r in v["results"]}
    assert words["timefold"] == "TRUE" and words["shuffle"] == "TOO GOOD" and max(map(len, v["tape"].split("\n"))) <= 38


def test_own_file(web, tmp_path):
    r = np.random.default_rng(1)
    n = 900
    d = pd.DataFrame(
        {
            "visit": pd.date_range("2025-01-01", periods=n, freq="6h").strftime("%d %b %Y"),
            "customer_id": r.integers(1, 30, n),
            "x": r.normal(size=n),
            "color": r.choice(["red", "blue", None], n),
        }
    )
    d["kind"] = np.where(d.x + r.normal(size=n) > 0.6, "A", np.where(r.random(n) < 0.5, "B", "C"))
    c = web.post("/api/cartridges", files={"file": ("../../my visits.csv", io.BytesIO(d.to_csv(index=False).encode()))}).json()
    assert c["name"] == "MY VISITS" and (c["time"], c["group"]) == ("visit", "customer_id")
    assert web.get(f"/api/cartridges/{c['id']}/field").status_code == 409
    roles = {"time": "visit", "group": "customer_id", "target": "kind", "features": ["x", "color"]}
    assert "several classes" in web.post(f"/api/cartridges/{c['id']}/roles", json=roles).json()["detail"]
    assert web.post(f"/api/cartridges/{c['id']}/roles", json={**roles, "positive": "A"}).status_code == 200
    v = finish(web, web.post(f"/api/cartridges/{c['id']}/run", json={"scheme": "timefold", "folds": 4, "gap": 7}))
    assert v["results"][0]["audit"]["valid"] and v["results"][0]["guess"]["score"] > 0.6
    # The Python file makes the same folds.
    (tmp_path / "timefold_cv.py").write_text(
        web.get(f"/api/cartridges/{c['id']}/timefold_cv.py?folds=4&gap=7").text, encoding="utf-8"
    )
    d.to_csv(tmp_path / "t.csv", index=False)
    out = subprocess.run([sys.executable, "timefold_cv.py", "t.csv"], check=False, cwd=tmp_path, capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.count("period") == 12, out.stderr
    assert web.delete(f"/api/cartridges/{c['id']}").status_code == 204
    assert [x["id"] for x in web.get("/api/cartridges").json()] == ["voices", "complaints", "pumps"]


def test_problems_are_explained(web):
    assert web.post("/api/cartridges", files={"file": ("a.csv", io.BytesIO(b"a,b\n1,2\n"))}).status_code == 422
    assert web.delete("/api/cartridges/pumps").status_code == 403
    for cid in ("nope", "..%2f..", "0" * 12):
        assert web.get(f"/api/cartridges/{cid}/field").status_code == 404
    r = web.post("/api/cartridges/pumps/split", json={"scheme": "timefold", "gap": 9999})
    assert r.status_code == 422 and "smaller gap" in r.json()["detail"]
    assert web.post("/api/cartridges/pumps/split", json={"scheme": "timefold", "folds": 99}).status_code == 422


def test_other_websites_are_locked_out(web):
    with TestClient(server.app) as other:
        assert other.post("/api/cartridges/pumps/run", json={"scheme": "shuffle"}).status_code == 403
        assert other.delete("/api/cartridges/pumps").status_code == 403
    assert web.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
