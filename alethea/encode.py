"""Encoding: similarity engine with vetoes (R9-R11), scoring (R12), the encode()
gate and observe() (R13, R14), T§5. Every ingestion point redacts first (G16).
"""
import os
import re

from alethea import markers, vectorize
from alethea.redact import redact
from alethea.vectorize import cosine, jaccard  # noqa: F401  (module-level so tests can stub)

NEAR_DUPLICATE = 0.88
ENCODE_THRESHOLD = 0.34
OBSERVE_DURABILITY = 0.45
REINFORCE_STEP = 0.5
IDENTITY_FLOOR = 0.62
DELIBERATE_FLOOR = 0.55
GIST_CHARS = 200
# Memories whose text came from a model (T27, ADR 0012). They are never `deliberate` and stay
# out of the SessionStart briefing and the exported rules until reinforced (access_count >= 2).
UNTRUSTED_SOURCES = ("llm-host", "llm-api")
PROMOTE_MIN_ACCESS = 2
# Per-turn input cap in bytes (env ALETHEA_MAX_TURN_BYTES), applied before redact/journal.
MAX_TURN_BYTES = 256 * 1024
# Dedup looks for neighbours in the FTS channel among the newest DEDUP_FTS_WINDOW rows only
# (plus the 600-row vector window), so the per-write cost is bounded instead of O(corpus).
# Exact while the store has <= this many rows. See lessons.md (write scaling).
DEDUP_FTS_WINDOW = 2000
TRUNCATION_MARKER = "\n[TRUNCATED]"
MAX_KEYWORDS = 12
VETO_FACTOR = 0.55

# Per-embedder thresholds; dense embedders (T25) register theirs here.
_THRESHOLDS = {}

_RAW_TOKEN = re.compile(r"[A-Za-z0-9_./\\:~#@-]+")
_CAMEL = re.compile(r"[a-z0-9][A-Z]|[A-Z]{2,}[a-z]")

_NEGATIONS = frozenset([
    "no", "not", "never", "none", "nothing", "nobody", "neither", "nor", "without",
    "cannot", "cant", "dont", "doesnt", "didnt", "isnt", "arent", "wasnt", "werent",
    "wont", "wouldnt", "shouldnt", "couldnt", "mustnt", "hasnt", "havent", "hadnt",
])
_ANTONYM_PAIRS = [
    ("enable", "disable"), ("allow", "deny"), ("allow", "forbid"), ("allow", "block"),
    ("add", "remove"), ("on", "off"), ("true", "false"), ("start", "stop"),
    ("open", "close"), ("include", "exclude"), ("accept", "reject"),
    ("increase", "decrease"), ("before", "after"), ("always", "never"),
    ("require", "forbid"), ("grant", "revoke"), ("lock", "unlock"),
    ("public", "private"), ("sync", "async"), ("up", "down"), ("min", "max"),
    ("minimum", "maximum"), ("pass", "fail"), ("success", "failure"),
    ("create", "delete"), ("install", "uninstall"), ("show", "hide"),
    ("pause", "resume"), ("push", "pull"), ("encrypt", "decrypt"),
    ("allowed", "denied"), ("enabled", "disabled"), ("valid", "invalid"),
]
_ANTONYM_MAP = {}
for _x, _y in _ANTONYM_PAIRS:
    _ANTONYM_MAP.setdefault(_x, set()).add(_y)
    _ANTONYM_MAP.setdefault(_y, set()).add(_x)


def _raw_tokens(text):
    """Original-case tokens (punctuation trimmed), keyed by lowercase form."""
    out = {}
    for m in _RAW_TOKEN.findall(text or ""):
        t = m.strip(".:-#@~")
        if t:
            out.setdefault(t.lower(), t)
    return out


def _words(text):
    """Lowercase word set with apostrophes folded (isn't -> isnt)."""
    return set(re.findall(r"[a-z0-9]+", (text or "").lower().replace("'", "").replace("’", "")))


