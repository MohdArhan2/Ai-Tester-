# repo-bench: Track 1 Coding Task Factory (pallets/click)
Reads a clean clone of `pallets/click` at a starting commit and produces 5 Harbor 0.25.x feature tasks, validates them, and scores an AI on them.

**Pipeline** (`app.py`, Python stdlib only; every task runs on click's own Python/pytest inside Docker)
1. `gen` — builds the task image at the starting commit and runs click's existing suite offline (`--network none`); it must fully pass. Agent 1 proposes features, then writes search/replace edits + hidden tests. Edits are applied to the real clone and diffed with git, so `solution.patch` is always well-formed. Free checks drop bad drafts (edits don't apply, syntax errors, network in tests, parametrized tests). Agent 2 reviews survivors in one call (approve / fix / drop). Tasks are spread across categories. Rejections and reasons go to `data/rejected.json`.
2. `check` — `harbor run` with `nop` (must be 0.0), `oracle` (must be 1.0) and a mutation of `solution.patch` (must be < 1.0).
3. `test` — the AI under test writes edits per task; Harbor grades them with the same hidden tests.

Reward (`tests/grade.py`): 0.0 if any regression test fails, otherwise the share of passing feature tests.

## Run
Needs Docker, git, Python 3, `pip install "harbor==0.25.*" pytest`, and `API_KEY` in the environment (optional `API_ENDPOINT`, `GEN_MODEL`, `VERIFY_MODEL`, `TEST_MODEL`).
```
git clone https://github.com/pallets/click && git -C click checkout <release-tag>
python3 app.py all ./click 5        # or: gen / check / test separately
```
A local clone must be clean (tasks can't start from a modified repo). With a URL instead of a path, `gen` clones the latest release tag (or `ref`). The full 40-char SHA is written to every `task.toml` as `base_commit`.

**From a phone:** push this repo to GitHub, add secret `API_KEY` (and optional variable `API_ENDPOINT`), then Actions > run-pipeline > Run workflow. Results are committed back.

## Outputs
`out/tasks/task_N/` (Harbor tasks), `out/logs/` (nop/oracle/mutation logs), `out/validation.json`, `data/{draft_dataset,final_dataset,rejected,ai_answers}.json`.
To use another starter repo, add an entry to `REPOS` in `app.py` (image, install, test command, license) and, for non-Python repos, a matching grader.
