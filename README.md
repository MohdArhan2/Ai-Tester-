🚀 Repo-Bench
Dynamic GitHub Coding Task Factory & BYOK AI Tester

Turn any public GitHub repository into an AI-powered coding benchmark.

Repo-Bench automatically analyzes repositories, generates coding tasks, validates solutions, and evaluates AI-generated code through an intelligent two-agent pipeline.

✨ Key Features
🌐 Any Public Repository — Automatically clones and analyzes public GitHub repositories to identify coding features and generate tasks.
🤖 Two-Agent Pipeline — Generates coding tasks, reference solutions, and tests, followed by an independent quality review.
🐳 Harbor Integration — Docker-based task validation and grading for pallets/click using Harbor 0.25.x.
📊 Dataset Generation — Creates verified feature datasets for other public repositories.
🔑 BYOK Support — Bring your own API key with support for Gemini, OpenRouter, Groq, and compatible endpoints.
📡 Live Streaming Logs — Monitor repository scanning, task generation, validation, and AI evaluation in real time.
📱 Mobile-Friendly Interface — Run and monitor the entire pipeline through a responsive web interface.
🔄 How It Works

Repo-Bench follows an automated workflow from repository analysis to AI-powered evaluation.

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

📁 Project Structure
text
repo-bench/
│
├── app.py                  # Core pipeline and task generation
├── server.py               # Web server and BYOK handling
├── index.html              # Mobile-friendly web interface
├── grade.py                # Harbor verification and grading
├── run.yml                 # GitHub Actions workflow
│
├── data/
│   ├── draft_dataset.json
│   ├── final_dataset.json
│   └── ai_answers.jsonl
│
└── out/
    └── tasks/              # Generated Harbor task packages

🚀 Quick Start
1. Start the Server
bash
python3 server.py

2. Open the Web Interface

Open the forwarded server port in your browser.

3. Configure Your Run
Enter a public GitHub repository URL.
Provide your own AI API key.
Select your preferred AI model.
4. Run and Monitor

Start the pipeline and follow its progress through live streaming logs.

🐳 Optional: Harbor Validation

For pallets/click Docker-based validation:

bash
pip install "harbor==0.25.*" pytest

🛠️ Tech Stack
Component	Technology
Backend	Python
Frontend	HTML, Tailwind CSS, Marked.js
AI Models	Gemini and compatible API providers
AI Providers	OpenRouter, Groq
Validation	Docker, Harbor 0.25.x, pytest
Streaming	Server-Sent Events (SSE)
Automation	GitHub Actions
🎯 Vision

Making coding benchmarks easier to generate, validate, and evaluate.

Repo-Bench combines real-world repositories, multi-agent task generation, and AI-powered testing to simplify automated coding evaluation.

👨‍💻 Author

Mohd Arhan

📜 License

This project is licensed under the MIT License.
