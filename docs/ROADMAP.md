# CommitPulse roadmap

Each task has a **prompt** to paste into Claude Code and a **done when** check.
Do them in order and tick each one off. Run one task per Claude Code session (use `/clear`
between tasks) so the context stays small.

---

## Phase 0 — Foundation ✅ (already done)

- [x] Merged the two half-projects into one repo: `backend/`, `frontend/`, `ml/`, `tests/`
- [x] Removed the committed virtualenv, the empty root files and the GitHub Pages workflow
- [x] Backend rewritten into modules; bare git clone + `git log --numstat` instead of 40+ API calls
- [x] Fixed: off-hours now use the author's **local** time (it used UTC, which flagged IST mornings)
- [x] Fixed: URL parsing, newest-first ordering, same author under two emails, bots and merges
- [x] Fixed: "refactor" no longer means "small commit"; commit types come from prefixes, a model or rules
- [x] Fixed: Gemini is one batched call with a fixed list of moods, optional and labelled decorative
- [x] Background jobs + progress polling; results cached per repo HEAD
- [x] Risk prediction pipeline (SZZ labels → LightGBM/logreg → per-commit reasons)
- [x] Commit-type classifier, activity forecast, dormancy risk, bus factor
- [x] Frontend wired to the real API: shared types, Predictions panel, synth actually uses
      author voices + repo key + real gaps, Stop button, DPI-sharp vinyl without per-frame re-renders
- [x] 27 pytest tests, ruff, ESLint, TypeScript and `next build` all pass

### Your checklist before Phase 1 (do these yourself, no AI — it's how you learn the setup)
- [ ] Create a new GitHub repo and push this code (`git init`, `git add .`, `git commit`, `git push`)
- [ ] Run the backend locally and open http://localhost:8000/docs; try `/api/analyze` from the docs page
- [ ] Run the frontend locally and analyse `https://github.com/pallets/click`
- [ ] Read `backend/app/features.py` top to bottom. For each feature, explain out loud why it might relate to bugs

---

## Phase 1 — Build the real dataset

- [ ] **1.1 Full dataset run**
  - Prompt: *"Run `python ml/build_dataset.py` for all repos in ml/repos.txt. If a repo fails or takes more than 10 minutes, tell me why and suggest a fix. Then summarise per repo: commits, fix commits, bug-inducing commits and positive rate, as a table in ml/reports/dataset_report.md."*
  - Done when: `dataset_report.md` exists and every repo has a positive rate between about 2% and 40%.
- [ ] **1.2 Check the labels by hand**
  - Prompt: *"Write ml/inspect_labels.py that samples 20 bug-inducing commits and the fix commit that blamed each, and prints both messages and diffs (shortened). Then help me judge whether each label looks right, and record the precision we estimate in dataset_report.md."*
  - Why: SZZ labels are noisy. Saying "I measured label noise at ~X%" is a strong interview answer.
- [ ] **1.3 Better SZZ**
  - Prompt: *"Improve SZZ in build_dataset.py: ignore deleted lines that are blank or comment-only, skip fix commits that touch more than 50 files, and skip candidate inducing commits that are pure merges. Add pytest tests with a tiny synthetic git repo built in a tmp dir. Rebuild and compare the positive rates before and after."*
- [ ] **1.4 Speed**
  - Prompt: *"Profile build_dataset.py on one repo. Parallelise per-repo processing with multiprocessing (max 4 workers) without changing results; prove it gives identical CSVs on 2 repos."*

## Phase 2 — Make the risk model good (and prove it)

- [ ] **2.1 Train on the full data** — run `ml/train_risk.py`, commit `ml/reports/risk_report.md` + PNG.
- [ ] **2.2 Cross-project evaluation**
  - Prompt: *"Add leave-one-repo-out evaluation to train_risk.py (train on all repos but one, test on that one). Report mean ± std PR-AUC and recall@20%LOC for logreg, LightGBM and the churn baseline. This shows how the model does on a repo it has never seen, which is how the app uses it."*
- [ ] **2.3 Tuning without cheating**
  - Prompt: *"Add a small hyperparameter search for LightGBM (num_leaves, min_child_samples, learning_rate, n_estimators) that selects ONLY on the validation split; the test split is used once at the end. Explain why."*
