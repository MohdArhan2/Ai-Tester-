🚀 Repo-Bench
Dynamic GitHub Coding Task Factory & BYOK AI Tester

Turn any public GitHub repository into an AI-powered coding benchmark.

Repo-Bench automatically analyzes repositories, generates coding tasks, validates solutions, and evaluates AI-generated code through a two-agent pipeline.

✨ Key Features
🌐 Any Public Repository — Automatically scans GitHub repositories and identifies coding tasks.
🤖 Two-Agent Pipeline — Generates tasks, reference solutions, tests, and performs quality reviews.
🐳 Harbor Integration — Docker-based validation and grading for pallets/click using Harbor 0.25.x.
📊 Dataset Generation — Creates verified datasets for other public repositories.
🔑 BYOK Support — Use your own Gemini, OpenRouter, Groq, or compatible API key.
📡 Live Streaming — Watch scanning, generation, validation, and AI evaluation in real time.
📱 Mobile-Friendly UI — Simple browser-based interface for running and monitoring tasks.
🔄 How It Works
mermaid
flowchart TD
    A["GitHub Repository URL"] --> B["Clone and Scan"]
    B --> C["Agent 1: Generate Tasks"]
    C --> D["Agent 2: Review Tasks"]
    D --> E{"Repository Type"}
    E -->|pallets/click| F["Harbor Docker Validation"]
    E -->|Other Repositories| G["Dataset Generation"]
    F --> H["AI Solution Evaluation"]
    G --> H
    H --> I["Judge Model"]
    I --> J["Results and Live Logs"]

    style A fill:#2563eb,color:#fff
    style J fill:#15803d,color:#fff

📁 Project Structure
text
repo-bench/
├── app.py                  # Core pipeline and task generation
├── server.py               # Web server and BYOK handling
├── index.html              # Mobile-friendly interface
├── grade.py                # Harbor verification and grading
├── run.yml                 # GitHub Actions workflow
├── data/
│   ├── draft_dataset.json
│   ├── final_dataset.json
│   └── ai_answers.jsonl
└── out/
    └── tasks/              # Generated Harbor tasks

🚀 Quick Start

1. Start the server

bash
python3 server.py


2. Open the forwarded port in your browser.

3. Configure your run

Enter a public GitHub repository URL.
Provide your AI API key.
Select your model.

4. Run and monitor

Watch the complete pipeline through live streaming logs.

Optional: Harbor validation

bash
pip install "harbor==0.25.*" pytest

🛠️ Tech Stack
Backend: Python
Frontend: HTML, Tailwind CSS, Marked.js
AI: Gemini and compatible API providers
Validation: Docker, Harbor 0.25.x, pytest
Streaming: Server-Sent Events
Automation: GitHub Actions
🎯 Vision

Making coding benchmarks easier to generate, validate, and evaluate — using real-world repositories and AI-powered agents.

👨‍💻 Author

Mohd Arhan

📜 License

MIT License
