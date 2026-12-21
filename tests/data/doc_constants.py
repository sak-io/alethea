"""Declarative table of the code constants that the documentation quotes, for tests/test_docs_constants.py.

Each row says: "this constant of this module is quoted in this document, on a line that mentions ANCHOR,
and the number on that line must be the code's value". Change a constant in code and the test fails
until the quoted line is updated (the failure message names the file and the lines to edit).

Row forms (see `row()`):
    "module.NAME"                       auto: the value, in any natural spelling (0.5, 1048576, 1 MiB,
                                        256 KiB), on a line that mentions NAME.
    ("module.NAME", expect, anchor, section, doc)
        expect   None = auto; or a template such as "{0}, {1}" (several refs: "recall.W_LEX,recall.W_SEM")
                 or "{kv}" for a dict value ("episodic 0.5, semantic 0.2, ...").
                 Placeholders: {0} {1} ... the values; {v} = {0}; {kv}; {kib} {mib} {inv} {min} {h} {d}
                 (value as KiB, MiB, 1/value, minutes, hours, days).
        anchor   text that must be on the same line (default: the NAME of the first ref).
        section  heading text: only lines under the first heading containing it are searched. Use it when
                 two modules define the same name (MAX_K, MAX_CUE_CHARS, ...).
        doc      document key in DOCS (default "td").

When you add a number to a document that the code owns, add a row here in the same change.
"""

DOCS = {
    "td": "docs/architecture/technical-details.md",
    "ov": "docs/architecture/overview.md",
}


def row(spec):
    """Normalise a table entry to (refs, expect, anchor, section, doc)."""
    if isinstance(spec, str):
        spec = (spec,)
    spec = tuple(spec) + (None,) * (5 - len(spec))
    refs, expect, anchor, section, doc = spec[:5]
    return [r.strip() for r in refs.split(",")], expect, anchor, section, doc or "td"


