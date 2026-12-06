#!/usr/bin/env python3
"""Task factory. pallets/click -> Docker-validated Harbor tasks; any other public GitHub repo -> dataset only.
  app.py gen <local_clone_or_url> [n] [ref]   scan -> agent 1 -> agent 2 -> data/*.json (+ out/tasks for click)
  app.py check                                harbor nop / oracle / mutation (click only)
  app.py test                                 AI under test solves each task and is graded
  app.py all <local_clone_or_url> [n] [ref]   gen + check + test
Env: API_KEY, API_ENDPOINT, GEN_MODEL, VERIFY_MODEL, TEST_MODEL (the web front end passes these in memory instead)"""
import ast, json, os, re, shutil, subprocess as sp, sys, tempfile, threading, time, urllib.error, urllib.request
from itertools import zip_longest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade import parse

E = os.environ
DEFAULT_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
DEFAULT_MODEL = "gemini-2.5-flash"
CFG, LOG = {}, print          # CFG lives in memory only; LOG is replaced by the web server
OUT, DATA = Path("out"), Path("data")
NAMES = {"gen": "agent 1", "ver": "agent 2", "sut": "AI under test"}
REPOS = {"pallets/click": dict(license="BSD-3-Clause", image="python:3.12-slim", testdir="tests",
                               install="pip install --no-cache-dir -e . pytest", test="python -m pytest -q -rA -p no:cacheprovider")}
SKIP = {"tests", "test", "__tests__", "docs", "examples", "node_modules", "vendor", "dist", "build", "target", "third_party", ".git", ".venv"}
EXTS = {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".c", ".cc", ".cpp", ".h", ".hpp", ".rb", ".cs", ".php", ".kt"}
SIG = re.compile(r"^\s*(?:export\s+|pub\s+|async\s+|public\s+|static\s+)*(?:def|class|function|func|fn|struct|interface)\s+\w+[^\n]*", re.M)

IDEA_SYS = ("You design hidden-test coding tasks for an existing repo. From the code digest invent n NEW features or behavior changes "
            "(never bug fixes; never something the repo already has; no vulnerabilities/exploits; nothing needing network or credentials). Tasks must differ "
            "in behavior, rules or interactions, not wording. The instruction is the ONLY thing the solver sees, so it must state the exact names, "
            "signatures, flags and messages the hidden tests use. category = short free-text tag. JSON only: "
            '{"ideas":[{"category":"","title":"","instruction":"","files":["existing paths"],"symbols":["function or class to edit"]}]}')
VER_SYS = ("Strict QA of benchmark tasks. Check: instruction states every name/flag/message the test relies on; test is correct and tests only "
           "stated behavior; edits implement the instruction and fit the source; feature is new (not already in the repo) and not a bug fix; no network/credentials; tasks don't duplicate each other. "
           'JSON only: {"verdicts":[{"i":0,"ok":true,"issues":[],"fixed":null}]} where fixed may be {"instruction":"","edits":[],"test":""}.')
SOLVE_SYS = ('Implement the task as exact search/replace edits (old must occur exactly once; old="" creates a file). '
             'JSON only: {"edits":[{"path":"","old":"","new":""}]}')
JUDGE_SYS = ('Compare the answer edits with the reference edits for the task. Pass only if the answer implements the behavior the instruction requires. '
             'JSON only: {"pass":true,"reason":"one line"}')


def impl_sys(validated):
    t = "a pytest file of plain test_ functions (no parametrize, no network)" if validated else "a test in the repo's own test framework (no network)"
    return ("For each idea write the reference change as exact search/replace edits against the shown source (old must occur exactly once "
            f'in the file; old="" creates a new file) plus {t} testing ONLY behavior stated in the instruction. JSON only: '
            '{"tasks":[{"i":0,"edits":[{"path":"","old":"","new":""}],"test":"code"}]}')


