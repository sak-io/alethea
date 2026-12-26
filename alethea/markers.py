"""Regex marker lists for scoring (R12, G23, T§5 Scoring).

Developer-defined lists; tests/data/phrases.py pins them with fixture phrases.
"""
import re

_I = re.IGNORECASE

# Negative knowledge: a rejected approach or dead end (issue #8, ADR 0015). Precision over
# recall, because a false positive becomes a long-lived, never-deleted memory: each alternative
# needs a technical, approach-like object or an outcome, and a hedge/negation/question guard
# applies (see _DeadEnd). Bare "tried", "failed", "rejected", "gave up on" do not match.
_OBJ = (r"(?:approach(?:es)?|options?|ideas?|designs?|librar(?:y|ies)|tools?|frameworks?|solutions?|"
        r"proposals?|alternatives?|implementations?|architectures?|patterns?|algorithms?|strateg(?:y|ies)|"
        r"plans?|techniques?|methods?|workarounds?|forks?)")
_DET = r"(?:(?:the|a|an|this|that|our|their|its)\s+)?(?:[\w-]+\s+){0,2}?"
_FAILED = (r"(?:didn'?t|did\s+not|failed|fails|lost|broke|kept\s+\w+|couldn'?t|could\s+not|"
           r"was\s+too\s+(?:slow|complex|brittle|fragile|expensive|flaky|heavy|noisy|hard|risky))")
_DEAD_END_CORE = re.compile(
    r"\b(?:rejected\s+" + _OBJ + r"\b|"
    r"(?:we|i|they)\s+(?:then\s+|have\s+|had\s+)?rejected\s+" + _DET + _OBJ + r"\b|"
    r"ruled\s+out\b|"
    r"dead[\s-]?ends?\b(?!\s+(?:street|road|st|job|alley|lane|drive|avenue|sign))|"
    r"tried\b[^.!?\n]{0,60}?,?\s*(?:but\s+)?(?:it\s+)?did(?:n'?t|\s+not)\s+work|"
    + _OBJ + r"\b[^.!?\n]{0,40}?(?:did(?:n'?t|\s+not)\s+work|never\s+worked)|"
    r"abandon(?:ed|ing)\s+" + _DET + _OBJ + r"\b|"
    r"gave\s+up\s+on\s+" + _DET + _OBJ + r"\b|"
    r"decided\s+against\s+(?:using|adopting|building|introducing|switching|migrating|moving|writing|"
    r"vendoring|forking|pinning|going\s+with)\b|"
    r"(?P<tf>tried\b[^.!?\n]{0,80}?\b(?:but|and)\s+(?:it\s+|that\s+|we\s+|they\s+)?" + _FAILED + r"\b))", _I)
# The "tried X but it failed" branch needs X to be something technical: a capitalised or
# identifier-like name (Celery, CDN, redis_client, v2.1) or an approach-like noun.
_TRIED_OBJ = re.compile(r"(?-i:\b[A-Z][\w.-]*|\b\w*[_.]\w+\b|\b\w*\d\w*\b)|\b" + _OBJ + r"\b", _I)
_BUT = re.compile(r"\b(?:but|and)\b", _I)
_HEDGE = re.compile(
    r"\b(?:not|never|yet|if|whether|should|might|maybe|could|would|please|don'?t|haven'?t|hasn'?t|"
    r"didn'?t|won'?t|can'?t|cannot|unless|until)\b|n't\b", _I)
_SENT_END = re.compile(r"[.!?\n]")


class _DeadEnd:
    """regex-like object (`search`) wrapping _DEAD_END_CORE with guards: a hedge or negation word
    earlier in the same sentence (within 60 chars) or a question (sentence ends with '?') cancels
    the match, and so does a match inside double quotes. "We have not ruled out Redis yet." and
    "Have we ruled out Redis?" do not count."""

    pattern = _DEAD_END_CORE.pattern

    def search(self, text):
        for m in _DEAD_END_CORE.finditer(text or ""):
            if m.group("tf") is not None:
                win = m.group(0)[5:]
                cut_at = _BUT.search(win)
                if not _TRIED_OBJ.search(win[:cut_at.start()] if cut_at else win):
                    continue
            if text.count('"', 0, m.start()) % 2:
                continue  # inside a quotation
            before = text[max(0, m.start() - 60):m.start()]
            cut = max(before.rfind(c) for c in ".!?\n")
            before = before[cut + 1:] if cut >= 0 else before
            if _HEDGE.search(before):
                continue
            end = _SENT_END.search(text, m.end())
            if end is not None and text[end.start()] == "?":
                continue
            return m
        return None


DEAD_END = _DeadEnd()

