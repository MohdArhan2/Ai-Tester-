🚀 Repo-Bench: Dynamic GitHub Coding Task Factory & BYOK AI Tester

A mobile-friendly, two-agent task generation and evaluation pipeline that works with any public GitHub repository URL.

Repo-Bench automatically scans repositories, generates coding feature tasks, creates verified datasets, and evaluates AI-generated solutions. It also provides full Docker/Harbor 0.25.x validation support for pallets/click.

✨ Key Features
🌐 Works With Any Public GitHub Repository
Automatically clones and scans any public GitHub repository.
Dynamically adapts feature ideas, reference solutions, and tests to the repository's actual codebase.
Supports two execution modes:

Harbor Mode (pallets/click)

Builds an offline Docker baseline with network access disabled.
Generates complete Harbor 0.25.x task packages.
Exports tasks into out/tasks/task_N.
Runs repository, oracle, and mutation checks.
Grades AI-generated solutions inside Docker.

Dataset Mode (All Other Public Repositories)

Generates verified feature datasets.
Saves drafts to data/draft_dataset.json.
Saves finalized datasets to data/final_dataset.json.
Runs two-agent quality assurance reviews.
Evaluates AI solutions using a judge model.
Stores evaluation results in data/ai_answers.jsonl.
🔑 Bring Your Own Key (BYOK)
Enter your own AI API key directly through the web interface.
API keys are used only for the active run.
Keys remain strictly in memory during execution.
Sensitive keys are scrubbed from logs.
Keys are never written to disk or committed to Git.
No permanent API key configuration is required.
📡 Live Streaming Logs

Follow the entire pipeline in real time through the browser.

The interface streams progress events, including:

[SCAN] — Repository scanning
[AGENT 1] — Task generation
[AGENT 2] — Review and quality assurance
[CHECK] — Validation and mutation checks
[AI TEST] — AI solution evaluation
[DONE] — Pipeline completion
🤖 Free AI Agent Defaults
Configured out of the box for Google's OpenAI-compatible Gemini endpoint.
Default model: gemini-3.1-flash.
Optional support for OpenRouter.
Optional support for Groq.
Custom API-compatible endpoints.
Separate model configurations for each agent.
🏗️ Project Architecture

Repo-Bench follows a two-agent workflow that transforms a public GitHub repository into verified coding tasks and AI evaluation results.

📊 Data Flow
mermaid
flowchart TD
    A["Public GitHub Repository URL"] --> B["Clone & Scan Repository"]
    B --> C["Analyze Features & Codebase"]
    C --> D["Agent 1: Task Generation"]
    D --> E["Agent 2: Review & QA"]
    E --> F["Validation & Mutation Checks"]
    F --> G{"Repository Mode"}

    G -->|pallets/click| H["Harbor Task Builder"]
    H --> I["Docker Validation"]
    I --> J["AI Solution Evaluation"]

    G -->|Other Repositories| K["Dataset Generation"]
    K --> L["Verified Feature Dataset"]
    L --> J

    J --> M["Judge Model"]
    M --> N["Evaluation Results"]
    N --> O["Live Browser Logs & Outputs"]

🧠 Two-Agent Evaluation Pipeline

The two-agent system separates task creation from quality assurance.

Agent 1: Analyzes the repository and generates coding feature tasks with reference solutions and tests.
Agent 2: Reviews generated tasks and performs quality assurance before they enter the evaluation pipeline.
Validation: Repository checks, oracle checks, and mutation testing help verify task quality.
AI Testing: Generated tasks are used to evaluate AI-generated solutions.
📁 Project Structure
text
repo-bench/
│
├── app.py
│   └── Core pipeline
│       ├── Task generation
│       ├── Two-agent review
│       ├── Mutation testing
│       └── Harbor task building
│
├── server.py
│   └── Lightweight Python web server
│       ├── Server-Sent Events (/stream)
│       └── In-memory BYOK handling
│
├── index.html
│   └── Mobile-responsive web interface
│       ├── GitHub repository URL input
│       ├── One-time API key input
│       ├── Model configuration
│       └── Live logs and results
│
├── grade.py
│   └── Harbor task verification and grading
│
├── run.yml
│   └── GitHub Actions workflow
│
├── data/
│   ├── draft_dataset.json
│   ├── final_dataset.json
│   └── ai_answers.jsonl
│
└── out/
    └── tasks/
        └── task_N/
            └── Generated Harbor task packages

⚙️ How It Works
Repository Input: Provide a public GitHub repository URL through the web interface.
Repository Scanning: Repo-Bench clones and analyzes the codebase.
Task Generation: Agent 1 identifies features and generates coding tasks.
Quality Assurance: Agent 2 reviews generated tasks and checks their quality.
Validation: The pipeline performs repository, oracle, and mutation checks.
Evaluation: AI-generated solutions are evaluated using the configured judge model.
Results: Generated datasets, evaluation results, and live execution logs are made available.
🚀 Quick Start
🌐 Web Front End (Recommended for Mobile / Codespaces)

Step 1: Open the Repository

Open the GitHub repository in a cloud development environment such as GitHub Codespaces.

Step 2: Start the Web Server

Open the terminal and execute:

bash
python3 server.py


Step 3: Open the Web Interface

Open the forwarded web server port in your browser.

Step 4: Configure Your Run

Enter your public GitHub repository URL.
Enter your one-time AI API key.
Configure the AI model settings if needed.
Start the pipeline.

Step 5: Monitor Results

Watch live execution logs and follow the pipeline until completion.

🐳 Optional: Harbor Docker Validation

For pallets/click Harbor Mode, install Harbor 0.25.x and pytest:

bash
pip install "harbor==0.25.*" pytest


This enables the Docker-based validation workflow.

🛠️ Tech Stack
Backend: Python
Frontend: HTML5, Tailwind CSS, Marked.js
AI: Google Gemini 3.1 Flash (OpenAI-compatible API)
AI Providers: OpenRouter, Groq, and custom endpoints
Containerization: Docker
Task Validation: Harbor 0.25.x and pytest
Communication: Server-Sent Events (SSE)
Automation: GitHub Actions
🎯 Project Goals

Repo-Bench aims to make AI coding evaluation more accessible, automated, and reproducible.

Generate coding tasks from real-world repositories.
Reduce the manual effort involved in creating coding benchmarks.
Validate generated tasks through independent agent review.
Evaluate AI coding solutions against repository-specific tests.
Support reproducible, isolated Docker-based evaluation.
Allow developers to use their own AI API keys.
🔮 Future Improvements
Expand support for additional repository types and programming languages.
Improve task-generation accuracy and test coverage.
Add more AI providers and model configurations.
Improve evaluation reporting and analytics.
Expand automated validation and benchmarking capabilities.
📜 License

This project is distributed under the MIT License.

👨‍💻 Author

Mohd Arhan

Built to explore automated coding benchmark generation, multi-agent evaluation, and AI-powered software testing.

⭐ If you find Repo-Bench useful, consider giving the repository a star!
