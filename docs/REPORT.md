# Custom Cross-Validation Strategy: report

## 1. Problem

The rows are **grouped** (many rows per patient, company or machine) and **ordered in time**. Design a valid cross-validation scheme, implement it by hand, and show why standard K-fold is invalid here.

## 2. What a valid scheme must do

Cross-validation should copy the day on which the model is used. On that day the model knows only the past, and it may meet groups it has never seen. So for every pair of training and test rows:

1. **Time:** every training row is older than every test row.
2. **Gap:** some time lies between them, because the real result of a row is not known at once.
3. **Groups:** if the model will meet new groups, no group may be on both sides. If it will only meet known groups, every test group must be known.

## 3. The scheme

1. Sort the rows by time and cut them into `k + 1` periods with about the same number of rows. Rows of one moment are never separated.
2. The first period only teaches. Each later period is a test once.
3. Training rows end `gap` before the test period, and can start at most `window` before that.
4. For new groups, deal the groups into three parts of about equal size. Each part is tested by a model that learned from the other two parts only.
5. The score of a period uses all its test rows. The result is the average over the periods.

The code is in `timefold/splitter.py` and uses NumPy only. Shuffled, blocked and group K-fold are written by hand in the same file, for comparison.

## 4. How the schemes were judged

The newest 20% of each table is sealed. Every scheme gives its answer from the older rows. Then the seal is broken: the model is trained on all older rows and meets the sealed ones. For new groups this is done in five rounds, and each group is answered by a model that never saw it. The 95% range draws whole groups, because rows of one group are not independent.

## 5. Why standard K-fold is invalid

**Voices:** 5,863 recordings of 42 patients, goal: symptom score, R². The truth for new patients: **−0.746** (−1.483 to −0.204).

| Method | The test says | Mistake | Test rows with a later training row | Test rows from a known group | Valid |
|---|---|---|---|---|---|
| Shuffled K-fold | 0.915 | +1.661 | 100% | 100% | No |
| Blocks of time | 0.879 | +1.626 | 80% | 100% | No |
| Group K-fold | −0.955 | −0.209 | 100% | 0% | No |
| Forward in time | 0.863 | +1.609 | 0% | 100% | No |
| **TimeFold** | −0.928 | −0.181 | 0% | 0% | Yes |

![Shuffled K-fold: every training row is pink](screenshots/01-too-good.png)

Three proofs:

1. **Counting.** With shuffled folds, 100% of the test rows have training rows from their own future, and 100% come from patients the model already knows.
2. **Memory.** A model that sees only the patient's number and the day, without any voice, still gets **0.999** from shuffled K-fold.
3. **The future.** The mistake is +1.661 R².

## 6. Real data with a small effect

**Bank:** 150,000 complaints, goal: money back, AUC, gap 30 days. The truth for new companies: **0.755** (0.706 to 0.813).

| Method | The test says | Mistake | Test rows with a later training row | Test rows from a known group | Valid |
|---|---|---|---|---|---|
| Shuffled K-fold | 0.801 | +0.046 | 100% | 98% | No |
| Blocks of time | 0.794 | +0.039 | 80% | 97% | No |
| Group K-fold | 0.772 | +0.017 | 100% | 0% | No |
| Forward in time | 0.781 | +0.026 | 0% | 100% | No |
| **TimeFold** | 0.752 | −0.003 | 0% | 0% | Yes |

Here the leak is smaller, because most of what the model learns also holds for other companies. Name and time alone reach 0.744. The same study with the last three years before six other dates:

| Method | Average mistake | Average size of the mistake |
|---|---|---|
| Shuffled K-fold | +0.042 | 0.042 |
| Blocks of time | +0.032 | 0.035 |
| Group K-fold | −0.004 | 0.026 |
| Forward in time | +0.018 | 0.024 |
| **TimeFold** | −0.015 | 0.030 |

Shuffled K-fold promised too much 6 times out of 6. Group K-fold, Forward and TimeFold were about equally close. On a single table a wrong scheme can be right by luck.

## 7. Invented data where the truth is known

**Pumps:** each pump has a hidden level, and each day has a hidden disturbance that hits all pumps. So groups and time both leak.

| Method | The test says | Mistake | Test rows with a later training row | Test rows from a known group | Valid |
|---|---|---|---|---|---|
| Shuffled K-fold | 0.896 | +0.662 | 99% | 100% | No |
| Blocks of time | 0.629 | +0.394 | 80% | 100% | No |
| Group K-fold | 0.529 | +0.294 | 99% | 0% | No |
| Forward in time | 0.578 | +0.344 | 0% | 100% | No |
| **TimeFold** | 0.196 | −0.038 | 0% | 0% | Yes |

30 such tables with other random numbers:

| Method | Average mistake | Average size of the mistake |
|---|---|---|
| Shuffled K-fold | +0.663 | 0.663 |
| Blocks of time | +0.384 | 0.384 |
| Group K-fold | +0.276 | 0.276 |
| Forward in time | +0.344 | 0.344 |
| **TimeFold** | −0.051 | 0.076 |

Group K-fold stops only the first leak and Forward only the second. Only the scheme that stops both is close. It is slightly too strict, because its models learn from fewer rows than the final one.

## 8. If the model only meets known groups

Then the third rule changes. The truth becomes 0.732 for voices, 0.788 for the bank and 0.554 for the pumps. TimeFold says 0.863, 0.781 and 0.578. For voices this is still too high: the sealed weeks lie further away from the last training day than most test rows do.

## 9. Limits

- One model with fixed settings was used everywhere.
- A table has only one future. The ranges show how uncertain it is.
- With few groups the answers vary a lot.

## 10. Repeat it

```bash
python scripts/study.py      # about five minutes, writes docs/study.json
```
