# Making a change to Alethea

Documentation is part of the change. A pull request that alters behaviour, an interface or a number the documents quote is incomplete until the documents say the same thing as the code. Code and the documents it maps to ship together, and the checks below fail the build when they do not.

Run the suite before you push: `python3 -m unittest discover -s tests -t .` (Python 3.9 or newer, standard library only; see the [README](README.md#tests) for the slow and performance extras). The change flow of the agent team in this repository is in `CLAUDE.md`; this page is the rule set any change follows.

## Which documents a change touches

The mapping lives in one reviewable table at the top of `scripts/check_docs_impact.py`; the gate fails when a matched row has none of its documents changed. Update the documents from the code (copy values, flags and names; run the commands you document).

| If you change | Update at least one of | Also keep in step (checked by tests) |
|---|---|---|
| `alethea/cli.py` (a command, flag or exit code) | [api.md](docs/reference/api.md), [usage.md](docs/guides/usage.md) | every subcommand and flag in `api.md`, every subcommand in `usage.md`, every `mnemo` command in the guides parses |
| `alethea/config.py` or any `ALETHEA_*` / `MNEMO_*` read | [configuration.md](docs/reference/configuration.md) | every variable the code reads has a table row, and every row exists in the code |
| `alethea/daemon.py`, `mcp_server.py`, `client.py` (verbs, tools, limits, errors) | [api.md](docs/reference/api.md), [technical-details.md](docs/architecture/technical-details.md) | verb, tool and error tables in `api.md` |
| `alethea/cortex.py` (schema, activation, constants) | [technical-details.md](docs/architecture/technical-details.md) sections 3 and 4 | the DDL block equals `_SCHEMA` and `_FTS`; quoted constants; the decay table |
| `consolidate`, `encode`, `recall`, `vectorize`, `markers`, `redact`, `render`, `export`, `fairlock`, `gitctx` | [technical-details.md](docs/architecture/technical-details.md) | quoted constants and derived numbers (`tests/data/doc_constants.py`) |
| `distill`, `llm_api`, `reembed`, `embedders_*` | [technical-details.md](docs/architecture/technical-details.md) or [configuration.md](docs/reference/configuration.md) | quoted constants |
| `install.py`, `install_hosts.py`, `alethea/hooks/`, `integrations/` | [usage.md](docs/guides/usage.md), [integrations.md](docs/guides/integrations.md) or the [hooks reference](docs/architecture/claude-code-hooks-reference.md) | hook events in the hooks reference and `technical-details.md` section 9 |
| `Dockerfile`, `docker-compose.yml` | [docker.md](docs/guides/docker.md) | |
| `pyproject.toml`, `MANIFEST.in` | [README](README.md), [usage.md](docs/guides/usage.md) | |
| Any file under `alethea/` | [status.md](docs/architecture/status.md) or [technical-details.md](docs/architecture/technical-details.md) | module map and components table when a module is added, renamed or removed |

## Check it before you push

```
python3 scripts/check_docs_impact.py --base origin/main       # which documents are owed, and are they changed
python3 -m unittest tests.test_docs_constants tests.test_docs_structure tests.test_docs_interfaces \
    tests.test_docs_api tests.test_docs_links tests.test_check_docs_impact
```

Each failure names the file and line to update. Pull requests run the first command in the `docs` CI job (see below for when it blocks); the second is part of the default suite. In the agent team, run the `/docs-sync` workflow, which does all of this in order.

State the outcome on one line of the pull request description (the [template](.github/pull_request_template.md) has it): `Docs: updated`, or `Docs: not needed - <reason>` with a reason of at least 20 characters and three distinct words, for example `Docs: not needed - internal rename inside consolidate.py, no behaviour or number changes`. The hatch line may be in the description (editing the description re-runs the gate) or in a commit message of the branch. A weak reason is a review finding.

What the gate does and does not do:

- It passes when, for every matched row of the table, at least one of that row's documents still exists and changed by a non-whitespace line. A deleted document or a whitespace-only edit does not count. It does not read the edit, so a trivial change satisfies it; the tests and the reviewer check the content.
- The catch-all row means any change under `alethea/` needs a touch to `status.md` or `technical-details.md`. A pure refactor therefore needs either such a touch or the hatch line with a real reason.
- A hatch line anywhere in the range waives every row at once; it cannot be limited to one row.
- The gate does not require the `Docs:` line to be present. Whether the line is there and honest is a review item.
- The `docs` job fails the pull request only if it is configured as a required status check in the branch protection of the repository. That is a repository setting and cannot be verified from the files; until it is set, a red `docs` check is advisory.

## What is checked and what needs judgement

Checked automatically: quoted constants, the schema, the module map, code references (paths and `module.function` names) in the current documents, the ADR index, environment variables, `mnemo` subcommands and flags, hook events, daemon verbs and MCP tools, links, and that something in the mapped documents changed at all.

Not checkable by a machine, so it is yours and the reviewer's: whether prose still tells the truth, how a feature is framed, what is verified and what is not, and whether a document that did not change should have. Write these by hand:

- **Design decisions** get an ADR in `docs/adr/` (`NNNN-short-title.md`, a `Status:` line, a row in the table in [docs/README.md](docs/README.md#decisions-and-evidence)).
- **Known gaps, unverified behaviour and limits** go in [status.md](docs/architecture/status.md) and, for design limits, [technical-details.md](docs/architecture/technical-details.md) section 14. Do not describe something as working unless it was run.
- **Numbers quoted in a document** need a row in `tests/data/doc_constants.py`, so the next change to that constant fails loudly.

The full description of the mechanism, including what each check cannot see, is in [keeping docs current](docs/project/keeping-docs-current.md).
