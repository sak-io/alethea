---
id: docs-sync
needs: [developer]
description: Brings the documentation in line with a code change before it is handed off - runs the docs-impact gate, updates every listed document from the code, runs the commands it documents and the documentation tests. Use before opening any pull request that touches alethea/, scripts, packaging or the container files.
---

# /docs-sync [base ref, default origin/main]

Documentation is part of the change, not a follow-up. Do this in the main session or in the developer role, after the code works and before the handoff. The mechanism and what is checked automatically are in `docs/project/keeping-docs-current.md`; the mapping from code to documents is in `CONTRIBUTING.md` and in the table at the top of `scripts/check_docs_impact.py`.

1. **Find the obligations.** Run `python3 scripts/check_docs_impact.py --base <base>` (default `origin/main`). It lists every document that must change for the files you touched. Treat the list as a minimum: also search the docs for the names you changed (`grep -rn "<name>" docs README.md integrations`).
2. **Update each listed document from the code, not from memory.** Open the code you changed and copy values, flags, names and behaviour from it. Never describe behaviour you have not read in the code or run.
3. **Run what you document.** Every command you add or change in a guide must be run (`mnemo ...` against a throwaway `ALETHEA_HOME`); paste real output, not remembered output. Tests parse `mnemo` commands in `docs/guides/usage.md` and `README.md`, but they do not run them.
4. **Keep the quoted numbers in step.** A constant that a document quotes has a row in `tests/data/doc_constants.py`; change the document line and, for a new quoted number, add a row. New environment variable: a row in `docs/reference/configuration.md`. New CLI flag or subcommand: `docs/reference/api.md` and `docs/guides/usage.md`. New or renamed module: the module map in `docs/architecture/technical-details.md` section 1 and the components table in `docs/architecture/overview.md`. Schema change: the DDL block in `technical-details.md` section 3. New hook event, verb or MCP tool: the tables named in `docs/reference/api.md` and the hooks table in `technical-details.md` section 9.
5. **Record judgement items.** If the change settles a design question, write or amend an ADR in `docs/adr/` (`Status:` line, a row in the table in `docs/README.md`). If it leaves a known gap, a behaviour you did not verify, or a limit, update `docs/architecture/status.md` (and `technical-details.md` section 14 when it is a design limit). Change prose and product framing only where the behaviour it describes changed.
6. **Run the documentation tests:** `python3 -m unittest tests.test_docs_constants tests.test_docs_structure tests.test_docs_interfaces tests.test_docs_api tests.test_docs_links tests.test_check_docs_impact`. Each failure names the file and line to update. Fix the document, not the test, unless the table in `tests/data/doc_constants.py` itself is stale.
7. **State the result** in the handoff or PR description with exactly one line: `Docs: updated` (list the documents), or `Docs: not needed - <reason of at least 20 characters>` when nothing documented changed (a pure refactor, a comment, a test). A weak reason is a review finding.
