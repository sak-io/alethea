# Alethea technical details (as built)

The as-built technical reference for Alethea: system design, data model, algorithms, constants, failure behaviour and known limits. It was rewritten from the code in `alethea/` and checked against it; where this document and the code disagree, the code is right and this document has a bug. It supersedes the pre-build design plan this file used to contain (see [As built versus the original plan](#as-built-versus-the-original-plan)).

Companion documents: [overview](overview.md) (the ten-minute map), [threat model](threat-model.md) (defences and gaps in detail), [API reference](../reference/api.md) (wire protocol, MCP tools, CLI, exit codes), [configuration](../reference/configuration.md) (every environment variable), [lessons](lessons.md) (pitfalls and measurements), [ADRs](../adr/0001-owner-choices.md) (why), [decay table](decay-halflives.md).

---

## 1. Scope and conventions

### What this document covers

Everything that runs: the daemon and its verbs, the SQLite store, the write and read paths, memory dynamics (activation, reinforcement, decay), the sleep cycle, concurrency and failure handling, the host-facing surfaces (client, MCP server, hooks, installers, rule export), the embedder plugins, the security design and what is and is not verified. It does not repeat the full verb, tool and flag listings of the [API reference](../reference/api.md) or the variable table of [configuration.md](../reference/configuration.md); where this document names an `ALETHEA_*` or `MNEMO_*` variable, that table is authoritative for its default.

### Conventions

| Topic | Convention |
|---|---|
| Authority | Code first, then this document, then ADRs (decisions at the time they were made), then `lessons.md` (measurements and pitfalls). A mismatch is a documentation bug; fix the document in the same change that changes the code. |
| Constants | Quoted as `NAME` with the file that defines it. The numbers are the shipped values, not aspirations. A value called "calculated" was derived by arithmetic, not measured on real use. |
| Time | Timestamps in the store are Unix epoch seconds (`float`, from `time.time()`). Deadlines and idle timers use `time.monotonic()`. Ages inside the activation function are in **days**. All logic takes an injectable clock (`Cortex.clock`, `now=` arguments) so tests can simulate months. |
| Kinds | `episodic`, `semantic`, `procedural`, `identity` (`cortex.KINDS`). |
| Status | `active`, `archived`, `suppressed` (`cortex.STATUSES`). Only `active` memories are ever returned, briefed or exported. |
| Ratios | Scores, similarities, salience and relevance are floats in `[0, 1]` unless a formula says otherwise; activation is unbounded. |
| Text limits | "chars" are Python string characters; "bytes" are UTF-8 bytes. |
| Verbs | Daemon requests are named `verb`s; MCP calls them `tools`; the CLI is `mnemo`. |
| Platform | POSIX only (`fcntl`, `AF_UNIX`). Python 3.9 or newer, standard library only at runtime. |

### Module map

Every file under `alethea/` and `alethea/hooks/`, one line each.

| File | Role |
|---|---|
| `__init__.py` | `__version__` (`0.1.0`). |
| `cli.py` | The `mnemo` command: argument parsing, formatting, exit codes, over `client.py`. No engine logic. |
| `client.py` | Fail-soft client (never raises), endpoint discovery, token handling, `autostart()`, `send_nowait()`. Imports nothing from the engine. |
| `config.py` | Defaults, `config.json` and environment loading, `home_dir`, `ensure_private_dir`, `SCHEMA_VERSION`, `DOWNSCALE_INTERVAL_S`, `MAX_REQUEST_BYTES`, `llm_mode`. |
| `consolidate.py` | The sleep cycle: replay, extractive gist, journal purge, downscale, recombine; `sleep_cycle()` orchestration. |
| `cortex.py` | SQLite schema, storage API (memories, edges, journal, sessions, meta), activation function and its constants. No policy. |
| `daemon.py` | `Alethea` (verb table, engine lock, sleep loop) and `Server` (sockets, limits, auth, discovery, lifecycle). |
| `distill.py` | Optional LLM distillation service: pending queue, `submit` (the only door), rate limits, API-mode cycle. |
| `embedders_ext.py` | Optional local embedder adapter (`fastembed:<model>`). |
| `embedders_remote.py` | Optional remote OpenAI-compatible embedder adapter (`openai:<model>`). |
| `encode.py` | The write gate: similarity and vetoes, salience scoring, classification, `encode()`, `observe()`, `remember`/`reflect`/`forget`, dedup window diagnostics. |
| `export.py` | Rule-file sync-back: daemon-side selection (render only) and client-side atomic writes. |
| `fairlock.py` | FIFO-fair re-entrant lock used as the one engine lock. |
| `gitctx.py` | `repo_root` resolution from a working directory; scrubbed environment for child processes. |
| `install.py` | `mnemo install\|uninstall claude-code`: the hooks block, merge/remove, safe file I/O primitives, `claude mcp add`. |
| `install_hosts.py` | `mnemo install\|uninstall cursor` and `install --print mcp`. |
| `llm_api.py` | Direct-API adapters (OpenAI chat completions, Anthropic messages) for the distiller, with breaker. |
| `markers.py` | Regex marker tables for salience, durability and classification. |
| `mcp_server.py` | Hand-rolled stdio JSON-RPC MCP server over `client.py`. |
| `recall.py` | Candidate retrieval (FTS + vector fusion, floors), spreading activation, `recall()`, `briefing()`. |
| `redact.py` | Best-effort secret masking, pure and linear-time. |
| `reembed.py` | Resumable background migration of stored vectors to the configured embedder. |
| `render.py` | The one renderer for memory text shown to a model: inert single-line list items under a "data" header. |
| `vectorize.py` | Tokeniser, stemmer, hashed n-gram embedder, cosine/jaccard, embedder registry, background loader, bounded worker, circuit breaker. |
| `hooks/__init__.py` | Package marker (so `-m alethea.hooks.alethea_hook` works). |
| `hooks/alethea_hook.py` | The Claude Code hook entry point for five events. |

Entry points (`pyproject.toml`): `mnemo` = `alethea.cli:main`, `alethea-daemon` = `alethea.daemon:main`, `alethea-hook` = `alethea.hooks.alethea_hook:main`, `alethea-mcp` = `alethea.mcp_server:main`. `scripts/mnemo` is a source-checkout launcher for the same CLI.

### Dependency sketch

Derived from the imports in the code (AST scan). `->` is a module-level import; `~>` is an import inside a function body (deferred).

```
no alethea imports      config  markers  redact  render  fairlock  gitctx  client  llm_api
                        vectorize  (~> embedders_remote for status; embedders_ext / embedders_remote
                                    are also loaded by name through importlib only when selected)
store                   cortex     -> config
write path              encode     -> markers redact vectorize          ~> recall
read path               recall     -> redact vectorize                  ~> encode
sleep cycle             consolidate-> config cortex encode vectorize
rule export             export     -> gitctx render redact              ~> client
embedder plugins        embedders_ext -> vectorize    embedders_remote -> redact vectorize
migration               reembed    -> vectorize
distillation            distill    -> consolidate encode redact render
daemon                  daemon     -> config consolidate cortex encode export fairlock gitctx
                                      recall reembed vectorize         ~> distill llm_api embedders_remote
front doors             mcp_server -> client config gitctx render
                        cli        -> client gitctx                     ~> daemon export install
                        install    -> export gitctx                     ~> install_hosts
                        install_hosts -> install export
                        hooks/alethea_hook -> (stdlib only at import)   ~> client export gitctx render
```

Why the deferred imports exist:

| Deferred import | Reason |
|---|---|
| `encode ~> recall` and `recall ~> encode` | The two modules need each other (dedup reads candidates; the briefing reads `encode.withheld`). Neither imports the other at module level, so import order cannot matter (ADR 0002). `encode` and `recall` take a `Cortex` object as an argument and do not import `cortex`. |
| `daemon ~> distill, llm_api, embedders_remote` | With the feature flag off nothing optional is imported (tested in a subprocess). |
| `vectorize` -> `embedders_ext` / `embedders_remote` | Selected by `ALETHEA_EMBEDDER`; the stdlib-only default path never loads them, and `fastembed` itself is imported inside the adapter's loader. |
| `export ~> client` | Keeps the daemon-side half of `export.py` free of client code. |
| `install ~> install_hosts` | `install_hosts` imports `install` for its file primitives. |
| `cli ~> daemon, export, install` | Fast startup for commands that need none of them; note that `cli.cmd_recall` imports `daemon` only for two size constants. |
| `hooks/alethea_hook ~> client, export, gitctx, render` | The hook process must start and exit inside 2 s, and imports only what the current event needs. |

`client.py` imports nothing from the engine on purpose: the hook, MCP server and CLI can load it without pulling in SQLite or the encoder.

### Old section numbers (`T§n`)

Other documents (the spec, ADRs, `lessons.md`, `plan.md`, code docstrings) cite the owner's pre-build plan as `T§n`. Those numbers refer to the old layout of this file. The original plan text is kept in git history: `git show fde7c36:docs/architecture/technical-details.md`. Map:

| Old reference | Topic | Now |
|---|---|---|
| `T preamble` | "reference starting values, verify and tune" | [1](#1-scope-and-conventions); constants are tables in each section |
| `T§1` | Constraints and stack | [1](#1-scope-and-conventions), [2](#2-system-design), [8](#8-concurrency-and-failure-model) |
| `T§2` | Layout | [1](#1-scope-and-conventions) (module map) |
| `T§3` | Memory model, activation, repository context | [3](#3-data-model), [4](#4-memory-dynamics) |
| `T§4` | Embeddings and the `Embedder` protocol | [10](#10-embedders-and-plugins) |
| `T§5` | Encoding, similarity, the `encode()` gate | [5](#5-write-path) |
| `T§6` | Retrieval | [6](#6-read-path) |
| `T§7` | Consolidation | [7](#7-sleep-cycle) |
| `T§8` | Process architecture, host integrations, sync-back | [2](#2-system-design), [9](#9-interfaces) |
| `T§9` | Build order | [1](#1-scope-and-conventions) (dependency sketch) |
| `T§10` | Test checklist | [13](#13-testing-and-verification) |
| `T§11` | Review priorities | [13](#13-testing-and-verification) (review checks) |
| `T§12` | Extensions | [10](#10-embedders-and-plugins), [14](#14-known-limitations) |

### As built versus the original plan

The file this one replaced was the owner's design plan, written before the code. Deviations found by comparing it with the code. Do not trust the old wording where it differs.

| Topic | Original plan | As built |
|---|---|---|
| Engine lock | one `threading.RLock` | `FairLock` (FIFO handoff); the sleep cycle takes it per batch (ADR 0005) |
| Daemon verbs | 11 | 15: adds `export_rules`, `pending`, `distill_submit`, `reembed` |
| Activation `n` | access count | `n = strength` (float, floor 1e-3); `access_count` is kept for the prune rule and export confidence only (ADR 0003) |
| Activation terms | `ln(n/(1-d)) - d*ln(age)`, "biased by salience and a small recency term" | adds `1.6*(salience-0.5)` and `0.3*exp(-days_since_access/7)`; age in days floored at one minute; every input clamped finite |
| Downscale rate | `0.93 ^ periods`, same for every kind | per-kind rate: episodic 1.0, semantic 0.4, procedural 0.2 periods per day (owner-approved, ADR 0003 item 4) |
| Hard delete | archived episodic with zero access after 45 days | same, where "zero access" is `access_count <= 1` (a new memory starts at 1); plus suppressed rows after 90 days; identity never |
| Sleep stages | four (replay, gist, downscale, recombine) | five in code order: consolidate (replay + gist + write), optional `distill_api`, journal purge (30/90 days), downscale (with the hard delete), recombine |
| Sleep timer | loop every 900 s after 180 s idle | the loop ticks every 1 s; a cycle needs activity since the last cycle, at least 900 s since the last cycle and at least 180 s idle |
| Encode order | trivia, dedup, salience | size cap and redaction first, then empty and trivia, then embed, then dedup (top 20 candidates, 2000-row window), then salience; `novelty()` still exists but `encode()` computes surprise from the dedup scan instead of calling it |
| Vetoes | identifier veto; negation veto "should be added" | identifier (wider: underscore, hyphen, dot, ALL_CAPS, case-only), negation/antonym (26 negators, 33 pairs), substitution damp, order veto; stacking rule in section 5 |
| Redaction, size cap | not in the plan | every ingestion point redacts; per-turn cap 256 KiB (section 5) |
| Retrieval floors | none | `SEM_MIN_COS` 0.35 and `LEX_MIN_COVER` 0.3 relevance floors, stopword-stripped core cue, scope boost and hard scope filter, early-stopping candidate loop |
| Hashed embedder | "4-char-grams of the whitespace-squashed text", stemmer "built to agree with FTS5's porter stemmer" | the 4-grams are taken over the stemmed tokens joined by single spaces (they cross word boundaries); the stemmer is a separate hand-rolled approximation and does not claim to agree with FTS5 |
| Embedder failures | fall back for that call, log once | background loader with deadline, one bounded worker (queue of one), circuit breaker with doubling cooldown, vectors computed before taking the lock |
| `repo_root` | `--show-toplevel` plus `--git-common-dir`, resolved in the hook or MCP process only | one command, `git rev-parse --is-bare-repository --git-common-dir`; also resolved by the daemon as a fallback when a request carries a `cwd` but no `repo_root`; negative cache 5 s |
| LLM consolidation | host returns bullets via `remember`; MCP sampling; a `Distiller` protocol | host returns bullets through `distill_submit` only (never `remember`); no MCP sampling; plus a direct-API mode (OpenAI, Anthropic) in idle cycles |
| CLI | `scripts/mnemo` | `alethea/cli.py`, installed as `mnemo`; `scripts/mnemo` is a launcher |
| Hook wiring | provided by the repo | the installer (`mnemo install claude-code`) writes it into the user's settings; the repo enables no hooks (ADR 0009) |
| Cursor MCP command | `python3 /abs/path/mcp_server.py` | `<python> -I -m alethea.mcp_server` written by `mnemo install cursor`; the repo's `.mcp.json` still uses the script path |
| Build order | `encode` depends on `cortex`; `recall` depends on `cortex` | neither imports `cortex` (they receive the object); see the dependency sketch |
| Modules | listed in section 2 of the plan | added: `config`, `fairlock`, `markers`, `redact`, `render`, `reembed`, `distill`, `llm_api`, `embedders_ext`, `embedders_remote`, `install`, `install_hosts`, `hooks` package |

---

## 2. System design

### Process model

```
 Claude Code hook events           MCP hosts (Claude Code, Cursor, Codex, ...)       terminal
        |  JSON on stdin                    |  JSON-RPC on stdio                          |
  alethea_hook (one process           mcp_server (one process                        mnemo (one process
  per event, <= 2 s)                  per host session)                              per command)
        \_____________________________________|__________________________________________/
                                   client.py  (fail-soft, deadlines 2 s / 5 s / 10 s)
                                              |  one JSON line out, one back
                       Unix socket 0600 in a 0700 dir      or      TCP (+ token)
                                              |
                          daemon (one per ALETHEA_HOME; the only process that opens the database)
                          threads: accept (unix), accept-tcp, sleep-loop, one per connection,
                                   session-end (background consolidate), embedder worker,
                                   embedder loader, reembed, llm-api-call
```

| Process | Lifetime | Talks to |
|---|---|---|
| Daemon | long-lived; autostarted on demand, or run as a service or container | the database, its sockets; optionally a remote embedding or LLM endpoint |
| Hook | one per Claude Code event, hard 2 s watchdog | the daemon through `client.py`; spawns a detached autostart or export child when needed |
| MCP server | one per host session | the daemon through `client.py`; never starts it |
| `mnemo` | one per command | the daemon through `client.py`; `mnemo up` starts it; `export-rules` and the installers write files in the caller's own process |

The processes share nothing but the socket. Only the daemon opens `alethea.db`. The only file writes outside `ALETHEA_HOME` are done by the CLI, the detached export child and the installers, in the caller's own process.

### Files on disk

Everything below `ALETHEA_HOME` (default `~/.alethea`). The directory is forced to mode 0700 (`ensure_private_dir`).

| Path | Mode | Content |
|---|---|---|
| `alethea.db`, `alethea.db-wal`, `alethea.db-shm` | 0600 (re-applied on open) | the store |
| `alethea.sock` | 0600 (created under umask 0177, then chmod) | Unix socket; removed on clean shutdown |
| `daemon.json` | 0600 | `{"pid", "socket" (or null), "version", "host", "port"}` (host and port only when TCP is on); written to `daemon.json.<pid>` then `os.replace`d |
| `daemon.lock` | 0600 | the single-instance `flock` |
| `token` | 0600 | TCP token (`secrets.token_hex(32)`, 64 hex chars), created `O_EXCL` when a listener starts and no `ALETHEA_TOKEN` is set and no file exists |
| `autostart.lock`, `autostart.stamp` | 0600 | autostart single-flight lock; the stamp's mtime is the cooldown clock and its content is the spawner's pid |
| `config.json` | user-created | optional settings (read only, never written by Alethea) |

Outside the home directory, written only on request and only in the caller's process: `<repo>/.claude/alethea_learned.md` and `<repo>/.cursor/rules/alethea_learned.mdc` (0644, `mnemo export-rules`), appended lines in `<repo>/.gitignore`, and the host configuration files the installers edit (each with a `.alethea-backup` of the first change).

### Startup and lifecycle

`daemon.main()`:

1. Refuses on a platform without `fcntl` or `AF_UNIX` (exit 2).
2. `Server.acquire_instance()`:
   1. `_plan()` validates the TCP and container policy before touching any file: `ALETHEA_PORT` must be an integer in 0..65535; container mode (`ALETHEA_CONTAINER` true) needs explicit `ALETHEA_BIND` and `ALETHEA_PORT`; a token, if present, must be at least `MIN_TOKEN_LEN` = 16 bytes; a token (env or file) is required in container mode and on any non-loopback bind. Violations raise `StartupError` (exit 2, the message never contains a token).
   2. `flock(LOCK_EX | LOCK_NB)` on `daemon.lock`. If another daemon holds it, return `False` and exit 0.
   3. Unless in container mode, bind the Unix socket: skip to the TCP fallback if the path is longer than `UNIX_PATH_MAX` = 104 bytes; probe the path (a successful `connect` means another daemon answers: exit 0); otherwise unlink a stale socket, bind under umask 0177, chmod 0600, `listen(512)`, accept timeout 0.5 s. Any other bind failure falls back to loopback TCP (a non-loopback `ALETHEA_BIND` is replaced by 127.0.0.1 in that case).
   4. If TCP is wanted (`ALETHEA_BIND`, `ALETHEA_PORT` or container mode, or the fallback): read the token (`ALETHEA_TOKEN`, else `<home>/token`); a missing token on loopback is generated; bind (`SO_REUSEADDR`, `listen(512)`); port 0 picks a free port, recorded in `daemon.json`.
   5. Ensure a token exists when any listener is up, and write `daemon.json`.
3. Construct `Alethea` (opens the database, refuses a newer `schema_version`, configures the embedder in background mode, resumes a reembed run that was running when the process died).
4. Install SIGTERM and SIGINT handlers (set the stop event), start the accept loops and the sleep loop, wait.

Exit codes: 0 normal or "another daemon won"; 2 refused configuration or unsupported platform; 1 other start failure.

Shutdown: set the stop event; `shutdown(SHUT_RDWR)` on the listeners so a blocked `accept()` wakes at once; join the loop threads (3 s each); only the lock owner removes `alethea.sock` and `daemon.json`; then `Alethea.close()` stops the reembed thread, takes the engine lock (5 s timeout), runs `PRAGMA wal_checkpoint(TRUNCATE)` and closes the connection.

**Autostart** (`client.autostart()`, used by `mnemo up` and, in a detached child, by the SessionStart hook; never by the MCP server): a no-op returning `False` in container mode or when `ALETHEA_PORT` is set. Otherwise: ping (0.5 s); open `autostart.lock` and take a non-blocking `flock` (a loser just polls); inside the lock, skip if `autostart.stamp` is younger than `AUTOSTART_COOLDOWN_S` = 10 s or a 0.3 s ping succeeds; write the stamp; `Popen([python, "-I", "-c", bootstrap, package_root], cwd=<home>, stdin/stdout/stderr=DEVNULL, start_new_session=True)`. The bootstrap inserts the real package root on `sys.path` and calls `alethea.daemon.main()`; `-I` drops the current directory, `PYTHONPATH` and user site so a project containing a fake `alethea/` package is never imported (tested in `tests/test_poisoned_cwd.py`). The caller then polls for up to `wait` seconds (default 2.0).

**Container mode** (`ALETHEA_CONTAINER=1`): TCP only (no Unix socket), explicit bind and port, token mandatory and never auto-generated, the client has no Unix endpoint and never autostarts. The shipped image runs `python3 -m alethea.daemon` as uid 10001 from `/data` with `PYTHONPATH=/app`; `docker-compose.yml` publishes only `127.0.0.1:<port>`, mounts a volume at `/data`, drops all capabilities and sets a read-only root (ADR 0013).

### Wire protocol

One request per line: a UTF-8 JSON object `{"verb": "<name>", "token": "<tcp only>", ...params}` terminated by `\n`. One reply per line: a JSON object with `"ok": true|false`, compact separators, `NaN`/`Infinity` replaced by `null`. A connection may carry any number of requests in sequence. Protocol-level errors (`invalid json`, `request too large`, `read timeout`, `busy`) and failed TCP authentication close the connection after the reply. Captured from a real daemon (`ALETHEA_HOME` in a temp directory, Unix socket; ids and times vary):

```
>> {"verb": "ping"}
<< {"ok":true,"pong":true}

>> {"verb": "remember", "content": "We decided against using Redis because it kept losing sessions.", "cwd": "/tmp"}
<< {"status":"created","id":"3da7c0005765449c89392366fd82492d","kind":"semantic","salience":0.55,"ok":true}

>> {"verb": "recall", "cue": "why not redis", "k": 3, "cwd": "/tmp"}
<< {"ok":true,"results":[{"id":"3da7c0005765449c89392366fd82492d","kind":"semantic","content":"We decided against using Redis because it kept losing sessions.","gist":"We decided against using Redis because it kept losing sessions.","keywords":"decided against using redis because kept losing sessions","salience":0.55,"strength":1.0,"access_count":1,"created_at":1797779026.5972276,"last_access":1797779026.5972276,"status":"active","session_id":null,"cwd":"/tmp","repo_root":null,"embedder_id":"hashed-ngram-v2:512","meta":{"deliberate":true},"score":0.7403406925299296,"via":"hit"}]}

>> {"verb": "observe", "content": "ok thanks", "role": "user", "session_id": "s1"}
<< {"ok":true,"journal_id":1,"promoted":null}

>> {"verb": "briefing", "cwd": "/tmp"}
<< {"ok":true,"text":"[fact] We decided against using Redis because it kept losing sessions.\n","count":1}

>> {"verb": "sleep", "deep": false}
<< {"ok":true,"deep":false,"consolidate_only":false,"stopped":false,"stages":{"consolidate":{"episodes":1,"skipped":1,"summaries":0,"facts":0,"errors":0,"poisoned":0,"stopped":false,"ms":0.161},"purge":{"consolidated":0,"unconsolidated":0,"ms":0.072}},"errors":{},"ms":0.281}

>> {"verb": "nope"}
<< {"ok":false,"error":"unknown verb"}
>> {"verb": "remember"}
<< {"ok":false,"error":"missing parameter: content"}
>> {not json}
<< {"ok":false,"error":"invalid json"}
```

Over TCP (daemon started with `ALETHEA_PORT=0`; `daemon.json` then holds `host` and `port`):

```
>> {"verb": "ping"}                       << {"ok":false,"error":"unauthorized"}
>> {"verb": "ping", "token": "wrong"}     << {"ok":false,"error":"auth"}
>> {"verb": "ping", "token": "<token>"}   << {"ok":true,"pong":true}
>> {"verb": "status"}                     << {"ok":false,"error":"auth"}
```

Every TCP request is checked on its own: the connection is not authenticated by history. The token is compared by SHA-256 digest with `hmac.compare_digest`, stripped from the parameters before any verb sees it, and never echoed or logged. A failed attempt closes the connection after a delay (see `AuthLimiter`, section 8).

Framing and abuse limits (`daemon.py`, `config.py`):

| Constant | Value | Meaning |
|---|---|---|
| `MAX_REQUEST_BYTES` | 1048576 | longest request line; longer gets `request too large` and the connection closes |
| `FIRST_BYTE_S` | 1.5 | an idle connection that sends no byte within this is closed without a reply |
| `READ_TIMEOUT_S` | 5.0 | a started line must complete within this (`read timeout`) |
| `SEND_TIMEOUT_S` | 10.0 | reply send deadline |
| `MAX_CONNECTIONS` | 64 | requests executing at once (`slots`); a request waits `SLOT_WAIT_S` for a slot, then gets `busy` |
| `SLOT_WAIT_S` | 0.25 | slot wait |
| pending sockets | 512 | `max(64*8, 512)` open connections (cheap, idle ones are dropped after `FIRST_BYTE_S`); beyond it the accept loop answers `busy` and closes |
| listen backlog | 512 | both listeners |
| client reply cap | 8388608 | `client.MAX_RESPONSE_BYTES` (8 MiB): larger is treated as offline |
| client request cap | 1048576 | `client.MAX_REQUEST_BYTES`: an oversize request is not sent |

Field limits (`daemon.py`):

| Constant | Value | Applies to |
|---|---|---|
| `MAX_CONTENT_CHARS` | 200000 | `content` of `remember`, `reflect`, `observe` |
| `MAX_CUE_CHARS` | 4096 | `cue` / `query` of `recall` (`recall.candidates` then caps it at 2000) |
| `MAX_FIELD_CHARS` | 4096 | every other string field (`cwd`, `repo_root`, `session_id`, `kind`, ...) |
| `MAX_K` | 50 | `k` of `recall` (1..50, default `recall.K` = 8) |
| `DUMP_DEFAULT`, `DUMP_MAX` | 100, 500 | `dump` `limit` (1..500) |
| `DUMP_CONTENT_CHARS` | 2000 | `dump` cuts each `content` |

Smaller limits are literal in the verbs: `role` 64 chars; `session_id` 256 on `session_end`; `id` 128; `cited_ids` at most 50 ids of at most 128 chars; `episode_id` 32; `sleep` `budget_s` 0.1..3600 (default `SLEEP_BUDGET_S` = 120); `pending` `n` 1..5 (default 3); `reembed` `batch` 1..64 (default 32). Validation failures are `{"ok": false, "error": "<message>"}`; the full message catalogue is in the [API reference](../reference/api.md#transport-level-errors-any-verb). An exception inside a verb is logged by class name only and returned as `internal error`.

### Configuration precedence

`config.load_config`: defaults, then `<ALETHEA_HOME>/config.json` (only keys present in `DEFAULTS`; unknown keys ignored; a missing or invalid file is ignored), then environment. Booleans accept `1/true/yes/on` (`ALETHEA_ALLOW_REMOTE_TOKEN`, read by the client, accepts only `1/true/yes`); integers that fail to parse fall back to the default. Keys in `DEFAULTS`: `ALETHEA_HOME`, `ALETHEA_EMBEDDER` (`hash`), `ALETHEA_EMBEDDER_LOAD_TIMEOUT` (120), `ALETHEA_EMBEDDER_TIMEOUT` (1.0), `ALETHEA_SLEEP_INTERVAL` (900), `ALETHEA_IDLE_SLEEP` (180), `ALETHEA_LLM_CONSOLIDATE` (false), `ALETHEA_LLM_API`, `ALETHEA_LLM_ALLOW_REMOTE`, `ALETHEA_LLM_URL`, `ALETHEA_LLM_MODEL`, `ALETHEA_LLM_PENDING_TTL` (259200), `ALETHEA_LLM_BUDGET` (5), `ALETHEA_LLM_DAILY_CAP` (50), `ALETHEA_LLM_TIMEOUT` (30). Everything else is read straight from the process environment and cannot be set in the file: `ALETHEA_TOKEN`, `ALETHEA_BIND`, `ALETHEA_PORT`, `ALETHEA_HOST`, `ALETHEA_CONTAINER`, `ALETHEA_ALLOW_REMOTE_TOKEN`, `ALETHEA_MAX_TURN_BYTES`, `ALETHEA_DEDUP_FTS_WINDOW`, `ALETHEA_HOOK_DEBUG`, `MNEMO_STRICT`, and the secrets and consent flags of the remote adapters (`ALETHEA_EMBEDDER_URL`, `ALETHEA_EMBEDDER_API_KEY`, `ALETHEA_EMBEDDER_ALLOW_REMOTE`, `ALETHEA_LLM_API_KEY`). `ALETHEA_LLM_API_KEY` is never in `DEFAULTS` and never copied into a config dict, status or log.

### Verb table

All fifteen verbs of `Alethea.verbs` (`daemon.py`). Parameters marked `scope` are the optional `cwd`, `repo_root` (derived from `cwd` by `gitctx` when absent) and `session_id`. The activity column says whether the verb resets the idle timer and marks "something happened since the last sleep"; every verb except `ping`, `status`, `export_rules` and `reembed` with action `status` or `plan` does. Error messages are in the [API reference](../reference/api.md).

| Verb | Parameters | Success reply | Activity | Notes |
|---|---|---|---|---|
| `ping` | none | `{ok, pong}` | no | liveness |
| `remember` | `content` (req), `kind`, `salience` 0..1, `meta` (object), scope | `{ok, status: created\|reinforced\|rejected, ...}` | yes | deliberate write (section 5); vector computed before the lock |
| `reflect` | `content` (req), `cited_ids`, scope | same as `remember` | yes | deliberate, kind defaults to `semantic`; a `created` result is linked to each cited existing memory by an `abstracts` edge |
| `observe` | `content` (req), `role`, scope | `{ok, journal_id, promoted}` | yes | journal always; promote when durable; opens the `sessions` row when `session_id` is given |
| `recall` | `cue` or `query`, `k`, `scope` (`all`\|`repo`), `reinforce`, `cwd`, `repo_root` | `{ok, results: [memory + score + via]}` | yes | section 6; cue embedded before the lock |
| `briefing` | scope | `{ok, text, count}` | yes | section 6; reinforces nothing |
| `forget` | `id` | `{ok, forgotten: true}` or `not found` | yes | status `suppressed`, `meta.suppressed_at` stamped; not a delete |
| `sleep` | `deep`, `consolidate_only`, `budget_s` | `{ok, deep, consolidate_only, stopped, stages, errors, ms}` or `{ok, skipped: "already running"}` | yes | section 7; single flight |
| `session_end` | `session_id` (req), `wait` | `{ok, scheduled: true}` or with `wait` `{ok, consolidated: true}` | yes | stamps `sessions.ended_at`; runs a consolidate-only cycle on a background thread |
| `status` | none | `{ok, version, schema_version, embedder_*, fts, counts, total, journal_pending, dedup, distiller, reembed, last_sleep, pid, uptime_s, sleep_interval_s, idle_sleep_s, ...}` | no | never loads a model or waits on one |
| `dump` | `limit`, `offset`, `kind`, `status` | `{ok, memories, limit, offset}` | yes | ordered by `created_at, id` |
| `export_rules` | `repo_root` (req, absolute, no `..`) | `{ok, items, count}` | no | render only; rejects `path`, `paths`, `target`, `targets`, `dir`, `directory`, `file`, `output` |
| `pending` | `n` | `{ok, episodes, count, mode, max_bullets, max_bullet_chars}` | yes | host-callback distillation only |
| `distill_submit` | `episode_id`, `bullets` | `{ok, accepted, created, merged, consolidated, ...}` | yes | the only door for model-written text |
| `reembed` | `action` (`plan`\|`start`\|`status`\|`cancel`), `confirm`, `batch`, `include_identity` | per action | yes except `plan`, `status` | section 10 |

---

## 3. Data model

One SQLite file in WAL mode. All access goes through `Cortex` (`cortex.py`), one connection (`check_same_thread=False`) shared by the daemon's threads under the engine lock.

### Connection settings

```
sqlite3.connect(path, check_same_thread=False); row_factory = sqlite3.Row
PRAGMA busy_timeout=5000
PRAGMA journal_mode=WAL
PRAGMA synchronous=NORMAL
```

Each storage call commits immediately; there is no long transaction except the reembed batch and the downscale batch. `synchronous=NORMAL` in WAL mode can lose the most recent commits on an operating-system crash or power loss but does not corrupt the database. Foreign keys are not used. The files `alethea.db`, `-wal`, `-shm` are chmod 0600 after open.

### DDL (verbatim from `cortex.py`)

```sql
CREATE TABLE IF NOT EXISTS memories (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL,
  gist TEXT NOT NULL DEFAULT '', keywords TEXT NOT NULL DEFAULT '',
  salience REAL NOT NULL DEFAULT 0.5, strength REAL NOT NULL DEFAULT 1.0,
  access_count INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL,
  last_access REAL NOT NULL, status TEXT NOT NULL DEFAULT 'active',
  session_id TEXT, cwd TEXT, repo_root TEXT, vector BLOB,
  embedder_id TEXT, meta TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_mem_repo ON memories(repo_root);
CREATE INDEX IF NOT EXISTS idx_mem_kind_status ON memories(kind, status);
CREATE INDEX IF NOT EXISTS idx_mem_vec ON memories(embedder_id, status, last_access);
CREATE TABLE IF NOT EXISTS edges (
  src TEXT NOT NULL, dst TEXT NOT NULL, kind TEXT NOT NULL,
  weight REAL NOT NULL, created_at REAL NOT NULL,
  PRIMARY KEY (src, dst, kind)
);
CREATE TABLE IF NOT EXISTS journal (
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT,
  content TEXT NOT NULL, cwd TEXT, repo_root TEXT, created_at REAL NOT NULL,
  consolidated INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, cwd TEXT, repo_root TEXT,
  started_at REAL NOT NULL, ended_at REAL, meta TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS alethea_meta (key TEXT PRIMARY KEY, value TEXT);

CREATE VIRTUAL TABLE IF NOT EXISTS mem_fts USING fts5(
  content, gist, keywords, content='memories', content_rowid='rowid',
  tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS mem_ai AFTER INSERT ON memories BEGIN
  INSERT INTO mem_fts(rowid, content, gist, keywords)
  VALUES (new.rowid, new.content, new.gist, new.keywords);
END;
CREATE TRIGGER IF NOT EXISTS mem_ad AFTER DELETE ON memories BEGIN
  INSERT INTO mem_fts(mem_fts, rowid, content, gist, keywords)
  VALUES ('delete', old.rowid, old.content, old.gist, old.keywords);
END;
CREATE TRIGGER IF NOT EXISTS mem_au AFTER UPDATE ON memories BEGIN
  INSERT INTO mem_fts(mem_fts, rowid, content, gist, keywords)
  VALUES ('delete', old.rowid, old.content, old.gist, old.keywords);
  INSERT INTO mem_fts(rowid, content, gist, keywords)
  VALUES (new.rowid, new.content, new.gist, new.keywords);
END;
```

Notes:

- `memories.rowid` is the implicit SQLite rowid (the table has a text primary key). It is the key of the external-content FTS table and the basis of the dedup window (section 5). Deleting rows leaves gaps in the rowid sequence.
- **FTS5 external-content table.** `mem_fts` stores only the index; the text lives in `memories`. The three triggers keep it in sync: an update issues a `'delete'` command with the old values and re-inserts the new ones (so every `UPDATE` of a memory, including a strength change by `reinforce`, re-indexes its text). Tokenizer `porter unicode61`: Unicode-aware splitting with Porter stemming. If FTS5 is missing from the SQLite build the `executescript` fails, `fts_available` becomes `False` and `search_fts` returns `[]`: recall then runs on the vector channel alone (reported by `status`).
- **Indexes.** `idx_mem_vec (embedder_id, status, last_access)` serves the vector-window query `WHERE status='active' AND embedder_id=? ... ORDER BY last_access DESC` (section 6). `idx_mem_kind_status` serves the kind-and-status scans of the briefing and the identity lookup. `idx_mem_repo` serves the export selection by `repo_root`. `edges` is indexed by its primary key `(src, dst, kind)`, which serves `edges_from(src)`; there is no index on `dst`, so the `WHERE src=? OR dst=?` that removes a hard-deleted memory's edges scans the table on the `dst` side (by schema; not measured). `journal` has no index on `consolidated`: `journal_pending` scans, bounded by the retention purge.
- **Vectors.** `vector` is a raw `array('f')` blob (float32, native byte order, 4 bytes per dimension: 2048 bytes at 512 dimensions) written by `vectorize.to_bytes`. `embedder_id` names the embedder that produced it. Vectors with different ids are never compared (section 10). Decoding is cached by the blob's bytes (`DECODE_CACHE_ENTRIES` 1024 and `DECODE_CACHE_FLOATS` 1048576, whichever is hit first), because dedup rescans the same recent vectors on every write.
- **Schema versioning.** `SCHEMA_VERSION` = 1 (`config.py`), stored in `alethea_meta` key `schema_version` on first open. `Cortex` refuses (`SchemaVersionError`, daemon start fails with exit 1) a database whose stored version is higher than the code's. There are no migrations yet: all tables use `CREATE IF NOT EXISTS`.
- **Edge upsert rule.** `link(src, dst, kind)` inserts weight `EDGE_STEP` = 0.15; on a conflict of `(src, dst, kind)` the weight becomes `MIN(1.0, weight + 0.15)` (Hebbian strengthening, capped at 1.0). Edge kinds in use: `abstracts` (fact or reflection to what it generalises), `recombined` (sleep cycle), and the default `assoc` (library use). Edges are directed and the spreading step follows only outgoing edges.
- **`memory.meta`** (JSON text) keys written by the code: `deliberate` (true for `remember` and `reflect`), `dedup_window_capped` (the window in force when a memory was created while the dedup window was capped), `suppressed_at` (set by `forget`), `archived_at` (set by downscale), `dead_end` (true on a rejected approach, set by `encode`, or by a caller through the `remember` verb's `meta`), `episode` (`turns`, `start`, `end`, `first_journal_id`, `last_journal_id` on summaries), `source` (`llm-host` or `llm-api`) and `distilled_from` (episode id) on model-written memories. Caller-supplied `meta` (the `remember` verb accepts an object) is merged in, with string values redacted.
- **`alethea_meta` keys.** `schema_version`; `last_downscale` and `last_sleep` (float seconds as text); `reembed` (JSON run state); `consol_attempts:<id>`, `consol_progress:<id>`, `consol_poison:<id>` (episode checkpoints, keyed by the episode's first journal id); `llm_pending:<id>`, `llm_done:<id>` (distillation queue and results); `llm_api_day` (`YYYYMMDD:count`). Episode keys are removed with their journal rows.
- **`sessions`** rows are created by the first `observe` that carries a `session_id` (`INSERT OR IGNORE`) and stamped `ended_at` by `session_end`. They exist so the purge never deletes the journal rows of a live session (section 7).

### Repository context (`gitctx.py`)

`repo_root` ties a memory to a repository so that "this repo" survives symlinks, subdirectories and worktrees.

| Step | Detail |
|---|---|
| Input | `cwd` resolved with `os.path.realpath`; a non-directory gives `None` |
| Command | `git rev-parse --is-bare-repository --git-common-dir` with `cwd=<real>`, `shell=False`, `stdin=DEVNULL`, `TIMEOUT` = 1.0 s, environment scrubbed of `ALETHEA_EMBEDDER_API_KEY`, `ALETHEA_LLM_API_KEY`, `ALETHEA_TOKEN` (`scrubbed_env`) |
| Result | a bare repository, a non-zero exit or an unexpected output gives `None`; otherwise the parent directory of `realpath(<common dir>)`, so every worktree of one repository shares one root |
| Caches | positive results in an LRU of `MAX_ENTRIES` = 1024 (no expiry); failures in a separate LRU for `NEG_TTL` = 5.0 s |
| Failure | any exception gives `None`; it never raises and never blocks a session beyond the timeout |
| Branch | not part of the key |

Who resolves it: the hook process and the MCP server resolve it themselves and pass `repo_root` (and `cwd`) in the request; `mnemo` does so for `recall`, `remember` and `export-rules`; the daemon calls `gitctx.repo_root(cwd)` only as a fallback when a request carries `cwd` but no `repo_root` (this does not work for a containerised daemon that cannot see the host path). A submodule resolves to `<superproject>/.git/modules` (the parent of its common dir), which is shared by all submodules of that superproject; this was observed with a real `git submodule add`.

---

## 4. Memory dynamics

### Activation (`cortex.base_activation`)

```
B = ln(n / (1 - d)) - d * ln(age) + 1.6 * (salience - 0.5) + 0.3 * exp(-since / 7)
```

| Symbol | Definition |
|---|---|
| `n` | `max(strength, MIN_STRENGTH)`; strength starts at 1.0 and is raised by reinforcement and multiplied down by downscale |
| `d` | per-kind decay exponent: episodic 0.5, semantic 0.2, procedural 0.1, identity 0.0 (`DECAY`) |
| `age` | `max((now - created_at) / 86400, MIN_AGE_DAYS)` days, floored at one minute |
| `since` | `max((now - last_access) / 86400, 0)` days (defaults to `age` when absent) |
| `salience` | clamped to `[0, 1]`, so the salience term lies in `[-0.8, +0.8]` |
| `d * ln(age)` | omitted when `d = 0` (identity does not age) |

Every input is passed through `_finite`: NaN, infinity and non-numbers fall back to the floors above, so the function is always finite. An unknown kind raises `ValueError`. A new memory (age at the one-minute floor, strength 1, salience 0.5) is at activation 4.629 (episodic), 1.978 (semantic), 1.133 (procedural), 0.300 (identity). Left unreinforced for 30 days, with strength shrunk by downscale at the per-kind rate, the same memories are at -3.180, -1.324, -0.666 and 0.004; the episodic one crosses -3.2 on day 31.

| Constant | Value | File |
|---|---|---|
| `DECAY` | episodic 0.5, semantic 0.2, procedural 0.1, identity 0.0 | `cortex.py` |
| `MIN_AGE_DAYS` | 1/1440 | `cortex.py` |
| `MIN_STRENGTH` | 0.001 | `cortex.py` |
| `RECENCY_WEIGHT` | 0.3 | `cortex.py` |
| `RECENCY_TAU_DAYS` | 7.0 | `cortex.py` |
| `ARCHIVE_ACTIVATION` | -3.2 | `cortex.py` |
| `DAY_S` | 86400.0 | `cortex.py` |

Where activation is used: it multiplies retrieval relevance through `score = relevance * (0.55 + 0.45 * sigmoid(B))`, a factor between 0.55 and 1.0 (section 6); it ranks the facts of the briefing and the rows of the identity lookup and export selection; and it is the archive test of downscale. It is not used to filter recall results, so activation modulates relevance and never overrides it.

### Reinforcement

| Event | Strength added | `access_count` | `last_access` |
|---|---|---|---|
| New memory | starts at 1.0 | 1 | now |
| Dedup merge (`REINFORCE_STEP`, `encode.py`) | +0.5 | +1 | now |
| `recall` direct hit or identity result (`HIT_BOOST`, `recall.py`) | +0.6 | +1 | now |
| `recall` spread result (`SPREAD_BOOST`) | +0.35 | +1 | now |
| Briefing, `dump`, `status`, `export_rules`, `recall` with `reinforce=false` | none | none | unchanged |

Strength has no upper bound; since `n` enters the formula through `ln`, repeated reinforcement has diminishing effect. A dedup merge made by the distiller is deliberately not reinforcement (`encode(reinforce=False)`).

### Downscale (`consolidate.downscale`)

Synaptic-homeostasis style forgetting: shrink strength with elapsed time, then archive what fell below the archive threshold.

| Constant | Value | File |
|---|---|---|
| `DOWNSCALE_FACTOR` | 0.93 | `cortex.py` |
| `DOWNSCALE_RATE` | episodic 1.0, semantic 0.4, procedural 0.2, identity 0.0 (periods per day) | `cortex.py` |
| `DOWNSCALE_INTERVAL_S` | 21600 (6 hours) | `config.py` |
| `MAX_PERIOD_DAYS` | 14.0 | `consolidate.py` |
| `BATCH` | 200 | `consolidate.py` |
| `MIN_STRENGTH` | 0.001 | `cortex.py` |
| `DEAD_END_RATE_FACTOR` | 0.25 (proposed, owner to confirm; ADR 0015) | `cortex.py` |

Rules, in code order:

1. `elapsed` = seconds since the stored `last_downscale`. A missing, non-numeric, NaN, negative or future marker is treated as **0 elapsed** and the marker is reset to now. If a valid marker is younger than 6 hours the call is a no-op (`ran: false`).
2. **Write before apply.** `last_downscale` is written (under the lock) before any strength is changed, so a crash mid-run loses that run's decay instead of applying it twice after the restart. Decay is gentle and repeatable; double-shrinking is the worse failure.
3. `days = min(elapsed / 86400, 14)`. A daemon that was down for a month applies at most 14 days of decay in one pass (the age term of activation still advances in real time).
4. For every non-identity `active` memory, in batches of 200 ids (lock taken per batch): `strength = max(0.001, strength * 0.93 ^ (days * rate_kind))`. Per day that is a factor of 0.93 (episodic), 0.9714 (semantic), 0.9856 (procedural). A memory with `meta.dead_end` set to `true` (a rejected approach, section 5) uses `rate_kind * DEAD_END_RATE_FACTOR` (`cortex.downscale_rate`), so it fades four times more slowly (ADR 0015).
5. After the shrink, if `activation(memory, now) < -3.2` the row becomes `archived` and `meta.archived_at = now`. Archived rows are excluded from recall, briefing and export; there is no verb that restores them.
6. Identity memories are never selected.
7. Then the hard delete (below).

The id list at step 4 is read before the batch loop without taking the lock (a single `SELECT` on the shared connection); every row is re-read and updated under the lock.

### Hard delete (`consolidate._prune`)

Runs at the end of `downscale`, so only when downscale itself ran (not inside the 6 h gate).

| Rows | Condition | Constant |
|---|---|---|
| `archived`, kind `episodic` | `access_count <= 1` (never reinforced after creation) and at least 45 days since `meta.archived_at` | `PRUNE_AFTER_DAYS` = 45.0 |
| `suppressed` (any kind except identity) | at least 90 days since `meta.suppressed_at` | `SUPPRESSED_PRUNE_DAYS` = 90.0 |
| `archived` semantic or procedural | never deleted | |
| `archived` with `meta.dead_end` (any kind) | never deleted | |
| `identity`, any status | never deleted, even after `forget` | |

A row without its timestamp stamp (for example one archived by an older build) is stamped with the current time and kept for this sweep. Deleting a row also deletes its edges (`src` or `dst`) and its FTS entry (trigger). The rule depends on absolute timestamps, so a forward clock jump can make rows eligible at once; only `last_downscale` is clamped.

### Days to archive (unreinforced memory)

Reproduced from `scripts/decay_table.py` (also in [decay-halflives.md](decay-halflives.md)); re-run here and identical. Assumptions: a memory that is never recalled, strength multiplied by 0.93 per downscale period, `last_access = created_at`, activation evaluated daily, archive below -3.2. Columns give the first day on which the memory is archived for salience 0.5 / 0.2 / 0.8.

| kind | d | uniform 0.93 (s=.5/.2/.8) | per-kind (s=.5/.2/.8) | per-kind rate/day |
|---|---|---|---|---|
| episodic | 0.5 | 31/25/36 | 31/25/36 | 1.0 |
| semantic | 0.2 | 38/32/44 | 88/72/103 | 0.4 |
| procedural | 0.1 | 41/35/47 | 192/160/224 | 0.2 |
| identity | 0.0 | never/never/never | never/never/never | 0.0 |

The shipped table is the per-kind one. These are **calculated** values: the constants (0.93, the per-kind rates, -3.2) were chosen by arithmetic and owner approval (ADR 0003), not tuned on observed retention. In practice downscale runs in chunks at most every 6 hours, only in deep sleep cycles, so the real day of archiving can lag these figures; a hard delete follows at least 45 days (episodic) or never (semantic, procedural, dead ends).

Dead ends (`meta.dead_end`, ADR 0015) use a slower rate. The slower rate is a **proposed** constant (`DEAD_END_RATE_FACTOR` = 0.25) that the owner has not yet confirmed; the figures below are calculated in the same way:

| kind | per-kind rate/day | days to archive (s=.5/.2/.8) |
|---|---|---|
| semantic dead end | 0.1 | 314/254/375 |
| procedural dead end | 0.05 | 730/603/858 |

---

## 5. Write path

### Two doors

| Door | Verb | Behaviour |
|---|---|---|
| Involuntary | `observe` (hooks) | The turn is cleaned (size cap, redaction) and **always journalled**. If `durability(content) >= OBSERVE_DURABILITY` (0.45) it also goes through `encode()` (not deliberate, not forced) and may become a long-term memory at once. Otherwise it waits for the sleep cycle. |
| Voluntary | `remember`, `reflect` | `encode(deliberate=True)`: skips the trivia filter, floors effective salience at 0.55, stamps `meta.deliberate = true`. `reflect` also defaults the kind to `semantic` and links `abstracts` edges to cited memories. |

The sleep cycle writes through `encode()` too: the episode summary with `force=True` (no salience threshold, no trivia filter) and each durable fact unforced.

### `encode()` step order (`encode.py`)

1. **Clean** (`_clean`): non-strings become empty; cut to `max_turn_bytes()` (default `MAX_TURN_BYTES` = 262144, floor 1024, env `ALETHEA_MAX_TURN_BYTES`), appending `"\n[TRUNCATED]"` when cut; then `redact()`. The size cap comes first so redaction cost is bounded; redaction comes before anything is stored, scored or embedded.
2. Empty after cleaning: `rejected`, reason `empty`.
3. **Trivia**: if the whole text matches `_TRIVIAL` (ok, okay, k, kk, thanks, thank you, thx, ty, lol, lgtm, yes, yeah, yep, yup, no, nope, nah, sure, cool, nice, great, good, fine, hi, hello, hey, bye, got it, sounds good, go ahead, continue, done, hmm, ah, oh, wow, haha, a smiley, a thumbs-up, with trailing whitespace and punctuation) and neither `force` nor `deliberate`: `rejected`, reason `trivial`.
4. **Embed**: the caller's precomputed `embedded` (the daemon always supplies it, computed before the lock) or `vectorize.embed_batch([content], embedder_id)`. One embedder serves the whole write; the stored `embedder_id` is the one that actually produced the vector (hashed after a fallback).
5. **Dedup scan** (`_best_duplicate`): `recall.candidates(content, relevance_floor=False, fts_window=dedup_fts_window())` with the default pool of 20, so the comparison set is the **20 best-scored neighbours** drawn from the FTS channel (the newest 2000 rowids) and the vector window (600 rows). Candidates stored under a different `embedder_id` are skipped. Each remaining candidate gets a raw `max(cosine, jaccard)` (text clipped to 8192 chars); candidates are visited by descending raw score and the loop stops once the raw score falls below the best veto-adjusted score found (vetoes only lower a score, so the result equals scoring everything). Ties go to the earliest candidate.
6. **Merge**: if the best match reaches `threshold(embedder_id)` (never below 0.88) the existing memory is reinforced (+0.5 strength, +1 access, `last_access` now) and `{"status": "reinforced", "id", "similarity"}` is returned; nothing new is written. (With `reinforce=False`, used by the distiller, the target is left untouched.)
7. **Salience**: `surprise = clamp(1 - best)`; `affect` = the explicit `salience` argument clamped to `[0, 1]`, else `amygdala(content)`; `effective = affect * (0.45 + 0.55 * surprise)`; an explicit salience floors it at `affect * 0.9`; `kind = kind or classify(content)`; identity floors at `IDENTITY_FLOOR` 0.62; deliberate floors at `DELIBERATE_FLOOR` 0.55; clamp to `[0, 1]`.
8. **Gate**: `effective < ENCODE_THRESHOLD` (0.34) and neither `force` nor `deliberate`: `rejected`, reason `low_salience`.
9. **Store**: redact `session_id`, `cwd`, `repo_root` and string values in `meta`; add `meta.dead_end` when `is_dead_end(content, kind)` (kind semantic or procedural and `markers.DEAD_END` matches; ADR 0015); add `meta.deliberate`; if `MAX(rowid) > dedup window` add `meta.dedup_window_capped = <window>`; insert with `gist` (whitespace-collapsed, at most `GIST_CHARS` 200 chars plus `...`), `keywords` (first `MAX_KEYWORDS` 12 distinct tokens of length 3 or more), `salience = effective`, strength 1.0, access count 1, the vector and its `embedder_id`. Returns `{"status": "created", "id", "kind", "salience"}` (plus `dedup_window_capped`).

| Constant | Value | File |
|---|---|---|
| `NEAR_DUPLICATE` | 0.88 | `encode.py` |
| `ENCODE_THRESHOLD` | 0.34 | `encode.py` |
| `OBSERVE_DURABILITY` | 0.45 | `encode.py` |
| `REINFORCE_STEP` | 0.5 | `encode.py` |
| `IDENTITY_FLOOR` | 0.62 | `encode.py` |
| `DELIBERATE_FLOOR` | 0.55 | `encode.py` |
| `GIST_CHARS` | 200 | `encode.py` |
| `MAX_KEYWORDS` | 12 | `encode.py` |
| `MAX_TURN_BYTES` | 262144 | `encode.py` |
| `DEDUP_FTS_WINDOW` | 2000 | `encode.py` |
| `VETO_FACTOR` | 0.55 | `encode.py` |
| `PROMOTE_MIN_ACCESS` | 2 | `encode.py` |

### Redaction (`redact.py`)

`redact(text)` replaces secret shapes with `[REDACTED:<kind>]`, in this order: private-key blocks (`private_key`; a truncated block drops the remainder), credentials in URLs (`url_credentials`), `curl -u user:pass` (`basic_auth`), `Authorization`/`Bearer` values (`bearer`, only if the value has a digit or is at least 20 chars), then provider shapes (`jwt`, `aws_key`, `github_token`, `slack_token`, `stripe_key`, `api_key` for `sk-...`, `google_key`, `npm_token`, `hf_token`, `sendgrid_key`, `twilio_key`), assignments to secret-looking names (`secret_assignment`: password, passwd, passphrase, pwd, secret, token, api_key, access_key, private_key, `*_key`, `*_cred(s)`, `*_credential(s)`, `*_pass`, `*_auth`, quoted or unquoted, skipping placeholders such as `none`, `changeme`, `xxx`, calls, identifiers, paths and `${...}` references), prose such as "the password is ..." (`secret_assignment`), and high-entropy values (at least 24 characters of a base64-like alphabet, entropy at least 3.6 bits per character, with letters and digits, not a 32 to 64 digit hex string or a UUID) next to a secret keyword (`high_entropy`).

Guarantees: pure (no I/O); linear time (every quantifier is bounded and anchored on a literal keyword; PEM blocks use bounded searches); idempotent (a second pass changes nothing; checked on examples above); leaves 40-hex git SHAs, UUIDs, ordinary prose and code such as `os.environ['API_KEY']` alone. Where it runs: `encode._clean` (content), the `session_id`, `cwd`, `repo_root` and `role` fields and string values inside `meta`, journal rows (through `observe`), `recall.embed_cue` (the query), the remote embedder's `prepare()`, the distiller's transcript rendering, and `export.select_items` as a skip test. It is best effort, not a guarantee: unlisted formats (`glpat-`, `ya29.` OAuth tokens, Azure `AccountKey=`, DigitalOcean `dop_v1_`, Slack webhook URLs, `sshpass -p`, `mysql -pXXX`, very short values under `*_CRED` names; see [lessons](lessons.md)) and secrets without a recognisable shape are stored as typed. Scoring, classification and durability read only the first `MAX_CHARS` = 8192 characters.

### Salience

`amygdala(text)` (affective salience): the sum of the weights of the markers that match anywhere in the first 8192 characters (each marker counts once), length-adjusted, clamped to `[0, 1]`. Weights (`markers.AMYGDALA`):

| Marker | Weight | Matches (case-insensitive unless noted) |
|---|---|---|
| `absolute` | 0.40 | never, always, must, must not, mustn't |
| `incident` | 0.35 | broke, broken, breaks, outage, data loss, lost data, downtime |
| `critical` | 0.30 | critical, urgent(ly), security, vulnerab*, CVE-n |
| `correction` | 0.30 | "no, that's wrong", "that's wrong/incorrect", "you're wrong", "actually, no", "not what I asked/meant" |
| `decision` | 0.25 | "we decided/chose/agreed/picked/will use", "decided to/on", decision, "going with", "let's use/go with", "we're using/going with" |
| `remember` | 0.25 | "remember this/that", "please remember", "don't forget", "note that", "keep in mind" |
| `error` | 0.20 | error(s), exception, traceback, bug(s), crash*, fail/failed/fails/failing/failure, regression |
| `deadline` | 0.20 | deadline, "due by/on/date", "by monday...friday/eod/end of", "ship by", "before the release" |
| `causal` | 0.20 | because, "since the", "due to", caused, causes, therefore, "as a result", lead(s) to, "root cause" |
| `deprecation` | 0.15 | deprecat*, migrat*, legacy, end of life, sunset |
| `emphasis` | 0.15 | a run of ALL-CAPS words, `!!`, IMPORTANT (case-sensitive) |
| `dead_end` | 0.50 | negative knowledge (`markers.DEAD_END`): "rejected approach/option/idea/design/proposal/alternative/solution", "we/I/they rejected", rule(d) out, dead end, "did not/didn't work", "never worked", "abandon(ed) the/this/that/our/a", "gave/give up on", "decided against", and "tried ... but/and (it/that/we/they) didn't/failed/lost/broke/kept/couldn't/was too/too X" within 80 characters. A bare "tried", "failed" or "rejected" does not match |

Length adjustment (`_length_adjust`, applied to the marker sum): fewer than `SHORT_WORDS` = 4 words multiplies by `SHORT_PENALTY` = 0.5; at least `LONG_WORDS` = 20 words adds `LONG_BONUS` = 0.05.

`durability(text)` (will this matter later, with or without affect): `max(amygdala, content)`, where `content` is 0 when none of six affect-free signals matches and otherwise `length_adjust(min(1, 0.45 + 0.1 * (n - 1)))` for `n` matching signals (so 0.45, 0.55, 0.65, 0.75, 0.85, 0.95 before length adjustment). The signals: identity or ownership ("I am", "I'm", "my role/name/job/title/team", "I own/lead/manage/maintain/work on/at/for", "we own", "owned by", "owner of"); decision language (the `decision` marker); a quantity (a number with a unit: milliseconds, seconds, minutes, hours, `ms`, `s`, `h`, `rps`, `qps`, `mb`, `gb`, `kb`, `%`, `$`, with the longest unit tried first so "seconds" is never read as "s"); causal language (the `causal` marker); a rule or convention (convention, policy, guideline, standard, rule, style guide, naming, "should always/never", "we always/never/require", "required to"); negative knowledge (the `dead_end` marker).

`classify(text)` routes, first match wins, on the first 8192 characters: **identity** ("I am", "I'm", "my role/name/job/title/team", "call me", "I lead/own/manage"); **procedural** (the text starts with an imperative cue such as `to <verb>`, run, use, call, set, add, install, build, deploy, restart, check, open, click, make sure, first, then, always run, step N, or contains "how to", "step(s):", "in order to", workflow, recipe, "then run/use/call", "before (you) run/deploy/commit/push"); **semantic** (negative knowledge per `markers.DEAD_END`, or because, decided, decision, "we use", uses, "is a/an/the", are, "runs on", configured, requires, caused, "due to", since, therefore, currently, "stored in"); otherwise **episodic**.

### Similarity and dedup safety

`similarity(a, b) = max(cosine, jaccard)`, never a blend, then damped by text vetoes. It is the most safety-critical function in the write path because a false merge is silent and permanent while a redundant copy is merely untidy; every choice biases towards false negatives.

- `_raw_similarity`: `0.0` if either text is empty; otherwise `max(cosine(va, vb), jaccard(stem set a, stem set b))`. `va, vb` are stored or precomputed vectors of the active embedder, or the hashed vectors if none are supplied. It never calls an optional embedder, so it can run under the lock.
- Why not a blend: `(cos + jac) / 1.4` turns inputs of 0.70 and 0.60 into 0.93, a confidence neither signal supports. Lexical overlap cannot see the swapped entity ("staging" vs "prod"), negation or swapped identifier that distinguishes near-identical technical statements.

Vetoes (`_apply_vetoes`), all textual (they never read vector values), applied under every embedder:

| Veto | Fires when | Effect |
|---|---|---|
| Identifier (`_identifier_veto`) | raw-case tokens are taken from `[A-Za-z0-9_./\\:~#@-]+` with `.:-#@~` trimmed from the ends. (1) For a token present on both sides in different case or spelling, fires if either form is camelCase/PascalCase (`[a-z0-9][A-Z]` or `[A-Z]{2,}[a-z]`) or contains `_`. (2) For a token present on one side only, fires if it contains a digit, `/`, `\`, `_`, `-` or `.`, is camelCase, or is ALL-CAPS of two or more characters. No token length floor (`v1`/`v2`, `s3`, `p0` are often the only difference). | x 0.55 |
| Negation/antonym (`_negation_veto`) | on lowercase word sets with apostrophes folded: the negators present on each side differ (26 negators: no, not, never, none, nothing, nobody, neither, nor, without, cannot, cant, dont, doesnt, didnt, isnt, arent, wasnt, werent, wont, wouldnt, shouldnt, couldnt, mustnt, hasnt, havent, hadnt), or a word only in A has an antonym only in B (33 pairs, for example enable/disable, allow/deny, add/remove, on/off, start/stop, before/after, always/never, require/forbid, create/delete, push/pull) | x 0.55 |
| Substitution (`_substitution_veto`) | both stemmed token sets contain tokens the other lacks (a swap, not a pure addition) | x 0.55 |
| Order (`_order_veto`) | the stemmed token multisets overlap at least 0.95 (multiset Jaccard) but the ordered sequences differ ("Alice reports to Bob" vs "Bob reports to Alice", ADR 0007) | x 0.55 |

**Stacking rule.** The identifier and negation vetoes each apply, so both together give x 0.3025. The substitution and order damps apply (once, even if both fire) **only if neither the identifier nor the negation veto fired**. The damps never produce more than two factors. Because the raw score is at most 1.0 and the merge threshold is 0.88, a single veto (1.0 x 0.55) already makes a merge impossible; the vetoes are a hard stop, not a nudge.

**Threshold.** `threshold(embedder)` = `max(0.88, registered value, the embedder's own declared NEAR_DUPLICATE)`: nothing can loosen it below 0.88; an embedder may only declare a stricter one.

**Fixture evidence.** The adversarial suite (`tests/data/dedup_pairs.py`, `dedup_pairs_extra.py`, run by `tests/test_dedup_adversarial.py`, `test_dedup_extra.py`, `test_dedup_dense.py`) holds 68 pairs: 24 short pairs (identifier 7, negation 5, antonym 4, entity 3, restatement 3, unrelated 2), 24 long pairs (entity, negation, antonym, `v1`/`v2`, `s3`, `p0`, path, camelCase, 3 each; asserted to score at least 0.88 with the vetoes off, so only a veto prevents the merge), 5 short and 15 extra pairs (word order, case-only differences, identifiers). Three are true restatements that must merge; 65 must not. Re-run here: restatement pairs score at least 1.000; the highest non-merge score is 0.550. The dense-embedder run uses a fake model (`tests/fake_dense.py`) that puts "enable X" and "disable X" at cosine 0.97 or more; the vetoes still hold. ADR 0014 additionally checked 202 random hash salts: no violation of the 0.88 contract.

### Dedup window and diagnosability

The FTS channel of the dedup scan only ranks the newest `DEDUP_FTS_WINDOW` = 2000 rowids (`ALETHEA_DEDUP_FTS_WINDOW`, minimum 1), because bm25 is computed for every matching row and costs O(corpus) (section 12). It is exact while the highest rowid is at most 2000. Beyond that, a near-duplicate that is neither among the newest 2000 rowids nor in the 600-row vector window is not seen and a second copy is stored (a false negative, the safe direction). Because the window is by rowid and hard deletes leave gaps, it can cover fewer than 2000 live rows. Diagnosis: `status.dedup` = `{fts_window, newest_rowid, cap_active, stored_while_capped, adr}`; every memory created while capped carries `meta.dedup_window_capped`; a `remember` reply carries `dedup_window_capped`; setting `ALETHEA_DEDUP_FTS_WINDOW` very large tests whether a suspected missed duplicate was caused by the cap (ADR 0008).

### Rejected approaches (dead ends)

Negative knowledge ("we tried X, it did not work") used to be dropped by the involuntary path because the scorers saw only marker words. Since ADR 0015 the `dead_end` marker (section above) scores it 0.50 and counts it as a durable signal, `classify` routes it to **semantic**, and `encode` flags the stored memory with `meta.dead_end` (retention: section 4; briefing: section 6). Re-run with `alethea.encode` on an empty store:

| Sentence | `amygdala` | `durability` | `classify` | `observe` | plain `encode` / `remember` |
|---|---|---|---|---|---|
| "Rejected approach: websockets for sync. Too complex." | 0.50 | 0.50 | semantic | created, semantic, flagged | created, semantic, 0.50 / created, semantic, 0.55 |
| "Tried approach A, did not work." | 0.50 | 0.50 | semantic | created, semantic, flagged | created, semantic, 0.50 / created, semantic, 0.55 |
| "Dead end: the polling approach hit rate limits." | 0.50 | 0.50 | semantic | created, semantic, flagged | created, semantic, 0.50 / created, semantic, 0.55 |
| "Ruled out GraphQL for this service since the schema churns weekly." | 0.70 | 0.70 | semantic | created, semantic, flagged | created, semantic, 0.70 / created, semantic, 0.70 |
| "We decided against using Redis because it kept losing sessions." | 0.95 | 0.95 | semantic | created, semantic, flagged | created, semantic, 0.95 / created, semantic, 0.95 |
| "Never use SQLite for the job queue: it locks under concurrent writers." | 0.40 | 0.40 | episodic | journal only (0.40 is below the 0.45 promotion line) | created, episodic, 0.40 / created, episodic, 0.55 |

Limits that remain: the last row is a prohibition, not a recorded rejection, so it has no marker and is still journal-only (word it as "ruled out" or "decided against", or save it deliberately). The markers are English keywords; a paraphrase without them ("that route was a mistake") scores as before. Memories stored before ADR 0015 are not flagged retroactively. If a rejected approach later becomes viable nothing supersedes the old note (limit 1).

## 14. Known limitations

Honest list, with what the code does instead.

1. **No supersession.** A newer fact never replaces an older, contradictory one: the vetoes make "we use Redis" and "we no longer use Redis" distinct memories, and nothing marks one as obsolete. Ranking prefers reinforced and recently used memories, not newer ones.
2. **No pointer memories.** There is no representation for "the answer lives in file X" or an external reference that can be followed or checked for staleness.
3. **Dead ends depend on wording.** The involuntary path keeps a rejected approach only when it contains a `dead_end` marker (section 5, "Rejected approaches"); a prohibition ("never use X") or a paraphrase without the marker words is still journal-only. Deliberate saves work. Dead ends fade four times more slowly and are never deleted, but they are still archived (hidden from recall) after about 314 days unrecalled; the 0.25 factor is a proposal awaiting owner confirmation (ADR 0015). There is no `mnemo` flag or MCP parameter to mark a dead end; only the daemon `remember` verb's `meta` carries `dead_end`.
4. **Work outside the conversation is not captured.** Hooks see prompts and each turn's final assistant message, not tool calls, tool output or edits. Voluntary saves depend on the model choosing to call `remember`.
5. **Cross-tool support is thin.** Only Claude Code has hooks (capture and briefing). Other hosts get voluntary MCP tools and, for Cursor, an unverified rule file; none gets an automatic briefing.
6. **Keyword salience is brittle.** Weights are a hand-written English marker table; negated or paraphrased statements score on the words, not the meaning (for example "never" inside a retracted claim); only the first 8192 characters are scored; non-English text is invisible to the tokeniser, stemmer and hashed embedder (ASCII-only tokenisation; the lexical query is built the same way, so non-ASCII cue words do not reach FTS either).
7. **Thresholds were tuned on a small synthetic corpus.** 43 tuned cues, 30 held-out, 19 negatives, 80 memories, one hash salt; the held-out target of 0.85 was not met (0.833). The weights `W_LEX`/`W_SEM`, `SEM_GAIN`, `SCOPE_BOOST`, `SPREAD_*` and the salience weights have no sweep evidence in the repository. No real usage data exists.
8. **The hashed embedder is blind to synonyms and negation.** Paraphrases without shared words miss ("which database does the billing service use" against a memory about Postgres); recall relies on the lexical coverage rule. A real model would help recall but its thresholds are unmeasured and it is unverified here.
9. **Decay constants are calculated, not measured.** 0.93, the per-kind rates, -3.2 and the table of days are arithmetic plus owner approval; real retention behaviour on real work is unknown. Decay is applied twice by design (strength shrink and the age term, ADR 0003).
10. **Duplicates accumulate by design.** Every veto biases to false negatives; the amount of redundancy this leaves in a real store is unmeasured. Dedup compares only the 20 best-scored neighbours and, past 2000 rowids, only the newest 2000 plus the 600-row vector window.
11. **Spreading activation follows outgoing edges only**, edges are created by consolidation (fact to episode), `reflect` (new to cited) and recombine (one direction per pair), and spread runs only when fewer than `k` direct hits fill the result. An episode does not lead back to its facts.
12. **Reinforcement feedback.** Recall reinforces its hits, which raises their activation; the `0.55` to `1.0` band limits the effect but a rich-get-richer tendency exists. Strength has no upper bound.
13. **Retention gaps.** Archived semantic and procedural memories are never deleted and cannot be restored by any verb; the journal rows of a session that never ends are never purged; the briefing, export selection and `dump` are linear in store size.
14. **Sleep scheduling interplay.** A `SessionEnd` consolidate-only run resets the interval and activity flag, so purge, downscale and recombine run on idle-timer cycles, `PreCompact` (purge only) or an explicit `mnemo sleep`; while the machine is idle after the last session nothing runs until new activity.
15. **`repo_root` for submodules** resolves to the superproject's `.git/modules`; for a bare repository or a directory outside git it is `NULL` and scoping falls back to `cwd` or to no scope.
16. **No encryption at rest, no TLS on TCP, POSIX only.** Journals of prompts and replies are plaintext on disk (30 days after consolidation, 90 if never consolidated, longer for a session that never ends); `forget` is a soft delete (90 days, identity never), not a secure erase.
17. **Redaction is best effort** with the listed gaps; a missed secret is stored, and sent if remote embedding or API distillation is on.
18. **Unverified in the real world:** live hosts, a real embedder, real providers, macOS, `docker compose`, human review, security scan (section 13).

### Where the design might be wrong

- **Forgetting is the least validated part.** Everything about decay, archive timing and the 14-day cap is derived by calculation. If real use needs facts to live longer or shorter, the per-kind rates and the threshold are the knobs, and a measurement loop does not exist.
- **Salience from marker words may be the wrong gate.** It decides what an involuntary capture keeps. A learned or LLM-assisted classifier could be better; the distiller is the optional step in that direction but its quality is unmeasured.
- **Safety by veto trades recall of duplicates for certainty.** If real stores bloat with near-copies, the vetoes (especially the identifier veto, which fires on any hyphenated, dotted or underscored word that differs) may be too eager.
- **One writer, one lock, one connection** is simple and easy to reason about, but a long verb under the lock (briefing and export at large scale, any future full scan) delays every other request; the architecture assumes the store stays in the thousands to tens of thousands of memories.
- **Reading from a recency-limited vector window** (600 most recently touched rows) means a semantically relevant old memory is reachable only through FTS; with a weak embedder this is acceptable, with a strong one it would become a recall ceiling.
- **Per-repository scoping by git common directory** assumes one project per repository; monorepos and submodules fall outside it.
