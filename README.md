# CommitPulse

**Hear a repository's history — and see which commits most likely introduced bugs.**

Paste a public GitHub repository. CommitPulse reads its history and:

- **Predicts bug-inducing commits** (just-in-time defect prediction) with a LightGBM model trained
  on SZZ-labelled open-source history, and explains every score ("touches many files", "author new
  to this part of the code", …)
- **Classifies every commit** — feat, fix, refactor, docs, test, chore…
- **Forecasts activity** for the next 4 weeks, the chance the repo goes quiet, and its bus factor
- **Turns it all into music**: each commit is a note in the repo's own key, each author plays their
  own instrument, risky commits clash, and the record spins on a vinyl you can click to scrub

## Results

> Fill in from `ml/reports/` after training on the full dataset (see docs/ROADMAP.md, Phase 2).

| Model | PR-AUC (test) | Recall @ 20% LOC reviewed |
|---|---|---|
| Churn-only baseline | – | – |
| Logistic regression | – | – |
| LightGBM | – | – |

## How it works

```
GitHub URL ─► bare git clone ─► git log --numstat ─► features.py ──┬─► risk model ──────► score + reasons
                                                                    ├─► commit-type model
                                                                    ├─► forecast + bus factor
                                                                    └─► music (key, instruments)
                                              FastAPI job ─► Next.js UI + Web Audio synth
```

**Training (offline, `ml/`)**: `build_dataset.py` finds bug-fix commits, `git blame`s the lines they
changed and labels the commits that wrote them as bug-inducing (the SZZ algorithm).
`train_risk.py` compares a churn baseline, logistic regression and LightGBM with a per-repository
time split.

## Run it locally

```bash
# 1. backend
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000

# 2. frontend (new terminal)
cd frontend
cp .env.example .env.local
npm install
npm run dev                                           # http://localhost:3000

# 3. train the models (optional; the app uses a labelled heuristic until you do)
pip install -r ml/requirements.txt
python ml/build_dataset.py && python ml/train_risk.py && python ml/train_classifier.py
```

## Tech
Python · FastAPI · scikit-learn · LightGBM · pandas · Next.js 16 · React 19 · TypeScript ·
Tailwind · Web Audio API · Docker · GitHub Actions

## Limitations
- SZZ labels are noisy: not every "fix" commit fixes a bug, and the blamed line isn't always the cause.
- Commits from the last 180 days of each training repo are excluded because their bugs may not be found yet.
- Author experience is counted inside the analysed window only (newest N commits).
- Mood labels (optional, Gemini) and author archetypes are for fun, not validated predictions.
