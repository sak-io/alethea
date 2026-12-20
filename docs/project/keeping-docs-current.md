# Keeping the documentation current

The documents describe the code, so a change to the code is not finished until they agree. Four mechanisms enforce that, each catching a different kind of drift. What none of them can judge is listed at the end.

## 1. Tests that compare the documents with the code

These run in the default suite (about 2 seconds in total) and fail with a message that names the file and line to update.

| Test | What it compares | Fails when |
|---|---|---|
| `tests/test_docs_constants.py`, table in `tests/data/doc_constants.py` | Constants quoted in [technical-details](../architecture/technical-details.md) sections 2 to 12 and the [overview](../architecture/overview.md), counts and computed examples (negators, activation values, score factors), the generated [decay table](../architecture/decay-halflives.md) | a constant changes in code and the quoted line still shows the old value |
| `tests/test_docs_structure.py` | The DDL block of technical-details section 3 against `cortex._SCHEMA` and `_FTS`; the module map and the overview components table against `alethea/`; every backticked path and `module.function` in the current documents; the ADR index | a table is changed, a module is added, renamed or removed, a document names a path or function that no longer exists, or an ADR is missing from [docs/README.md](../README.md#decisions-and-evidence) |
| `tests/test_docs_interfaces.py` | Every `ALETHEA_*` and `MNEMO_*` name in the code against [configuration](../reference/configuration.md); every `mnemo` subcommand and flag against [api.md](../reference/api.md) and the [usage guide](../guides/usage.md); the five hook events; every `mnemo` command shown in the usage guide and README parses with the real argument parser | a variable, command, flag or hook event is added or removed without its documentation |
| `tests/test_docs_api.py` | Daemon verbs, MCP tools, exit codes and fixed error messages against [api.md](../reference/api.md) | a verb or tool is added or removed without its table row |
| `tests/test_docs_links.py` | Relative links, anchors, and that every document is reachable from [docs/README.md](../README.md) | a link breaks or a document is orphaned |

References are not checked in the historical records: the ADRs, per-task reviews, the original plan and task cards, and the lessons log describe the code as it was when they were written. Compose-only and test-only variable names that the configuration page documents are listed in `tests/test_docs_interfaces.py` (`DOC_ONLY`), and the test verifies where each one lives.

When a document starts quoting a new number from the code, add a row to `tests/data/doc_constants.py`. The format is described at the top of that file.

## 2. The docs-impact gate in CI

`scripts/check_docs_impact.py` maps the paths a pull request changes to the documents that describe them (the table is at the top of the script and in [CONTRIBUTING](../../CONTRIBUTING.md)). It fails when a matched row has none of its documents changed. The `docs` job in `.github/workflows/ci.yml` runs it on every pull request against the base branch. It sees only which files changed, not whether the edit is right; the tests above check the parts of the content that can be checked.

The gate passes when, for every matched row, at least one of that row's documents still exists and changed by at least one non-whitespace line (`git diff --numstat -w --ignore-blank-lines --diff-filter=d`). A deleted document, a re-indented one or one with only blank-line or line-ending changes does not count.

**Escape hatch.** A line `Docs: not needed - <reason>` in the pull request description or in any commit message of the range. The reason needs at least 20 characters and at least 3 distinct words (case-insensitive), and must not be a placeholder, so `xxxxx xxxxx xxxxx` and `TBD TBD TBD` fail. Editing the description re-runs the job (the workflow listens for `edited`; the test and package jobs skip that event).

- Accepted: any case, leading indentation, one or more spaces, a separator of `-`, `:`, an en dash or an em dash, and CRLF line endings.
- Rejected: a Unicode minus (U+2212), a list bullet before `Docs:`, text before `Docs:` on the line, and anything inside an HTML comment (the template's own instruction text is a comment).
- A hatch anywhere in the range waives every rule at once. There is no per-rule scoping.

**Limits of the enforcement.**
- The `docs` check blocks a merge only if it is configured as a required status check in the branch protection of the repository. That is a repository setting that the files cannot prove; without it the job reports but does not stop anything.
- The gate does not require the `Docs:` line. Its presence and honesty are a review item (section 3).
- The catch-all row (any change under `alethea/` needs `status.md` or `technical-details.md`) means a pure refactor needs a documentation touch or the hatch line.
- Adding or reading an environment variable under `alethea/` additionally requires a change to the configuration page.

## 3. The agent workflow and the review rule

- The `/docs-sync` workflow (`.autocraft/custom/workflows/docs-sync.md`, generated into `.claude/skills/docs-sync/`) is the developer's checklist: run the gate, update each listed document from the code, run the commands that are documented, update the quoted-number table, record decisions and gaps, run the documentation tests, and end the handoff with the `Docs:` line.
- `.autocraft/custom/team-rules.md` makes this a rule for every role, and the `developer` and `pr-reviewer` role additions in `.autocraft/custom/roles/` make it concrete: the developer runs the workflow before opening a pull request; the reviewer runs the gate and the tests, treats a missing or weak `Docs:` line as a major finding and withholds approval.
- Change these files under `.autocraft/custom/` and run `python3 .autocraft/framework/bin/autocraft sync`; the generated copies in `CLAUDE.md` and `.claude/` must not be edited by hand.

## 4. What remains human judgement

No script can decide these; they are the author's responsibility and the reviewer's check.

- Whether a paragraph still tells the truth after a change that touched none of its quoted numbers.
- How a feature is described and framed, and what is claimed to be verified. Status and the known gaps in [status](../architecture/status.md) stay as honest as the author makes them.
- Whether a change deserves an [ADR](../README.md#decisions-and-evidence).
- A document the mapping table does not know about, and prose that mentions a behaviour without a number or a name the tests can look up.
- Whether the commands in a guide produce the output shown. The tests check that they parse, not that they run.

A new kind of file that carries documented behaviour is a reason to extend the mapping table and add a test, in the same change.
