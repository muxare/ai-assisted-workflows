"""Rough size measures per function, used to find a unit by name and to decide when to nudge. Pure.

Python is measured from its syntax tree. Brace languages are measured from text with strings and
comments blanked out, which is approximate, so the two scales are not comparable. Nothing here gates a
decision. The survey uses the cognitive totals for hotspots (churn times complexity) only to rank files
within one language (`graph.hotspots`), and nothing in the survey gates on that rank.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass

BRACE_EXT = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cs", ".java", ".go", ".rs", ".kt", ".swift", ".c", ".h", ".cpp", ".php"}
CONTROL = {"if", "for", "foreach", "while", "switch", "catch", "else", "do", "try", "using", "lock", "fixed",
           "finally", "with", "when", "synchronized", "return", "await", "throw", "new", "typeof", "sizeof", "nameof"}
SKIP = {"func", "function", "async", "delegate", "fn", "fun", "def"}
TYPE_WORD = re.compile(r"\b(class|struct|interface|record|enum|namespace|trait|impl|module)\b")
BEFORE_PAREN = re.compile(r"([A-Za-z_$][\w$]*)\s*(?:<[^()]*>)?$")
ENDS_LIKE_FN = re.compile(r"\)\s*(?:(?::|->)\s*[^{};=]+|where\b[^{};]+|throws\b[^{};]+|[A-Za-z_*\[][\w.*\[\]]*)?$")
ARROW = re.compile(r"([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^()]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>$")
ATTRIBUTE = re.compile(r"^\s*(?:\[[^\]]*\]|@[\w.]+(?:\([^()]*\))?)\s*")
KEYWORD = re.compile(r"\b(else\s+if|if|for|foreach|while|case|catch|switch)\b|&&|\|\|")


@dataclass(frozen=True)
class Unit:
    name: str
    start: int
    end: int
    nesting: int
    cognitive: int

    @property
    def lines(self) -> int:
        return self.end - self.start + 1


# ------------------------------------------------------------------ python

def _py_measure(fn) -> tuple[int, int]:
    total = 0
    deepest = 0

    def visit(node, depth: int, chained: bool = False) -> None:
        nonlocal total, deepest
        if isinstance(node, ast.If):
            total += 1 if chained else 1 + depth
            deepest = max(deepest, depth + 1)
            visit(node.test, depth)
            for child in node.body:
                visit(child, depth + 1)
            if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
                visit(node.orelse[0], depth, chained=True)
            else:
                total += 1 if node.orelse else 0
                for child in node.orelse:
                    visit(child, depth + 1)
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            total += 1 + depth
            deepest = max(deepest, depth + 1)
            visit(node.iter if hasattr(node, "iter") else node.test, depth)
            for child in node.body + node.orelse:
                visit(child, depth + 1)
        elif isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            for child in node.body + node.orelse + node.finalbody:
                visit(child, depth)
            for handler in node.handlers:
                total += 1 + depth
                deepest = max(deepest, depth + 1)
                for child in handler.body:
                    visit(child, depth + 1)
        elif isinstance(node, ast.Match):
            total += 1 + depth
            deepest = max(deepest, depth + 1)
            for case in node.cases:
                for child in case.body:
                    visit(child, depth + 1)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            body = node.body if isinstance(node.body, list) else [node.body]
            for child in body:
                visit(child, depth + 1)
        else:
            if isinstance(node, ast.BoolOp):
                total += 1
            elif isinstance(node, ast.IfExp):
                total += 1 + depth
            for child in ast.iter_child_nodes(node):
                visit(child, depth)

    for statement in fn.body:
        visit(statement, 0)
    return total, deepest


def py_units(text: str) -> list[Unit]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    found: list[Unit] = []

    def walk(node, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                cognitive, nesting = _py_measure(child)
                start = min([child.lineno] + [d.lineno for d in child.decorator_list])
                found.append(Unit(prefix + child.name, start, child.end_lineno or child.lineno, nesting, cognitive))
                walk(child, prefix + child.name + ".")
            elif isinstance(child, ast.ClassDef):
                walk(child, prefix + child.name + ".")
            else:
                walk(child, prefix)

    walk(tree, "")
    return found


# ------------------------------------------------------------------ brace languages

def blank(text: str) -> str:
    """Replace the contents of strings and comments with spaces. Length and line breaks are kept."""
    out: list[str] = []
    mode = ""
    i = 0
    size = len(text)
    while i < size:
        char = text[i]
        pair = text[i:i + 2]
        if not mode:
            if pair == "//":
                mode = "line"
                out.append("  ")
                i += 2
                continue
            if pair == "/*":
                mode = "block"
                out.append("  ")
                i += 2
                continue
            if char in "\"'`":
                mode = char
            out.append(char)
        elif mode == "line":
            if char == "\n":
                mode = ""
            out.append("\n" if char == "\n" else " ")
        elif mode == "block":
            if pair == "*/":
                mode = ""
                out.append("  ")
                i += 2
                continue
            out.append("\n" if char == "\n" else " ")
        else:
            if char == "\\" and i + 1 < size:
                out.append(" \n" if text[i + 1] == "\n" else "  ")
                i += 2
                continue
            if char == mode:
                mode = ""
                out.append(char)
            elif char == "\n":
                out.append("\n")
                mode = mode if mode == "`" else ""
            else:
                out.append(" ")
        i += 1
    return "".join(out)


def fn_name(header: str) -> str | None:
    """The function name a block header declares, or None when the block is not a named function."""
    text = header
    while True:
        stripped = ATTRIBUTE.sub("", text, count=1)
        if stripped == text:
            break
        text = stripped
    text = " ".join(text.split())
    if not text:
        return None
    if text.endswith("=>"):
        arrow = ARROW.search(text)
        return arrow.group(1) if arrow else None
    tail = ENDS_LIKE_FN.search(text)
    if not tail:
        return None
    close = tail.start()
    for _ in range(2):  # a second look covers `func f(a int) (int, error)`
        level = 0
        opened = -1
        for i in range(close, -1, -1):
            level += text[i] == ")"
            level -= text[i] == "("
            if level == 0:
                opened = i
                break
        if opened < 0:
            return None
        before = text[:opened].rstrip()
        if TYPE_WORD.search(before):
            return None
        named = BEFORE_PAREN.search(before)
        if named:
            name = named.group(1)
            prefix = before[:named.start()].rstrip()
            if name in SKIP or name in CONTROL or prefix.endswith("new") or prefix.endswith((".", "=", "(", ",")):
                return None
            return name
        if not before.endswith(")"):
            return None
        close = len(before) - 1
    return None


def brace_units(text: str) -> list[Unit]:
    clean = blank(text)
    depth_at = [0] * (len(clean) + 1)
    line_at = [1] * (len(clean) + 1)
    spans: list[tuple[str, int, int, int]] = []
    stack: list[tuple[str | None, int, int]] = []
    depth = 0
    line = 1
    segment = 0
    for i, char in enumerate(clean):
        depth_at[i] = depth
        line_at[i] = line
        if char == "\n":
            line += 1
        elif char == ";":
            segment = i + 1
        elif char == "{":
            header = clean[segment:i]
            gap = max(header.rstrip().rfind("\n\n"), 0)  # a blank line inside the header ends what came before
            lead = gap + len(header[gap:]) - len(header[gap:].lstrip())
            stack.append((fn_name(header[gap:]), line_at[min(segment + lead, i)], i))
            depth += 1
            segment = i + 1
        elif char == "}":
            depth = max(0, depth - 1)
            if stack:
                name, start, opened = stack.pop()
                if name:
                    spans.append((name, start, opened, i))
            segment = i + 1
    units: list[Unit] = []
    for name, start, opened, closed in spans:
        body = depth_at[opened] + 1
        cognitive = 0
        nesting = 0
        for match in KEYWORD.finditer(clean, opened, closed):
            word = match.group(1)
            level = max(0, depth_at[match.start()] - body)
            if word is None or word == "case" or (word and word.startswith("else")):
                cognitive += 1
            else:
                cognitive += 1 + level
                nesting = max(nesting, level + 1)
        units.append(Unit(name, start, line_at[closed], nesting, cognitive))
    units.sort(key=lambda unit: unit.start)
    return units


# ------------------------------------------------------------------ dispatch and lookup

def units(path: str, text: str) -> list[Unit]:
    dot = path.rfind(".")
    ext = path[dot:].lower() if dot >= 0 else ""
    if ext == ".py":
        return py_units(text)
    return brace_units(text) if ext in BRACE_EXT else []


def find(found: list[Unit], name: str) -> Unit | None:
    """Exact name first, then the last dotted segment. Ambiguous names resolve to nothing."""
    exact = [u for u in found if u.name == name]
    if len(exact) == 1:
        return exact[0]
    tail = [u for u in found if u.name.rsplit(".", 1)[-1] == name.rsplit(".", 1)[-1]]
    return tail[0] if len(tail) == 1 and not exact else None


def is_hot(unit: Unit, thresholds: dict) -> bool:
    return (unit.cognitive >= thresholds["min_cognitive"]
            or unit.nesting >= thresholds["min_nesting"]
            or (unit.lines >= thresholds["min_lines"] and unit.cognitive >= thresholds["min_cognitive"] // 2))
