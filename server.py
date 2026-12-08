#!/usr/bin/env python3
"""Web front end. Run: python3 server.py  then open http://localhost:8000
API keys arrive in the request, live only in memory for the run, are never written to disk or logs, and are dropped when the run ends."""
import json, os, secrets, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import app

ROOT = Path(__file__).resolve().parent
JOBS, COND, BUSY = {}, threading.Condition(), threading.Lock()


def emit(job, **ev):
    with COND:
        job.append(ev); COND.notify_all()


def collect(data, out, mode):
    J = lambda p: json.loads(p.read_text()) if p.exists() else []
    fin = json.loads((data / "final_dataset.json").read_text())
    meta = {k: v for k, v in fin["meta"].items() if k != "p2p"}
    val, ans = {r["task"]: r for r in J(out / "validation.json")}, {r["id"]: r for r in J(data / "ai_answers.json")}
    tasks = []
    for t in fin["tasks"]:
        pf = out / "tasks" / t["id"] / "solution/solution.patch"
        a = ans.get(t["id"]) or {}
        tasks.append({"id": t["id"], "title": t.get("title"), "category": t.get("category"), "instruction": t["instruction"],
                      "reference": (t.get("answer") or (pf.read_text() if pf.exists() else json.dumps(t.get("edits"), indent=1)))[:4000],
                      "issues": t.get("issues", []), "validation": val.get(t["id"]),
                      "ai": {k: v for k, v in a.items() if k not in ("edits", "answer")}, "ai_answer": (a.get("answer") or json.dumps(a.get("edits", ""), indent=1))[:3000] if a else ""})
    return {"meta": meta, "mode": mode, "tasks": tasks, "rejected": len(J(data / "rejected.json"))}


def work(job, b, jid):
    keys = [b.get(k) for k in ("key", "ver_key", "sut_key") if b.get(k)]
    def scrub(m):
        for k in keys:
            m = m.replace(k, "***")
        return m
    try:
        app.use({"gen": {"endpoint": b.get("endpoint"), "key": b.get("key"), "model": b.get("model")},
                 "ver": {"endpoint": b.get("ver_endpoint"), "key": b.get("ver_key"), "model": b.get("ver_model")},
                 "sut": {"endpoint": b.get("sut_endpoint"), "key": b.get("sut_key"), "model": b.get("sut_model")}})
        app.STOP.clear()
        app.LOG = lambda m: emit(job, log=scrub(str(m)))
        run = Path("runs") / jid
        app.OUT, app.DATA = run / "out", run / "data"
        mode = app.gen(b["url"].strip(), max(1, min(int(b.get("count") or 3), 8)))
        if mode == "harbor":
            app.check()
        app.test()
        emit(job, done=True, result=collect(app.DATA, app.OUT, mode))
    except app.Stopped:
        emit(job, stopped=True)
    except SystemExit as e:
        emit(job, error=scrub(str(e.code)))
    except Exception as e:
        emit(job, error=scrub(f"{type(e).__name__}: {e}"))
    finally:
        app.CFG.clear(); app.LOG = print; b.clear(); keys.clear(); BUSY.release()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):  # no access logs
        pass

    def reply(self, code, obj=None, ctype="application/json", raw=None):
        self.send_response(code); self.send_header("Content-Type", ctype); self.end_headers()
        self.wfile.write(raw if raw is not None else json.dumps(obj).encode())

    def do_GET(self):
        path, _, qs = self.path.partition("?")
        if path == "/":
            return self.reply(200, raw=(ROOT / "index.html").read_bytes(), ctype="text/html; charset=utf-8")
        job = JOBS.get(qs.removeprefix("job="))
        if path != "/stream" or job is None:
            return self.reply(404, {"error": "not found"})
        i = int(self.headers.get("Last-Event-ID", -1)) + 1
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Cache-Control", "no-cache"); self.end_headers()
        try:
            while True:
                with COND:
                    if i >= len(job) and job and any(k in job[-1] for k in ("done", "error", "stopped")):
                        return
                    while i >= len(job):
                        if not COND.wait(15):
                            break
                    batch = job[i:]
                if not batch:
                    self.wfile.write(b": ping\n\n"); self.wfile.flush(); continue
                for ev in batch:
                    self.wfile.write(f"id: {i}\ndata: {json.dumps(ev)}\n\n".encode()); i += 1
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_POST(self):
        if self.path == "/stop":
            try:
                job = JOBS.get(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))).get("job"))
            except ValueError:
                job = None
            if job is not None:
                app.STOP.set(); emit(job, log="[STOP] stop requested: finishing the current step and shutting down ...")
            return self.reply(200, {"ok": True})
        if self.path != "/start":
            return self.reply(404, {"error": "not found"})
        try:
            b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            assert str(b.get("key")).strip() and str(b.get("endpoint", "")).startswith("https://") and str(b.get("url", "")).strip()
        except (ValueError, AssertionError):
            return self.reply(400, {"error": "fill in the GitHub URL, an https endpoint and an API key"})
        if not BUSY.acquire(blocking=False):
            return self.reply(409, {"error": "another run is in progress; wait for it to finish"})
        jid = secrets.token_hex(6)
        job = JOBS[jid] = []
        threading.Thread(target=work, args=(job, b, jid), daemon=True).start()
        self.reply(200, {"job": jid})


if __name__ == "__main__":
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", 8000))
    print(f"open http://localhost:{port}")
    ThreadingHTTPServer((host, port), H).serve_forever()
