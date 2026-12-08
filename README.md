# 🚀 AI Tester

**Dynamic Task Factory & BYOK AI Tester**

Turn a public GitHub repository, a Google Drive file, a document or a whole dataset into verified problems with reference answers, then test how well an AI solves them. **AI Tester** loads your data, generates tasks with one AI agent, has a second agent review them, validates them, and grades the AI under test, with every step streamed live to your browser.

---

## ✨ Features

- **Any Data Source:** GitHub repos, Google Drive files, Docs, Sheets and Slides, Dropbox, OneDrive, any public `https` file or zip link, or a local folder.
- **Three Smart Modes:** `pallets/click` gets Docker-validated Harbor tasks, other code repos get feature tasks, and documents or data get grounded Q&A tasks.
- **Two-Agent Pipeline:** Agent 1 writes tasks, reference answers and tests. Agent 2 independently approves, fixes or drops each one.
- **Anti-Hallucination Checks:** Q&A answers must cite a quote that really exists in your data, and code edits must apply cleanly before any review tokens are spent.
- **Harbor Integration:** Docker-based `nop`, `oracle` and mutation checks for `pallets/click` using Harbor 0.25.x.
- **BYOK Support:** Bring your own free API key for Gemini, OpenRouter, Groq or any OpenAI-compatible endpoint.
- **Live Streaming Logs:** Watch loading, generation, review, validation and AI evaluation as they happen, with a stage tracker and timer.
- **Stop Anytime:** A Stop button halts the run, kills running Docker and git processes, and frees the server.
- **Fast by Design:** Docker baseline runs while Agent 1 works, checks run in parallel, and only small code excerpts are sent to the models to save tokens.
- **Privacy-Focused API Handling:** Keys are used for one run only, kept in memory, masked in logs and never written to disk.
- **Mobile-Friendly UI:** Run and monitor the entire pipeline from a responsive browser interface.

---

## 🔄 How It Works

**AI Tester** loads a source, detects what it is, generates and reviews tasks, validates them where Docker is available, and grades an AI's solutions.

```mermaid
flowchart TD
    A["Source link or repo URL"] --> B["Load data<br/>clone, download, unpack"]
    B --> C{"What is it?"}
    C -->|"pallets/click"| D["Harbor mode"]
    C -->|"Other code repo"| E["Code-task mode"]
    C -->|"Docs, data, links, zips"| F["Q&A mode"]
    D --> G["Agent 1: tasks, solutions, tests"]
    E --> G
    F --> H["Agent 1: grounded questions and answers"]
    G --> I["Automatic checks<br/>edits apply, syntax, no network"]
    H --> I2["Automatic checks<br/>quote exists in the data"]
    I --> J["Agent 2: approve, fix or drop"]
    I2 --> J
    J --> K{"Docker validation?"}
    K -->|"click only"| L["Harbor: nop, oracle, mutation"]
    K -->|"others"| M["Verified dataset"]
    L --> M
    M --> N["AI under test solves each task"]
    N --> O{"Grader"}
    O -->|"click"| P["Hidden tests in Docker"]
    O -->|"others"| Q["Judge model"]
    P --> R["Results and live logs"]
    Q --> R
```

### 🔁 Request Lifecycle

```mermaid
sequenceDiagram
    actor U as You
    participant UI as Browser UI
    participant S as server.py
    participant A as app.py
    participant L as AI Provider
    participant H as Docker and Harbor
    U->>UI: Source link and one-time API key
    UI->>S: POST /start
    S-->>UI: Job id
    UI->>S: GET /stream (SSE)
    S->>A: Run pipeline in background thread
    A->>L: Agent 1 and Agent 2 calls
    A->>H: Baseline, nop, oracle, mutation (click only)
    A-->>S: Log lines
    S-->>UI: Live events
    U->>UI: Press Stop (optional)
    UI->>S: POST /stop
    S->>A: Stop signal, processes killed
    S-->>UI: Final results
```

### ⏱️ Run States

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Running: Launch
    Running --> Finished: all stages done
    Running --> Stopped: Stop pressed
    Running --> Failed: error
    Finished --> Idle
    Stopped --> Idle
    Failed --> Idle