# (name, weight, pattern) amygdala marker table.
AMYGDALA = [
    ("absolute", 0.40, re.compile(r"\b(never|always|must|must\s+not|mustn'?t)\b", _I)),
    ("incident", 0.35, re.compile(r"\b(broke|broken|breaks|outage|data[\s-]?loss|lost\s+data|downtime)\b", _I)),
    ("critical", 0.30, re.compile(r"\b(critical|urgent|urgently|security|vulnerab\w*|cve-\d+)\b", _I)),
    ("correction", 0.30, re.compile(
        r"\b(no,?\s+(that'?s|that\s+is|it'?s)\s+(wrong|incorrect|not)|that'?s\s+(wrong|incorrect)|"
        r"that\s+is\s+(wrong|incorrect)|you'?re\s+wrong|actually,?\s+no|not\s+what\s+i\s+(asked|meant))\b", _I)),
    ("decision", 0.25, re.compile(
        r"\b(we\s+(decided|chose|agreed|picked|will\s+use)|decided\s+(to|on)|decision|"
        r"going\s+with|let'?s\s+(use|go\s+with)|we'?re\s+(using|going\s+with))\b", _I)),
    ("remember", 0.25, re.compile(r"\b(remember\s+(this|that)|please\s+remember|don'?t\s+forget|note\s+that|keep\s+in\s+mind)\b", _I)),
    ("error", 0.20, re.compile(r"\b(error|errors|exception|traceback|bug|bugs|crash\w*|fail(ed|s|ing|ure)?|regression)\b", _I)),
    ("deadline", 0.20, re.compile(r"\b(deadline|due\s+(by|on|date)|by\s+(monday|tuesday|wednesday|thursday|friday|eod|end\s+of)|ship\s+by|before\s+the\s+release)\b", _I)),
    ("causal", 0.20, re.compile(r"\b(because|since\s+the|due\s+to|caused|causes|therefore|as\s+a\s+result|leads?\s+to|root\s+cause)\b", _I)),
    ("deprecation", 0.15, re.compile(r"\b(deprecat\w*|migrat\w*|legacy|end[\s-]of[\s-]life|sunset)\b", _I)),
    ("emphasis", 0.15, re.compile(r"(\b[A-Z]{3,}\b(\s+\b[A-Z]{2,}\b)+|!{2,}|\bIMPORTANT\b)")),
    # Appended last: DECISION and CAUSAL below index into this table.
    ("dead_end", 0.50, DEAD_END),
]

SHORT_WORDS = 4
SHORT_PENALTY = 0.5
LONG_WORDS = 20
LONG_BONUS = 0.05

# Content-type signals (no affect, still durable).
IDENTITY = re.compile(
    r"\b(i\s*am|i'?m|my\s+(role|name|job|title|team)|i\s+(own|lead|manage|maintain|work\s+(on|at|for)))\b"
    r".*|\b(we\s+own|owned\s+by|owner\s+of)\b", _I)
DECISION = AMYGDALA[4][2]
CAUSAL = AMYGDALA[8][2]
RULE = re.compile(
    r"\b(convention|policy|policies|guideline|standard|rule|style\s+guide|naming|"
    r"should\s+(always|never)|we\s+(always|never|require)|required\s+to)\b", _I)

# Longest suffix first so "seconds" is never read as bare "s", "ms" before "s".
UNITS = ["milliseconds", "millisecond", "seconds", "second", "minutes", "minute", "hours", "hour",
         "msec", "ms", "secs", "sec", "mins", "min", "rps", "qps", "mb", "gb", "kb", "%", "$", "s", "h"]
_UNIT_ALT = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
QUANTITY = re.compile(
    r"(?<![\d,.])(?:\$\s?\d+(?:,\d{3})*(?:\.\d{1,6})?|\d+(?:,\d{3})*(?:\.\d{1,6})?\s?(?:%|(?:" + _UNIT_ALT + r")\b))", _I)

# Scoring functions only look at the first MAX_CHARS characters (ReDoS / cost bound).
MAX_CHARS = 8192

# classify cues (checked in this order).
CLASS_IDENTITY = re.compile(r"\b(i\s*am|i'?m|my\s+(role|name|job|title|team)|call\s+me|i\s+(lead|own|manage))\b", _I)
CLASS_PROCEDURAL = re.compile(
    r"^\s*(to\s+\w+|run|use|call|set|add|install|build|deploy|restart|check|open|click|make\s+sure|"
    r"first|then|always\s+run|step\s+\d)\b|\b(how\s+to|steps?:|in\s+order\s+to|workflow|recipe|"
    r"then\s+(run|use|call)|before\s+(you\s+)?(run|deploy|commit|push))\b", _I)
CLASS_SEMANTIC = re.compile(
    r"\b(because|decided|decision|we\s+use|uses|is\s+(a|an|the)|are|runs\s+on|configured|"
    r"requires|caused|due\s+to|since|therefore|currently|stored\s+in)\b", _I)
