"""Quoted constants: a number that the documentation quotes from the code must match the code.

The table of what is quoted where is tests/data/doc_constants.py. Changing a constant in code without
updating the quoted line fails here, and the message names the document, the lines to edit and the
value the code now has. Also: docs/architecture/decay-halflives.md is the output of scripts/decay_table.py
and the same rows are quoted in technical-details.md section 4."""
import importlib
import itertools
import os
import re
import sys
import unittest

from tests import docs_helpers as H
from tests.data import doc_constants as T

sys.path.insert(0, os.path.join(H.ROOT, "scripts"))


def _resolve(ref):
    """'module.NAME' or 'module.DICT[KEY]' -> (value, 'alethea/module.py NAME')."""
    m = re.match(r"^(.+)\.([A-Za-z_][A-Za-z_0-9]*)(?:\[([^\]]+)\])?$", ref)
    mod_name, attr, key = m.groups()
    mod = importlib.import_module("alethea." + mod_name)
    val = getattr(mod, attr)
    if key is not None:
        val = val[key]
    return val, "alethea/%s.py %s%s" % (mod_name.replace(".", "/"), attr, "[%s]" % key if key else "")


def _num_variants(v):
    out = [str(v), "%g" % v]
    if float(v).is_integer():
        out.append(str(int(v)))
    return list(dict.fromkeys(out))


def variants(v):
    """Natural spellings of a value in prose."""
    if isinstance(v, bool):
        return [str(v)]
    if isinstance(v, (int, float)):
        out = _num_variants(v)
        if float(v).is_integer() and v >= 1024:
            for div, unit in ((1024, "KiB"), (1048576, "MiB")):
                if v % div == 0:
                    out += ["%d %s" % (v // div, unit)]
        return out
    if isinstance(v, bytes):
        return [v.decode()]
    return [str(v)]


def placeholders(vals):
    """name -> list of spellings, for a template."""
    ph = {}
    for i, v in enumerate(vals):
        ph[str(i)] = variants(v)
    v = vals[0]
    ph["v"] = ph["0"]
    if isinstance(v, dict):
        ph["kv"] = [", ".join("%s %s" % (k, x) for k, x in v.items())]
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        ph["kib"] = _num_variants(v / 1024)
        ph["mib"] = _num_variants(v / 1048576)
        ph["min"] = _num_variants(v / 60)
        ph["h"] = _num_variants(v / 3600)
        ph["d"] = _num_variants(v / 86400)
        if v:
            ph["inv"] = _num_variants(round(1 / v))
    return ph


def expansions(template, ph):
    names = sorted(set(re.findall(r"\{(\w+)\}", template)))
    for combo in itertools.product(*(ph[n] for n in names)):
        out = template
        for n, c in zip(names, combo):
            out = out.replace("{%s}" % n, c)
        yield out


def contains(line, text):
    """`text` occurs in `line` as a whole token (digits do not run into neighbouring digits)."""
    line = line.replace("`", "")
    text = text.replace("`", "")
    pre = r"(?<![\w.])" if re.match(r"[\w-]", text[:1]) else ""
    post = r"(?![\w]|\.\d)" if re.match(r"\w", text[-1:]) else ""
    return re.search(pre + re.escape(text) + post, line) is not None


def check_row(spec):
    """Return an error message for one table row, or None."""
    refs, expect, anchor, section, doc_key = T.row(spec)
    vals, where = [], []
    for r in refs:
        v, w = _resolve(r)
        vals.append(v)
        where.append(w)
    rel = T.DOCS[doc_key]
    dl = H.lines(rel)
    lo, hi = (0, len(dl))
    if section:
        lo, hi = H.section_range(dl, section)
    anchor = anchor or re.split(r"[.\[]", refs[0].split(".", 1)[1])[0]
    anchored = [(i + 1, dl[i]) for i in range(lo, hi) if anchor in dl[i]]
    scope = " (section %r)" % section if section else ""
    if not anchored:
        return ("%s: no line%s mentions %r, but the code defines %s = %s. Quote it (or fix the row in "
                "tests/data/doc_constants.py)." % (rel, scope, anchor, " / ".join(where),
                                                  " / ".join(repr(v) for v in vals)))
    ph = placeholders(vals)
    if expect is None:
        wanted = ph["0"]
    else:
        wanted = list(expansions(expect, ph))
    for _n, line in anchored:
        if any(contains(line, w) for w in wanted):
            return None
    return ("%s: the code says %s = %s, but no line%s mentioning %r shows it (expected one of %s). "
            "Update the quoted value on line(s) %s." % (
                rel, " / ".join(where), " / ".join(repr(v) for v in vals), scope, anchor,
                wanted[:4], ", ".join(str(n) for n, _ in anchored[:6])))


class QuotedConstants(unittest.TestCase):
    def test_technical_details_constants_match_the_code(self):
        problems = [m for m in map(check_row, T.CONSTANTS) if m]
        self.assertEqual(problems, [], "\n" + "\n".join(problems))
        self.assertGreaterEqual(len(T.CONSTANTS), 150)

    def test_overview_numbers_match_the_code(self):
        problems = [m for m in map(check_row, T.OVERVIEW) if m]
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_derived_values_match_the_code(self):
        problems = []
        for label, doc_key, anchor, expected in T.DERIVED:
            want = expected()
            rel = T.DOCS[doc_key]
            hits = [(i, l) for i, l in enumerate(H.lines(rel), 1) if anchor in l]
            if not any(want in l.replace("`", "") or want in l for _i, l in hits):
                problems.append("%s: %s should read %r on a line mentioning %r (lines %s)" % (
                    rel, label, want, anchor, [i for i, _ in hits][:6] or "none"))
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_every_table_entry_names_an_existing_constant(self):
        # a rename in code must surface as a clear error here, not as a silent skip
        for spec in T.CONSTANTS + T.OVERVIEW:
            for r in T.row(spec)[0]:
                _resolve(r)

    def test_decay_table_is_the_generated_one_and_is_quoted_in_technical_details(self):
        import decay_table
        generated = decay_table.render()
        if H.read("docs/architecture/decay-halflives.md") != generated:
            self.fail("docs/architecture/decay-halflives.md is stale (a decay constant changed): run "
                      "`python3 scripts/decay_table.py`, then update the 'Days to archive' table in "
                      "docs/architecture/technical-details.md section 4 to match")
        td = H.read("docs/architecture/technical-details.md")
        for line in generated.splitlines():
            if re.match(r"^\| (episodic|semantic|procedural|identity) \|", line):
                self.assertIn(line, td, "technical-details.md section 4 'Days to archive' must repeat the "
                                        "row of decay-halflives.md: %s" % line)


if __name__ == "__main__":
    unittest.main()