```

---

## 🔌 Supported Data Sources

| Source | How it is read |
|---|---|
| **GitHub repository** | Cloned with `git` (shallow, except `pallets/click` which starts at a release tag) |
| **Google Docs / Sheets / Slides** | Exported as text, CSV or pptx (file must be shared as "Anyone with the link") |
| **Google Drive file** | Direct download (public files, roughly under 25 MB) |
| **Google Drive folder** | Downloaded with `gdown` (`pip install gdown`) |
| **Dropbox / OneDrive** | Share link converted to a direct download link |
| **Any `https` file or zip** | Safe download (public addresses only, 100 MB limit) |
| **Local folder** | Copied and read |

Readable formats: text, Markdown, CSV, JSON, YAML, XML, HTML, source code, `docx`, `pptx`, `xlsx`, and `pdf` when `pdftotext` is installed.

```mermaid
flowchart LR
    L["Link or path"] --> G{"Type"}
    G -->|"GitHub"| C["git clone"]
    G -->|"Google Docs, Sheets, Slides"| X["Export"]
    G -->|"Drive file"| D["Direct download"]
    G -->|"Drive folder"| F["gdown"]
    G -->|"Dropbox, OneDrive"| T["Convert link"]
    G -->|"Any https file or zip"| W["Safe download"]
    G -->|"Local folder"| P["Copy"]
    C --> R["Readable files"]
    X --> R
    D --> R
    F --> R
    T --> R
    W --> R
    P --> R
    R --> Z["Task generation"]
```

---

## 🧠 Two-Agent Architecture

| Component | Role & Responsibility |
|---|---|
| **Agent 1 — Task Generator** | Analyzes the source and creates feature-based coding tasks with reference solutions and tests, or grounded questions with answers and supporting quotes. |
| **Agent 2 — Quality Reviewer** | Reviews all generated tasks in one call, then approves, fixes or drops each one. Using a different model than Agent 1 catches more mistakes. |
| **Validation Layer** | Runs automatic checks, then Harbor `nop`, `oracle` and mutation testing for `pallets/click`. |
| **AI Evaluator** | Tests the AI-generated solutions against the verified tasks, using hidden tests in Docker for `click` and a judge model elsewhere. |

---

## ✅ Validation Matrix (Harbor)

Every `pallets/click` task must pass three checks. Tasks that fail are skipped in the AI test.

```mermaid
flowchart TD
    T["Task folder"] --> N["nop run<br/>repo untouched"]
    T --> O["oracle run<br/>apply solution.patch"]
    T --> M["mutation run<br/>break the patch on purpose"]
    N --> N1{"reward 0.0?"}
    O --> O1{"reward 1.0?"}
    M --> M1{"reward below 1.0?"}
    N1 --> V{"All three true?"}
    O1 --> V
    M1 --> V
    V -->|"yes"| OK["VALID"]
    V -->|"no"| BAD["INVALID, skipped in AI test"]
```

| Check | Expected reward | Proves |
|---|---|---|
| `nop` | `0.0` | The feature tests really fail without the feature |
| `oracle` | `1.0` | The reference solution passes every feature and regression test |
| `mutation` | below `1.0` | The tests catch a deliberately broken solution |

**Reward rule:** `0.0` if any existing regression test fails, `1.0` if all feature tests pass, otherwise the share of passing feature tests. A `null` reward means an environment crash.

---

## 🔐 Privacy & Key Handling

```mermaid
flowchart LR
    K["Key typed in the page"] --> S["Sent once in the request body"]
    S --> M["Held in memory for one run"]
    M --> U["Used only for AI provider calls"]
    U --> E["Run ends or Stop pressed"]
    E --> W["Config cleared, key dropped"]
    M -. never .-> X["Disk, saved results, plain-text logs"]