# --- technical-details.md, sections 2-12 ---------------------------------------------------------------
CONSTANTS = [
    # 4 memory dynamics
    ("cortex.DECAY", "{kv}"),
    ("cortex.MIN_AGE_DAYS", "1/{inv}"),
    "cortex.MIN_STRENGTH",
    "cortex.RECENCY_WEIGHT",
    "cortex.RECENCY_TAU_DAYS",
    "cortex.ARCHIVE_ACTIVATION",
    "cortex.DAY_S",
    "cortex.EDGE_STEP",
    "cortex.DOWNSCALE_FACTOR",
    ("cortex.DOWNSCALE_RATE", "{kv}"),
    "cortex.DEAD_END_RATE_FACTOR",
    # 2 / 3 system design and data model
    "config.DOWNSCALE_INTERVAL_S",
    "config.MAX_REQUEST_BYTES",
    "config.SCHEMA_VERSION",
    ("config.HASH_SALT", None, "HASH_SALT"),
    # 7 sleep cycle
    "consolidate.MAX_PERIOD_DAYS",
    "consolidate.PRUNE_AFTER_DAYS",
    "consolidate.SUPPRESSED_PRUNE_DAYS",
    "consolidate.BATCH",
    "consolidate.RECOMBINE_TOP",
    "consolidate.RECOMBINE_MAX_LINKS",
    ("consolidate.RECOMBINE_LO,consolidate.RECOMBINE_HI", "{0}, {1}", "RECOMBINE_LO"),
    "consolidate.EPISODE_GAP",
    "consolidate.MIN_EPISODE_TURNS",
    "consolidate.MAX_EPISODE_TURNS",
    "consolidate.TOP_SENTENCES",
    "consolidate.JACCARD_DEDUP",
    "consolidate.MAX_TURN_CHARS",
    "consolidate.MAX_LINE_CHARS",
    "consolidate.MAX_SENTENCE_CHARS",
    "consolidate.MAX_CANDIDATES",
    "consolidate.MAX_SUMMARY_CHARS",
    "consolidate.MAX_ATTEMPTS",
    "consolidate.JOURNAL_CONSOLIDATED_DAYS",
    "consolidate.JOURNAL_UNCONSOLIDATED_DAYS",
    "consolidate.PURGE_BATCH",
    # 5 write path
    "encode.NEAR_DUPLICATE",
    "encode.ENCODE_THRESHOLD",
    "encode.OBSERVE_DURABILITY",
    ("encode.REINFORCE_STEP", None, None, "Write path"),
    "encode.IDENTITY_FLOOR",
    "encode.DELIBERATE_FLOOR",
    "encode.GIST_CHARS",
    "encode.MAX_KEYWORDS",
    "encode.MAX_TURN_BYTES",
    "encode.DEDUP_FTS_WINDOW",
    "encode.VETO_FACTOR",
    "encode.PROMOTE_MIN_ACCESS",
    "markers.SHORT_WORDS",
    "markers.SHORT_PENALTY",
    "markers.LONG_WORDS",
    "markers.LONG_BONUS",
    "markers.MAX_CHARS",
    # 6 read path
    ("recall.W_LEX,recall.W_SEM", "{0}, {1}", "W_LEX"),
    "recall.SEM_GAIN",
    "recall.SEM_MIN_COS",
    "recall.LEX_MIN_COVER",
    "recall.POOL",
    "recall.VECTOR_WINDOW_MIN",
    "recall.MAX_QUERY_TOKENS",
    ("recall.MAX_CUE_CHARS", None, None, "Read path"),
    "recall.PREFETCH",
    ("recall.K", None, "`K` (default result count)"),
    "recall.HIT_BOOST",
    "recall.SPREAD_BOOST",
    "recall.SPREAD_TOP",
    "recall.SPREAD_DAMP",
    "recall.SCOPE_BOOST",
    "recall.BRIEF_IDENTITY",
    "recall.BRIEF_FACTS",
    "recall.BRIEF_EPISODES",
    "recall.BRIEF_TRIED",
    "recall.BRIEF_MAX_BYTES",
    "recall.BRIEF_LINE_CHARS",
    "recall.REPO_BOOST",
    # 2 / 8 daemon, transport, limits
    "daemon.MAX_CONTENT_CHARS",
    ("daemon.MAX_CUE_CHARS", None, None, "Wire protocol"),
    "daemon.MAX_FIELD_CHARS",
    ("daemon.MAX_K", None, "MAX_K", "Wire protocol"),
    "daemon.DUMP_DEFAULT",
    "daemon.DUMP_MAX",
    "daemon.DUMP_CONTENT_CHARS",
    "daemon.READ_TIMEOUT_S",
    ("daemon.SEND_TIMEOUT_S", None, None, "Wire protocol"),
    "daemon.FIRST_BYTE_S",
    "daemon.SLOT_WAIT_S",
    "daemon.MAX_CONNECTIONS",
    "daemon.SLEEP_TICK_S",
    "daemon.SLEEP_BUDGET_S",
    "daemon.UNIX_PATH_MAX",
    "daemon.MIN_TOKEN_LEN",
    "daemon.AUTH_TABLE_MAX",
    # 8 client
    "client.TIMEOUT_HOOK",
    "client.TIMEOUT_MCP",
    "client.TIMEOUT_CLI",
    ("client.MAX_RESPONSE_BYTES", None, "client.MAX_RESPONSE_BYTES", "Wire protocol"),
    ("client.MAX_REQUEST_BYTES", None, "MAX_REQUEST_BYTES", "Wire protocol"),
    "client.AUTOSTART_COOLDOWN_S",
    # 9 interfaces: hook, MCP, installers, export
    ("hooks.alethea_hook.DEADLINE_S", None, "DEADLINE_S"),
    ("hooks.alethea_hook.STDIN_CAP", None, "STDIN_CAP"),
    ("hooks.alethea_hook.BRIEFING_WAIT_S", None, "BRIEFING_WAIT_S"),
    ("hooks.alethea_hook.BRIEFING_LINE_CHARS", None, "BRIEFING_LINE_CHARS"),
    ("hooks.alethea_hook.BRIEFING_CAP", None, "BRIEFING_CAP"),
    ("hooks.alethea_hook.TURN_CAP_BYTES", None, "TURN_CAP_BYTES"),
    ("hooks.alethea_hook.SEND_TIMEOUT_S", None, "SEND_TIMEOUT_S", "Hooks ("),
    ("hooks.alethea_hook.MAX_CONTENT_CHARS", None, "MAX_CONTENT_CHARS", "Hooks ("),
    ("mcp_server.MAX_LINE_BYTES", None, "MAX_LINE_BYTES"),
    ("mcp_server.MAX_CONTENT", None, "MAX_CONTENT", "MCP server"),
    ("mcp_server.MAX_CUE", None, "MAX_CUE", "MCP server"),
    ("mcp_server.MAX_K", None, "MAX_K", "MCP server"),
    ("mcp_server.MAX_ITEM_CHARS", None, "MAX_ITEM_CHARS", "MCP server"),
    ("mcp_server.MAX_TEXT_CHARS", None, "MAX_TEXT_CHARS", "MCP server"),
    ("export.MAX_ITEMS", None, "MAX_ITEMS"),
    ("export.MAX_BYTES", None, "MAX_BYTES", "Rule export"),
    ("export.ITEM_MAX_CHARS", None, "ITEM_MAX_CHARS"),
    ("export.STALE_TMP_S", None, "STALE_TMP_S"),
    ("install.TIMEOUT_S", None, "TIMEOUT_S", "Installers"),
    ("install.SESSION_END_TIMEOUT_S", None, "SESSION_END_TIMEOUT_S", "Installers"),
    ("install.MAX_BYTES", None, "MAX_BYTES", "Installers"),
    ("install.MCP_TIMEOUT_S", None, "MCP_TIMEOUT_S", "Installers"),
    # 3 repository context
    ("gitctx.TIMEOUT", None, "TIMEOUT"),
    "gitctx.NEG_TTL",
    "gitctx.MAX_ENTRIES",
    # 8 / 10 embedders
    "vectorize.DIM",
    ("vectorize.SALT", None, "SALT"),
    "vectorize.EMBEDDER_ID",
    ("vectorize.W_UNI,vectorize.W_BI,vectorize.W_GRAM", "{0}, {1}, {2}", "W_UNI"),
    "vectorize.DECODE_CACHE_ENTRIES",
    "vectorize.DECODE_CACHE_FLOATS",
    "vectorize.EMBED_TIMEOUT",
    "vectorize.LOAD_TIMEOUT",
    "vectorize.BREAKER_N",
    "vectorize.COOLDOWN_MIN",
    "vectorize.COOLDOWN_MAX",
    "vectorize.RETRY_S",
    "vectorize._CACHE_MAX",
    ("reembed.DEFAULT_BATCH,reembed.MAX_BATCH", "{0}, {1}", "DEFAULT_BATCH"),
    "reembed.PAUSE_S",
    ("reembed.FAIL_LIMIT", "FAIL_LIMIT = {0}"),
    "reembed.BUSY_WAIT_S",
    "reembed.BUSY_LIMIT",
    "reembed.MAX_SWEEPS",
    "reembed.CHAR_CAP",
    # 7 / 10 distillation and remote adapters
    "distill.MAX_BULLETS",
    "distill.MAX_BULLET_CHARS",
    "distill.QUEUE_MAX",
    "distill.MAX_SUBMITS",
    "distill.RATE_SESSION",
    "distill.RATE_GLOBAL",
    ("distill.TRANSCRIPT_CHARS", "TRANSCRIPT_CHARS = {0}"),
    "distill.API_INPUT_CHARS",
    ("llm_api.MAX_RESPONSE_BYTES", None, None, "Distiller and"),
    "llm_api.MAX_REPLY_CHARS",
    "llm_api.DEFAULT_MAX_TOKENS",
    "llm_api.BREAKER_THRESHOLD",
    "llm_api.BREAKER_BASE_S",
    "llm_api.BREAKER_MAX_S",
    "llm_api.ANTHROPIC_VERSION",
    ("embedders_remote.MAX_ITEM_CHARS", None, None, "Remote adapter"),
    ("embedders_remote.MAX_BATCH", None, None, "Remote adapter"),
    ("embedders_remote.MAX_RESPONSE_BYTES", None, None, "Remote adapter"),
    "embedders_remote.MAX_DIM",
    "embedders_remote.RETRY_AFTER_CAP_S",
]

