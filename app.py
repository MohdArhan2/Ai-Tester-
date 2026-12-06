import json
import os
import queue
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
REPOS_DIR = BASE_DIR / "repos"
RUNS_DIR = BASE_DIR / "runs"


def call_free_llm(endpoint: str, api_key: str, model: str, system_prompt: str, user_prompt: str, temp: float = 0.2) -> dict:
    payload = {
        "model": model,
        "temperature": temp,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"].strip()
    if raw.startswith("```"):
        lines = raw.splitlines()[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines)
    return json.loads(raw)


def scan_repo_files(github_url: str, run_id: str, log_fn) -> tuple[Path, list[dict]]:
    REPOS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = urllib.parse.quote(github_url, safe="").replace("%", "_")[-40:]
    target_dir = REPOS_DIR / f"{run_id}_{safe_name}"
    log_fn(f"[SCAN] Cloning repository from {github_url} ...")
    subprocess.run(["git", "clone", "--depth", "1", github_url, str(target_dir)], check=True)

    skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
    code_exts = {".py", ".js", ".ts", ".jsx", ".tsx", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".go", ".rs", ".java"}
    collected = []

    for root, dirs, files in os.walk(target_dir):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in sorted(files):
            fpath = Path(root) / fname
            if fpath.suffix.lower() in code_exts and fpath.stat().st_size < 120_000:
                rel = str(fpath.relative_to(target_dir))
                try:
                    content = fpath.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                collected.append({"path": rel, "snippet": content[:4500]})
                if len(collected) >= 8:
                    break
        if len(collected) >= 8:
            break

    log_fn(f"[SCAN] Analyzed {len(collected)} source files in {target_dir.name}.")
    return target_dir, collected


def run_workflow(github_url: str, api_key: str, endpoint: str, model: str, task_count: int, log_fn) -> dict:
    run_id = os.urandom(4).hex()
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    repo_dir = None
    try:
        # 1. Scan repository dynamically based on the given GitHub URL
        repo_dir, files = scan_repo_files(github_url, run_id, log_fn)
        file_index = [{"path": f["path"], "preview": f["snippet"][:1200]} for f in files]

        # 2. Agent 1: Analyze repo, create new feature ideas, problems, solutions & tests -> Draft Dataset
        log_fn("[AGENT 1] Analyzing codebase and generating feature ideas + coding problems...")
        draft_data = call_free_llm(
            endpoint,
            api_key,
            model,
            "You scan a repository and invent NEW feature ideas (never bug fixes). "
            "Return ONLY valid JSON: {\"repo_summary\": \"...\", \"problems\": ["
            "{\"id\": \"p1\", \"feature_idea\": \"...\", \"problem_prompt\": \"...\", "
            "\"target_files\": [\"path\"], \"reference_solution\": \"...\", \"test_code\": \"...\"}]}",
            json.dumps({"github_url": github_url, "task_count": task_count, "files": file_index}),
            temp=0.3,
        )
        draft_problems = draft_data.get("problems", [])[:task_count]
        draft_dataset = {
            "github_url": github_url,
            "repo_summary": draft_data.get("repo_summary", ""),
            "problems": draft_problems,
        }
        (run_dir / "draft_dataset.json").write_text(json.dumps(draft_dataset, indent=2), encoding="utf-8")
        log_fn(f"[DATASET] Saved draft_dataset.json with {len(draft_problems)} generated problems.")

        # 3. Agent 2: Check all questions, solutions & tests for bugs -> Final Dataset
        log_fn("[AGENT 2] Checking generated problems, solutions, and tests for bugs...")
        verified_problems = []
        for idx, prob in enumerate(draft_problems, start=1):
            log_fn(f"[AGENT 2] Inspecting problem {idx}/{len(draft_problems)} ({prob.get('id', f'p{idx}')})...")
            verdict = call_free_llm(
                endpoint,
                api_key,
                model,
                "You are a strict software QA agent. Check the coding problem, reference solution, and tests "
                "for logic bugs, syntax issues, unclear requirements, or broken tests. "
                "Return ONLY JSON: {\"passed\": true/false, \"bugs_found\": [\"...\"], \"cleaned_problem_prompt\": \"...\"}",
                json.dumps(prob),
                temp=0.0,
            )
            if verdict.get("passed"):
                clean_item = dict(prob)
                if verdict.get("cleaned_problem_prompt"):
                    clean_item["problem_prompt"] = verdict["cleaned_problem_prompt"]
                clean_item["qa_notes"] = verdict.get("bugs_found", [])
                verified_problems.append(clean_item)
                log_fn(f"[AGENT 2] APPROVED problem {idx} for final dataset.")
            else:
                log_fn(f"[AGENT 2] REJECTED problem {idx} (bugs: {verdict.get('bugs_found', [])}).")

        final_dataset = {
            "github_url": github_url,
            "verified_count": len(verified_problems),
            "problems": verified_problems,
        }
        (run_dir / "final_dataset.json").write_text(json.dumps(final_dataset, indent=2), encoding="utf-8")
        log_fn(f"[DATASET] Saved final_dataset.json with {len(verified_problems)} verified problems.")

        # 4. Ask the AI to solve each problem in final_dataset.json and show answers
        log_fn("[AI SOLVER] Testing AI on final dataset problems and generating answers...")
        answers = []
        for idx, item in enumerate(verified_problems, start=1):
            log_fn(f"[AI SOLVER] Generating answer for final problem {idx}/{len(verified_problems)}...")
            sol = call_free_llm(
                endpoint,
                api_key,
                model,
                "Solve the feature coding task clearly and accurately. "
                "Return ONLY JSON: {\"answer_summary\": \"...\", \"code_solution\": \"...\"}",
                json.dumps({"problem_prompt": item["problem_prompt"], "target_files": item.get("target_files", [])}),
                temp=0.2,
            )
            answers.append({
                "id": item.get("id", f"p{idx}"),
                "feature_idea": item.get("feature_idea", ""),
                "answer_summary": sol.get("answer_summary", ""),
                "code_solution": sol.get("code_solution", ""),
            })

        (run_dir / "ai_answers.json").write_text(json.dumps(answers, indent=2), encoding="utf-8")
        log_fn("[DONE] Completed repo scan, draft dataset, bug check, final dataset, and AI answers.")

        return {
            "run_id": run_id,
            "github_url": github_url,
            "draft_count": len(draft_problems),
            "final_count": len(verified_problems),
            "answers": answers,
        }
    finally:
        # Remove cloned repo after run so temporary workspace stays clean
        if repo_dir and repo_dir.exists():
            shutil.rmtree(repo_dir, ignore_errors=True)
        # Explicitly drop reference to one-time API key
        api_key = ""


HTML_PAGE = """<!doctype html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Repo Feature & AI Tester</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 720px; margin: 20px auto; padding: 0 14px; }
    label { display: block; margin-top: 12px; font-weight: 600; }
    input, button { width: 100%; padding: 10px; margin-top: 4px; box-sizing: border-box; }
    button { margin-top: 16px; cursor: pointer; font-weight: 700; }
    pre { background: #111; color: #eee; padding: 12px; border-radius: 6px; overflow-x: auto; white-space: pre-wrap; }
  </style>
</head>
<body>
  <h2>GitHub Feature Generator & AI Tester (Free Agents / One-Time Key)</h2>
  <p>Your API key is used once in memory for this run and is never saved.</p>
  <form id="runForm">
    <label>GitHub Repository URL
      <input type="url" name="github_url" placeholder="https://github.com/pallets/click" required>
    </label>
    <label>Free AI API Key (One-Time Use Only)
      <input type="password" name="api_key" placeholder="Paste free API key..." required>
    </label>
    <label>Free AI OpenAI-Compatible Endpoint URL
      <input type="text" name="endpoint" value="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions" required>
    </label>
    <label>Free Model Name
      <input type="text" name="model" value="gemini-2.5-flash" required>
    </label>
    <label>Number of Problems to Generate
      <input type="number" name="task_count" value="3" min="1" max="5" required>
    </label>
    <button type="submit">Scan Repo, Build Datasets & Test AI</button>
  </form>

  <h3>Live Working Log</h3>
  <pre id="liveLog">Waiting to start...</pre>

  <h3>Final AI Answers</h3>
  <pre id="answersBox">No answers yet.</pre>

  <script>
    const form = document.getElementById("runForm");
    const liveLog = document.getElementById("liveLog");
    const answersBox = document.getElementById("answersBox");

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      liveLog.textContent = "Starting job...\\n";
      answersBox.textContent = "Working...";

      const data = Object.fromEntries(new FormData(form).entries());
      // Clear password field immediately after capturing in JS object
      form.elements["api_key"].value = "";

      const res = await fetch("/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data)
      });
      const { job_id } = await res.json();

      const es = new EventSource(`/stream?job_id=${encodeURIComponent(job_id)}`);
      es.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.log) {
          liveLog.textContent += msg.log + "\\n";
          liveLog.scrollTop = liveLog.scrollHeight;
        }
        if (msg.done) {
          es.close();
          answersBox.textContent = JSON.stringify(msg.result.answers, null, 2);
        }
        if (msg.error) {
          es.close();
          liveLog.textContent += "[ERROR] " + msg.error + "\\n";
          answersBox.textContent = "Run failed.";
        }
      };
    });
  </script>
</body>
</html>
"""

JOBS: dict[str, queue.Queue] = {}


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_PAGE.encode("utf-8"))
        elif parsed.path == "/stream":
            qs = urllib.parse.parse_qs(parsed.query)
            job_id = qs.get("job_id", [""])[0]
            q = JOBS.get(job_id)
            if not q:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            while True:
                item = q.get()
                self.wfile.write(f"data: {json.dumps(item)}\n\n".encode("utf-8"))
                self.wfile.flush()
                if item.get("done") or item.get("error"):
                    JOBS.pop(job_id, None)
                    break
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/start":
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            job_id = os.urandom(6).hex()
            q: queue.Queue = queue.Queue()
            JOBS[job_id] = q

            def worker():
                try:
                    result = run_workflow(
                        github_url=body["github_url"].strip(),
                        api_key=body["api_key"].strip(),
                        endpoint=body["endpoint"].strip(),
                        model=body["model"].strip(),
                        task_count=int(body.get("task_count", 3)),
                        log_fn=lambda text: q.put({"log": text}),
                    )
                    q.put({"done": True, "result": result})
                except Exception as exc:
                    q.put({"error": str(exc)})
                finally:
                    body["api_key"] = ""

            threading.Thread(target=worker, daemon=True).start()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"job_id": job_id}).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()


if __name__ == "__main__":
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    HTTPServer(("0.0.0.0", 8000), AppHandler).serve_forever()
