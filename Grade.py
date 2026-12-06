"""Verifier run inside the task container. Reward = 0.0 if any regression test fails, else share of passing feature tests.
Usage: python /tests/grade.py <test command...>"""
import json, re, subprocess, sys


def parse(out):
    return set(re.findall(r"^PASSED (.+?)\s*$", out, re.M))


def score(passed, f2p, p2p):
    if not f2p or any(t not in passed for t in p2p):
        return 0.0
    return sum(t in passed for t in f2p) / len(f2p)


if __name__ == "__main__":
    f2p, p2p = (json.load(open(f"/tests/{n}.json")) for n in ("fail_to_pass", "pass_to_pass"))
    out = subprocess.run(sys.argv[1:], capture_output=True, text=True, cwd="/app").stdout
    open("/logs/verifier/reward.txt", "w").write(f"{score(parse(out), f2p, p2p):.4f}\n")
