<!-- Rules every role must follow in THIS project (style, frameworks, company standards). Then run: autocraft sync -->

## Documentation is part of the change
- A change that alters behaviour, an interface (`mnemo` commands and flags, daemon verbs, MCP tools, hook events, environment variables, files on disk), a constant the documents quote, the schema, packaging or the container updates the documentation in the same change. The mapping from code to documents is in `CONTRIBUTING.md`; the mechanism is in `docs/project/keeping-docs-current.md`.
- Update documents from the code, never from memory, and run every command you document.
- Run `/docs-sync` (or `python3 scripts/check_docs_impact.py` and the documentation tests) before handing work off. The final line of a handoff or pull request description is `Docs: updated` or `Docs: not needed - <reason, at least 20 characters>`.
- A design decision gets an ADR in `docs/adr/`; a known gap or unverified behaviour goes in `docs/architecture/status.md`. Do not describe something as working unless it was run.
- Never weaken or skip a documentation test or the docs-impact gate to get green. If a table such as `tests/data/doc_constants.py` is stale, fix the table and say so.
