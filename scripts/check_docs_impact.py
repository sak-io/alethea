#!/usr/bin/env python3
"""Docs-impact gate: a change to behaviour must come with a change to the documentation that describes it.

    python3 scripts/check_docs_impact.py [--base origin/main] [--head HEAD]

It lists the files changed between the merge base of BASE and HEAD and HEAD, maps them to documentation
obligations with the table RULES below, and exits 1 when a rule matched and none of that rule's documents
changed. Exit 0: nothing to do or everything covered. Exit 2: could not read the git history.

Escape hatch, for changes that really need no documentation (a refactor, a comment, an internal rename):
a line

    Docs: not needed - <reason of at least 20 characters and 3 distinct words>

in the pull request body (environment variable PR_BODY) or in any commit message of the range. A bare
"Docs: not needed" or a reason that is a placeholder fails. This script only checks that SOME mapped document
changed; whether it changed correctly is the job of tests/test_docs_*.py and of review (see CONTRIBUTING.md).

Standard library only; works on Python 3.9.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys

MIN_REASON_CHARS = 20
MIN_REASON_WORDS = 3

D_API = "docs/reference/api.md"
D_CONFIG = "docs/reference/configuration.md"
D_USAGE = "docs/guides/usage.md"
D_INTEGRATIONS = "docs/guides/integrations.md"
D_DOCKER = "docs/guides/docker.md"
D_TECH = "docs/architecture/technical-details.md"
D_STATUS = "docs/architecture/status.md"
D_HOOKS = "docs/architecture/claude-code-hooks-reference.md"
D_README = "README.md"

# (name, path globs that trigger the rule, documents of which AT LEAST ONE must change in the same range).
# A changed file can match several rules; each matched rule is judged on its own. Globs use fnmatch, where
# `*` also matches `/`. Edit this table when a new kind of file starts to carry documented behaviour.
RULES = [
    ("mnemo CLI", ["alethea/cli.py"], [D_API, D_USAGE]),
    ("configuration", ["alethea/config.py"], [D_CONFIG]),
    ("daemon, wire protocol, verbs", ["alethea/daemon.py"], [D_API, D_TECH]),
    ("MCP server tools", ["alethea/mcp_server.py"], [D_API, D_TECH]),
    ("client", ["alethea/client.py"], [D_API, D_TECH]),
    ("store and schema", ["alethea/cortex.py"], [D_TECH]),
    ("engine: write, read and sleep paths",
     ["alethea/consolidate.py", "alethea/encode.py", "alethea/recall.py", "alethea/vectorize.py",
      "alethea/markers.py", "alethea/redact.py", "alethea/fairlock.py", "alethea/gitctx.py",
      "alethea/render.py", "alethea/export.py"], [D_TECH]),
    ("optional services and embedder plugins",
     ["alethea/distill.py", "alethea/llm_api.py", "alethea/reembed.py", "alethea/embedders_ext.py",
      "alethea/embedders_remote.py"], [D_TECH, D_CONFIG]),
    ("installers and hooks", ["alethea/install.py", "alethea/install_hosts.py", "alethea/hooks/*",
                              "integrations/*"], [D_USAGE, D_INTEGRATIONS, D_HOOKS]),
    ("container packaging", ["Dockerfile", "docker-compose.yml", ".dockerignore"], [D_DOCKER]),
    ("packaging and install", ["pyproject.toml", "MANIFEST.in"], [D_README, D_USAGE]),
    ("any change to the package", ["alethea/*"], [D_STATUS, D_TECH]),
]

# Content trigger: an added or removed line under alethea/ that names an environment variable.
QUOTED_ENV = re.compile(r"[\"'](?:ALETHEA|MNEMO)_[A-Z0-9_]+[\"']")
ENV_RULE = ("environment variable read or removed", [D_CONFIG])

ESCAPE = re.compile(r"^[ \t]*Docs:[ \t]*not needed[ \t]*(?:-|\u2013|\u2014|:)[ \t]*(.+?)[ \t]*$", re.I | re.M)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)


def matches(path, globs):
    return any(fnmatch.fnmatchcase(path, g) for g in globs)


def is_docs(path):
    return path.endswith(".md") or path.startswith("docs/")


def weak_reason(reason):
    """Why `reason` is not an acceptable justification, or None."""
    reason = reason.strip()
    if re.fullmatch(r"<[^>]*>|\.\.\.|tbd|todo|n/?a|none", reason, re.I):
        return "it is a placeholder"
    if len(reason) < MIN_REASON_CHARS:
        return "the reason has %d characters, at least %d are required" % (len(reason), MIN_REASON_CHARS)
    if len({w.lower() for w in reason.split()}) < MIN_REASON_WORDS:
        return "the reason needs at least %d distinct words" % MIN_REASON_WORDS
    return None


def find_escape(texts):
    """(reason, None) for the first acceptable escape line, else (None, [problems])."""
    problems = []
    for text in texts:
        for m in ESCAPE.finditer(HTML_COMMENT.sub("", (text or "").replace("\r\n", "\n").replace("\r", "\n"))):
            why = weak_reason(m.group(1))
            if why is None:
                return m.group(1).strip(), []
            problems.append("`Docs: not needed - %s` ignored: %s" % (m.group(1).strip()[:60], why))
    return None, problems


def evaluate(changed, env_touched, texts, satisfying=None):
    """Pure decision. changed: every path touched (they trigger rules); env_touched: True when a diff line
    under alethea/ names an environment variable; texts: PR body and commit messages; satisfying: the paths
    that may satisfy a rule (default: `changed`). `collect` passes only documents that still exist and
    changed by at least one non-whitespace line, so deleting a document or re-indenting it does not count.
    Returns a dict."""
    changed = sorted(set(changed))
    satisfying = set(changed if satisfying is None else satisfying)
    obligations = []
    for name, globs, docs in RULES:
        files = [p for p in changed if matches(p, globs) and not is_docs(p)]
        if files:
            obligations.append((name, files, docs))
    if env_touched:
        obligations.append((ENV_RULE[0], ["(lines naming ALETHEA_* / MNEMO_* under alethea/)"], ENV_RULE[1]))
    unmet = [(n, f, d) for n, f, d in obligations if not any(x in satisfying for x in d)]
    reason, ignored = find_escape(texts)
    return {"changed": changed, "satisfying": satisfying, "obligations": obligations, "unmet": unmet, "escape": reason,
            "ignored": ignored, "ok": not unmet or reason is not None}


def _git(*args):
    p = subprocess.run(("git",) + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True)
    if p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), p.stderr.strip()))
    return p.stdout


def collect(base, head):
    """(changed paths, env_touched, commit messages, satisfying paths) for merge-base(base, head)..head."""
    mb = _git("merge-base", base, head).strip()
    changed = [l for l in _git("diff", "--name-only", "--no-renames", mb, head).splitlines() if l]
    satisfying = []
    numstat = _git("diff", "--numstat", "-w", "--ignore-blank-lines", "--no-renames", "--diff-filter=d", mb, head)
    for line in numstat.splitlines():
        added, removed, name = line.split("\t", 2)
        if added == "-" or int(added) + int(removed) > 0:  # "-": binary file
            satisfying.append(name)
    diff = _git("diff", "-U0", "--no-renames", mb, head, "--", "alethea")
    env_touched = any(QUOTED_ENV.search(l) for l in diff.splitlines()
                      if l[:1] in "+-" and l[:3] not in ("+++", "---"))
    messages = _git("log", "--format=%B%x00", "%s..%s" % (mb, head)).split("\x00")
    return changed, env_touched, messages, satisfying


def report(result, out):
    p = lambda s="": out.write(s + "\n")  # noqa: E731
    p("docs-impact: %d changed file(s), %d documentation rule(s) matched" % (
        len(result["changed"]), len(result["obligations"])))
    for name, files, docs in result["obligations"]:
        met = any(d in result["satisfying"] for d in docs)
        p("  [%s] %s: %s" % ("ok" if met else "MISSING", name, ", ".join(files[:4]) + (" ..." if len(files) > 4 else "")))
    if result["unmet"]:
        p("")
        p("These changes alter documented behaviour but no document that describes them changed.")
        p("Update at least one of these for each item, from the code (not from memory):")
        for name, files, docs in result["unmet"]:
            p("  - %s -> %s" % (name, " | ".join(docs)))
        p("A document counts only if it still exists and changed by at least one non-whitespace line.")
        p("Then run: python3 -m unittest tests.test_docs_constants tests.test_docs_structure "
          "tests.test_docs_interfaces tests.test_docs_api tests.test_docs_links tests.test_check_docs_impact")
        for msg in result["ignored"]:
            p("note: " + msg)
        if result["escape"]:
            p("")
            p("Accepted escape hatch: Docs: not needed - %s" % result["escape"])
        else:
            p("")
            p("If no documentation is affected, say why with a line `Docs: not needed - <reason, 20+ "
              "characters>` in the PR description or a commit message.")
    p("docs-impact: %s" % ("PASS" if result["ok"] else "FAIL"))


def main(argv=None, env=None, out=None):
    env = os.environ if env is None else env
    out = sys.stdout if out is None else out
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default="origin/main", help="base ref (default origin/main)")
    ap.add_argument("--head", default="HEAD", help="head ref (default HEAD)")
    args = ap.parse_args(argv)
    try:
        changed, env_touched, messages, satisfying = collect(args.base, args.head)
    except (RuntimeError, OSError) as e:
        sys.stderr.write("docs-impact: cannot read history: %s\n" % e)
        return 2
    result = evaluate(changed, env_touched, [env.get("PR_BODY", "")] + messages, satisfying)
    report(result, out)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