- [ ] **2.4 Calibration**
  - Prompt: *"Check whether risk scores are calibrated (reliability plot + Brier score on the test split). If not, add isotonic or Platt calibration fitted on validation. Make sure risk.py still produces explanations."*
- [ ] **2.5 Feature ablation + new features**
  - Prompt: *"Run an ablation: drop each feature group (size, diffusion, history, experience, time) and report the PR-AUC change. Then propose 2 new features (e.g. touches test files, ratio of test lines, message contains 'wip'/'temp'), add them in features.py with tests, rebuild and retrain."*
- [ ] **2.6 Explanations in the UI**
  - Prompt: *"In PredictionsPanel, show a small bar of the top 3 contributions for each risky commit (backend already computes them; expose the numeric contributions in the API as well as the text)."*

## Phase 3 — Commit-type classifier

- [ ] **3.1 More labelled data** — add 6–10 more Conventional Commit repos to `ml/repos.txt`
      (check the last 200 commits use `feat:`/`fix:` prefixes) and rebuild.
- [ ] **3.2 Stronger model**
  - Prompt: *"In train_classifier.py, add a second model: sentence-transformers all-MiniLM-L6-v2 embeddings + logistic regression. Compare macro-F1 with TF-IDF+LR and the rules on the same repo-grouped split. Keep the winner, but only if it fits a 512 MB server; otherwise explain the trade-off."*
- [ ] **3.3 Confidence**
  - Prompt: *"Use the classifier only when its top probability is above a threshold chosen on validation, and fall back to rules otherwise. Report coverage vs accuracy."*
- [ ] **3.4 Error analysis** — confusion matrix image + 15 misclassified examples in `classifier_report.md`.

## Phase 4 — Forecast

- [ ] **4.1** Run `ml/evaluate_forecast.py` on the full dataset. (In a small test, `mean_8w` slightly beat SES.)
- [ ] **4.2**
  - Prompt: *"Add two methods to the backtest: Croston's method (for weeks with zero commits) and a Poisson regression on the last 8 weekly lags. Also check how well the dormancy-risk probability is calibrated. Port the best method into backend/app/forecast.py and update its tests."*

## Phase 5 — Product quality

- [ ] **5.1 Generated types**
  - Prompt: *"Replace hand-written frontend/lib/types.ts with types generated from FastAPI's OpenAPI schema using openapi-typescript (script `npm run gen:types`). Add a CI check that fails if the generated file is out of date."*
- [ ] **5.2 Persistence** — *"Store jobs and results in SQLite (stdlib sqlite3) instead of memory, so restarts don't lose them. Keep the same API."*
- [ ] **5.3 Abuse limits** — *"Check repo size via the GitHub API before cloning (reject over 500 MB), add per-IP rate limiting on /api/analyze, and delete clones not used for 7 days."*
- [ ] **5.4 Commit detail drawer** — clicking a commit opens a panel with the full message, files changed, risk reasons and a link to the commit on GitHub.
- [ ] **5.5 Accessibility + mobile** — keyboard-play the record, visible focus, check layout at 375 px.
- [ ] **5.6 Frontend tests** — Vitest for `lib/api.ts` and the synth's pure functions (`scaleNote`, `chordFor`).

## Phase 6 — Ship it

- [ ] **6.1 Backend** — deploy the Docker image (repo-root `docker build -f backend/Dockerfile .`) to Render or Hugging Face Spaces; set `ALLOWED_ORIGINS`.
- [ ] **6.2 Frontend** — deploy `frontend/` to Vercel; set `NEXT_PUBLIC_API_URL` to the backend URL.
- [ ] **6.3 README** — real metrics from `ml/reports`, a 20-second demo GIF, a "Limitations" section.
- [ ] **6.4 Resume line** — fill in with your real numbers:
      *"Built a just-in-time defect predictor (LightGBM, SHAP explanations) trained on [N] commits from [M] open-source repos with SZZ labels; on unseen repos it catches [X]% of bug-inducing commits while reviewing 20% of changed lines, vs [Y]% for a churn baseline. Served via FastAPI + Next.js with a generative Web Audio front end."*

---

## Interview questions you should be able to answer after Phase 2
1. Why is a random train/test split wrong here, and what is "censoring" in the SZZ labels?
2. Why PR-AUC and not accuracy? What PR-AUC would a random model get?
3. What does a SHAP value mean for one prediction?
4. Name two ways SZZ labels can be wrong.
5. Why is `features.py` shared between training and the API?
