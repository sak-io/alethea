"""Shared helpers for the documentation drift tests (tests/test_docs_*.py)."""
import os
import re

from tests.daemon_helpers import ROOT

FENCE = re.compile(r"^\s*(```|~~~)")


def path(rel):
    return os.path.join(ROOT, *rel.split("/"))


_CACHE = {}


def read(rel):
    """File text, cached per process (the documents do not change while the suite runs)."""
    if rel not in _CACHE:
        with open(path(rel), encoding="utf-8") as f:
            _CACHE[rel] = f.read()
    return _CACHE[rel]


def lines(rel):
    return read(rel).splitlines()


def section_range(doc_lines, title):
    """(start, end) line indexes of the first heading containing `title` up to the next heading of the
    same or a higher level (fenced code is skipped, so `# comment` lines are not headings)."""
    fenced, start, level = False, None, 0
    for i, line in enumerate(doc_lines):
        if FENCE.match(line):
            fenced = not fenced
            continue
        m = None if fenced else re.match(r"^(#{1,6})\s+(.*)$", line)
        if not m:
            continue
        if start is None:
            if title in m.group(2):
                start, level = i, len(m.group(1))
        elif len(m.group(1)) <= level:
            return start, i
    if start is None:
        raise KeyError(title)
    return start, len(doc_lines)


def line_of(doc_lines, needle):
    """1-based number of the first line containing `needle`, or None."""
    for i, line in enumerate(doc_lines, 1):
        if needle in line:
            return i
    return None


def require(case, needle, haystack, message):
    """assertIn without dumping the whole haystack into the failure: only `message` is shown."""
    if needle not in haystack:
        case.fail(message)