def _identifier_shaped(tok):
    """digits, path separators, camel/Pascal, snake_case, kebab/dotted names, ALL_CAPS."""
    return (any(c.isdigit() for c in tok) or "/" in tok or "\\" in tok
            or "_" in tok or "-" in tok or "." in tok
            or bool(_CAMEL.search(tok)) or (len(tok) > 1 and tok.isupper()))


def _identifier_veto(a, b):
    ta, tb = _raw_tokens(a), _raw_tokens(b)
    for k in set(ta) & set(tb):  # case-only / inserted-capital differences
        x, y = ta[k], tb[k]
        if x != y and (_CAMEL.search(x) or _CAMEL.search(y) or "_" in x or "_" in y):
            return True
    for k in set(ta) ^ set(tb):
        tok = ta.get(k) or tb.get(k)
        if _identifier_shaped(tok):
            return True
    return False


def _negation_veto(a, b):
    wa, wb = _words(a), _words(b)
    if (wa & _NEGATIONS) != (wb & _NEGATIONS):
        return True
    da, db = wa - wb, wb - wa
    for w in da:
        if _ANTONYM_MAP.get(w, frozenset()) & db:
            return True
    return False


def _substitution_veto(a, b):
    """Both sides carry tokens the other lacks: a swap (staging/prod, alice/bob),
    not a pure addition. Lexical overlap cannot tell a swapped entity from a
    restatement, so damp it (false negatives are safe)."""
    wa, wb = set(vectorize.stem_tokens(a)), set(vectorize.stem_tokens(b))
    return bool(wa - wb) and bool(wb - wa)


def _order_veto(a, b):
    """Same bag of stemmed tokens (>= 0.95 multiset overlap) in a different order:
    role swaps ("Alice reports to Bob" / "Bob reports to Alice") that no set-based
    signal can see. A pure reordering restatement therefore does not merge (ADR 0007)."""
    sa, sb = vectorize.stem_tokens(a), vectorize.stem_tokens(b)
    if sa == sb or not sa or not sb:
        return False
    from collections import Counter
    ca, cb = Counter(sa), Counter(sb)
    inter = sum((ca & cb).values())
    union = sum((ca | cb).values())
    return union > 0 and inter / union >= 0.95


def threshold(embedder=None):
    """Near-duplicate threshold for an embedder id (hook for dense embedders).

    Never below NEAR_DUPLICATE: a looser threshold risks silent false merges. An embedder
    may declare a stricter one (`Embedder.NEAR_DUPLICATE`, read via `vectorize.tuning`).
    """
    declared = vectorize.tuning(embedder, "NEAR_DUPLICATE", NEAR_DUPLICATE)
    return max(NEAR_DUPLICATE, _THRESHOLDS.get(embedder, NEAR_DUPLICATE), declared)


def register_threshold(embedder, value):
    _THRESHOLDS[embedder] = float(value)


def _raw_similarity(a, b, embedder=None, vectors=None):
    """max(cosine, jaccard). The cosine is taken between `vectors` (a pair of blobs that the
    caller already has, for example stored vectors or ones computed before the engine lock was
    taken) or, when none are given, between the HASHED vectors of the two texts. This function
    never calls an optional embedder: it can run under the engine lock (T25, ADR 0010).
    Jaccard and every veto work on text and do not depend on the vectors."""
    if not (a or "").strip() or not (b or "").strip():
        return 0.0  # a dense model embeds "" to a real vector; empty text is similar to nothing
    if vectors is not None:
        va, vb = vectors
    else:
        va, vb = vectorize.embed(a), vectorize.embed(b)
    return max(cosine(va, vb), jaccard(a, b))


def similarity(a, b, embedder=None, vectors=None):
    """max(cosine, jaccard), damped x0.55 by identifier and negation/antonym vetoes.

    Vetoes apply under every embedder and look at the text only, never at the vectors.
    `vectors=(va, vb)` supplies the vectors of the embedder `embedder` (stored or precomputed);
    without them the hashed vectors are used and `embedder` only selects the threshold.
    """
    return _apply_vetoes(a, b, _raw_similarity(a, b, embedder, vectors))


