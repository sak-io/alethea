"""Structure drift guards: the schema quoted in the technical reference, the module map, code references
in the current documents, and the ADR index. Each failure message says which file and line to update."""
import ast
import glob
import os
import re
import unittest

from alethea import cortex
from tests import docs_helpers as H

TD = "docs/architecture/technical-details.md"
OVERVIEW = "docs/architecture/overview.md"

# Modules that need no row of their own in the overview components table (they are package markers
# with no behaviour). Every other file under alethea/ must appear there.
OVERVIEW_EXEMPT = {"__init__.py", "hooks/__init__.py"}


def _package_files():
    out = []
    for p in sorted(glob.glob(H.path("alethea/**/*.py"), recursive=True)):
        out.append(os.path.relpath(p, H.path("alethea")).replace(os.sep, "/"))
    return out


def _norm_sql(text):
    """Whitespace-insensitive form: collapse runs, and ignore spacing around punctuation."""
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r" ?([(),;]) ?", r"\1", text)


class SchemaMatchesCode(unittest.TestCase):
    def test_ddl_block_equals_cortex_schema(self):
        text = H.read(TD)
        start = text.index("### DDL")
        m = re.search(r"```sql\n(.*?)```", text[start:], re.S)
        self.assertIsNotNone(m, "%s section 3 must keep a ```sql block with the DDL" % TD)
        doc = _norm_sql(m.group(1))
        code = _norm_sql(cortex._SCHEMA + "\n" + cortex._FTS)
        if doc != code:
            # point at the first differing statement
            ds, cs = doc.split(";"), code.split(";")
            for i in range(max(len(ds), len(cs))):
                a = ds[i] if i < len(ds) else "<missing>"
                b = cs[i] if i < len(cs) else "<missing>"
                if a != b:
                    self.fail("%s section 3 DDL differs from alethea/cortex.py (_SCHEMA + _FTS) at statement "
                              "%d.\n  doc : %s\n  code: %s\nCopy the DDL from the code into the sql block." % (
                                  TD, i + 1, a[:300], b[:300]))


class ModuleMap(unittest.TestCase):
    def _map_rows(self):
        lines = H.lines(TD)
        lo, hi = H.section_range(lines, "Module map")
        return re.findall(r"^\| `([\w/]+\.py)` \|", "\n".join(lines[lo:hi]), re.M)

    def test_every_module_is_in_the_technical_details_module_map(self):
        rows = set(self._map_rows())
        for f in _package_files():
            H.require(self, f, rows, "alethea/%s is missing from the module map in %s section 1 (add a row "
                                     "`%s` | role)" % (f, TD, f))

    def test_documented_modules_exist(self):
        files = set(_package_files())
        for f in self._map_rows():
            H.require(self, f, files, "%s section 1 lists `%s`, which is not a file under alethea/" % (TD, f))

    def test_every_module_is_in_the_overview_components_table(self):
        lines = H.lines(OVERVIEW)
        lo, hi = H.section_range(lines, "2. Components")
        table = "\n".join(lines[lo:hi])
        for f in _package_files():
            if f in OVERVIEW_EXEMPT:
                continue
            H.require(self, "`%s`" % f, table, "alethea/%s is missing from the components table in %s "
                                               "(section 2)" % (f, OVERVIEW))


# ---- code references in the current documents -----------------------------------------------------------
# Historical records describe the code as it was when a decision or review was written; renamed or removed
# things are expected there, so they are not checked: ADRs, per-task reviews, the original plan and task
# cards, and the lessons log. Everything else is current and must resolve.
HISTORICAL = ("docs/adr/", "docs/architecture/reviews/", "docs/architecture/plan.md",
              "docs/architecture/work-breakdown.md", "docs/architecture/lessons.md")
CURRENT_GLOBS = ("README.md", "CONTRIBUTING.md", "docs/**/*.md", "integrations/**/*.md")
DOC_EXTS = (".md", ".json", ".toml", ".yml", ".yaml", ".lock", ".db", ".sock", ".stamp", ".mdc", ".txt",
            ".sql", ".cfg", ".ini", ".html", ".sh", ".wal", ".tmp")
PATH_ROOTS = ("alethea/", "scripts/", "tests/", "docs/", "integrations/", ".github/", ".autocraft/", ".claude/")
# Backticked paths that are examples of files created at run time or in other people's repositories.
PATH_OK = {"docs/adr/NNNN-title.md"}
SPAN = re.compile(r"`([^`\n]+)`")


def _current_docs():
    out = set()
    for g in CURRENT_GLOBS:
        out.update(glob.glob(H.path(g), recursive=True))
    rel = sorted(os.path.relpath(p, H.ROOT).replace(os.sep, "/") for p in out)
    return [r for r in rel if not r.startswith(HISTORICAL)]


def _spans(rel):
    fenced = False
    for n, line in enumerate(H.lines(rel), 1):
        if H.FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            for m in SPAN.finditer(line):
                yield n, m.group(1).strip()


_SYMBOLS = {}


