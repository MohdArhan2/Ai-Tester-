# repo-bench: Dynamic GitHub Coding Task Factory & BYOK AI Tester

A mobile-friendly, two-agent task generation and evaluation pipeline that works on **any public GitHub repository URL**—producing verified coding feature tasks, datasets, and AI solver evaluations—with full **Docker/Harbor 0.25.x** validation support for `pallets/click`[cite: 3, 5, 9].

## Key Features
- **Works With Any Public GitHub URL:** Clones and scans the repository you provide, dynamically adapting feature ideas, reference solutions, and tests to that codebase[cite: 3, 9].
  - **`pallets/click` (Harbor Mode):** Builds an offline Docker baseline (`--network none`), exports complete Harbor `0.25.x` task packages (`out/tasks/task_N/`), runs `nop`, `oracle`, and mutation checks, and grades AI solutions inside Docker.
  - **All Other Public GitHub Repos (Dataset Mode):** Generates verified feature datasets (`data/draft_dataset.json`, `data/final_dataset.json`), runs a two-agent QA review, and evaluates AI solutions with a judge model (`data/ai_answers.json`)[cite: 3, 9].
- **Bring Your Own Key (BYOK — One-Time Use Only):** Enter your free AI API key in the web UI (`server.py` + `index.html`) per run[cite: 8, 9]. Keys stay strictly in memory during that active run, are scrubbed from logs, and are never written to disk or Git[cite: 8, 9].
- **Live Streaming Logs:** Streams real-time progress (`[SCAN]`, `[AGENT 1]`, `[AGENT 2]`, `[CHECK]`, `[AI TEST]`, `[DONE]`) directly to your browser while running[cite: 3, 8, 9].
- **Free AI Agent Defaults:** Configured out of the box for Google Gemini's OpenAI-compatible endpoint using `gemini-3.6-flash`, with optional overrides for OpenRouter, Groq, or custom endpoints and separate models per agent[cite: 3, 9].

## Project Structure
- `app.py` — Core pipeline (`gen`, `check`, `test`, `all`), two-agent task generator/reviewer, mutation tester, and Harbor task builder[cite: 3].
- `server.py` — Lightweight Python web server with Server-Sent Events (`/stream`) and in-memory BYOK handling[cite: 8].
- `index.html` — Mobile-responsive web front end for entering a GitHub URL, one-time API key, model settings, and viewing live logs and results.
- `grade.py` — Verifier script executed inside Harbor containers (`0.0` if any regression test fails; otherwise the share of passing feature tests)[cite: 3, 4].
- `.github/workflows/run.yml` — GitHub Actions workflow to run the pipeline and commit generated artifacts back to the repository[cite: 6, 11].

## Quick Start (Web Front End — Recommended on Mobile / Codespaces)
1. Open the repository in a cloud workspace with a terminal (such as **GitHub Codespaces**)[cite: 5, 13].Start the web server by typing (**python3 server.py**) in the terminal and pressing Enter. 
2. *(Optional, for `pallets/click` Docker validation)* Install Harbor and `pytest`:
   ```bash
   pip install "harbor==0.25.*" pytest