def _apply_vetoes(a, b, s):
    if s <= 0.0:
        return 0.0
    ident = _identifier_veto(a, b)
    if ident:
        s *= VETO_FACTOR
    neg = _negation_veto(a, b)
    if neg:
        s *= VETO_FACTOR
    if not neg and not ident and (_substitution_veto(a, b) or _order_veto(a, b)):
        s *= VETO_FACTOR
    return s


def is_near_duplicate(a, b, embedder=None):
    return similarity(a, b, embedder=embedder) >= threshold(embedder)


def _nwords(text):
    return len(re.findall(r"\S+", text or ""))


def _length_adjust(score, text):
    n = _nwords(text)
    if n < markers.SHORT_WORDS:
        return score * markers.SHORT_PENALTY
    if n >= markers.LONG_WORDS:
        return score + markers.LONG_BONUS
    return score


def amygdala(text):
    """Affective salience in [0, 1]: summed marker weights, length-adjusted.

    Only the first markers.MAX_CHARS characters are scored (cost bound).
    """
    if not text or not text.strip():
        return 0.0
    text = text[:markers.MAX_CHARS]
    raw = sum(w for _, w, rx in markers.AMYGDALA if rx.search(text))
    if raw <= 0.0:
        return 0.0
    return max(0.0, min(1.0, _length_adjust(raw, text)))


def durability(text):
    """Union of amygdala() with affect-free durable signals, in [0, 1]."""
    if not text or not text.strip():
        return 0.0
    text = text[:markers.MAX_CHARS]
    signals = [markers.IDENTITY, markers.DECISION, markers.QUANTITY, markers.CAUSAL, markers.RULE,
               markers.DEAD_END]
    n = sum(1 for rx in signals if rx.search(text))
    content = 0.0
    if n:
        content = _length_adjust(min(1.0, 0.45 + 0.1 * (n - 1)), text)
    return max(0.0, min(1.0, max(amygdala(text), content)))


def classify(text):
    """Route to a kind: identity, procedural, semantic, else episodic."""
    t = (text or "")[:markers.MAX_CHARS]
    if markers.CLASS_IDENTITY.search(t):
        return "identity"
    if markers.CLASS_PROCEDURAL.search(t):
        return "procedural"
    if markers.CLASS_SEMANTIC.search(t) or markers.DEAD_END.search(t):
        return "semantic"
    return "episodic"


def novelty(text, candidates=None, embedder=None):
    """1 - best similarity against candidate texts (not rank-normalized score).

    `candidates` is a callable returning candidate texts (injected in tests);
    when None, recall.candidates is imported here (deferred, ADR 0002).
    """
    if candidates is None:
        from alethea import recall  # deferred: recall imports encode
        candidates = recall.candidates
    items = candidates(text) if callable(candidates) else candidates
    text = (text or "")[:markers.MAX_CHARS]
    best = 0.0
    for c in items or ():
        if isinstance(c, dict):
            c = c.get("text", "")
        c = (c or "")[:markers.MAX_CHARS]
        best = max(best, similarity(text, c, embedder=embedder))
    return max(0.0, 1.0 - best)


def compare_vectors(a, b):
    """Compare (embedder_id, vector) pairs; differing ids are never compared."""
    if a[0] != b[0]:
        return None
    return vectorize.cosine(a[1], b[1])


# --- the encode() gate (R13) -------------------------------------------------

_TRIVIAL = re.compile(
    r"^\s*(?:ok(?:ay)?|k|kk|thanks?|thank\s+you|thx|ty|lol|lgtm|yes|yeah|yep|yup|no|nope|nah|"
    r"sure|cool|nice|great|good|fine|hi|hello|hey|bye|got\s+it|sounds\s+good|go\s+ahead|"
    r"continue|done|hmm+|ah+|oh+|wow|haha+|:\)|👍)[\s.!?,]*$", re.IGNORECASE)