DOCKER = """FROM {image}
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN git clone {url} /app && git -C /app checkout {sha}
WORKDIR /app
RUN {install}
"""
TOML = """version = "1.0"
[metadata]
repo = {repo}
base_commit = "{sha}"
category = {cat}
license = "{lic}"
[verifier]
timeout_sec = 900
[agent]
timeout_sec = 900
"""
SOLVE = "#!/bin/bash\ncd /app && git apply /solution/solution.patch\n"
TEST = """#!/bin/bash
mkdir -p /logs/verifier
cp /tests/{tf} /app/{td}/{tf}
cd /app && python /tests/grade.py {cmd} {td}
"""


def use(c):  # c = {"gen": {key, endpoint, model}, "ver": {...}, "sut": {...}}; blanks inherit from "gen"
    CFG.clear()
    CFG["gen"] = {"endpoint": DEFAULT_ENDPOINT, "model": DEFAULT_MODEL, **{k: v for k, v in c.get("gen", {}).items() if v}}
    for r in ("ver", "sut"):
        CFG[r] = {**CFG["gen"], **{k: v for k, v in c.get(r, {}).items() if v}}


def env_cfg():
    return {"gen": {"key": E.get("API_KEY"), "endpoint": E.get("API_ENDPOINT"), "model": E.get("GEN_MODEL")},
            "ver": {"model": E.get("VERIFY_MODEL")}, "sut": {"model": E.get("TEST_MODEL")}}