def _symbols(modname):
    """name -> set of member names (or None for non-classes) defined at module level."""
    if modname in _SYMBOLS:
        return _SYMBOLS[modname]
    p = H.path("alethea/%s.py" % modname.replace(".", "/"))
    if not os.path.exists(p):
        _SYMBOLS[modname] = None
        return None
    with open(p, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    syms = {}
    any_member = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            syms[node.name] = None
        elif isinstance(node, ast.ClassDef):
            members = set()
            for sub in ast.walk(node):
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    members.add(sub.name)
                elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                    members.add(sub.id)
                elif isinstance(sub, ast.Attribute) and isinstance(sub.ctx, ast.Store):
                    members.add(sub.attr)
            syms[node.name] = members
            any_member |= members
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                for n in ast.walk(t):
                    if isinstance(n, ast.Name):
                        syms[n.id] = None
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                syms[(a.asname or a.name).split(".")[0]] = None
        elif isinstance(node, (ast.If, ast.Try)):  # conditional definitions
            for sub in ast.walk(node):
                if isinstance(sub, (ast.FunctionDef, ast.ClassDef)):
                    syms[sub.name] = None
                elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                    syms[sub.id] = None
    syms["*members*"] = any_member  # `daemon._init_llm` is accepted shorthand for `daemon.Alethea._init_llm`
    _SYMBOLS[modname] = syms
    return syms


def _module_names():
    names = {os.path.splitext(f)[0].replace("/", ".") for f in _package_files()}
    names.discard("__init__")
    names.discard("hooks.__init__")
    return names


def _basenames():
    """basename -> number of files with that name under alethea/, scripts/ and tests/."""
    found = {}
    for d in ("alethea", "scripts", "tests"):
        for p in glob.glob(H.path(d + "/**/*.py"), recursive=True):
            found[os.path.basename(p)] = found.get(os.path.basename(p), 0) + 1
    return found


def _check_ref(token, modules, basenames):
    """Return ('path'|'symbol'|None, ok) for one backticked token."""
    t = token
    if " " in t or "<" in t or "*" in t or "$" in t or t.startswith(("-", "/", "~", ".")):
        return None, True
    if t.startswith(PATH_ROOTS):
        if t in PATH_OK:
            return None, True
        t = t.rstrip("/")
        t = re.sub(r"::.*$|:\d+(-\d+)?$", "", t)
        if re.search(r"/\d{4}$", t):  # an ADR number prefix such as docs/adr/0001
            return "path", bool(glob.glob(H.path(t) + "-*"))
        return "path", os.path.exists(H.path(t))
    # bare file name of a module or script, e.g. `cortex.py`, `hooks/alethea_hook.py`
    if re.fullmatch(r"[\w/]+\.py", t):
        if "/" in t:
            return "path", os.path.exists(H.path("alethea/" + t)) or os.path.exists(H.path(t))
        # a bare name must name exactly one file, else the reader cannot tell which; write the path.
        # (`__init__.py` is generic by nature and is not checked.)
        n = basenames.get(t, 0)
        return "path", n == 1 or t == "__init__.py"
    if t.endswith(DOC_EXTS):
        return None, True
    # module.symbol, module.Class.member, alethea.module.symbol (call parentheses allowed)
    sym = re.sub(r"\(.*\)$", "", t)
    sym = re.sub(r"^alethea\.", "", sym)
    if re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*){1,3}", sym):
        parts = sym.split(".")
        # longest module prefix
        for k in range(len(parts) - 1, 0, -1):
            mod = ".".join(parts[:k])
            if mod in modules:
                rest = parts[k:]
                syms = _symbols(mod)
                if rest[0] not in syms or rest[0] == "*members*":
                    return "symbol", rest[0] in syms["*members*"] and len(rest) == 1
                if len(rest) > 1:
                    members = syms[rest[0]]
                    return "symbol", members is None or rest[1] in members
                return "symbol", True
    return None, True


class CodeReferences(unittest.TestCase):
    def test_backticked_paths_and_symbols_in_current_docs_resolve(self):
        modules, basenames = _module_names(), _basenames()
        problems, checked = [], 0
        for rel in _current_docs():
            for n, token in _spans(rel):
                kind, ok = _check_ref(token, modules, basenames)
                if kind:
                    checked += 1
                if not ok:
                    problems.append("%s:%d: `%s` does not resolve to a real %s (renamed or removed? update "
                                    "this line)" % (rel, n, token, kind))
        self.assertGreaterEqual(checked, 300, "the reference scan found too little to be meaningful")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))


class AdrIndex(unittest.TestCase):
    def _adrs(self):
        return sorted(os.path.basename(p) for p in glob.glob(H.path("docs/adr/*.md")))

    def test_numbers_are_contiguous_from_0001(self):
        nums = []
        for f in self._adrs():
            m = re.match(r"^(\d{4})-[a-z0-9-]+\.md$", f)
            self.assertIsNotNone(m, "docs/adr/%s must be named NNNN-short-title.md" % f)
            nums.append(int(m.group(1)))
        self.assertEqual(nums, list(range(1, len(nums) + 1)),
                         "ADR numbers in docs/adr/ must be contiguous from 0001: %s" % nums)

    def test_each_adr_has_a_status_line(self):
        for f in self._adrs():
            head = "\n".join(H.lines("docs/adr/" + f)[:12])
            if not re.search(r"(?im)^status:\s*(accepted|proposed|superseded|deprecated|rejected)", head):
                self.fail("docs/adr/%s needs a `Status: Accepted|Proposed|Superseded|...` line near the "
                          "top" % f)

    def test_each_adr_is_in_the_docs_readme_table(self):
        text = H.read("docs/README.md")
        table = text[text.index("## Decisions and evidence"):]
        for f in self._adrs():
            H.require(self, "(adr/%s)" % f, table, "docs/adr/%s is not listed in the ADR table of "
                                                   "docs/README.md (add a row)" % f)
        for target in re.findall(r"\(adr/([^)]+)\)", table):
            H.require(self, target, self._adrs(), "docs/README.md lists adr/%s, which does not exist" % target)


if __name__ == "__main__":
    unittest.main()