def dedup_fts_window():
    """Rows (newest first, by rowid) the dedup FTS channel may look at. Default
    DEDUP_FTS_WINDOW; env ALETHEA_DEDUP_FTS_WINDOW overrides (set very large to test whether
    a suspected missed duplicate is caused by this cap). See docs/adr/0008-dedup-fts-window-cap.md."""
    try:
        return max(1, int(os.environ.get("ALETHEA_DEDUP_FTS_WINDOW", DEDUP_FTS_WINDOW)))
    except ValueError:
        return DEDUP_FTS_WINDOW


def dedup_cap_state(cortex):
    """Diagnostics for the dedup window cap (shown by `mnemo status`).

    cap_active: the store has more rows than the window, so an old near-duplicate may be
    outside it. stored_while_capped: memories created while it was active (meta key
    `dedup_window_capped` holds the window in force); these are the only ones that can be a
    'second copy' caused by the cap. None when SQLite has no JSON1."""
    window = dedup_fts_window()
    top = cortex.db.execute("SELECT MAX(rowid) FROM memories").fetchone()[0] or 0
    try:
        n = cortex.db.execute(
            "SELECT COUNT(*) FROM memories WHERE json_extract(meta,'$.dedup_window_capped') IS NOT NULL"
        ).fetchone()[0]
    except Exception:
        n = None
    return {"fts_window": window, "newest_rowid": top, "cap_active": top > window,
            "stored_while_capped": n, "adr": "docs/adr/0008-dedup-fts-window-cap.md"}


def max_turn_bytes():
    try:
        return max(1024, int(os.environ.get("ALETHEA_MAX_TURN_BYTES", MAX_TURN_BYTES)))
    except ValueError:
        return MAX_TURN_BYTES


def _clean(content):
    """Cap size first (cost bound), then redact; truncation is marked."""
    if not isinstance(content, str):
        return ""
    cap = max_turn_bytes()
    cut = len(content) > cap  # cheap pre-cut by chars before encoding
    if cut:
        content = content[:cap]
    raw = content.encode("utf-8", errors="replace")
    if len(raw) > cap:
        content = raw[:cap].decode("utf-8", errors="ignore")
        cut = True
    if cut:
        content += TRUNCATION_MARKER
    return redact(content)


def _r(v):
    return redact(v) if isinstance(v, str) else v


