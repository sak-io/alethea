"""Interface drift guards: every environment variable, `mnemo` subcommand and flag, and Claude Code hook
event that the code defines is documented, everything documented exists, and every `mnemo ...` command
shown in the usage guide and README parses against the real argument parser. Failure messages name the
document to edit."""
import argparse
import ast
import glob
import io
import os
import re
import shlex
import contextlib
import unittest

from alethea import cli, config, install
from alethea.hooks import alethea_hook
from tests import docs_helpers as H

CONFIG_DOC = "docs/reference/configuration.md"
API_DOC = "docs/reference/api.md"
USAGE_DOC = "docs/guides/usage.md"
README = "README.md"
TD = "docs/architecture/technical-details.md"
HOOKS_REF = "docs/architecture/claude-code-hooks-reference.md"

ENV_NAME = re.compile(r"(?:ALETHEA|MNEMO)_[A-Z0-9_]+")

# Names documented in configuration.md that no module under alethea/ reads. Each entry says where the name
# really lives, and the test checks that claim, so the allowlist cannot silently rot.
DOC_ONLY = {
    "ALETHEA_HOST_PORT": "docker-compose.yml",   # host port compose publishes; Alethea itself never reads it
    "ALETHEA_SLOW_TESTS": "tests/",              # enables slow benchmarks in the test suite
    "ALETHEA_PERF": "tests/",                    # enables the 10k-memory performance test
}


def _code_env_names():
    """Every ALETHEA_* / MNEMO_* string literal under alethea/ (os.environ reads, config.DEFAULTS keys, dict
    lookups on an injected env). Docstrings and messages are longer strings, so only exact names count."""
    names = {}
    for p in glob.glob(H.path("alethea/**/*.py"), recursive=True):
        with open(p, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and ENV_NAME.fullmatch(node.value):
                names.setdefault(node.value, set()).add(os.path.relpath(p, H.ROOT))
    for k in config.DEFAULTS:
        if ENV_NAME.fullmatch(k):
            names.setdefault(k, set()).add("alethea/config.py")
    return names


def _documented_env_names():
    return set(re.findall(r"^\| `((?:ALETHEA|MNEMO)_[A-Z0-9_]+)`", H.read(CONFIG_DOC), re.M))


class EnvironmentVariables(unittest.TestCase):
    def test_every_variable_the_code_reads_is_documented(self):
        code, doc = _code_env_names(), _documented_env_names()
        self.assertGreaterEqual(len(code), 25)
        missing = sorted(set(code) - doc)
        self.assertEqual(missing, [], "\nundocumented environment variable(s): add a row to the table in "
                                      "%s for: %s" % (CONFIG_DOC, ", ".join(
                                          "%s (read in %s)" % (n, ", ".join(sorted(code[n]))) for n in missing)))

    def test_every_documented_variable_exists_in_the_code(self):
        code = _code_env_names()
        stale = sorted(n for n in _documented_env_names() if n not in code and n not in DOC_ONLY)
        self.assertEqual(stale, [], "\n%s documents variable(s) that no module under alethea/ reads: %s. "
                                    "Remove the row, or (for compose-only or test-only names) add the name "
                                    "to DOC_ONLY in tests/test_docs_interfaces.py with its location."
                         % (CONFIG_DOC, ", ".join(stale)))

    def test_doc_only_allowlist_is_true(self):
        for name, where in DOC_ONLY.items():
            hits = []
            if where.endswith("/"):
                for p in glob.glob(H.path(where + "**/*.py"), recursive=True):
                    if p.endswith("test_docs_interfaces.py"):
                        continue
                    with open(p, encoding="utf-8") as f:
                        if name in f.read():
                            hits.append(p)
            else:
                hits = [where] if name in H.read(where) else []
            self.assertTrue(hits, "%s is allow-listed as living in %s but is not there; delete it from "
                                  "DOC_ONLY (and from %s)" % (name, where, CONFIG_DOC))
            self.assertIn(name, _documented_env_names())


# ---- CLI ---------------------------------------------------------------------------------------------
def _subparsers():
    parser = cli.build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return parser, dict(action.choices)
    raise AssertionError("alethea/cli.py: no subcommands found")


def _flags(sub):
    out = []
    for a in sub._actions:
        out += [o for o in a.option_strings if o not in ("-h", "--help")]
    return out


GLOBAL_FLAGS = ("--json", "--strict")


class CliDocs(unittest.TestCase):
    def _rows(self, name):
        api = H.read(API_DOC)
        a = api.index("### Commands")
        table = api[a:api.index("\n## ", a)]
        return [l for l in table.splitlines() if re.match(r"^\| `%s[ `]" % re.escape(name), l)]

    def test_every_subcommand_and_flag_is_in_the_api_reference(self):
        parser, subs = _subparsers()
        self.assertGreaterEqual(len(subs), 11, "fewer subcommands than before; if some were removed on purpose, "
                                               "lower this floor and remove their documentation")
        problems = []
        api = H.read(API_DOC)
        for g in GLOBAL_FLAGS + tuple(_flags(parser)):
            if g not in api:
                problems.append("global flag %s is not mentioned in %s" % (g, API_DOC))
        for name, sub in sorted(subs.items()):
            rows = self._rows(name)
            if not rows:
                problems.append("`mnemo %s` has no row in the Commands table of %s" % (name, API_DOC))
                continue
            text = "\n".join(rows)
            for flag in _flags(sub):
                if flag in GLOBAL_FLAGS:
                    continue
                if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(flag), text):
                    problems.append("`mnemo %s %s` is not shown in the %s row(s) of the Commands table "
                                    "in %s" % (name, flag, name, API_DOC))
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_every_subcommand_is_in_the_usage_guide(self):
        _parser, subs = _subparsers()
        text = H.read(USAGE_DOC)
        for name in sorted(subs):
            pat = r"mnemo\s+(?:--\w+\s+)*%s(?![\w-])|`%s[ `\]]" % (re.escape(name), re.escape(name))
            if not re.search(pat, text):
                self.fail("`mnemo %s` is not described in %s" % (name, USAGE_DOC))

    def test_documented_subcommands_exist(self):
        _parser, subs = _subparsers()
        api = H.read(API_DOC)
        a = api.index("### Commands")
        table = api[a:api.index("\n## ", a)]
        for name in re.findall(r"^\| `([a-z][a-z-]*)[ `]", table, re.M):
            H.require(self, name, subs, "%s documents `mnemo %s`, which the parser does not define" % (API_DOC, name))


