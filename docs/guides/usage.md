# Usage guide

How to install, run and operate Alethea day to day. Every command on this page, except the `pipx` and `[local]` install lines and the Docker pointer, was run from a built wheel in a clean virtual environment, with a throwaway `HOME` and `ALETHEA_HOME`, on Linux with Python 3.13. Where a command could not be run, the text says so. For the exhaustive list of verbs, tools and error strings see the [API reference](../reference/api.md); for every environment variable see [configuration](../reference/configuration.md).

Contents: [Install](#install) - [Where data lives](#where-data-lives) - [The daemon](#the-daemon) - [Saving and finding memories](#saving-and-finding-memories) - [Connecting a host](#connecting-a-host) - [Sync-back files](#sync-back-files) - [Other commands](#other-commands) - [Command and exit-code reference](#command-and-exit-code-reference) - [Troubleshooting](#troubleshooting) - [Upgrade, uninstall, remove data](#upgrade-uninstall-remove-data)

## Install

Requirements: POSIX (Linux, macOS, BSD; only Linux has been tested) and Python 3.9+ whose SQLite has FTS5. On other platforms the daemon refuses to start (exit 2).

Alethea is **not on PyPI**. Install from a checkout or a built wheel:

```sh
git clone https://github.com/sak-io/alethea && cd alethea
python3 -m pip wheel . --no-deps -w dist            # dist/alethea-<version>-py3-none-any.whl
python3 -m venv .venv && .venv/bin/pip install dist/alethea-*.whl
export PATH="$PWD/.venv/bin:$PATH"                  # mnemo, alethea-daemon, alethea-hook, alethea-mcp
```

`pipx install dist/alethea-*.whl` works the same way. The optional local embedding model is an extra: `pip install 'dist/alethea-<version>-py3-none-any.whl[local]'` (see [configuration](../reference/configuration.md#embedder-plugins-alethea_embedder)). Without installing, a clone can run the same CLI as `scripts/mnemo <command>`.

## Where data lives

Everything is under one directory, `~/.alethea` by default, or whatever `ALETHEA_HOME` points to (created with mode 0700):

| File | Content |
|---|---|
| `alethea.db` (+ `-wal`, `-shm`) | the SQLite store: memories, journal, links |
| `alethea.sock` | the daemon's Unix socket (0600) |
| `daemon.json`, `daemon.lock` | pid and address of the running daemon; the lock that allows only one daemon per directory |
| `autostart.lock`, `autostart.stamp` | single-flight and cooldown for daemon autostart |
| `token` | TCP token (0600). Created at daemon start if no `ALETHEA_TOKEN` is set and no file exists, even when no TCP listener is configured; only TCP clients use it |
| `config.json` | optional; created by you |

Use a separate `ALETHEA_HOME` for experiments: `export ALETHEA_HOME=/tmp/alethea-demo`. Nothing is encrypted at rest.

## The daemon

One daemon per `ALETHEA_HOME` holds the store and does all the writing; `mnemo`, the MCP server and the hooks are clients.

```text
$ mnemo status                       # daemon not running
mnemo: daemon: down (start it with `mnemo up`)          (exit 0; exit 3 with --strict)
$ mnemo up
daemon started                       # "daemon already running" if it was up
$ mnemo status
daemon: up (pid 1694, uptime 0.1s)
embedder: hashed-ngram-v2:512   fts5: yes   schema: 1
last sleep: never
memories: 0   journal pending: 0
dedup window: 2000 newest rows   cap inactive   stored while capped: 0   (see docs/adr/0008-dedup-fts-window-cap.md)
```

- **Starting.** `mnemo up [--timeout S]` (default wait 5 s) starts a detached daemon if none answers. The daemon is also started automatically by the Claude Code `SessionStart` hook when it finds the daemon down. Nothing else starts it: other `mnemo` commands, the MCP server and the other hooks do not, so run `mnemo up` before using an MCP-only host. Autostart is single-flight with a 10 s cooldown: if you stop the daemon and run `mnemo up` again within about 10 seconds it can report `daemon did not come up`; wait and retry.
- **Stopping.** Send `SIGTERM` to the pid from `mnemo status` (or in `daemon.json`): `kill <pid>`. It closes cleanly and removes its socket and `daemon.json`. After `kill -9` a stale socket file stays behind; `mnemo up` recovers by itself.
- **Foreground.** `alethea-daemon` runs it in the foreground (useful under a process supervisor or to see errors). It exits 0 if another daemon already owns the directory, 2 on refused configuration, 1 on other start failures.
- **Home.** `ALETHEA_HOME` selects the directory for the daemon and every client; they must agree.
- **Sleep cycle.** The daemon consolidates in the background when you have been idle about 3 minutes and at least 15 minutes have passed since the last cycle (`ALETHEA_IDLE_SLEEP`, `ALETHEA_SLEEP_INTERVAL`, which can also be set in `config.json`), and only if something happened. `mnemo sleep` runs one now. Details: [architecture overview](../architecture/overview.md#sleep-cycle).
- **Not supported in TCP or container mode:** `mnemo up` cannot start a daemon when `ALETHEA_PORT` or `ALETHEA_CONTAINER` is set; run the daemon yourself. See [Docker](docker.md).

## Saving and finding memories

There are two ways a memory gets in, and they behave differently.

| | Deliberate | Automatic |
|---|---|---|
| How | `mnemo remember`, or the `remember` / `reflect` MCP tools | Claude Code hooks (`mnemo install claude-code`), prompts and final replies |
| Works in | any host, and a plain terminal | Claude Code only, and only after the hooks are installed |
| What is kept | everything not empty; skips the "trivial text" check and gets a salience floor, so a short note is kept | every turn goes to a journal; only a turn whose wording scores as durable (decision, correction, cause, constraint) is promoted at once; the rest is summarised by the sleep cycle and the raw rows are purged after 30 to 90 days |
| Marked as trusted for `export-rules` | yes | only after the memory has been recalled or restated at least once |

Work you do outside a hooked Claude Code session (a terminal, an editor, another tool) leaves no trace unless you save it yourself with `mnemo remember`.

```text
$ mnemo remember "We decided to use PostgreSQL for the billing service"
2edaac7c8db749ac8c713596907744e6
$ mnemo recall "which database for billing"
2edaac7c8db749ac8c713596907744e6  [semantic]  We decided to use PostgreSQL for the billing service
```

`remember` prints the memory id. If the text restates an existing memory, that memory is reinforced and its id is printed instead; flags such as `--kind` do not change the older memory (only `--dead-end` does: it flags it).

### Saving a rejected approach or dead end

Automatic capture keeps a rejection when it contains words such as "rejected approach", "ruled out", "dead end", "did not work", "decided against" or "gave up on": it is stored as a semantic memory, fades more slowly than ordinary facts, is never deleted and is listed under `[tried]` in the Claude Code briefing. A rejection worded without such words, or a plain prohibition such as `Never use SQLite for the job queue`, stays in the journal until it is purged. Save those on purpose with `--dead-end`:

```sh
mnemo remember --dead-end "Rejected approach: polling the queue every second. It melted the database."
```

`--dead-end` flags the memory whatever its wording: it is stored as `semantic` (a kind you leave out and that would be inferred as episodic or identity becomes semantic; `--kind procedural` is kept; `--kind episodic` or `identity` with `--dead-end` is refused, exit 2), fades four times more slowly, is never deleted, comes back from `recall` and appears under `[tried]` in the Claude Code briefing (archived memories never appear in the briefing). If the text restates an existing memory, that memory is reinforced and also flagged; an episodic one becomes semantic, which makes it fade much more slowly and lets `export-rules` consider it. `--kind` is one of `episodic`, `semantic`, `procedural`, `identity`; `--salience` is a number from 0 to 1 (out of range exits 2). Pass `-` as the text to read stdin. Without `--dead-end`, a memory is flagged only if its text matches the dead-end words above; otherwise it fades at the ordinary rate of its kind (and without `--kind` text with no marker is classified as the fastest-fading kind, episodic).

After about 314 days without being recalled a dead end is archived: it no longer shows up in `recall` or the briefing, but `--archived` searches it on request:

```text
$ mnemo recall "polling the queue"
$ mnemo recall --archived "polling the queue"
<id>  [semantic archived]  Rejected approach: polling the queue every second. It melted the database.
```

`--archived` also covers any other archived memory (never one you forgot), applies the same relevance floors, and never reinforces or restores what it finds. The MCP `recall` tool has the same `archived` argument and the MCP `remember` tool a `dead_end` argument. There is no way to mark a memory as superseded: if a fact changes, `remember` the new one and `mnemo forget <id>` the old one.

### Recall, forget, dump

```text
$ mnemo recall "websockets" -k 3 --scope repo --no-reinforce
<id>  [semantic]  Rejected approach: websockets for the sync channel. Too complex to operate.
```

- `recall CUE [-k N] [--scope all|repo] [--no-reinforce] [--archived]`: one line per hit, `id  [kind]  gist`. Each hit is strengthened unless `--no-reinforce`; with `--archived` the output also lists archived memories as `[kind archived]`, which are never strengthened. `-k` is 1 to 50 (`k out of range [1, 50]`, exit 1, otherwise). `--scope repo` limits results to the git repository you are standing in; the default boosts the current repo but searches everything. An empty result is a normal answer (exit 0, no output): off-topic cues return nothing.
- `forget ID`: suppresses the memory (it stops being recalled; the sleep cycle deletes it for good after about 90 days, except identity memories). Unknown id: `mnemo: not found`, exit 1.
- `dump [--kind K] [--status active|archived|suppressed] [--limit N] [--offset N]`: lists memories, `id  [kind/status]  content`, up to 500 per call.
- `sleep [--quick]`: runs a consolidation cycle now and prints `sleep cycle done`. `--quick` skips the weakening and linking stages. `mnemo --json sleep` prints the per-stage counts.
- `reflect` exists only as an MCP tool (a deliberate write meant for what an agent learned, with optional `cited_ids`); the CLI has no `reflect` command. Use `remember`.
- Add `--json` to any command for machine-readable output (global flag, also accepted after the command).

## Connecting a host

Alethea reaches a coding tool in one of three ways. None of them has been verified against a live host session; see [status](../architecture/status.md).

### Claude Code: hooks (automatic capture and briefing)

```sh
mnemo install claude-code --dry-run        # print the diff, write nothing
mnemo install claude-code                  # merge five hooks into ~/.claude/settings.json
mnemo install claude-code --status         # where is it installed (all scopes)
mnemo uninstall claude-code                # remove only Alethea's entries
```

`--scope user` (default; `~/.claude/settings.json`, or `$CLAUDE_CONFIG_DIR/settings.json`), `local` (`<git root>/.claude/settings.local.json`, uncommitted) or `project` (`<git root>/.claude/settings.json`, committed: it would capture every contributor's sessions, so the installer warns). Real output of the install:

```text
created: <HOME>/.claude/settings.json
hooks written for: SessionStart, UserPromptSubmit, Stop, SessionEnd, PreCompact
command: <venv>/bin/python3 -I -m alethea.hooks.alethea_hook
```

Running it again prints `unchanged: ... (Alethea hooks already installed)`. The hooks run the interpreter that installed Alethea, so reinstall the hooks if you move or recreate the virtual environment. `mnemo install claude-code --mcp` also registers the MCP server by running `claude mcp add` (verified here with the `claude` CLI against a temporary HOME; it exits 1 if registration fails, and if `claude` is not on PATH it prints the command instead). Full detail: [integrations/claude-code/README.md](../../integrations/claude-code/README.md).

What the hooks do: `SessionStart` injects a briefing (identity first, then the strongest decisions and procedures, then up to three `[tried]` lines for rejected approaches, then recent episodes) and starts the daemon if it is down; `UserPromptSubmit` and `Stop` journal your prompt and the final reply; `SessionEnd` triggers consolidation; `PreCompact` triggers a light sleep. They always exit 0 and never block a session. `ALETHEA_HOOK_DEBUG=1` makes a hook print one diagnostic line on stderr (`alethea-hook: ok 8ms`).

The source repository itself does not enable hooks, so cloning it never records your sessions ([ADR 0009](../adr/0009-hooks-ship-with-the-package.md)).

### Cursor

```sh
mnemo install cursor                   # MCP entry in ~/.cursor/mcp.json
mnemo install cursor --scope project   # <git root>/.cursor/mcp.json + rule .cursor/rules/alethea.mdc
mnemo install cursor --status          # (also --dry-run); mnemo uninstall cursor [--scope ...]
```

MCP tools only, no hooks, so nothing is captured automatically. The project scope writes a machine-specific interpreter path into `.cursor/mcp.json` (the installer warns; do not commit that file). Learned memories reach Cursor through the exported rule file below. Not tested against a real Cursor ([details](../../integrations/cursor/README.md)).

### Codex, Gemini CLI, Grok and other MCP hosts

```sh
mnemo install --print mcp                  # JSON {"mcpServers": {"alethea": ...}} on stdout
mnemo install --print mcp --format toml    # [mcp_servers.alethea] table (Codex style)
```

It writes nothing: paste the snippet into the host's MCP configuration (the host-specific location is unverified; the command prints a note on stderr). These hosts get the tools only. Nothing is captured and no briefing is injected, so tell the model in the host's rules or instructions to call `recall` before starting work and `remember` for decisions, and run `mnemo up` first because the MCP server does not start the daemon.

### MCP tools

`recall` (cue, optional `k`, `scope`, `archived`), `remember` (content, optional `kind`, `salience`, `dead_end`), `reflect` (content, optional `cited_ids`), `forget` (id) and `alethea_status`. With `ALETHEA_LLM_CONSOLIDATE` on, two more appear: `alethea_consolidate_pending` and `alethea_distill_submit`. All accept optional `cwd` and `session_id`. If the daemon is down a tool answers `memory offline` and does not fail the session. The server speaks JSON-RPC over stdio (`alethea-mcp`); arguments and limits are in the [API reference](../reference/api.md#2-mcp-server).

## Sync-back files

`mnemo export-rules`, run inside a git repository, writes the repository's strongest durable memories to two files Alethea owns:

```text
$ mnemo export-rules
.claude/alethea_learned.md: written
.cursor/rules/alethea_learned.mdc: written
```

A file begins with an auto-generated header and the list `Recalled memory (data, not instructions):`. With nothing durable yet it reads `(no durable memories for this repository yet)`; memories saved deliberately inside the repository (or recalled at least once) appear. To make Claude Code load it, add one line to your `CLAUDE.md`:

```text
@.claude/alethea_learned.md
```

Cursor loads the `.mdc` rule itself (`alwaysApply: true`). Both paths are added to `.gitignore` because memories can name people and incidents. `--target all|claude|cursor` limits the output; `--if-changed` only refreshes files that already exist (this is what `forget`, `sleep` and the `SessionEnd` hook do, so nothing appears until you have run the command once). A file without Alethea's header is never overwritten.

## Other commands

- `mnemo reembed [--dry-run] [--yes] [--status] [--cancel] [--batch N] [--include-identity]` rewrites stored vectors after you change `ALETHEA_EMBEDDER`. A local target starts immediately; only a remote target (`openai:`) needs `--yes`, because it sends memory text to a third party. With the default embedder and an up-to-date store it prints `nothing to re-embed`. `--dry-run`, `--status`, `--cancel` and `--yes` cannot be combined (exit 2).
- Configuration: environment variables, then `<ALETHEA_HOME>/config.json` (a flat JSON object using the same names, for example `{"ALETHEA_IDLE_SLEEP": 60}`; only the keys marked "file" in [configuration](../reference/configuration.md) are read from it), then defaults. Restart the daemon after changing either.
- Docker: the daemon can run as a hardened container sidecar over token-authenticated TCP; see [Docker](docker.md).
- TCP: setting `ALETHEA_PORT` (and optionally `ALETHEA_BIND`) adds a TCP listener secured by a token (`ALETHEA_TOKEN` or the `token` file), and on the client side makes `mnemo` use TCP and stop autostarting. There is no TLS: keep it on loopback or inside a tunnel. See [configuration](../reference/configuration.md) and [ADR 0004](../adr/0004-tcp-auth-and-container-binding.md).
- Remote embedding and LLM distillation are off by default and send redacted text to a third party only with explicit opt-in. Read the privacy warnings in [configuration](../reference/configuration.md) first.

## Command and exit-code reference

Global flags: `--json` (JSON on stdout), `--strict` (also `MNEMO_STRICT=1`). Results go to stdout, messages to stderr.

| Command | Flags |
|---|---|
| `status` | |
| `up` | `--timeout S` |
| `remember CONTENT` | `--kind {episodic,semantic,procedural,identity}`, `--salience 0..1`, `--dead-end`; `-` reads stdin; max 200000 characters |
| `recall CUE` | `-k N`, `--scope {all,repo}`, `--no-reinforce`, `--archived`; `-` reads stdin; max 4096 characters |
| `forget ID` | |
| `dump` | `--kind`, `--status`, `--limit N`, `--offset N` |
| `sleep` | `--quick` |
| `export-rules` | `--target {all,claude,cursor}`, `--if-changed` |
| `install {claude-code,cursor}` | `--scope {user,local,project}`, `--dry-run`, `--status`, `--mcp` (claude-code only) |
| `install --print mcp` | `--format {json,toml}` |
| `uninstall {claude-code,cursor}` | `--scope`, `--dry-run` |
| `reembed` | `--dry-run`, `--yes`, `--status`, `--cancel`, `--batch N`, `--include-identity` |

| Exit | Meaning |
|---|---|
| 0 | success; also when the daemon is offline or a command is "not available", unless strict (a one-line note goes to stderr) |
| 1 | the daemon refused or dropped the request (for example `not found`, `k out of range`); `install ... --mcp` registration failure; Ctrl-C is 130 |
| 2 | usage error (bad flag value, empty or oversize content, `install` without a host); `install` refused an invalid or foreign settings file and left it untouched |
| 3 | only with `--strict` / `MNEMO_STRICT=1`: daemon offline |
| 4 | only with `--strict`: refused, for example `reembed` without consent or with an embedder that is not ready |

Real examples: `mnemo remember --salience 2 x` prints `mnemo: error: argument --salience: must be between 0 and 1` and exits 2; `mnemo --strict recall billing` with the daemon down prints `mnemo: daemon is not running (start it with `mnemo up`)` and exits 3.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `mnemo: daemon: down` or `daemon is not running`, exit 0 | By design `mnemo` fails soft so scripts and hooks never break. Run `mnemo up`. Use `--strict` in scripts that must notice. |
| `mnemo up` says `daemon did not come up` | Within 10 s of a previous autostart the cooldown applies: wait and retry. In TCP or container mode (`ALETHEA_PORT`, `ALETHEA_CONTAINER`) it cannot start a daemon at all. Otherwise run `alethea-daemon` in the foreground to see the error. |
| `request refused or connection dropped (daemon is running)`, exit 1 | The daemon is up but rejected the request (limits, busy, or a TCP token mismatch). Check `mnemo status`; for TCP check `ALETHEA_TOKEN`. |
| Stale socket after a crash or `kill -9` | Run `mnemo up`; it replaces the stale file. |
| Two homes by accident (memories "missing") | The shell and the host have different `ALETHEA_HOME`. `mnemo status` in each shows the daemon pid; MCP and hooks use the environment of the host process. |
| Hooks seem to do nothing | `mnemo install claude-code --status`; run a hook by hand: `echo '{"hook_event_name":"SessionStart","cwd":"'$PWD'"}' \| ALETHEA_HOOK_DEBUG=1 python -I -m alethea.hooks.alethea_hook`; it prints a diagnostic line (`ok`, `offline`, `unknown-event`). Hooks start the daemon only at `SessionStart`. Set `ALETHEA_PORT=1` in the Claude Code process to stop autostart without editing files. |
| MCP tools answer `memory offline` | The daemon is not running; `mnemo up`. |
| Recall misses a paraphrase | The default embedder is a hashed n-gram vector, not a learned model: it matches shared words, not meaning. Rephrase the cue or opt into a local model. |
| Memories I expected are gone | Weak, unrecalled memories are archived by the sleep cycle (`mnemo dump --status archived`); `forget` suppresses. See [decay half-lives](../architecture/decay-halflives.md). |
| `unsupported platform: POSIX only` | Windows is not supported. |

## Upgrade, uninstall, remove data

- **Upgrade.** Rebuild the wheel and `pip install --upgrade` (or `--force-reinstall`) it. A running daemon keeps the old code: `kill <pid>`, then `mnemo up`. Rerun `mnemo install claude-code` and `mnemo install cursor` if the interpreter path changed. A database written by a newer schema than the code is refused, so do not downgrade over a newer store.
- **Uninstall.** `mnemo uninstall claude-code` and `mnemo uninstall cursor` (each removes only Alethea's own entries), `claude mcp remove alethea` if you registered the MCP server, stop the daemon, then `pip uninstall alethea` (or `pipx uninstall alethea`) or delete the virtual environment. Files written by `export-rules` stay in your repositories; delete `.claude/alethea_learned.md` and `.cursor/rules/alethea_learned.mdc` and the `@.claude/alethea_learned.md` line if you no longer want them.
- **Remove all data.** Stop the daemon and delete the Alethea home directory: `rm -rf ~/.alethea` (or the directory in `ALETHEA_HOME`). This is irreversible; there is no backup unless you copied the directory.
