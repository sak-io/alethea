# Alethea

A shared, compact, long-term memory of your projects that belongs to you, not to one coding tool.

The name: Alethea comes from the Greek *aletheia*, "un-forgetting" (the opposite of Lethe, the river of forgetting). In neuroscience an engram is a memory trace, which is what this project stores.

## The problem

You build on existing projects in iterations. Each time new work or an enhancement starts, the coding agent has to be brought up to date on the project, on related projects and on the history. The usual answer is hand-maintained markdown (`CLAUDE.md`, `README.md`, `architecture.md`) that needs constant upkeep and must be re-read every session, so the token cost grows with the project. Each coding tool also keeps its own private memory of your interactions and decisions, readable only by that tool: move between Claude, Gemini or Cursor and that memory is useless. And work done outside an AI tool, in a terminal or an editor, leaves no trace in any agent's memory, so the agent reconstructs it from code and docs.

What is missing is one current, compact memory of your projects that is yours and that every agent can read.

## What Alethea is

A clone of your memory for your projects, shared by multiple agents. It runs on your machine: a local daemon with one SQLite file, a `mnemo` command, an MCP server and Claude Code hooks. It keeps four kinds of memory (episodic, semantic, procedural, identity) that fade at different rates and get stronger each time they are recalled. A background "sleep cycle" summarises sessions, archives what has faded and links related memories; that selective forgetting is how the memory stays current and small, not the goal in itself. Pure Python standard library plus SQLite; by default no network calls and no embedding API. Stored text is secret-redacted and rendered as inert data before it reaches a model.

## Status

Pre-release: not on PyPI. The engine, daemon, client, MCP server, `mnemo` CLI, Claude Code hooks and installer, Cursor installer, rule export, Docker image and the optional remote embedder and LLM distillation are built and covered by an automated test suite. Plainly, what is not there or not proven:

- Only Claude Code has automatic capture, and no live Claude Code or Cursor session has been run; Cursor is MCP registration only and Codex, Gemini CLI and Grok are MCP-only. Cross-tool memory is a design, not something verified end to end.
- Work done outside a hooked session is not captured unless you run `mnemo remember` by hand.
- A changed fact is not marked as replaced, there are no "where to find things" pointers, and a rejected approach is kept automatically only when it is worded with words like "rejected", "ruled out" or "did not work" (otherwise save it with `mnemo remember --dead-end`).
- Token savings compared with re-reading documents are unmeasured, and recall numbers come from a synthetic corpus. Recall uses a hashed n-gram embedder by default, so paraphrases sharing no words with a memory can miss.
- Not verified: a real embedding model or provider, `docker compose`, macOS. Every review so far was done by AI agents.

Remote embedding and LLM distillation are off by default and send redacted memory text to a third party only with explicit opt-in; read the privacy warning in [configuration](docs/reference/configuration.md) first. Detail: [status](docs/architecture/status.md) and the [traction checklist](docs/project/traction-checklist.md).

## Install

POSIX only (Linux, macOS, BSD); Python 3.9+ with SQLite compiled with FTS5. **Not on PyPI yet**: install from a checkout or a built wheel.

```sh
git clone https://github.com/sak-io/alethea && cd alethea
python3 -m pip wheel . --no-deps -w dist                       # builds dist/alethea-<version>-py3-none-any.whl
python3 -m venv .venv && .venv/bin/pip install dist/alethea-*.whl
export PATH="$PWD/.venv/bin:$PATH"                             # puts mnemo, alethea-daemon, alethea-hook, alethea-mcp on PATH
```

## Quick start

Every command below was run in a clean venv from a built wheel (Python 3.13, Linux) with a temporary `HOME`. Use a throwaway data directory:

```sh
export ALETHEA_HOME=/tmp/alethea-demo      # default is ~/.alethea
mnemo up                                   # starts the daemon in the background
mnemo remember "We decided to use PostgreSQL for the billing service"
mnemo recall "which database for billing"
mnemo sleep                                # run a consolidation cycle now
mnemo status
mnemo dump
git init /tmp/alethea-demo-repo && cd /tmp/alethea-demo-repo
mnemo export-rules                         # write the learned-memory files for this repo
mnemo install claude-code --dry-run        # show the hooks diff; nothing is written
mnemo install --print mcp                  # MCP-only config snippet for other hosts
```

The daemon keeps running until you stop it (`kill <pid>`, with the pid shown by `mnemo status`). `mnemo` exits 0 when the daemon is down; use `--strict` or `MNEMO_STRICT=1` for non-zero exit codes. Without installing, from a clone, `scripts/mnemo <command>` runs the same CLI.

The [usage guide](docs/guides/usage.md) covers the rest: the daemon, saving a rejected approach on purpose, connecting Claude Code, Cursor and other MCP hosts, `export-rules`, troubleshooting, upgrade and removal. This source repository does not enable hooks, so cloning it never journals your sessions ([ADR 0009](docs/adr/0009-hooks-ship-with-the-package.md)).

## Documentation

Start at the [documentation home](docs/README.md); it lays out reading paths from a five-minute idea to the full design. Direct links:

- [Usage guide](docs/guides/usage.md): install, run, every command, host setup, troubleshooting.
- [What is Alethea?](docs/product/what-is-alethea.md): the problem and the idea in plain language.
- [Business case](docs/product/business-case.md): alternatives, assumptions and a validation plan.
- [Architecture overview](docs/architecture/overview.md) and [technical details](docs/architecture/technical-details.md): how it works.
- [API reference](docs/reference/api.md) and [configuration](docs/reference/configuration.md): every command, tool and environment variable.
- [Integrations](docs/guides/integrations.md) and [Docker sidecar](docs/guides/docker.md).

## Tests

```sh
python3 -m unittest discover -s tests -t .                 # default suite (929 tests, about 2.5 minutes)
ALETHEA_SLOW_TESTS=1 python3 -m unittest discover -s tests -t .   # adds slow sleep-cycle benchmarks
ALETHEA_PERF=1 python3 -m unittest tests.test_perf          # 10k-memory recall latency
```

Documentation is part of every change: [CONTRIBUTING](CONTRIBUTING.md) maps code areas to the documents they owe, and a CI job and the documentation tests fail when they drift.

## License

Apache-2.0. See [LICENSE](LICENSE).
