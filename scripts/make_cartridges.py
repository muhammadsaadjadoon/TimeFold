"""Create the three cartridges that come with the machine.

python scripts/make_cartridges.py parkinsons_updrs.data complaints.parquet

parkinsons_updrs.data: https://archive.ics.uci.edu/dataset/189/parkinsons+telemonitoring (CC BY 4.0)
complaints.parquet:    the BankPulse dataset, made from the CFPB Consumer Complaint Database
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "cartridges"
BANK = {
    "date_received": "date",
    "company": "company",
    "product_group": "product",
    "issue": "issue",
    "submitted_via": "submitted_via",
    "state": "state",
    "days_to_route": "days_to_route",
    "company_complaints_30d": "company_complaints_30d",
    "company_hist_untimely_rate": "company_late_rate",
    "company_hist_relief_rate": "company_payout_rate",
    "is_older_american": "older_customer",
    "target_monetary_relief": "got_money_back",
}


def pumps(seed: int = 5, n: int = 70, days: int = 160) -> pd.DataFrame:
    """Invented pumps. Two things make the rows depend on each other, and both are known exactly:

    every pump has its own hidden level of wear, and every day has its own hidden disturbance that hits all pumps.
    The sensors only show a part of the truth. A model that saw the same pump or the same day before seems to know more.
    """
    r = np.random.default_rng(seed)
    own, day = r.normal(0, 2.6, n), np.zeros(days)
    for i in range(1, days):
        day[i] = 0.5 * day[i - 1] + r.normal(0, 2.0)
    plant, power = r.normal(21, 3, days), r.normal(50, 6, days)
    serial, flow = r.normal(100, 12, n), r.normal(40, 5, n)
    rows = []
    for p in range(n):
        on = r.random(days) < 0.62
        k = on.sum()
        load = r.normal(60, 15, k)
        hum = r.normal(0, 1, k)
        rows.append(
            pd.DataFrame(
                {
                    "date": pd.Timestamp("2026-03-01") + pd.to_timedelta(np.flatnonzero(on), unit="D"),
                    "pump": f"P{p + 1:02d}",
                    "load_pct": load.round(1),
                    "vibration": (2 + 0.02 * load + 0.5 * hum).round(3),
                    "calibration": (serial[p] + r.normal(0, 0.05, k)).round(2),
                    "pipe_flow": (flow[p] + r.normal(0, 0.05, k)).round(2),
                    "plant_temperature": plant[on].round(2),
                    "power_use": power[on].round(2),
                    "wear": (30 + 0.16 * load + 2.2 * hum + own[p] + day[on] + r.normal(0, 1, k)).round(2),
                }
            )
        )
    return pd.concat(rows).sort_values(["date", "pump"]).reset_index(drop=True)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    v = pd.read_csv(sys.argv[1])
    v = v[v.test_time >= 0].rename(columns={"subject#": "patient", "motor_UPDRS": "symptom_score", "test_time": "day"})
    v.columns = [c.lower().replace("(%)", "_pct").replace("(abs)", "_abs").replace("(db)", "_db").replace(":", "_") for c in v]
    v = v.drop(columns="total_updrs")
    v["patient"] = v.patient.map(lambda p: f"Patient {p:02d}")
    v.sort_values(["day", "patient"]).to_csv(OUT / "voices.csv", index=False)
    pumps().to_csv(OUT / "pumps.csv", index=False)
    b = pd.read_parquet(sys.argv[2])[list(BANK)].rename(columns=BANK)
    for c in ("older_customer", "got_money_back"):
        b[c] = b[c].astype(int).map({1: "Yes", 0: "No"}).astype("category")
    b.to_parquet(OUT / "complaints.parquet", compression="zstd", index=False)
    info = {
        "voices": {
            "name": "VOICES",
            "about": "How strong are the symptoms? 42 people with Parkinson's, recorded at home",
            "source": "A. Tsanas and M. Little, UCI, CC BY 4.0",
            "file": "voices.csv",
            "setup": {"time": "day", "group": "patient", "target": "symptom_score", "positive": None},
            "unit": "patients",
        },
        "complaints": {
            "name": "BANK",
            "about": "Who gets money back? 150,000 real complaints",
            "source": "US Consumer Financial Protection Bureau",
            "file": "complaints.parquet",
            "setup": {"time": "date", "group": "company", "target": "got_money_back", "positive": None},
            "unit": "companies",
        },
        "pumps": {
            "name": "PUMPS",
            "about": "How worn is the pump? Invented, so the truth is known",
            "source": "Invented by scripts/make_cartridges.py",
            "file": "pumps.csv",
            "setup": {"time": "date", "group": "pump", "target": "wear", "positive": None},
            "unit": "pumps",
        },
    }
    for k, i in info.items():
        f = OUT / i["file"]
        d = pd.read_parquet(f) if f.suffix == ".parquet" else pd.read_csv(f)
        i["setup"]["features"] = [c for c in d if c not in (i["setup"]["time"], i["setup"]["target"], i["setup"]["group"])]
        i["rows"] = len(d)
        print(k, d.shape, f"{f.stat().st_size / 1e6:.1f} MB", i["setup"]["features"])
    info["complaints"]["setup"]["features"].insert(0, "company")
    (OUT / "index.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
