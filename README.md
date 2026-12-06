# 🚀 Repo-Bench
**Dynamic GitHub Coding Task Factory & BYOK AI Tester**

Turn any public GitHub repository into an AI-powered coding benchmark. Repo-Bench automatically analyzes repositories, generates coding tasks, validates solutions, and evaluates AI-generated code through an intelligent two-agent pipeline.

---

## ✨ Features

* **Any Public Repository:** Automatically clones and analyzes public GitHub repositories to identify coding features and generate tasks.
* **Two-Agent Pipeline:** Agent 1 generates coding tasks, reference solutions, and tests. Agent 2 independently reviews their quality.
* **Harbor Integration:** Docker-based validation and grading for `pallets/click` using Harbor 0.25.x.
* **Dataset Generation:** Creates draft and verified datasets for other public repositories.
* **BYOK Support:** Bring your own API key with support for Gemini, OpenRouter, Groq, and compatible endpoints.
* **Live Streaming Logs:** Monitor repository scanning, task generation, validation, and AI evaluation in real time.
* **Mobile-Friendly UI:** Run and monitor the entire pipeline through a responsive browser interface.
* **Privacy-Focused API Handling:** API keys are kept in memory during execution and scrubbed from logs.

---

## 🔄 How It Works

Repo-Bench transforms a public GitHub repository into coding tasks and evaluates AI-generated solutions through a two-agent workflow.

```mermaid
flowchart TD
    A["GitHub Repository URL"] --> B["Clone and Scan Repository"]
    B --> C["Agent 1: Task Generation"]
    C --> D["Agent 2: Quality Review"]
    D --> E{"Repository Type"}

    E -->|pallets/click| F["Harbor Task Builder"]
    E -->|Other Repositories| G["Dataset Generation"]

    F --> H["AI Solution Evaluation"]
    G --> H

    H --> I["Judge Model"]
    I --> J["Evaluation Results"]
    J --> K["Live Logs and Output"]
```

---

## 🧠 Two-Agent Architecture

| Component | Role & Responsibility |
| :--- | :--- |
| **Agent 1 — Task Generator** | Analyzes the repository and creates feature-based coding tasks with reference solutions and tests. |
| **Agent 2 — Quality Reviewer** | Reviews generated tasks and performs quality assurance before evaluation. |
| **Validation Layer** | Runs repository checks, oracle checks, and mutation testing. |
| **AI Evaluator** | Tests AI-generated solutions against the generated tasks using a judge model. |

---

## 📁 Project Structure

| Path | Description |
| :--- | :--- |
| `server.py` | Backend server entry point and pipeline orchestration |
| `agents/` | Agent 1 (task generation) and Agent 2 (quality review) logic |
| `validation/` | Repository checks, oracle checks, mutation testing, and Harbor integration |
| `evaluator/` | AI solution runner and judge model evaluation |
| `frontend/` | HTML5, Tailwind CSS, and Marked.js web UI with live SSE logs |
| `datasets/` | Generated draft and verified benchmark datasets |

```mermaid
flowchart LR
    Root["Repo-Bench/"]
    Root --> Server["server.py"]
    Root --> Agents["agents/ (Agent 1 & Agent 2)"]
    Root --> Validation["validation/ (Checks, Mutation, Harbor)"]
    Root --> Evaluator["evaluator/ (AI & Judge Model)"]
    Root --> Frontend["frontend/ (Web UI & SSE Logs)"]
    Root --> Datasets["datasets/ (Draft & Verified)"]
```

---

## 🚀 Quick Start

| Step | Action | Details / Command |
| :--- | :--- | :--- |
| **1. Start the Server** | Launch the backend service | `python3 server.py` |
| **2. Open the Web Interface** | Access the UI in your browser | Open the forwarded server port in your browser. |
| **3. Configure Your Run** | Set up inputs and start | Enter a public GitHub repository URL, provide your own AI API key, select your preferred AI model, and start the pipeline. |
| **4. Monitor Execution** | Track progress in real time | Follow live streaming logs as Repo-Bench scans the repository, generates tasks, performs validation, and evaluates AI solutions. |

---

## 🐳 Optional: Harbor Validation

For `pallets/click` Docker-based validation:

```bash
pip install "harbor==0.25.*" pytest
```

---

## 🛠️ Tech Stack

| Component | Technology |
| :--- | :--- |
| **Backend** | Python |
| **Frontend** | HTML5, Tailwind CSS, Marked.js |
| **AI Models** | Gemini and compatible models |
| **AI Providers** | OpenRouter, Groq |
| **Validation** | Docker, Harbor 0.25.x, pytest |
| **Communication** | Server-Sent Events (SSE) |
| **Automation** | GitHub Actions |

---

## 🎯 Vision

* Make coding benchmarks easier to generate, validate, and evaluate.
* Combine real-world repositories, multi-agent task generation, automated testing, and AI-powered evaluation to simplify coding benchmark creation.

---

## 🔮 Future Improvements

* Support for additional programming languages and repositories.
* Improved task generation and test coverage.
* More AI providers and model configurations.
* Advanced evaluation reports and analytics.
* Expanded automated validation and benchmarking.

---

## 👨‍💻 Author

* **Mohd Arhan**

---

## 📄 License

* **MIT License**