# --- overview.md: the numbers the sleep-cycle, write-path and quality prose quote ------------------------
OVERVIEW = [
    ("encode.MAX_TURN_BYTES", "{kib} KiB per turn", "caps it", None, "ov"),
    ("consolidate.EPISODE_GAP", "{min}-minute gap", "gap starts a new one", None, "ov"),
    ("consolidate.JOURNAL_CONSOLIDATED_DAYS", "{0} days after they were consolidated", "Journal purge", None, "ov"),
    ("consolidate.JOURNAL_UNCONSOLIDATED_DAYS", "or {0} days if they never were", "Journal purge", None, "ov"),
    ("consolidate.MAX_PERIOD_DAYS", "at most {0} days", "Downscale", None, "ov"),
    ("config.DOWNSCALE_INTERVAL_S", "once per {h} hours", "Downscale", None, "ov"),
    ("cortex.ARCHIVE_ACTIVATION", "below {0}", "Downscale", None, "ov"),
    ("consolidate.PRUNE_AFTER_DAYS", "never recalled again (after {0} days)", "never recalled again", None, "ov"),
    ("consolidate.SUPPRESSED_PRUNE_DAYS", "after {0} days", "suppressed memories", None, "ov"),
    ("daemon.SLEEP_BUDGET_S", "{0} s by default", "wall-clock budget", None, "ov"),
    ("hooks.alethea_hook.DEADLINE_S", "{0} s watchdog", "watchdog", None, "ov"),
    ("encode.DEDUP_FTS_WINDOW", "capped at {0} rows", "Dedup full-text window", None, "ov"),
    ("client.TIMEOUT_HOOK", "hook {0} s", "Client deadlines", None, "ov"),
    ("client.TIMEOUT_MCP", "MCP {0} s", "Client deadlines", None, "ov"),
    ("client.TIMEOUT_CLI", "CLI {0} s", "Client deadlines", None, "ov"),
    ("config.DEFAULTS[ALETHEA_IDLE_SLEEP]", "at least {0} s", "ALETHEA_IDLE_SLEEP", None, "ov"),
    ("config.DEFAULTS[ALETHEA_SLEEP_INTERVAL]", "at least {0} s", "ALETHEA_SLEEP_INTERVAL", None, "ov"),
]


