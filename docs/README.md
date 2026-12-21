# Alethea documentation

Alethea is a shared, compact, long-term memory of a developer's projects that belongs to the developer, not to one coding tool: a local daemon with one SQLite file, a `mnemo` command, an MCP server and Claude Code hooks, so several coding agents can draw on the same current picture of past decisions and work. It keeps that memory current and small by forgetting selectively, the way human memory does.

The project [README](../README.md) is the front door. This page is the map of everything else. Each path below runs from the shortest read to the deepest.

## Start here

### The idea in minutes

1. [README](../README.md): the problem, the pitch and a five-minute quick start.
2. [What is Alethea](product/what-is-alethea.md): the problem and the idea in plain language, how a memory gets in and fades, what it is not, privacy.

### Judge fit and maturity

1. [What is Alethea: how mature is it](product/what-is-alethea.md#how-mature-is-it): one table of what was verified by running it and what was not.
2. [Business case](product/business-case.md): the problem's cost, alternatives, assumptions and a validation plan, every claim tagged with its evidence level.
3. [Status](architecture/status.md): what is built, the tests, and the known gaps stated plainly.
4. [Traction checklist](project/traction-checklist.md): what must be done before announcing, and which checks nobody has run yet.

### Install and use

1. [README quick start](../README.md#quick-start): install from a wheel and run the first commands.
2. [Usage guide](guides/usage.md): every `mnemo` command, the daemon, saving and finding memories, host setup, troubleshooting, upgrade and removal.
3. [Integrations](guides/integrations.md): which host gets what, with links to each installer's own page.
4. [Docker](guides/docker.md): the daemon as a hardened container sidecar.
5. [Configuration](reference/configuration.md): every environment variable, with the privacy warnings for the opt-in remote features.
6. [API reference](reference/api.md): daemon verbs, MCP tools, CLI commands and exit codes, checked against the code by a test.

### How it works

1. [Architecture overview](architecture/overview.md): components, the write, read and sleep flows, key decisions and quality attributes, in about ten minutes.
2. [Technical details](architecture/technical-details.md): the full design, from data model and memory dynamics to the concurrency model and known limitations.
3. [Threat model](architecture/threat-model.md): assets, trust boundaries, defences and the gaps that remain.
4. [Claude Code hooks reference](architecture/claude-code-hooks-reference.md) and [decay half-lives](architecture/decay-halflives.md): the hook payloads as the script uses them, and how long each kind of memory lasts.

### Decisions and evidence

1. [Decisions](#decisions-and-evidence): one record per significant decision, with the reasons.
2. [Specification](specs/alethea.md): requirements with acceptance criteria, traced to the owner's source documents.
3. [Lessons](architecture/lessons.md): pitfalls found while building, redaction gaps and the recall measurements.
4. [Review history](architecture/reviews/index.md): what each task's review found.
5. [Product concept](product/product-concept.md): the owner's original design thesis, which the specification traces back to.

### Change and review the project

1. [Review guide](project/review-guide.md): what to read, which properties matter, where each is enforced and tested, how to try to break them.
2. [Build plan](architecture/plan.md) and [work breakdown](architecture/work-breakdown.md): the original plan and the task cards T01 to T31.
3. [Technical details](architecture/technical-details.md) and the [ADRs](#decisions-and-evidence): the design a change must respect.
4. [Traction checklist](project/traction-checklist.md): the open release items.
5. [Keeping the documentation current](project/keeping-docs-current.md): which checks fail when code and documents drift, what the pull-request gate does and what stays a matter of judgement; the [contribution rules](../CONTRIBUTING.md) carry the code-to-document mapping.

## Every document

| Document | What it gives you |
|---|---|
| [../README.md](../README.md) | Pitch, install, quick start, links into these docs |
| **Product** | |
| [product/what-is-alethea.md](product/what-is-alethea.md) | The problem, the idea, behaviour, limits, privacy and maturity in plain language |
| [product/business-case.md](product/business-case.md) | Business case with evidence levels, assumptions and a validation plan |
| [product/product-concept.md](product/product-concept.md) | The owner's design thesis (a source document) |
| **Guides** | |
| [guides/usage.md](guides/usage.md) | Install, run, save, recall, connect a host, troubleshoot, upgrade, remove |
| [guides/integrations.md](guides/integrations.md) | Which host gets what, and where its instructions are |
| [guides/docker.md](guides/docker.md) | Running the daemon as a container sidecar |
| [../integrations/claude-code/README.md](../integrations/claude-code/README.md) | Claude Code hooks and MCP registration in detail |
| [../integrations/cursor/README.md](../integrations/cursor/README.md) | Cursor and other MCP hosts in detail |
| **Reference** | |
| [reference/api.md](reference/api.md) | Daemon verbs, MCP tools, `mnemo` commands, exit codes, errors |
| [reference/configuration.md](reference/configuration.md) | Every `ALETHEA_*` and `MNEMO_*` variable |
| **Architecture** | |
| [architecture/overview.md](architecture/overview.md) | Components, flows, decisions, quality attributes |
| [architecture/technical-details.md](architecture/technical-details.md) | The complete design: schema, algorithms, thresholds, processes, limitations |
| [architecture/threat-model.md](architecture/threat-model.md) | Assets, trust boundaries, defences, known gaps |
| [architecture/claude-code-hooks-reference.md](architecture/claude-code-hooks-reference.md) | Claude Code hook events and payloads as the hook script uses them |
| [architecture/decay-halflives.md](architecture/decay-halflives.md) | Generated table: days until a memory is archived, per kind |
| [architecture/lessons.md](architecture/lessons.md) | Pitfalls, redaction gaps and recall measurements |
| [architecture/status.md](architecture/status.md) | What is built, what is unverified, known gaps |
| [architecture/plan.md](architecture/plan.md) | The original build plan |
| [architecture/work-breakdown.md](architecture/work-breakdown.md) | Task cards T01 to T31 |
| [architecture/reviews/index.md](architecture/reviews/index.md) | Per-task review history (T01 to T21) |
| [specs/alethea.md](specs/alethea.md) | Requirements with acceptance criteria, traced to the source documents |
| **Project** | |
| [project/review-guide.md](project/review-guide.md) | What to read, which properties matter, where they are enforced and tested |
| [project/traction-checklist.md](project/traction-checklist.md) | Release blockers and checks not yet done |
| [project/keeping-docs-current.md](project/keeping-docs-current.md) | The checks, CI gate and workflow that keep documents in step with code, and what they cannot judge |

## Decisions and evidence

Architecture decision records, one per significant decision. They live in `docs/adr/`, where the team framework expects them.

| ADR | Decision |
|---|---|
| [0001](adr/0001-owner-choices.md) | Owner technical choices, adopted as given |
| [0002](adr/0002-package-layout.md) | Package layout and script entry points |
| [0003](adr/0003-activation-and-downscale.md) | Activation uses effective strength; time units; downscale calibration |
| [0004](adr/0004-tcp-auth-and-container-binding.md) | TCP bind policy and token authentication |
| [0005](adr/0005-sleep-lock-granularity.md) | Sleep cycle must not hold the global lock for its whole run |
| [0006](adr/0006-substitution-damp.md) | Substitution damp in similarity |
| [0007](adr/0007-order-and-case-vetoes.md) | Order and case vetoes in similarity |
| [0008](adr/0008-dedup-fts-window-cap.md) | Dedup full-text window capped at 2000 rows |
| [0009](adr/0009-hooks-ship-with-the-package.md) | Hooks ship with the installed package, not the source repo |
| [0010](adr/0010-embedder-plugin-loading-and-thresholds.md) | Embedder plugin loading, containment and per-embedder thresholds |
| [0011](adr/0011-remote-embedding-consent-and-redaction.md) | Remote embedding: consent, redaction at the boundary, key handling |
| [0012](adr/0012-llm-distillation.md) | Optional LLM distillation |
| [0013](adr/0013-docker-sidecar-packaging.md) | Docker sidecar packaging |
| [0014](adr/0014-hash-salt-version-and-semantic-floor.md) | Hash salt, embedder id `hashed-ngram-v2:512`, semantic floor |
| [0015](adr/0015-dead-end-retention.md) | Dead-end markers, slower decay (owner-confirmed 0.25), never pruned, briefing section, archived recall, `dead_end` remember flag |

## Conventions

- **Verified versus not.** Documents say plainly what has been run and what has not. Nothing is described as working with a real Claude Code, Cursor, Codex, Gemini, Grok, embedding model, provider, `docker compose` or macOS unless that is stated as verified. The business case tags every claim `[Verified]`, `[Owner]`, `[Assumption]` or `[Unknown]`. Where status lives: [status](architecture/status.md) for the engineering state, the [traction checklist](project/traction-checklist.md) for release items, the [overview](architecture/overview.md#reading-the-design-critically) for design limits.
- **Every number has a source.** Figures come from the code, the test suite or a recorded measurement; recall numbers are from a synthetic corpus written by the build agents.
- **Documents must match the code.** Tests compare the reference pages, the quoted constants, the schema, the module map and the code references with the code, and `tests/test_docs_links.py` fails if a relative link or anchor is broken or a document is not listed on this page; a CI gate asks for a documentation change with every behaviour change. See [keeping the documentation current](project/keeping-docs-current.md).
- **Folders.** `product/` what and why, `guides/` how to do things, `reference/` look-up material, `architecture/` how it is built plus build notes and status, `adr/` and `specs/` decision records and requirements (paths fixed by the team framework), `project/` release and review material.