def _redact_meta(v):
    if isinstance(v, str):
        return redact(v)
    if isinstance(v, dict):
        return {k: _redact_meta(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_redact_meta(x) for x in v]
    return v


def _keywords(text):
    seen, out = [], set()
    for t in vectorize.tokenize(text):
        if len(t) > 2 and t not in out:
            out.add(t)
            seen.append(t)
    return " ".join(seen[:MAX_KEYWORDS])


def _gist(text):
    g = " ".join(text.split())
    return g if len(g) <= GIST_CHARS else g[:GIST_CHARS].rstrip() + "..."


def _best_duplicate(cortex, content, embedder_id, vec=None):
    """(best_similarity, memory) over same-embedder recall candidates. `vec` is the vector of
    `content` under `embedder_id` (computed by the caller before any lock). For a loaded
    optional embedder the candidates' STORED vectors are compared with it; no embedder call."""
    from alethea import recall  # deferred: recall imports encode (ADR 0002)
    best, best_m, best_i = 0.0, None, -1
    pool = []
    dense = vec is not None and vectorize.is_loaded_id(embedder_id)
    for i, m in enumerate(recall.candidates(cortex, content, embedder_id=embedder_id, relevance_floor=False,
                                            fts_window=dedup_fts_window(),
                                            embedded=(embedder_id, [vec]) if vec is not None else None)):
        if m.get("embedder_id") != embedder_id:
            continue  # never compare across embedders
        a, b = content[:markers.MAX_CHARS], (m["content"] or "")[:markers.MAX_CHARS]
        stored = m.get("vector")
        vecs = (vec, bytes(stored)) if dense and stored else None
        pool.append((-_raw_similarity(a, b, embedder_id, vecs), i, a, b, m, vecs))
    # Vetoes only damp (x < 1), so similarity <= raw. Visit by descending raw and stop
    # once raw < best: the result (best score and, on ties, the earliest candidate) is
    # identical to scoring every candidate, but the veto work is skipped.
    pool.sort(key=lambda t: (t[0], t[1]))
    for nraw, i, a, b, m, vecs in pool:
        if -nraw < best:
            break
        s = similarity(a, b, embedder=embedder_id, vectors=vecs)
        if s > best or (s == best and best_m is not None and i < best_i):
            best, best_m, best_i = s, m, i
    return best, best_m


def encode(cortex, content, kind=None, salience=None, force=False, deliberate=False,
           session_id=None, cwd=None, repo_root=None, meta=None,
           embedder_id=None, embedded=None, reinforce=True, dead_end=False):
    """The encode gate. Returns {"status": "created"|"reinforced"|"rejected", ...}.

    Content, gist, keywords and meta are redacted before anything is stored. `embedded` is
    `embed_for(content)`: a (embedder_id, [vector]) pair computed BEFORE the caller took the
    engine lock (the daemon always passes it); without it the vector is computed here, which
    is fine for library use but must not happen under a lock shared with other requests.
    """
    content = _clean(content)
    if not content.strip():
        return {"status": "rejected", "reason": "empty"}
    if _TRIVIAL.match(content) and not (force or deliberate):
        return {"status": "rejected", "reason": "trivial"}
    # One embedder for this whole write: the configured one, or hashed if it failed (the
    # stored embedder_id is the one that really produced the vector).
    if embedded is not None:
        embedder_id, (vec,) = embedded[0], embedded[1][:1]
    else:
        embedder_id, (vec,) = vectorize.embed_batch([content], embedder_id)
    if dead_end and kind in ("episodic", "identity"):
        raise ValueError("dead_end needs kind semantic or procedural")
    best, dup = _best_duplicate(cortex, content, embedder_id, vec)
    if dup is not None and best >= threshold(embedder_id):
        flagged = _flag_dead_end(cortex, dup) if dead_end else False
        kind_now = "semantic" if flagged and dup["kind"] == "episodic" else dup["kind"]
        if reinforce:  # False: report the merge target but leave it untouched (T27 distiller)
            cortex.reinforce(dup["id"], REINFORCE_STEP)
        res = {"status": "reinforced", "id": dup["id"], "similarity": best, "kind": kind_now}
        if dead_end:
            res["dead_end"] = flagged
        return res
    surprise = max(0.0, min(1.0, 1.0 - best))
    explicit = salience is not None
    affect = max(0.0, min(1.0, float(salience))) if explicit else amygdala(content)
    effective = affect * (0.45 + 0.55 * surprise)
    if explicit:
        effective = max(effective, affect * 0.9)
    kind = kind or classify(content)
    if dead_end and kind in ("episodic", "identity"):
        kind = "semantic"  # an inferred kind is coerced; an explicit one was rejected above
    if kind == "identity":
        effective = max(effective, IDENTITY_FLOOR)
    if deliberate:
        effective = max(effective, DELIBERATE_FLOOR)
    effective = max(0.0, min(1.0, effective))
    if effective < ENCODE_THRESHOLD and not (force or deliberate):
        return {"status": "rejected", "reason": "low_salience", "salience": effective}
    session_id, cwd, repo_root = _r(session_id), _r(cwd), _r(repo_root)
    meta = _redact_meta(meta or {})
    if dead_end or is_dead_end(content, kind):
        meta["dead_end"] = True  # slower downscale, never pruned, own briefing section (ADR 0015)
    if deliberate:
        meta["deliberate"] = True  # confidence floor for export-rules (R25)
    window = dedup_fts_window()
    capped = (cortex.db.execute("SELECT MAX(rowid) FROM memories").fetchone()[0] or 0) > window
    if capped:  # trace: a duplicate of an old memory may have been missed (ADR 0008)
        meta["dedup_window_capped"] = window
    mid = cortex.insert(
        kind, content, gist=_gist(content), keywords=_keywords(content), salience=effective,
        session_id=session_id, cwd=cwd, repo_root=repo_root,
        vector=vec, embedder_id=embedder_id,
        meta=meta)
    res = {"status": "created", "id": mid, "kind": kind, "salience": effective}
    if dead_end:
        res["dead_end"] = True
    if capped:
        res["dedup_window_capped"] = window
    return res


def _flag_dead_end(cortex, mem):
    """Explicit beats inferred: mark an existing memory a dead end (ADR 0015). An episodic memory
    becomes semantic (as a fresh dead-end write would be); identity is left alone. Returns True
    when the memory is (now) flagged."""
    if mem["kind"] == "identity":
        return False
    meta = dict(mem.get("meta") or {})
    fields = {}
    if meta.get("dead_end") is not True:
        meta["dead_end"] = True
        fields["meta"] = meta
    if mem["kind"] == "episodic":
        fields["kind"] = "semantic"
    if fields:
        cortex.update(mem["id"], **fields)
    return True


def is_dead_end(content, kind):
    """True for a stored rejected approach / dead end: negative-knowledge wording in a
    semantic or procedural memory. Episode summaries (episodic) and identity never qualify."""
    return kind in ("semantic", "procedural") and bool(
        markers.DEAD_END.search((content or "")[:markers.MAX_CHARS]))


def withheld(mem):
    """True for a model-written memory that has not been reinforced yet (not promotable)."""
    meta = mem.get("meta") or {}
    return (isinstance(meta, dict) and meta.get("source") in UNTRUSTED_SOURCES
            and meta.get("deliberate") is not True
            and mem.get("access_count", 0) < PROMOTE_MIN_ACCESS)


def remember(cortex, content, **kw):
    """Voluntary write: deliberate encode."""
    kw["deliberate"] = True
    return encode(cortex, content, **kw)


def reflect(cortex, content, cited_ids=(), **kw):
    """Deliberate write linked by `abstracts` edges to the cited memories."""
    kw["deliberate"] = True
    kw.setdefault("kind", "semantic")
    res = encode(cortex, content, **kw)
    if res["status"] == "created":
        for cid in cited_ids or ():
            if cid != res["id"] and cortex.get(cid) is not None:
                cortex.link(res["id"], cid, "abstracts")
    return res


def forget(cortex, mid):
    """Suppress (not delete) a memory, stamping meta['suppressed_at']."""
    m = cortex.get(mid)
    if m is None:
        return False
    meta = dict(m["meta"])
    meta["suppressed_at"] = cortex.clock()
    cortex.update(mid, meta=meta, status="suppressed")
    return True


def embed_for(content, embedder_id=None):
    """(embedder_id_used, [vector]) for what encode() would store for `content` (redacted and
    capped first), or None when there is nothing to store. Bounded and fail-soft (hashed on any
    problem); call it BEFORE taking the engine lock and pass the result as `embedded=`."""
    clean = _clean(content)
    if not clean.strip():
        return None
    return vectorize.embed_batch([clean], embedder_id)


def would_promote(content):
    """True when observe() would pass `content` to encode() (cheap, no embedding)."""
    clean = _clean(content)
    return bool(clean.strip()) and durability(clean) >= OBSERVE_DURABILITY


def observe(cortex, content, session_id=None, role=None, cwd=None, repo_root=None,
            embedder_id=None, embedded=None):
    """Involuntary pathway: always journal (redacted); promote if durable."""
    content = _clean(content)
    if not content.strip():
        return {"journal_id": None, "promoted": None}
    session_id, role, cwd, repo_root = _r(session_id), _r(role), _r(cwd), _r(repo_root)
    jid = cortex.journal_add(content, session_id=session_id, role=role, cwd=cwd,
                             repo_root=repo_root)
    promoted = None
    if durability(content) >= OBSERVE_DURABILITY:
        promoted = encode(cortex, content, session_id=session_id, cwd=cwd,
                          repo_root=repo_root, embedder_id=embedder_id, embedded=embedded)
    return {"journal_id": jid, "promoted": promoted}