# --- values the document derives from the code (counts, tables, computed examples) ----------------------
# (label, doc key, anchor text that must share the line, callable returning the exact text the line must
# contain). Callables import lazily so a rename fails with a message naming this table.
def _m(name):
    return __import__("alethea." + name, fromlist=["x"])


def _marker_rows():
    return [("marker weight `%s`" % name, "td", "`%s` |" % name,
             (lambda n=name, w=weight: "`%s` | %.2f" % (n, w)))
            for name, weight, _rx in _m("markers").AMYGDALA]


def _activation(kind, strength, days):
    return "%.3f" % _m("cortex").base_activation(kind, strength, .5, days, days)


def _sigmoid(a):
    import math
    return "%.3f" % (0.55 + 0.45 / (1 + math.exp(-a)))


def _new_memory():
    c = _m("cortex")
    return ", ".join("%s (%s)" % (_activation(k, 1, c.MIN_AGE_DAYS), k)
                     for k in ("episodic", "semantic", "procedural", "identity"))


def _after_30_days():
    c = _m("cortex")
    v = ["%.3f" % c.base_activation(k, c.DOWNSCALE_FACTOR ** (30 * c.DOWNSCALE_RATE[k]), .5, 30, 30)
         for k in ("episodic", "semantic", "procedural", "identity")]
    return "%s, %s, %s and %s" % tuple(v)


DERIVED = [
    ("number of negators", "td", "negators", lambda: "%d negators" % len(_m("encode")._NEGATIONS)),
    ("number of antonym pairs", "td", "negators", lambda: "%d pairs" % len(_m("encode")._ANTONYM_PAIRS)),
    ("per-day downscale factor, semantic", "td", "0.93 (episodic)",
     lambda: "%.4f (semantic)" % (_m("cortex").DOWNSCALE_FACTOR ** _m("cortex").DOWNSCALE_RATE["semantic"])),
    ("per-day downscale factor, procedural", "td", "0.93 (episodic)",
     lambda: "%.4f (procedural)" % (_m("cortex").DOWNSCALE_FACTOR ** _m("cortex").DOWNSCALE_RATE["procedural"])),
    ("score factor at activation ARCHIVE_ACTIVATION", "td", "sigmoid", lambda: _sigmoid(-3.2)),
    ("score factor at activation 0", "td", "sigmoid", lambda: _sigmoid(0)),
    ("score factor at activation 2", "td", "sigmoid", lambda: _sigmoid(2)),
    ("activation of a new memory, by kind", "td", "A new memory", _new_memory),
    ("activation after 30 unreinforced days, by kind", "td", "30 days", _after_30_days),
    ("stemmer suffix order", "td", "ization", lambda: " ".join(_m("vectorize")._SUFFIXES)),
] + _marker_rows()
