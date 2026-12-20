"""scripts/check_docs_impact.py: the mapping table, the escape hatch and, against a throwaway git repository,
the real range handling (code only fails; code plus doc passes; escape hatch passes; a weak reason fails)."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.daemon_helpers import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_docs_impact as G  # noqa: E402

GOOD = "Docs: not needed - internal refactor, no behaviour or interface change"


class Evaluate(unittest.TestCase):
    def test_code_without_docs_fails_and_names_the_docs(self):
        r = G.evaluate(["alethea/cli.py"], False, [""])
        self.assertFalse(r["ok"])
        names = {n for n, _f, _d in r["unmet"]}
        self.assertIn("mnemo CLI", names)
        docs = {d for _n, _f, ds in r["unmet"] for d in ds}
        self.assertTrue({"docs/reference/api.md", "docs/guides/usage.md"} <= docs)

    def test_code_with_one_mapped_doc_each_passes(self):
        r = G.evaluate(["alethea/cli.py", "docs/reference/api.md", "docs/architecture/status.md"], False, [""])
        self.assertTrue(r["ok"], r["unmet"])

    def test_every_rule_is_enforced_independently(self):
        # api.md satisfies the CLI rule but not the catch-all "any change to the package" rule
        r = G.evaluate(["alethea/cli.py", "docs/reference/api.md"], False, [""])
        self.assertEqual([n for n, _f, _d in r["unmet"]], ["any change to the package"])

    def test_documentation_only_change_passes(self):
        self.assertTrue(G.evaluate(["docs/guides/usage.md", "README.md"], False, [""])["ok"])

    def test_tests_and_scripts_alone_need_no_docs(self):
        self.assertTrue(G.evaluate(["tests/test_x.py", "scripts/bench_write.py"], False, [""])["ok"])

    def test_each_mapping_row_demands_its_docs(self):
        cases = {
            "alethea/config.py": "docs/reference/configuration.md",
            "alethea/daemon.py": "docs/reference/api.md",
            "alethea/cortex.py": "docs/architecture/technical-details.md",
            "alethea/recall.py": "docs/architecture/technical-details.md",
            "alethea/install.py": "docs/guides/integrations.md",
            "alethea/hooks/alethea_hook.py": "docs/architecture/claude-code-hooks-reference.md",
            "Dockerfile": "docs/guides/docker.md",
            "docker-compose.yml": "docs/guides/docker.md",
            "pyproject.toml": "README.md",
        }
        for code, doc in cases.items():
            self.assertFalse(G.evaluate([code], False, [""])["ok"], code)
            extra = ["docs/architecture/status.md"] if code.startswith("alethea/") else []
            self.assertTrue(G.evaluate([code, doc] + extra, False, [""])["ok"], code)

    def test_environment_variable_change_demands_the_configuration_reference(self):
        r = G.evaluate(["tests/x.py"], True, [""])
        self.assertFalse(r["ok"])
        self.assertTrue(G.evaluate(["docs/reference/configuration.md"], True, [""])["ok"])

    def test_escape_hatch_accepts_a_real_reason(self):
        for texts in ([GOOD], ["", "subject\n\n" + GOOD]):
            self.assertTrue(G.evaluate(["alethea/encode.py"], False, texts)["ok"])

    def test_escape_hatch_rejects_weak_reasons(self):
        for bad in ("Docs: not needed", "Docs: not needed - n/a", "Docs: not needed - refactor",
                    "Docs: not needed - <reason>",
                    "Docs: updated | not needed - <reason>"):
            r = G.evaluate(["alethea/encode.py"], False, [bad])
            self.assertFalse(r["ok"], bad)

    def test_repeated_words_are_not_distinct_words(self):
        for bad in ("Docs: not needed - xxxxx xxxxx xxxxx", "Docs: not needed - TBD TBD TBD TBD",
                    "Docs: not needed - Same same SAME same"):
            self.assertFalse(G.evaluate(["alethea/encode.py"], False, [bad])["ok"], bad)

    def test_accepted_spellings_of_the_hatch(self):
        reason = "internal rename inside one module, nothing documented moves"
        variants = [
            "Docs: not needed - " + reason,
            "docs: NOT NEEDED - " + reason,
            "   Docs: not needed - " + reason,
            "\tDocs:  not needed  -  " + reason,
            "Docs: not needed: " + reason,
            "Docs: not needed \u2013 " + reason,   # en dash
            "Docs: not needed \u2014 " + reason,   # em dash
            "summary\r\n\r\nDocs: not needed - " + reason + "\r\n",   # CRLF
        ]
        for text in variants:
            self.assertTrue(G.evaluate(["alethea/encode.py"], False, [text])["ok"], repr(text))

    def test_rejected_spellings_of_the_hatch(self):
        reason = "internal rename inside one module, nothing documented moves"
        variants = [
            "Docs: not needed \u2212 " + reason,          # Unicode minus
            "- Docs: not needed - " + reason,              # bullet
            "* Docs: not needed - " + reason,
            "<!-- Docs: not needed - " + reason + " -->",  # HTML comment
            "see Docs: not needed - " + reason,            # not at line start
        ]
        for text in variants:
            self.assertFalse(G.evaluate(["alethea/encode.py"], False, [text])["ok"], repr(text))

    def test_a_deleted_or_unchanged_document_does_not_satisfy(self):
        r = G.evaluate(["alethea/cortex.py", "docs/architecture/technical-details.md",
                        "docs/architecture/status.md"], False, [""], satisfying=["alethea/cortex.py"])
        self.assertFalse(r["ok"])

    def test_template_comment_does_not_count(self):
        body = "<!-- write: %s -->\nDocs: updated" % GOOD
        self.assertFalse(G.evaluate(["alethea/encode.py"], False, [body])["ok"])

    def test_report_names_the_docs_to_update(self):
        out = io.StringIO()
        G.report(G.evaluate(["alethea/cortex.py"], False, [""]), out)
        text = out.getvalue()
        self.assertIn("docs/architecture/technical-details.md", text)
        self.assertIn("FAIL", text)


class GuidanceIsInPlace(unittest.TestCase):
    """The process around the gate: contributor page, PR template, skill, role rules, CI job."""

    def read(self, rel):
        with open(os.path.join(ROOT, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_contributing_lists_every_document_the_gate_maps_to(self):
        text = self.read("CONTRIBUTING.md")
        docs = {d for _n, _g, ds in G.RULES for d in ds}
        for d in sorted(docs):
            self.assertIn(d, text, "CONTRIBUTING.md must link %s (the gate maps code to it)" % d)

    def test_pull_request_template_has_the_docs_line(self):
        self.assertIn("Docs: updated | not needed - <reason", self.read(".github/pull_request_template.md"))

    def test_skill_and_role_rules_exist_and_are_generated_in(self):
        self.assertIn("scripts/check_docs_impact.py", self.read(".claude/skills/docs-sync/SKILL.md"))
        for agent in ("developer", "pr-reviewer"):
            self.assertIn("check_docs_impact.py", self.read(".claude/agents/%s.md" % agent))
        self.assertIn("/docs-sync", self.read("CLAUDE.md"))

    def test_ci_runs_the_gate_on_pull_requests(self):
        ci = self.read(".github/workflows/ci.yml")
        self.assertIn("scripts/check_docs_impact.py", ci)
        self.assertIn("pull_request", ci)
        self.assertIn("fetch-depth: 0", ci)
        self.assertIn("edited", ci)  # editing the description re-runs the gate


@unittest.skipUnless(shutil.which("git"), "git is required")
class AgainstGit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="docsgate")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.write("alethea/cli.py", "x = 1\n")
        self.write("docs/reference/api.md", "api\n")
        self.write("docs/guides/usage.md", "usage\n")
        self.write("docs/architecture/status.md", "status\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("checkout", "-q", "-b", "topic")

    def git(self, *a):
        return subprocess.run(("git",) + a, cwd=self.tmp, check=True, stdout=subprocess.PIPE,
                              universal_newlines=True).stdout

    def write(self, rel, text):
        p = os.path.join(self.tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def run_gate(self, body=""):
        cwd = os.getcwd()
        out = io.StringIO()
        os.chdir(self.tmp)
        try:
            code = G.main(["--base", "main", "--head", "HEAD"], env={"PR_BODY": body}, out=out)
        finally:
            os.chdir(cwd)
        return code, out.getvalue()

    def test_code_only_fails(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.commit("change cli")
        code, out = self.run_gate()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/reference/api.md", out)

    def test_code_and_docs_pass(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.write("docs/reference/api.md", "api v2\n")
        self.write("docs/architecture/status.md", "status v2\n")
        self.commit("change cli and docs")
        self.assertEqual(self.run_gate()[0], 0)

    def test_docs_in_a_later_commit_of_the_range_count(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.commit("change cli")
        self.write("docs/reference/api.md", "api v2\n")
        self.write("docs/architecture/status.md", "status v2\n")
        self.commit("docs")
        self.assertEqual(self.run_gate()[0], 0)

    def test_escape_hatch_in_pr_body_and_in_commit_message(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.commit("change cli")
        self.assertEqual(self.run_gate(GOOD)[0], 0)
        self.write("alethea/cli.py", "x = 3\n")
        self.commit("tidy\n\n" + GOOD)
        self.assertEqual(self.run_gate("")[0], 0)

    def test_a_deleted_document_does_not_satisfy(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.git("rm", "-q", "docs/reference/api.md", "docs/guides/usage.md", "docs/architecture/status.md")
        self.commit("change cli, delete its docs")
        code, out = self.run_gate()
        self.assertEqual(code, 1, out)
        self.assertIn("MISSING", out)

    def test_a_whitespace_only_edit_does_not_satisfy(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.write("docs/reference/api.md", "  api  \n\n\n")      # re-indented, extra blank lines
        self.write("docs/guides/usage.md", "usage\r\n")            # line endings only
        self.write("docs/architecture/status.md", "status\n\n")
        self.commit("change cli, touch docs without changing them")
        code, out = self.run_gate()
        self.assertEqual(code, 1, out)

    def test_a_real_edit_next_to_whitespace_noise_satisfies(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.write("docs/reference/api.md", "api\nnew sentence\n")
        self.write("docs/architecture/status.md", "status\nnote\n")
        self.commit("change cli with docs")
        self.assertEqual(self.run_gate()[0], 0)

    def test_short_reason_fails(self):
        self.write("alethea/cli.py", "x = 2\n")
        self.commit("change cli")
        code, out = self.run_gate("Docs: not needed - tiny")
        self.assertEqual(code, 1, out)
        self.assertIn("ignored", out)

    def test_adding_an_env_var_read_demands_configuration_md(self):
        self.write("tests/helper.py", "x = 1\n")
        self.commit("base2")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "topic")
        self.git("checkout", "-q", "-b", "topic2")
        self.write("alethea/cli.py", 'import os\nx = os.environ.get("ALETHEA_NEWTHING")\n')
        self.write("docs/reference/api.md", "api v2\n")
        self.write("docs/architecture/status.md", "s2\n")
        self.commit("read env")
        code, out = self.run_gate()
        self.assertEqual(code, 1, out)
        self.assertIn("configuration.md", out)

    def test_unknown_base_is_a_usage_error(self):
        out = io.StringIO()
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            err, sys.stderr = sys.stderr, io.StringIO()
            try:
                code = G.main(["--base", "nope/nope"], env={}, out=out)
            finally:
                sys.stderr = err
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
