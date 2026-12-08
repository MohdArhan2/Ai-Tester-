#!/usr/bin/env python3
"""Task factory. pallets/click -> Docker-validated Harbor tasks; other code repos -> judged feature tasks;
any other data (Drive/Docs/Sheets/Dropbox/OneDrive/direct links, zips, folders) -> grounded Q&A tasks.
  app.py gen <path_or_link> [n] [ref]   load -> agent 1 -> agent 2 -> data/*.json (+ out/tasks for click)
  app.py check                                harbor nop / oracle / mutation (click only)
  app.py test                                 AI under test solves each task and is graded
  app.py all <path_or_link> [n] [ref]   gen + check + test
Env: API_KEY, API_ENDPOINT, GEN_MODEL, VERIFY_MODEL, TEST_MODEL (the web front end passes these in memory instead)"""
import ast, base64, hashlib, ipaddress, json, mimetypes, os, re, shutil, socket, subprocess as sp, sys, tarfile, tempfile, threading, time
import urllib.error, urllib.parse, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade import parse

E = os.environ
DEFAULT_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
DEFAULT_MODEL = "gemini-3.8-flash"
CFG, LOG = {}, print          # CFG lives in memory only; LOG is replaced by the web server
STOP, PL = threading.Event(), threading.Lock()
WORKERS = int(E.get("WORKERS") or 2)
TIMEOUT = int(E.get("LLM_TIMEOUT") or 300)
WAITS = (5, 15, 30, 60)
GH = re.compile(r"(?:git@github\.com:|https://github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?$")
TEXT = {".txt", ".md", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".xml", ".html", ".htm", ".log", ".ini", ".toml", ".tex"}


class Stopped(Exception):
    pass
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
VER_SYS = ("Strict QA of benchmark tasks. Check: instruction is unambiguous and self-contained; the reference (answer, or edits+test) is correct and fits the shown source; "
           "code tasks: test checks only stated behavior, feature is new not a bug fix, no network/credentials; no duplicate tasks. "
           'JSON only: {"verdicts":[{"i":0,"ok":true,"issues":[],"fixed":null}]} where fixed is null or an object with the corrected fields.')
QA_SYS = ("From the data write n question/answer tasks, each answerable ONLY from the data, with one unambiguous answer, testing different skills "
          "(lookup, comparison, inference). file = a path shown; quote = exact text (under 200 chars) copied from that file that supports the answer. "
          'JSON only: {"tasks":[{"category":"","title":"","instruction":"question","answer":"","file":"","quote":""}]}')
SOLVE_QA = 'Answer using only the given source. JSON only: {"answer":"..."}'
SOLVE_SYS = ('Implement the task as exact search/replace edits (old must occur exactly once; old="" creates a file). '
             'JSON only: {"edits":[{"path":"","old":"","new":""}]}')