def llm(role, system, user, temp=0.2):
    c = CFG[role]
    if not c.get("key"):
        sys.exit("missing API key")
    body = json.dumps({"model": c["model"], "temperature": temp, "messages": [
        {"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
    req = urllib.request.Request(c["endpoint"], body, {"Content-Type": "application/json", "Authorization": "Bearer " + c["key"]})
    for wait in (5, 15, 30, 60):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                txt = json.load(r)["choices"][0]["message"]["content"]
            return json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip())
        except (urllib.error.URLError, json.JSONDecodeError, KeyError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503):
                sys.exit(f"API error {e.code} from {NAMES[role]}: check its key, model name and endpoint")
            LOG(f"[API] {NAMES[role]} is rate-limited or sent a bad reply; retrying in {wait}s ...")
            time.sleep(wait)
    sys.exit(f"{NAMES[role]} kept failing; try again later or use another model")


def sh(*a, cwd=None):
    return sp.run(a, cwd=cwd, check=True, capture_output=True, text=True, timeout=300,
                  env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).stdout


def clone(url, sha=None, shallow=False):
    d = tempfile.mkdtemp()
    try:
        sh("git", "clone", "-q", *(["--depth", "1"] if shallow else []), "--", url, d)
        if sha:
            sh("git", "checkout", "-q", sha, cwd=d)
    except sp.CalledProcessError:
        sys.exit("could not clone: is the repo public and the URL correct?")
    return d


def scan(d, validated):
    exts, items = ({".py"} if validated else EXTS), []
    texts = {}
    for p in sorted(Path(d).rglob("*")):
        rel = p.relative_to(d)
        if p.suffix in exts and p.is_file() and not SKIP & set(rel.parts) and p.stat().st_size < 300_000:
            t = texts[str(rel)] = p.read_text(errors="ignore")
            sigs = [s.strip()[:90] for s in SIG.findall(t)][:20]
            if sigs:
                items.append((len(sigs), str(rel) + "\n  " + "\n  ".join(sigs) + "\n"))
    digest = ""
    for _, block in sorted(items, key=lambda x: -x[0]):  # files with the most functions first
        if len(digest) + len(block) > 12000:
            break
        digest += block
    return texts, digest


def ex(t, texts, cap=9000):  # show only the code around the symbols to edit: cheaper and anchors stay unique
    out = {}
    for f in t.get("files", []):
        lines, parts = texts.get(f, "").splitlines(), []
        for s in t.get("symbols", []):
            for i, l in enumerate(lines):
                if re.search(rf"\b(def|class|function|func|fn|struct|interface)\s+{re.escape(s.split('.')[-1])}\b", l):
                    parts.append("\n".join(lines[i:i + 70])); break
        if f in texts:
            out[f] = ("\n...\n".join(parts) or texts[f])[:cap]
    return out


def apply(d, edits):
    root = Path(d).resolve()
    for e in edits:
        p = (root / e["path"]).resolve()
        if root not in p.parents or p.relative_to(root).parts[0] in SKIP:
            raise ValueError("bad path")
        old = p.read_text() if p.exists() else None
        if e.get("old"):
            if old is None or old.count(e["old"]) != 1:
                raise ValueError("anchor")
            new = old.replace(e["old"], e["new"])
        elif old is None:
            new = e["new"]
        else:
            raise ValueError("exists")
        if p.suffix == ".py":
            ast.parse(new)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(new)


def patch_of(d, edits):
    try:
        apply(d, edits); sh("git", "add", "-N", ".", cwd=d)
        return sh("git", "diff", cwd=d) or None
    except (ValueError, SyntaxError, KeyError, TypeError, AttributeError, OSError, sp.CalledProcessError):
        return None
    finally:
        sh("git", "reset", "-q", "--hard", cwd=d); sh("git", "clean", "-fdq", cwd=d)


def f2p_ids(src, tf):
    ids = []
    for n in ast.parse(src).body:
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test"):
            ids.append(f"tests/{tf}::{n.name}")
        elif isinstance(n, ast.ClassDef) and n.name.startswith("Test"):
            ids += [f"tests/{tf}::{n.name}::{m.name}" for m in n.body if isinstance(m, ast.FunctionDef) and m.name.startswith("test")]
    return ids


def why_bad(d, t, validated):  # None = passes the free deterministic checks; else the rejection reason
    try:
        if not (t["instruction"].strip() and t["test"].strip()):
            return "empty instruction or test"
        if re.search(r"\b(socket|urllib|requests|httpx|http\.client)\b", t["test"]):
            return "test uses network"
        if validated:
            ast.parse(t["test"])
            if "parametrize" in t["test"] or not f2p_ids(t["test"], "x.py"):
                return "test needs plain test_ functions"
        if not patch_of(d, t["edits"]):
            return "edits do not apply cleanly"
    except (SyntaxError, KeyError, TypeError, AttributeError) as e:
        return f"invalid draft ({type(e).__name__})"


def build(dest, t, patch, meta):
    d, cfg, tf = Path(dest), REPOS[meta["repo"]], f"test_{t['id']}.py"
    shutil.rmtree(d, ignore_errors=True)
    for s in ("environment", "solution", "tests"):
        (d / s).mkdir(parents=True)
    (d / "instruction.md").write_text(t["instruction"].strip() + "\n")
    (d / "task.toml").write_text(TOML.format(repo=json.dumps(meta["repo"]), sha=meta["sha"], cat=json.dumps(t["category"]), lic=cfg["license"]))
    (d / "environment/Dockerfile").write_text(DOCKER.format(image=cfg["image"], url=meta["url"], sha=meta["sha"], install=cfg["install"]))
    (d / "solution/solution.patch").write_text(patch)
    (d / "solution/solve.sh").write_text(SOLVE)
    (d / "tests" / tf).write_text(t["test"])
    (d / "tests/fail_to_pass.json").write_text(json.dumps(f2p_ids(t["test"], tf), indent=1))
    (d / "tests/pass_to_pass.json").write_text(json.dumps(meta["p2p"]))
    (d / "tests/test.sh").write_text(TEST.format(tf=tf, td=cfg["testdir"], cmd=cfg["test"]))
    shutil.copy(Path(__file__).resolve().parent / "grade.py", d / "tests/grade.py")
    for s in ("solution/solve.sh", "tests/test.sh"):
        (d / s).chmod(0o755)


def norm(u):
    u = u.strip().removesuffix(".git").rstrip("/")
    m = re.match(r"(?:git@github\.com:|https://github\.com/)([\w.-]+/[\w.-]+)$", u)
    return m[1] if m else sys.exit("enter a public GitHub repo URL like https://github.com/owner/repo")


def source(arg, ref):  # -> (working copy at the starting commit, "owner/repo")
    if Path(arg).is_dir():
        if sh("git", "status", "--porcelain", cwd=arg).strip():
            sys.exit("the clone has uncommitted changes; tasks must start from an unmodified commit")
        d = tempfile.mkdtemp() + "/r"
        shutil.copytree(arg, d, symlinks=True)
        return d, norm(E.get("REPO_URL") or sh("git", "config", "--get", "remote.origin.url", cwd=arg))
    repo = norm(arg)
    d = clone(f"https://github.com/{repo}", shallow=repo not in REPOS)
    if repo in REPOS:  # Docker-validated mode starts from a release tag
        try:
            ref = ref or sh("git", "describe", "--tags", "--abbrev=0", cwd=d).strip()
        except sp.CalledProcessError:
            pass
        if ref:
            sh("git", "checkout", "-q", ref, cwd=d)
    return d, repo


def baseline(meta):  # build the task image once; the existing suite must pass offline at this commit
    cfg, tag = REPOS[meta["repo"]], "repo-bench-" + meta["sha"][:12]
    try:
        sp.run(["docker", "build", "-q", "-t", tag, "-"], input=DOCKER.format(image=cfg["image"], url=meta["url"], sha=meta["sha"], install=cfg["install"]),
               text=True, check=True, capture_output=True, timeout=1800)
        out = sp.run(["docker", "run", "--rm", "--network", "none", tag, *cfg["test"].split(), cfg["testdir"]],
                     capture_output=True, text=True, timeout=3600).stdout
    except (FileNotFoundError, sp.CalledProcessError):
        sys.exit("Docker is not available or the image failed to build (run this inside a Codespace or on a machine with Docker)")
    bad = re.findall(r"^(?:FAILED|ERROR) .+$", out, re.M)
    if bad or not parse(out):
        sys.exit(f"existing tests do not all pass offline at {meta['sha']} ({bad[:3]}); choose another ref")
    return sorted(parse(out))


def gen(arg, n=5, ref=None):
    d, repo = source(arg, ref)
    v = repo in REPOS
    try:
        meta = {"repo": repo, "url": f"https://github.com/{repo}", "sha": sh("git", "rev-parse", "HEAD", cwd=d).strip(), "mode": "harbor" if v else "dataset"}
        LOG(f"[SCAN] {repo} at commit {meta['sha'][:10]}. Mode: " + ("Docker-validated Harbor tasks" if v else "dataset only (no Docker validation for this repo)"))
        if v:
            LOG("[BASELINE] building the Docker image and running the repo's existing tests offline (can take several minutes) ...")
            meta["p2p"] = baseline(meta)
            LOG(f"[BASELINE] {len(meta['p2p'])} existing tests pass at this commit")
        texts, digest = scan(d, v)
        if not digest:
            sys.exit("no readable source code found in this repo")
        LOG(f"[SCAN] read {len(texts)} source files; sending a {len(digest)}-character digest to agent 1")
        LOG("[AGENT 1] inventing feature ideas ...")
        ideas = llm("gen", IDEA_SYS, json.dumps({"n": n + 2, "digest": digest}), 0.5).get("ideas", [])
        LOG(f"[AGENT 1] got {len(ideas)} ideas; writing reference solutions and tests ...")
        src = [{"i": i, "idea": x, "source": ex(x, texts)} for i, x in enumerate(ideas)]
        impl = llm("gen", impl_sys(v), json.dumps(src), 0.2).get("tasks", [])
        drafts, rej = [], []
        for t in impl:
            if isinstance(t.get("i"), int) and 0 <= t["i"] < len(ideas):
                t = {**ideas[t["i"]], **t}
                r = why_bad(d, t, v)
                LOG(f"[CHECK] draft '{t.get('title')}': " + (f"rejected ({r})" if r else "passes automatic checks"))
                (rej.append({"title": t.get("title"), "stage": "automatic-checks", "reason": r}) if r else drafts.append(t))
        DATA.mkdir(parents=True, exist_ok=True)
        (DATA / "draft_dataset.json").write_text(json.dumps({"meta": {k: x for k, x in meta.items() if k != "p2p"}, "tasks": drafts}, indent=1))

        LOG(f"[AGENT 2] reviewing {len(drafts)} drafts for bugs, vague wording and duplicates ...")
        view = [{"i": i, "instruction": t["instruction"], "edits": t["edits"], "test": t["test"], "source": ex(t, texts)} for i, t in enumerate(drafts)]
        good = []
        for vd in (llm("ver", VER_SYS, json.dumps(view), 0).get("verdicts", []) if drafts else []):
            k = vd.get("i")
            if not (isinstance(k, int) and 0 <= k < len(drafts)):
                continue
            t = drafts[k]
            if not vd.get("ok"):
                fx = vd.get("fixed") or {}
                t = {**t, **{a: fx[a] for a in ("instruction", "edits", "test") if a in fx}, "fixed": True}
                r = "agent 2 dropped it" if not fx else why_bad(d, t, v)
                if r:
                    LOG(f"[AGENT 2] '{t.get('title')}': dropped ({r}; issues: {vd.get('issues', [])})")
                    rej.append({"title": t.get("title"), "stage": "agent2", "reason": r, "issues": vd.get("issues", [])}); continue
                LOG(f"[AGENT 2] '{t.get('title')}': fixed ({vd.get('issues', [])})")
            else:
                LOG(f"[AGENT 2] '{t.get('title')}': approved")
            good.append({**t, "issues": vd.get("issues", [])})
        by = {}
        for t in good:
            by.setdefault(t["category"], []).append(t)
        final = [dict(t, id=f"task_{i + 1}") for i, t in enumerate([t for grp in zip_longest(*by.values()) for t in grp if t][:n])]  # spread across categories
        if not v:
            final = [{**t, "source": ex(t, texts)} for t in final]
        if len(final) < n:
            LOG(f"[WARN] only {len(final)} of {n} tasks survived review; run again for more")
        (DATA / "final_dataset.json").write_text(json.dumps({"meta": meta, "tasks": final}, indent=1))
        (DATA / "rejected.json").write_text(json.dumps(rej, indent=1))
        if v:
            for t in final:
                LOG(f"[BUILD] writing Harbor task folder {t['id']} ...")
                build(OUT / "tasks" / t["id"], t, patch_of(d, t["edits"]), meta)
        LOG(f"[DATASET] saved final_dataset.json: {len(final)} verified tasks, {len(rej)} rejected")
        return meta["mode"]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def run(task, agent, tag):
    log = OUT / "logs" / f"{Path(task).name}_{tag}"
    shutil.rmtree(log, ignore_errors=True)
    try:
        p = sp.Popen(["harbor", "run", "-p", str(task), "-a", agent, "-k", "1", "-o", str(log), "--no-delete", "-y"],
                     stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
    except FileNotFoundError:
        sys.exit('Harbor is not installed: pip install "harbor==0.25.*"')
    timer = threading.Timer(3600, p.kill); timer.start()
    try:
        for line in p.stdout:
            if line.strip():
                LOG("   harbor| " + line.rstrip()[:160])
        p.wait()
    finally:
        timer.cancel()
    r = sorted(log.rglob("reward.txt"))
    return float(r[0].read_text()) if r else None  # None = environment crash


SWAPS = [("==", "!="), ("!=", "=="), (" < ", " > "), (" > ", " < "), (" and ", " or "), (" or ", " and "), ("True", "False"), ("False", "True")]


def mutate(patch):  # break one condition on an added non-test code line of solution.patch
    lines, cur = patch.splitlines(True), ""
    for i, l in enumerate(lines):
        if l.startswith("+++ "):
            cur = l
        elif re.match(r"\+\s*(if|elif|while|return|assert)\b", l) and "tests/" not in cur:
            for a, b in SWAPS:
                if a in l[1:]:
                    lines[i] = "+" + l[1:].replace(a, b, 1)
                    return "".join(lines)


def check():
    res = []
    if not (OUT / "tasks").exists():
        return False
    for t in sorted((OUT / "tasks").iterdir()):
        LOG(f"[CHECK] {t.name}: running Harbor without the solution (nop, must score 0) ...")
        nop = run(t, "nop", "nop")
        LOG(f"[CHECK] {t.name}: running Harbor with the reference solution (oracle, must score 1) ...")
        orc, mut = run(t, "oracle", "oracle"), None
        m = mutate((t / "solution/solution.patch").read_text())
        if m:
            LOG(f"[CHECK] {t.name}: breaking the solution on purpose (mutation test, must score below 1) ...")
            w = OUT / "work" / t.name
            shutil.rmtree(w, ignore_errors=True); shutil.copytree(t, w)
            (w / "solution/solution.patch").write_text(m)
            mut = run(w, "oracle", "mutation")
        res.append({"task": t.name, "nop": nop, "oracle": orc, "mutation": mut, "ok": nop == 0 and orc == 1 and mut is not None and mut < 1})
        LOG(f"[CHECK] {t.name}: nop={nop} oracle={orc} mutation={mut} -> " + ("VALID" if res[-1]["ok"] else "INVALID"))
    (OUT / "validation.json").write_text(json.dumps(res, indent=1))
    return all(r["ok"] for r in res)


def test():
    D = json.loads((DATA / "final_dataset.json").read_text()); meta, rows = D["meta"], []
    if meta.get("mode", "harbor") == "dataset":
        for t in D["tasks"]:
            LOG(f"[AI TEST] {t['id']}: the AI under test writes its solution ...")
            edits = llm("sut", SOLVE_SYS, json.dumps({"task": t["instruction"], "source": t["source"]})).get("edits", [])
            LOG(f"[AI TEST] {t['id']}: a judge compares it with the reference ...")
            j = llm("ver", JUDGE_SYS, json.dumps({"task": t["instruction"], "reference": t["edits"], "answer": edits}), 0)
            rows.append({"id": t["id"], "edits": edits, "pass": bool(j.get("pass")), "reason": j.get("reason", "")})
            LOG(f"[AI TEST] {t['id']}: " + ("PASS" if rows[-1]["pass"] else "FAIL") + f" - {rows[-1]['reason']}")
    else:
        v = OUT / "validation.json"
        good = {r["task"] for r in json.loads(v.read_text()) if r["ok"]} if v.exists() else None
        d = clone(meta["url"], meta["sha"])
        try:
            texts, _ = scan(d, True)
            for t in D["tasks"]:
                if good is not None and t["id"] not in good:
                    continue
                LOG(f"[AI TEST] {t['id']}: the AI under test writes its solution ...")
                edits = llm("sut", SOLVE_SYS, json.dumps({"task": t["instruction"], "source": ex(t, texts)})).get("edits", [])
                patch, reward = patch_of(d, edits), None
                if patch:
                    LOG(f"[AI TEST] {t['id']}: grading its patch with the hidden tests in Docker ...")
                    build(OUT / "eval" / t["id"], t, patch, meta)
                    reward = run(OUT / "eval" / t["id"], "oracle", "ai")
                else:
                    LOG(f"[AI TEST] {t['id']}: its edits did not apply cleanly (counts as a fail)")
                rows.append({"id": t["id"], "edits": edits, "reward": reward})
                LOG(f"[AI TEST] {t['id']}: reward {reward}")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    (DATA / "ai_answers.json").write_text(json.dumps(rows, indent=1))
    LOG(f"[DONE] AI solved {sum(r.get('reward') == 1 or r.get('pass') is True for r in rows)} of {len(rows)} tasks")


if __name__ == "__main__":
    a = sys.argv[1:]
    use(env_cfg())
    if a[:1] in (["gen"], ["all"]) and len(a) > 1:
        mode = gen(a[1], int(a[2]) if len(a) > 2 else 5, a[3] if len(a) > 3 else None)
        if a[0] == "all":
            if mode == "harbor":
                check()
            test()
    elif a[:1] == ["check"]:
        sys.exit(0 if check() else 1)
    elif a[:1] == ["test"]:
        test()
    else:
        sys.exit(__doc__)
