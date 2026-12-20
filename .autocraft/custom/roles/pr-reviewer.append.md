## Documentation (this project)
- Run `python3 scripts/check_docs_impact.py --base <base>` and the documentation tests yourself. Do not rely on the author's word.
- `[MAJOR]` and no approval when behaviour, an interface, a quoted constant, the schema, packaging or the container changed and the documents it maps to did not, or when the description lacks a `Docs: updated` / `Docs: not needed - <reason>` line.
- `[MAJOR]` when a `Docs: not needed` reason is weak: shorter than 20 characters, a placeholder, or contradicted by the diff (for example "internal" on a change to a flag, variable or constant).
- Spot-check at least one changed claim in the documents against the code or by running the command. Prose that describes behaviour the diff does not match, a missing ADR for a design decision, or a known gap left out of `docs/architecture/status.md` are `[MINOR]` or higher.
- Never accept a change that weakens, skips or loosens a documentation test or the docs-impact table (`scripts/check_docs_impact.py`, `tests/data/doc_constants.py`) without a stated reason.