```

- The key field is cleared in the browser the moment you press Launch, so you enter it again for each run.
- Any appearance of a key in log output is masked before it is streamed.
- Share links are stored without their query string, because it can contain access tokens.
- Downloads only accept `https` links to public addresses, including after redirects, and archives are unpacked safely with size limits.
- Free-tier providers may use submitted content to improve their products, so use public or non-sensitive data.

---

## 📁 Project Structure

| Path | Description |
|---|---|
| `app.py` | Core pipeline: data loaders, Agent 1, Agent 2, validation, AI evaluation |
| `server.py` | Backend server entry point: serves the UI, streams live logs, handles Stop |
| `index.html` | Frontend web UI with live logs, stage tracker and results view |
| `grade.py` | Harbor verifier that computes the reward inside each task container |
| `.github/workflows/run.yml` | GitHub Actions workflow for batch runs |
| `data/` | Draft and verified datasets, rejected tasks, AI answers |
| `out/` | Harbor task folders, validation logs and results (`pallets/click`) |
| `runs/` | Per-run output saved by the web UI |

---

## 📊 Output Files

| File | Contents |
|---|---|
| `data/draft_dataset.json` | Tasks that passed the automatic checks |
| `data/final_dataset.json` | Tasks approved or fixed by Agent 2 |
| `data/rejected.json` | Every rejected task and the reason (failure evidence) |
| `data/ai_answers.json` | The AI under test's answers and scores |
| `out/tasks/task_N/` | Harbor task: `instruction.md`, `task.toml`, `environment/`, `solution/`, `tests/` |
| `out/validation.json` | `nop`, `oracle` and mutation results per task |
| `out/logs/` | Raw Harbor logs for every check |

---

## 🚀 Quick Start

| Step | Action | Details / Command |
|---|---|---|
| **1. Open a Workspace** | Use GitHub Codespaces or any machine with Python 3 | Codespaces include Docker; run `docker ps` to confirm |
| **2. Install (click only)** | Add Harbor for Docker validation | `pip install "harbor==0.25.*" pytest` |
| **3. Start the Server** | Launch the backend service | `python3 server.py` |
| **4. Open the Web Interface** | Access the UI in your browser | Open the forwarded port `8000` (Ports tab, globe icon) |
| **5. Configure Your Run** | Set inputs and start | Paste a source link, pick a free provider, paste your API key, choose a model and task count, then press **Launch** |
| **6. Monitor Execution** | Track progress in real time | Follow the stage tracker and live log, press **Stop** at any time |

**Batch option:** add the secret `API_KEY` in your repository settings, then run the workflow from the **Actions** tab.

**Command line:** `API_KEY=... python3 app.py all <path_or_link> 5`

---

## 🐳 Optional: Harbor Validation

For `pallets/click` Docker-based validation:

```bash
pip install "harbor==0.25.*" pytest
```

Docker must be running. Other sources work without Docker and are graded by a judge model, which is less strict than hidden tests.

---

## 🧯 Troubleshooting

| Message | Fix |
|---|---|
| `API error 401 / 403` | Wrong or expired key. Paste it again |
| `API error 404 / 400` | Wrong model name or endpoint. Check the provider's model list |
| `rate-limited ... retrying` | Free-tier limit. The tool retries automatically; lower the task count if it persists |
| `Docker is not available` | Use Codespaces, or choose a non-click source |
| `existing tests do not all pass` | Use a different release tag for `pallets/click` |
| `Google returned a web page` | Share the file as "Anyone with the link can view" |
| `Drive folders need gdown` | `pip install gdown`, or share one zip file instead |

---

## 🛠️ Tech Stack

| Component | Technology |
|---|---|
| **Backend** | Python (standard library only) |
| **Frontend** | HTML5, CSS3, vanilla JavaScript |
| **AI Models** | Gemini (default `gemini-3.8-flash`) and compatible models |
| **AI Providers** | Gemini, OpenRouter, Groq, any OpenAI-compatible endpoint |
| **Validation** | Docker, Harbor 0.25.x, pytest |
| **Data Loading** | git, urllib, zipfile; optional gdown and pdftotext |
| **Communication** | Server-Sent Events (SSE) |
| **Automation** | GitHub Actions |

---

## 🎯 Vision

- Make coding benchmarks and data-grounded evaluations easier to generate, validate and run.
- Combine real-world sources, multi-agent task generation, automated testing and AI-powered evaluation to simplify benchmark creation.

---

## 🔮 Future Improvements

- Docker-validated support for more repositories and programming languages.
- Improved task generation and test coverage.
- More AI providers and model configurations.
- Advanced evaluation reports and analytics.
- Expanded automated validation and benchmarking.

---

## 👨‍💻 Author

- **Mohd Arhan**

---

## 📄 License

- MIT License
