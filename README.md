<div align="center">

<img src="timefold/static/logo.svg" alt="TimeFold logo" width="110">

# TimeFold

### Is your test score true?

**A machine that tests machine learning models on rows that belong to groups and come in an order of time. Put in a table, turn the knobs, and see if the test told the truth.**

[![CI](https://github.com/muhammadsaadjadoon/TimeFold/actions/workflows/ci.yml/badge.svg)](https://github.com/muhammadsaadjadoon/TimeFold/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-Splitter-013243?style=flat-square&logo=numpy&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-Compatible-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Server-009688?style=flat-square&logo=fastapi&logoColor=white)

<img src="docs/screenshots/readme-feature.png" alt="TimeFold: is your test score true?" width="100%">

</div>

## The problem

42 people with Parkinson's recorded their voice at home for six months. A model should guess how strong the symptoms of a **new** patient are. Standard K-fold says R² = **0.915**. Almost perfect.

For new patients in the following weeks, the true score is **-0.746**. That is worse than always saying the average.

The model had learned to recognise the patients. If it sees **only the patient's number and the day, and no voice at all**, standard K-fold gives it 0.999.

TimeFold says -0.928 before anyone relies on that model.

## Switch it on

You need [Python 3.11 or newer](https://www.python.org/downloads/). Nothing else.

```bash
git clone https://github.com/muhammadsaadjadoon/TimeFold.git
cd TimeFold
python run.py
```

On Windows you can also double-click `start_windows.bat`. In VS Code, press `Ctrl+Shift+B`.

The first start installs the packages and takes a few minutes. Then the machine opens at **http://localhost:8000**. Press **Demo**, and it explains itself in about a minute.

| Command | Purpose |
|---|---|
| `python run.py` | Switch the machine on |
| `python run.py --port 8001` | Use another port |
| `python run.py --no-browser` | Do not open the browser |

## The machine

![The TimeFold machine: cartridges, display, method knob, meter and printer](docs/screenshots/readme-machine.png)

**Put in a cartridge, turn the knob, press Run.** Every dot is a row, time runs to the right, and pink rows teach but know too much.

### Which column is which?

![Three questions about your own file: when, who, and what to predict](docs/screenshots/readme-columns.jpg)

**Your own file in three questions.** When did it happen, who does it belong to, and what should be predicted.

### True by luck

![Shuffled K-fold says 0.652 AUC and the future said 0.640, true by luck](docs/screenshots/readme-true-by-luck.jpg)

**Sometimes the test is right by luck.** The receipt says so plainly, with the range and the reason.

### All clean

![TimeFold test 5 of 5: 232 rows teach, 49 rows test, all clean](docs/screenshots/readme-clean.jpg)

**No row knows too much.** With TimeFold, training rows are older, separated by a gap, and never from a test group.

| Part | What it does |
|---|---|
| **Cartridges** | Three tables are ready. Drop your own CSV, Excel or Parquet file anywhere, and it becomes a cartridge |
| **Display** | Every dot is a row. Time runs to the right, each group has its own band. Blue teaches, yellow is the test, **pink teaches but knows too much** |
| **Method** | Shuffled, Blocks, Groups, Forward, TimeFold |
| **Folds, gap, looks back** | How many tests, how much time is thrown away before each test, how far back the model may learn |
| **Switch** | Will the model meet groups it knows, or new ones? |
| **Run** | Trains a model for each fold. Then the seal breaks, and the model meets the newest fifth of the rows |
| **Meter** | Orange: what the test says. Black: what the future said. The pink arc is the mistake |
| **Printer** | Every result as a receipt, to print or to save as PDF |
| **All five** | All methods on one strip, and the score of a model that can only remember |
| **.py file** | The splitter for your own code, set like your knobs |

| | |
|---|---|
| ![Bank complaints with all five methods](docs/screenshots/03-all-five.png) | ![The manual unfolds over the machine](docs/screenshots/04-manual.png) |
| ![Three questions about your own file](docs/screenshots/05-your-file.png) | ![The demo explains every step](docs/screenshots/06-demo.png) |

On a phone the same machine is built upright.

## The splitter

[`timefold/splitter.py`](timefold/splitter.py) is written by hand, needs only NumPy and works inside scikit-learn:

```python
from sklearn.model_selection import cross_val_score
from timefold.splitter import TimeFold

cv = TimeFold(n_splits=5, gap=30, groups="new").at(table["date"].to_numpy())
cross_val_score(model, X, y, groups=table["company"], cv=cv)
```

For every pair of training and test rows it keeps three rules:

1. Every training row is **older** than every test row.
2. At least `gap` days lie between them, because real results arrive late.
3. With `groups="new"`, **no group is on both sides**. With `groups="known"`, every test group is already known.

## Does it tell the truth?

The newest fifth of each table stays sealed until all methods have given their answer. Here the model meets **new** groups:

| Method | Voices (R²) | Bank (AUC) | Pumps (R²) |
|---|---|---|---|
| Shuffled K-fold | 0.915 | 0.801 | 0.896 |
| Blocks of time | 0.879 | 0.794 | 0.629 |
| Group K-fold | -0.955 | 0.772 | 0.529 |
| Forward in time | 0.863 | 0.781 | 0.578 |
| **TimeFold** | -0.928 | 0.752 | 0.196 |
| *What the future said* | *-0.746* | *0.755* | *0.235* |

On 30 invented tables, where every trap is known:

| Method | Average mistake | Average size of the mistake |
|---|---|---|
| Shuffled K-fold | +0.663 | 0.663 |
| Blocks of time | +0.384 | 0.384 |
| Group K-fold | +0.276 | 0.276 |
| Forward in time | +0.344 | 0.344 |
| **TimeFold** | -0.051 | 0.076 |

On the bank data the differences are small, and on six earlier dates Group K-fold and Forward came about as close as TimeFold. Shuffled K-fold promised too much 6 times out of 6. More in [docs/REPORT.md](docs/REPORT.md).

## Project structure

```text
timefold/
├── run.py                     switch on with one command
├── start_windows.bat          the same, with a double-click
├── timefold/
│   ├── splitter.py            the cross-validation scheme, by hand
│   ├── lab.py                 sealed rows, five methods, the truth
│   ├── data.py                reads files and guesses the columns
│   ├── tape.py                receipts and the .py file
│   ├── server.py              FastAPI
│   └── static/                the machine: plain HTML, CSS and JavaScript
├── cartridges/                three ready tables
├── scripts/                   how the tables and the study were made
├── tests/
└── docs/
```

## Develop

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS and Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn timefold.server:app --reload
python -m pytest
```

The tests check the three rules row by row on messy tables, compare with scikit-learn, destroy all sealed answers to prove that no method looks at them, and run the .py file. GitHub Actions runs them on Windows and Linux.

## Good to know

- Everything stays on this computer. Your files are in `storage/`, and the × on a cartridge deletes its file. There are no accounts, because only this computer can reach the machine.
- A table needs at least 300 rows and 6 groups. At most 12,000 open and 8,000 sealed rows are used.
- The model is always the same: boosted trees with fixed settings. Only the test changes.
- One future is one future. Even a right test can miss it when the world changes.
- The voice data is for learning about tests, not for medical use.

## Author

**Muhammad Saad Jadoon**, AI Engineer
[GitHub](https://github.com/muhammadsaadjadoon) · [LinkedIn](https://www.linkedin.com/in/muhammad-saad-jadoon/) · [Portfolio](https://muhammadsaadjadoon.netlify.app)

## Rights

© 2027 Muhammad Saad Jadoon. All rights reserved. This project is not open source. Voice recordings: A. Tsanas and M. Little, UCI Machine Learning Repository, CC BY 4.0. Complaints: US Consumer Financial Protection Bureau. Fonts: Doto, Host Grotesk and Martian Mono, SIL Open Font License.