def _command_lines(rel):
    """Yield (line number, argv) for each `mnemo ...` command inside a fenced block."""
    fenced, buf, start = False, "", 0
    for n, line in enumerate(H.lines(rel), 1):
        if H.FENCE.match(line):
            fenced = not fenced
            buf = ""
            continue
        if not fenced:
            continue
        text = line.strip()
        if buf:
            text = buf + " " + text
        elif not re.match(r"^(\$ )?mnemo( |$)", text):
            continue
        if text.endswith("\\"):
            buf, start = text[:-1].strip(), start or n
            continue
        buf = ""
        text = re.sub(r"^\$ ", "", text)
        lex = shlex.shlex(text, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = "#"
        argv = []
        try:
            for tok in lex:
                if set(tok) <= set("();<>|&"):  # shell operator: the rest is another command
                    break
                argv.append(tok)
        except ValueError:
            continue
        yield n, argv
        start = 0


def _synopsis(argv):
    """Lines that describe syntax (`[--dry-run]`, `<id>`, `|` alternatives) are not runnable commands."""
    return any(re.search(r"[\[\]<>|]|\.\.\.", t) for t in argv)


class UsageCommandsParse(unittest.TestCase):
    def test_every_mnemo_command_in_the_guides_parses(self):
        parser = cli.build_parser()
        problems, ok = [], 0
        for rel in (USAGE_DOC, README):
            for n, argv in _command_lines(rel):
                if argv[:1] != ["mnemo"] or _synopsis(argv):
                    continue
                err = io.StringIO()
                try:
                    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                        parser.parse_args(argv[1:])
                    ok += 1
                except SystemExit as e:
                    if e.code in (0, None):  # --help
                        ok += 1
                    else:
                        problems.append("%s:%d: `%s` is rejected by the real parser: %s" % (
                            rel, n, " ".join(argv), err.getvalue().strip().splitlines()[-1] if err.getvalue()
                            else "exit %s" % e.code))
        self.assertGreaterEqual(ok, 20, "too few commands found to be meaningful")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))


# ---- hooks -------------------------------------------------------------------------------------------
class HookEvents(unittest.TestCase):
    def test_hook_events_are_documented_and_consistent(self):
        events = set(alethea_hook.HANDLERS)
        self.assertEqual(events, set(install.EVENTS),
                         "alethea/hooks/alethea_hook.py HANDLERS and alethea/install.py EVENTS disagree")
        self.assertEqual(len(events), 5, "the hook has %d events; if one was added or removed on purpose, update "
                                         "this count, the hooks tables and integrations/claude-code" % len(events))
        lines = H.lines(TD)
        lo, hi = H.section_range(lines, "Hooks (")
        hooks_section = "\n".join(lines[lo:hi])
        ref = H.read(HOOKS_REF)
        for e in sorted(events):
            H.require(self, "| `%s` |" % e, hooks_section,
                      "hook event %s has no row in the Hooks table of %s section 9" % (e, TD))
            if not re.search(r"\b%s\b" % e, ref):
                self.fail("hook event %s is not covered in %s" % (e, HOOKS_REF))
        documented = set(re.findall(r"^\| `([A-Z][A-Za-z]+)` \|", hooks_section, re.M))
        self.assertEqual(documented, events, "%s section 9 Hooks table lists events the code does not handle"
                         % TD)


if __name__ == "__main__":
    unittest.main()