JUDGE_SYS = ('Compare the answer with the reference for the task. Pass only if the answer satisfies what the task requires. '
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


def watch(p, limit):  # kill the process on Stop or timeout
    def w():
        t0 = time.time()
        while p.poll() is None:
            if STOP.is_set() or time.time() - t0 > limit:
                p.kill(); return
            time.sleep(.3)
    threading.Thread(target=w, daemon=True).start()


def sh(*a, cwd=None, inp=None, t=300, check=True):
    p = sp.Popen(a, cwd=cwd, stdin=sp.PIPE if inp else None, stdout=sp.PIPE, stderr=sp.PIPE, text=True,
                 env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    watch(p, t)
    out, err = p.communicate(inp)
    if STOP.is_set():
        raise Stopped
    if check and p.returncode:
        raise sp.CalledProcessError(p.returncode, a, out, err)
    return out


def pmap(f, xs):
    with ThreadPoolExecutor(WORKERS) as x:
        return list(x.map(f, xs))


def llm(role, system, user, temp=0.2):
    c = CFG[role]
    if not c.get("key"):
        sys.exit("missing API key")
    body = json.dumps({"model": c["model"], "temperature": temp, "messages": [
        {"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
    req = urllib.request.Request(c["endpoint"], body, {"Content-Type": "application/json", "Authorization": "Bearer " + c["key"]})
    for wait in WAITS:
        if STOP.is_set():
            raise Stopped
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                txt = json.load(r)["choices"][0]["message"]["content"]
            return json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip())
        except (OSError, json.JSONDecodeError, KeyError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503):
                sys.exit(f"API error {e.code} from {NAMES[role]}: check its key, model name and endpoint")
            LOG(f"[API] {NAMES[role]} timed out, was rate-limited or sent a bad reply ({type(e).__name__}); retrying in {wait}s ...")
            for _ in range(int(wait * 2)):
                if STOP.is_set():
                    raise Stopped
                time.sleep(.5)
    sys.exit(f"{NAMES[role]} kept failing; try again later or use another model")


def clone(url, sha=None, shallow=False):
    d = tempfile.mkdtemp()
    try:
        sh("git", "clone", "-q", *(["--depth", "1"] if shallow else []), "--", url, d)
        if sha:
            sh("git", "checkout", "-q", sha, cwd=d)
    except sp.CalledProcessError:
        sys.exit("could not clone: is the repo public and the URL correct?")
    return d


# ---------- loading any kind of data ----------
def read_any(p):
    s = p.suffix.lower()
    try:
        if s in TEXT or s in EXTS:
            return p.read_text(errors="ignore")[:300_000]
        if s in (".docx", ".pptx", ".xlsx"):
            with zipfile.ZipFile(p) as z:
                xml = " ".join(z.read(n).decode("utf8", "ignore") for n in z.namelist()
                               if re.match(r"(word/document|ppt/slides/slide\d+|xl/sharedStrings)\.xml$", n))
            return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))[:300_000]
        if s == ".pdf":
            return sh("pdftotext", "-q", str(p), "-")[:300_000]
    except (OSError, zipfile.BadZipFile, sp.CalledProcessError):
        pass
    return ""


def read_all(d):
    texts, skipped = {}, set()
    for p in sorted(Path(d).rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            t = read_any(p)
            if t.strip():
                texts[str(p.relative_to(d))] = t
            else:
                skipped.add(p.suffix.lower() or "?")
    return texts, skipped


def direct(url):  # share link -> direct download link
    u = urllib.parse.urlparse(url); h, kind = u.netloc.lower(), u.path.split("/")[1:2] or [""]
    m = re.search(r"/d/([\w-]+)", u.path) or re.search(r"[?&]id=([\w-]+)", u.query)
    if h == "docs.google.com" and m and kind[0] in ("document", "spreadsheets", "presentation"):
        end = {"document": "export?format=txt", "spreadsheets": "export?format=csv", "presentation": "export/pptx"}[kind[0]]
        return f"https://docs.google.com/{kind[0]}/d/{m[1]}/{end}"
    if h == "drive.google.com" and m:
        return f"https://drive.google.com/uc?export=download&id={m[1]}"
    if h.endswith("dropbox.com"):
        b = re.sub(r"[?&]dl=0", "", url)
        return b + ("&" if "?" in b else "?") + "dl=1"
    if h.endswith(("1drv.ms", "onedrive.live.com")):
        return "https://api.onedrive.com/v1.0/shares/u!" + base64.urlsafe_b64encode(url.encode()).decode().rstrip("=") + "/root/content"
    return url


def public_https(url):  # refuse non-https and private/internal addresses
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or not u.hostname:
        sys.exit("only https links are allowed")
    try:
        if not all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(u.hostname, None)):
            sys.exit("that address is not public")
    except socket.gaierror:
        sys.exit("could not resolve that link's host")


class Safe(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        public_https(newurl)
        return super().redirect_request(req, fp, code, msg, hdrs, newurl)


def unpack(f, d):  # zip / tar -> files (safe extraction, size capped)
    if zipfile.is_zipfile(f):
        with zipfile.ZipFile(f) as z:
            if sum(i.file_size for i in z.infolist()) > 500_000_000:
                sys.exit("archive is too large when unpacked")
            z.extractall(d)
    elif tarfile.is_tarfile(f):
        try:
            with tarfile.open(f) as t:
                t.extractall(d, filter="data")
        except TypeError:
            sys.exit("tar files need Python 3.12 or newer; use a zip instead")
    else:
        return
    Path(f).unlink()


def fetch(link):  # any public link -> directory of files
    d = tempfile.mkdtemp()
    if "drive.google.com" in link and "/folders/" in link:
        LOG("[LOAD] downloading a Google Drive folder with gdown ...")
        try:
            sh("gdown", "--folder", link, "-O", d, "-q", t=1800)
        except FileNotFoundError:
            sys.exit("Drive folders need gdown (pip install gdown), or share one zip file instead")
        return d
    url = direct(link); public_https(url)
    LOG(f"[LOAD] downloading from {urllib.parse.urlparse(url).netloc} ...")
    try:
        return _download(url, d)
    except (OSError, ValueError) as e:
        sys.exit(f"could not download that link ({type(e).__name__}); check it is public and try again")


def _download(url, d):
    with urllib.request.build_opener(Safe).open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        ctype = r.headers.get("Content-Type", "").split(";")[0]
        name = re.sub(r"[^\w.-]", "_", r.headers.get_filename() or Path(urllib.parse.urlparse(url).path).name or "download")[:80]
        if not Path(name).suffix:
            name += mimetypes.guess_extension(ctype) or ".txt"
        if ctype == "text/html" and "google.com" in url and "export" in url:
            sys.exit("Google returned a web page: share the file as 'Anyone with the link can view', and keep large files under ~25 MB")
        n = 0
        with open(Path(d) / name, "wb") as f:
            while chunk := r.read(1 << 20):
                if STOP.is_set():
                    raise Stopped
                n += len(chunk)
                if n > 100_000_000:
                    sys.exit("download is larger than 100 MB")
                f.write(chunk)
    unpack(Path(d) / name, d)
    return d


def source(arg, ref):  # -> (dir, name, url, is_code_repo)
    arg = arg.strip(); gh = GH.match(arg)
    if Path(arg).is_dir():
        d = tempfile.mkdtemp() + "/r"
        if (Path(arg) / ".git").exists():
            if sh("git", "status", "--porcelain", cwd=arg).strip():
                sys.exit("the clone has uncommitted changes; tasks must start from an unmodified commit")
            shutil.copytree(arg, d, symlinks=True)
            m = GH.match((E.get("REPO_URL") or sh("git", "config", "--get", "remote.origin.url", cwd=arg)).strip())
            return d, (m[1] if m else Path(arg).name), (f"https://github.com/{m[1]}" if m else arg), True
        shutil.copytree(arg, d)
        return d, Path(arg).name, arg, False
    if gh:
        repo = gh[1]
        d = clone(f"https://github.com/{repo}", shallow=repo not in REPOS)
        if repo in REPOS:  # Docker-validated mode starts from a release tag
            try:
                ref = ref or sh("git", "describe", "--tags", "--abbrev=0", cwd=d).strip()
            except sp.CalledProcessError:
                pass
            if ref:
                sh("git", "checkout", "-q", ref, cwd=d)
        return d, repo, f"https://github.com/{repo}", True
    u = urllib.parse.urlparse(arg)
    return fetch(arg), (u.netloc + u.path)[:60], f"{u.scheme}://{u.netloc}{u.path}", False  # query string may hold a share token: not stored


# ---------- code tasks ----------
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
    with PL:  # the working copy is shared between threads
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


def baseline(meta):  # build the task image once; the existing suite must pass offline at this commit
    cfg, tag = REPOS[meta["repo"]], "repo-bench-" + meta["sha"][:12]
    try:
        sh("docker", "build", "-q", "-t", tag, "-", inp=DOCKER.format(image=cfg["image"], url=meta["url"], sha=meta["sha"], install=cfg["install"]), t=1800)
        out = sh("docker", "run", "--rm", "--network", "none", tag, *cfg["test"].split(), cfg["testdir"], t=3600, check=False)
    except (FileNotFoundError, sp.CalledProcessError):
        sys.exit("Docker is not available or the image failed to build (run this inside a Codespace or on a machine with Docker)")
    bad = re.findall(r"^(?:FAILED|ERROR) .+$", out, re.M)
    if bad or not parse(out):
        sys.exit(f"existing tests do not all pass offline at {meta['sha']} ({bad[:3]}); choose another ref")
    return sorted(parse(out))


# ---------- shared steps ----------
def save(name, meta, tasks):
    DATA.mkdir(parents=True, exist_ok=True)
    m = {k: x for k, x in meta.items() if k != "p2p"} if name == "draft" else meta
    (DATA / f"{name}_dataset.json").write_text(json.dumps({"meta": m, "tasks": tasks}, indent=1))


def review(drafts, view, keys, bad):  # agent 2: approve / fix / drop, all drafts in one call
    good, rej = [], []
    LOG(f"[AGENT 2] reviewing {len(drafts)} drafts for mistakes, vague wording and duplicates ...")
    for vd in (llm("ver", VER_SYS, json.dumps(view), 0).get("verdicts", []) if drafts else []):
        k = vd.get("i")
        if not (isinstance(k, int) and 0 <= k < len(drafts)):
            continue
        t, iss = drafts[k], vd.get("issues", [])
        if not vd.get("ok"):
            fx = vd.get("fixed") or {}
            t = {**t, **{a: fx[a] for a in keys if a in fx}, "fixed": True}
            r = "agent 2 dropped it" if not fx else bad(t)
            if r:
                LOG(f"[AGENT 2] '{t.get('title')}': dropped ({r}; {iss})")
                rej.append({"title": t.get("title"), "stage": "agent2", "reason": r, "issues": iss}); continue
            LOG(f"[AGENT 2] '{t.get('title')}': fixed ({iss})")
        else:
            LOG(f"[AGENT 2] '{t.get('title')}': approved")
        good.append({**t, "issues": iss})
    return good, rej


def finalize(good, n):  # spread across categories, number the tasks
    by = {}
    for t in good:
        by.setdefault(t.get("category") or "general", []).append(t)
    final = [dict(t, id=f"task_{i + 1}") for i, t in enumerate([t for g in zip_longest(*by.values()) for t in g if t][:n])]
    if len(final) < n:
        LOG(f"[WARN] only {len(final)} of {n} tasks survived review; run again for more")
    return final


def gen(arg, n=5, ref=None):
    d, name, url, code = source(arg, ref)
    pool = ThreadPoolExecutor(1)
    try:
        return gen_code(d, name, url, n, pool) if code else gen_qa(d, name, url, n)
    finally:
        pool.shutdown(wait=False); shutil.rmtree(d, ignore_errors=True)


def gen_code(d, repo, url, n, pool):
    v = repo in REPOS
    meta = {"repo": repo, "url": url, "sha": sh("git", "rev-parse", "HEAD", cwd=d).strip(), "mode": "harbor" if v else "dataset"}
    LOG(f"[SCAN] {repo} at commit {meta['sha'][:10]}. Mode: " + ("Docker-validated Harbor tasks" if v else "code tasks judged by a model (no Docker setup for this repo)"))
    bl = pool.submit(baseline, meta) if v else None
    if v:
        LOG("[BASELINE] building the Docker image and running the existing tests in the background ...")
    texts, digest = scan(d, v)
    if not digest:
        sys.exit("no readable source code found in this repo")
    LOG(f"[SCAN] read {len(texts)} source files; sending a {len(digest)}-character digest to agent 1")
    LOG("[AGENT 1] inventing feature ideas ...")
    ideas = llm("gen", IDEA_SYS, json.dumps({"n": n + 2, "digest": digest}), 0.5).get("ideas", [])
    LOG(f"[AGENT 1] got {len(ideas)} ideas; writing solutions and tests, {WORKERS} at a time ...")
    one = lambda ix: llm("gen", impl_sys(v), json.dumps([{"i": ix[0], "idea": ix[1], "source": ex(ix[1], texts)}]), 0.2).get("tasks", [])
    impl = [t for ts in pmap(one, list(enumerate(ideas))) for t in ts]
    drafts, rej = [], []
    for t in impl:
        if isinstance(t.get("i"), int) and 0 <= t["i"] < len(ideas):
            t = {**ideas[t["i"]], **t}
            r = why_bad(d, t, v)
            LOG(f"[CHECK] draft '{t.get('title')}': " + (f"rejected ({r})" if r else "passes automatic checks"))
            (rej.append({"title": t.get("title"), "stage": "automatic-checks", "reason": r}) if r else drafts.append(t))
    save("draft", meta, drafts)
    view = [{"i": i, "instruction": t["instruction"], "edits": t["edits"], "test": t["test"], "source": ex(t, texts)} for i, t in enumerate(drafts)]
    good, r2 = review(drafts, view, ("instruction", "edits", "test"), lambda t: why_bad(d, t, v))
    final = finalize(good, n)
    if v:
        meta["p2p"] = bl.result()
        LOG(f"[BASELINE] {len(meta['p2p'])} existing tests pass at this commit")
        for t in final:
            LOG(f"[BUILD] writing Harbor task folder {t['id']} ...")
            build(OUT / "tasks" / t["id"], t, patch_of(d, t["edits"]), meta)
    else:
        final = [{**t, "source": ex(t, texts)} for t in final]
    return done(meta, final, rej + r2)


def why_qa(texts, t):
    try:
        norm = lambda x: re.sub(r"\s+", " ", x)
        body, q = norm(texts[t["file"]]), norm(t["quote"]).strip()
        i = body.find(q)
        if not (t["instruction"].strip() and t["answer"].strip() and q):
            return "empty question, answer or quote"
        if i < 0:
            return "quote not found in the file (possible invention)"
        t["source"] = {t["file"]: body[max(0, i - 2500): i + len(q) + 2500]}
    except (KeyError, TypeError, AttributeError):
        return "invalid draft"


def gen_qa(d, name, url, n):
    texts, skipped = read_all(d)
    LOG(f"[LOAD] read {len(texts)} readable files" + (f"; skipped types: {', '.join(sorted(skipped))}" if skipped else ""))
    if not texts:
        sys.exit("no readable text found in this data (PDFs need poppler's pdftotext)")
    per, digest = max(400, 12000 // len(texts)), ""
    for p, t in sorted(texts.items(), key=lambda x: -len(x[1])):
        b = f"### {p}\n{t[:per]}\n"
        if len(digest) + len(b) > 12000:
            break
        digest += b
    meta = {"repo": name, "url": url, "mode": "qa", "sha": hashlib.sha256(json.dumps(sorted((k, len(v)) for k, v in texts.items())).encode()).hexdigest()[:12]}
    LOG(f"[AGENT 1] writing grounded questions and answers from a {len(digest)}-character digest ...")
    drafts, rej = [], []
    for t in llm("gen", QA_SYS, json.dumps({"n": n + 2, "data": digest}), 0.4).get("tasks", []):
        r = why_qa(texts, t)
        LOG(f"[CHECK] draft '{t.get('title')}': " + (f"rejected ({r})" if r else "quote found in the data"))
        (rej.append({"title": t.get("title"), "stage": "automatic-checks", "reason": r}) if r else drafts.append(t))
    save("draft", meta, drafts)
    view = [{"i": i, "instruction": t["instruction"], "answer": t["answer"], "source": t["source"]} for i, t in enumerate(drafts)]
    good, r2 = review(drafts, view, ("instruction", "answer"), lambda t: why_qa(texts, t))
    return done(meta, finalize(good, n), rej + r2)


def done(meta, final, rej):
    save("final", meta, final)
    (DATA / "rejected.json").write_text(json.dumps(rej, indent=1))
    LOG(f"[DATASET] saved final_dataset.json: {len(final)} verified tasks, {len(rej)} rejected")
    return meta["mode"]


# ---------- Harbor checks and AI test ----------
def run(task, agent, tag):
    log = OUT / "logs" / f"{Path(task).name}_{tag}"
    shutil.rmtree(log, ignore_errors=True)
    try:
        p = sp.Popen(["harbor", "run", "-p", str(task), "-a", agent, "-k", "1", "-o", str(log), "--no-delete", "-y"],
                     stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
    except FileNotFoundError:
        sys.exit('Harbor is not installed: pip install "harbor==0.25.*"')
    watch(p, 3600)
    for line in p.stdout:
        if line.strip():
            LOG(f"   harbor[{Path(task).name}]| " + line.rstrip()[:150])
    p.wait()
    if STOP.is_set():
        raise Stopped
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


def check_one(t):
    LOG(f"[CHECK] {t.name}: Harbor without the solution (nop, must score 0), then with it (oracle, must score 1) ...")
    nop, orc, mut = run(t, "nop", "nop"), run(t, "oracle", "oracle"), None
    m = mutate((t / "solution/solution.patch").read_text())
    if m:
        LOG(f"[CHECK] {t.name}: breaking the solution on purpose (must score below 1) ...")
        w = OUT / "work" / t.name
        shutil.rmtree(w, ignore_errors=True); shutil.copytree(t, w)
        (w / "solution/solution.patch").write_text(m)
        mut = run(w, "oracle", "mutation")
    row = {"task": t.name, "nop": nop, "oracle": orc, "mutation": mut, "ok": nop == 0 and orc == 1 and mut is not None and mut < 1}
    LOG(f"[CHECK] {t.name}: nop={nop} oracle={orc} mutation={mut} -> " + ("VALID" if row["ok"] else "INVALID"))
    return row


def check():
    if not (OUT / "tasks").exists():
        return False
    res = pmap(check_one, sorted((OUT / "tasks").iterdir()))
    (OUT / "validation.json").write_text(json.dumps(res, indent=1))
    return all(r["ok"] for r in res)


def test_one(t, mode):  # code (judged) and Q&A tasks
    qa = mode == "qa"
    LOG(f"[AI TEST] {t['id']}: the AI under test works on it ...")
    r = llm("sut", SOLVE_QA if qa else SOLVE_SYS, json.dumps({"task": t["instruction"], "source": t["source"]}))
    ans = r.get("answer", "") if qa else r.get("edits", [])
    j = llm("ver", JUDGE_SYS, json.dumps({"task": t["instruction"], "reference": t["answer"] if qa else t["edits"], "answer": ans}), 0)
    row = {"id": t["id"], "answer" if qa else "edits": ans, "pass": bool(j.get("pass")), "reason": j.get("reason", "")}
    LOG(f"[AI TEST] {t['id']}: " + ("PASS" if row["pass"] else "FAIL") + f" - {row['reason']}")
    return row


def test_harbor(D):
    meta, v = D["meta"], OUT / "validation.json"
    good = {r["task"] for r in json.loads(v.read_text()) if r["ok"]} if v.exists() else None
    d = clone(meta["url"], meta["sha"])
    try:
        texts, _ = scan(d, True)

        def one(t):
            LOG(f"[AI TEST] {t['id']}: the AI under test writes its solution ...")
            edits = llm("sut", SOLVE_SYS, json.dumps({"task": t["instruction"], "source": ex(t, texts)})).get("edits", [])
            patch, reward = patch_of(d, edits), None
            if patch:
                LOG(f"[AI TEST] {t['id']}: grading its patch with the hidden tests in Docker ...")
                build(OUT / "eval" / t["id"], t, patch, meta)
                reward = run(OUT / "eval" / t["id"], "oracle", "ai")
            else:
                LOG(f"[AI TEST] {t['id']}: its edits did not apply cleanly (counts as a fail)")
            LOG(f"[AI TEST] {t['id']}: reward {reward}")
            return {"id": t["id"], "edits": edits, "reward": reward}
        return pmap(one, [t for t in D["tasks"] if good is None or t["id"] in good])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test():
    D = json.loads((DATA / "final_dataset.json").read_text()); mode = D["meta"].get("mode", "harbor")
    rows = test_harbor(D) if mode == "harbor" else pmap(lambda t: test_one(t, mode), D["tasks"])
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
