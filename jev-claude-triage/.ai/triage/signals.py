"""Measure functions and classes in C#, TypeScript and Python and report smells with evidence.

Pure over source text: parse with tree-sitter, walk the tree, return plain dicts. No model calls.
Cognitive complexity follows SonarSource's rules closely enough for ranking (not for gating).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import tree_sitter as ts
import tree_sitter_c_sharp
import tree_sitter_python
import tree_sitter_typescript

from .smells import SMELLS

STATE_RE = re.compile(r"(?i)(status|state|phase|stage|mode|lifecycle)$")
ADAPTER_RE = re.compile(r"(?i)(client|adapter|gateway|api|repository|repo|http|proxy|sdk)$")
APPEND_NAMES = {"Add", "AddRange", "Append", "Push", "Enqueue", "push", "append", "extend", "add", "unshift", "set"}


@dataclass(frozen=True)
class Spec:
    name: str
    functions: frozenset
    classes: frozenset
    ifs: frozenset
    elifs: frozenset
    elses: frozenset
    loops: frozenset
    switches: frozenset
    catches: frozenset
    ternaries: frozenset
    lambdas: frozenset
    bool_nodes: frozenset
    bool_ops: frozenset
    members: frozenset
    identifiers: frozenset
    calls: frozenset
    awaits: frozenset
    literals: frozenset
    strings: frozenset
    returns: frozenset
    throws: frozenset
    breaks: frozenset
    assigns: frozenset
    aug_assigns: frozenset
    self_names: frozenset
    io: re.Pattern
    vendor: re.Pattern
    raw_type: re.Pattern
    fire_and_forget: re.Pattern


def _fs(*xs):
    return frozenset(xs)


SPECS = {
    "csharp": Spec(
        name="csharp",
        functions=_fs("method_declaration", "constructor_declaration", "local_function_statement", "operator_declaration"),
        classes=_fs("class_declaration", "record_declaration", "struct_declaration"),
        ifs=_fs("if_statement"), elifs=_fs(), elses=_fs(),
        loops=_fs("for_statement", "foreach_statement", "while_statement", "do_statement"),
        switches=_fs("switch_statement", "switch_expression"),
        catches=_fs("catch_clause"), ternaries=_fs("conditional_expression"),
        lambdas=_fs("lambda_expression", "anonymous_method_expression"),
        bool_nodes=_fs("binary_expression"), bool_ops=_fs("&&", "||"),
        members=_fs("member_access_expression"), identifiers=_fs("identifier"),
        calls=_fs("invocation_expression"), awaits=_fs("await_expression"),
        literals=_fs("integer_literal", "real_literal", "string_literal", "boolean_literal", "null_literal",
                     "character_literal", "verbatim_string_literal", "raw_string_literal"),
        strings=_fs("string_literal", "verbatim_string_literal", "raw_string_literal"),
        returns=_fs("return_statement"), throws=_fs("throw_statement", "throw_expression"),
        breaks=_fs("break_statement"), assigns=_fs("assignment_expression"), aug_assigns=_fs(),
        self_names=_fs("this"),
        io=re.compile(r"DateTime\.(Now|UtcNow|Today)|Guid\.NewGuid|new Random|Random\.Shared|\bFile\.|\bDirectory\."
                      r"|Console\.|HttpClient|_http\w*\.|\.(Get|Post|Put|Delete|Send)Async\(|SaveChanges|_db\w*\."
                      r"|_context\.|Environment\.GetEnvironmentVariable"),
        vendor=re.compile(r"HttpClient|_http\w*\.|\.(Get|Post|Put|Delete|Send)Async\(|new (SqlConnection|BlobClient"
                          r"|ServiceBusClient|CosmosClient)"),
        raw_type=re.compile(r"^(object|dynamic|JsonElement|JObject|JToken|JsonNode)\??$|^I?Dictionary<string,\s*object\??>$"),
        fire_and_forget=re.compile(r"^(Task\.Run|Task\.Factory\.StartNew|ThreadPool\.QueueUserWorkItem)$"),
    ),
    "typescript": Spec(
        name="typescript",
        functions=_fs("function_declaration", "method_definition", "generator_function_declaration"),
        classes=_fs("class_declaration", "abstract_class_declaration"),
        ifs=_fs("if_statement"), elifs=_fs(), elses=_fs("else_clause"),
        loops=_fs("for_statement", "for_in_statement", "while_statement", "do_statement"),
        switches=_fs("switch_statement"), catches=_fs("catch_clause"), ternaries=_fs("ternary_expression"),
        lambdas=_fs("arrow_function", "function_expression", "function"),
        bool_nodes=_fs("binary_expression"), bool_ops=_fs("&&", "||", "??"),
        members=_fs("member_expression", "subscript_expression"), identifiers=_fs("identifier"),
        calls=_fs("call_expression"), awaits=_fs("await_expression"),
        literals=_fs("string", "number", "true", "false", "null", "undefined", "template_string"),
        strings=_fs("string", "template_string"),
        returns=_fs("return_statement"), throws=_fs("throw_statement"), breaks=_fs("break_statement"),
        assigns=_fs("assignment_expression"), aug_assigns=_fs("augmented_assignment_expression"),
        self_names=_fs("this"),
        io=re.compile(r"\bfetch\(|Date\.now\(|new Date\(\)|Math\.random|console\.|\bfs\.|axios|process\.env"
                      r"|localStorage|\bdb\.|\bprisma\."),
        vendor=re.compile(r"\bfetch\(|axios|new \w+Client\("),
        raw_type=re.compile(r"\bany\b|^Record<string,\s*any>$|^(object|Object)$"),
        fire_and_forget=re.compile(r"^(setTimeout|setInterval)$"),
    ),
    "python": Spec(
        name="python",
        functions=_fs("function_definition"), classes=_fs("class_definition"),
        ifs=_fs("if_statement"), elifs=_fs("elif_clause"), elses=_fs("else_clause"),
        loops=_fs("for_statement", "while_statement"),
        switches=_fs("match_statement"), catches=_fs("except_clause", "except_group_clause"),
        ternaries=_fs("conditional_expression"), lambdas=_fs("lambda"),
        bool_nodes=_fs("boolean_operator"), bool_ops=_fs("and", "or"),
        members=_fs("attribute", "subscript"), identifiers=_fs("identifier"),
        calls=_fs("call"), awaits=_fs("await"),
        literals=_fs("string", "integer", "float", "true", "false", "none"), strings=_fs("string"),
        returns=_fs("return_statement"), throws=_fs("raise_statement"), breaks=_fs("break_statement"),
        assigns=_fs("assignment"), aug_assigns=_fs("augmented_assignment"),
        self_names=_fs("self", "cls"),
        io=re.compile(r"datetime\.(now|utcnow|today)|\btime\.time\(|\brandom\.|requests\.|httpx\.|\bopen\("
                      r"|\bprint\(|os\.environ|\.execute\(|\bsession\.|boto3"),
        vendor=re.compile(r"requests\.|httpx\.|boto3\.|urllib\.request|aiohttp\."),
        raw_type=re.compile(r"\bAny\b|^(dict|Dict)$"),
        fire_and_forget=re.compile(r"^(asyncio\.(create_task|ensure_future)|loop\.create_task)$"),
    ),
}

EXT_GRAMMAR = {".cs": ("csharp", "csharp"), ".ts": ("typescript", "typescript"), ".mts": ("typescript", "typescript"),
               ".tsx": ("typescript", "tsx"), ".js": ("typescript", "tsx"), ".jsx": ("typescript", "tsx"),
               ".mjs": ("typescript", "tsx"), ".py": ("python", "python")}
LANG_GRAMMAR = {"csharp": "csharp", "typescript": "typescript", "python": "python"}

_LANGUAGES = {
    "csharp": lambda: tree_sitter_c_sharp.language(),
    "typescript": lambda: tree_sitter_typescript.language_typescript(),
    "tsx": lambda: tree_sitter_typescript.language_tsx(),
    "python": lambda: tree_sitter_python.language(),
}
_PARSERS: dict = {}


def parse(source: bytes, grammar: str):
    if grammar not in _PARSERS:
        _PARSERS[grammar] = ts.Parser(ts.Language(_LANGUAGES[grammar]()))
    return _PARSERS[grammar].parse(source)


# ------------------------------------------------------------------ small tree helpers

def walk(node, stop=lambda n: False):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        if n is node or not stop(n):
            stack.extend(reversed(n.children))


def line(n) -> int:
    return n.start_point[0] + 1


class File:
    def __init__(self, path: str, language: str, source: bytes, tree):
        self.path, self.language, self.src, self.tree = path, language, source, tree
        self.spec = SPECS[language]

    def text(self, n) -> str:
        return self.src[n.start_byte:n.end_byte].decode("utf-8", errors="replace")

    def op(self, n) -> str:
        o = n.child_by_field_name("operator")
        return o.type if o is not None else ""

    def is_function(self, n) -> bool:
        if n.type in self.spec.functions:
            return True
        # TS: arrow functions / function expressions bound to a name are units
        return (self.language == "typescript" and n.type in ("arrow_function", "function_expression", "function")
                and n.parent is not None and n.parent.type in ("variable_declarator", "public_field_definition"))

    def is_else_if(self, n) -> bool:
        p = n.parent
        if n.type != "if_statement" or p is None:
            return False
        if self.language == "csharp":
            alt = p.child_by_field_name("alternative") if p.type == "if_statement" else None
            return alt is not None and alt.id == n.id
        return self.language == "typescript" and p.type == "else_clause"

    def name_of(self, n) -> str:
        nm = n.child_by_field_name("name")
        if nm is None and n.parent is not None and n.parent.type in ("variable_declarator", "public_field_definition"):
            nm = n.parent.child_by_field_name("name")
        own = self.text(nm) if nm is not None else "<anonymous>"
        owners, p = [], n.parent
        while p is not None:
            if p.type in self.spec.classes:
                cn = p.child_by_field_name("name")
                if cn is not None:
                    owners.append(self.text(cn))
            p = p.parent
        return ".".join(reversed(owners + [])) + ("." if owners else "") + own

    def inside_nested_function(self, root):
        return lambda n: n.id != root.id and self.is_function(n)


# ------------------------------------------------------------------ function analysis

class FunctionAnalysis:
    def __init__(self, f: File, fn, th: dict):
        self.f, self.fn, self.sp, self.th = f, fn, f.spec, th
        self.cc, self.max_depth = 0, 0
        self.body = fn.child_by_field_name("body")
        self._nodes = [n for n in walk(fn, f.inside_nested_function(fn)) if n.id == fn.id or not f.is_function(n)]
        self._cognitive(fn, 0)

    # -- cognitive complexity
    def _cognitive(self, n, nesting):
        f, sp, t = self.f, self.sp, n.type
        if n.id != self.fn.id and f.is_function(n):
            return
        inner = nesting
        if t in sp.ifs:
            if f.is_else_if(n):
                self.cc += 1
            else:
                self.cc += 1 + nesting
                inner = nesting + 1
                self.max_depth = max(self.max_depth, inner)
            if f.language == "csharp":
                alt = n.child_by_field_name("alternative")
                if alt is not None and alt.type != "if_statement":
                    self.cc += 1
        elif t in sp.elifs:
            self.cc += 1
        elif t in sp.elses:
            if not any(c.type == "if_statement" for c in n.named_children):
                self.cc += 1
        elif t in sp.loops or t in sp.switches or t in sp.catches or t in sp.ternaries:
            self.cc += 1 + nesting
            inner = nesting + 1
            self.max_depth = max(self.max_depth, inner)
        elif t in sp.lambdas:
            inner = nesting + 1
        elif t in sp.bool_nodes:
            op = f.op(n)
            if op in sp.bool_ops and not (n.parent is not None and n.parent.type == t and f.op(n.parent) == op):
                self.cc += 1
        for c in n.children:
            self._cognitive(c, inner)

    # -- helpers over this function's own nodes
    def nodes(self, types):
        return [n for n in self._nodes if n.type in types]

    def params(self) -> list[tuple[str, str]]:
        """(name, type text) per parameter."""
        f, out = self.f, []
        plist = self.fn.child_by_field_name("parameters") or self.fn.child_by_field_name("parameter")
        if plist is None:
            return out
        items = [plist] if plist.type == "identifier" else plist.named_children
        for p in items:
            if f.language == "csharp" and p.type == "parameter":
                nm, ty = p.child_by_field_name("name"), p.child_by_field_name("type")
            elif f.language == "typescript" and p.type in ("required_parameter", "optional_parameter"):
                nm = p.child_by_field_name("pattern")
                ann = p.child_by_field_name("type")
                ty = ann.named_children[0] if ann is not None and ann.named_children else None
            elif f.language == "python":
                if p.type == "identifier":
                    nm, ty = p, None
                elif p.type in ("typed_parameter",):
                    nm = next((c for c in p.named_children if c.type == "identifier"), None)
                    ty = p.child_by_field_name("type")
                elif p.type in ("default_parameter", "typed_default_parameter"):
                    nm, ty = p.child_by_field_name("name"), p.child_by_field_name("type")
                else:
                    continue
            elif p.type == "identifier":
                nm, ty = p, None
            else:
                continue
            if nm is not None and f.text(nm) not in ("self", "cls"):
                out.append((f.text(nm), f.text(ty) if ty is not None else ""))
        return out

    def inputs(self, cond) -> set[str]:
        """Variables and members a condition reads (maximal member chains, call targets)."""
        f, sp, out = self.f, self.sp, set()
        stack = [cond]
        while stack:
            n = stack.pop()
            if n.type in sp.members:
                out.add(f.text(n))
            elif n.type in sp.calls:
                fnode = n.child_by_field_name("function") or (n.named_children[0] if n.named_children else None)
                if fnode is not None:
                    out.add(f.text(fnode) + "()")
            elif n.type in sp.identifiers:
                txt = f.text(n)
                if txt not in ("true", "false", "null", "undefined", "None", "True", "False"):
                    out.add(txt)
            elif n.type not in sp.literals:
                stack.extend(n.named_children)
        return out

    def statements(self, body) -> list:
        if body is None:
            return []
        if body.type in ("block", "statement_block"):
            return [c for c in body.named_children if c.type != "comment"]
        return [body]

    def contains(self, node, types) -> bool:
        return any(n.type in types for n in walk(node, self.f.inside_nested_function(self.fn)))

    # -- branch structures
    def chains(self):
        """[(head, [(condition, body)], else_body)] for if/else-if chains."""
        f, out = self.f, []
        for head in self.nodes(self.sp.ifs):
            if f.is_else_if(head):
                continue
            branches, else_body, cur = [], None, head
            while cur is not None:
                branches.append((cur.child_by_field_name("condition"), cur.child_by_field_name("consequence")))
                nxt = None
                if f.language == "python":
                    for c in cur.named_children:
                        if c.type == "elif_clause":
                            branches.append((c.child_by_field_name("condition"), c.child_by_field_name("consequence")))
                        elif c.type == "else_clause":
                            else_body = c.child_by_field_name("body")
                else:
                    alt = cur.child_by_field_name("alternative")
                    if alt is not None and f.language == "typescript" and alt.type == "else_clause":
                        inner = next((c for c in alt.named_children if c.type == "if_statement"), None)
                        if inner is not None:
                            nxt = inner
                        else:
                            else_body = next((c for c in alt.named_children), None)
                    elif alt is not None and alt.type == "if_statement":
                        nxt = alt
                    elif alt is not None:
                        else_body = alt
                cur = nxt
            out.append((head, branches, else_body))
        return out

    def switches(self):
        """[(node, subject, [(label, [statements])])]."""
        f, out = self.f, []
        for sw in self.nodes(self.sp.switches):
            cases = []
            if sw.type == "switch_statement" and f.language == "csharp":
                subject = sw.child_by_field_name("value")
                body = sw.child_by_field_name("body")
                for sec in (body.named_children if body is not None else []):
                    if sec.type != "switch_section":
                        continue
                    stmts = [c for c in sec.named_children if c.type.endswith("_statement") or c.type == "block"]
                    labels = [c for c in sec.named_children if c not in stmts]
                    cases.append((labels[0] if labels else None, stmts))
            elif sw.type == "switch_expression":
                subject = sw.named_children[0] if sw.named_children else None
                for arm in sw.named_children[1:]:
                    if arm.type == "switch_expression_arm" and arm.named_children:
                        cases.append((arm.named_children[0], [arm.named_children[-1]]))
            elif sw.type == "switch_statement":  # typescript
                subject = sw.child_by_field_name("value")
                body = sw.child_by_field_name("body")
                for c in (body.named_children if body is not None else []):
                    if c.type in ("switch_case", "switch_default"):
                        cases.append((c.child_by_field_name("value"), c.children_by_field_name("body")))
            else:  # python match
                subject = sw.child_by_field_name("subject")
                body = sw.child_by_field_name("body")
                for c in (body.named_children if body is not None else []):
                    if c.type == "case_clause":
                        cases.append((c.named_children[0] if c.named_children else None,
                                      self.statements(c.child_by_field_name("consequence"))))
            out.append((sw, subject, cases))
        return out

    def is_lookup_branch(self, stmts) -> bool:
        stmts = [s for s in stmts if s.type not in self.sp.breaks]
        if len(stmts) != 1:
            return False
        s = stmts[0]
        if self.contains(s, self.sp.calls) or self.contains(s, self.sp.throws):
            return False
        return any(n.type in self.sp.literals or n.type in self.sp.members for n in walk(s))

    def assigned_targets(self, nodes_root) -> set[str]:
        out = set()
        for n in walk(nodes_root, self.f.inside_nested_function(self.fn)):
            if n.type in self.sp.assigns or n.type in self.sp.aug_assigns:
                left = n.child_by_field_name("left")
                if left is not None:
                    out.add(self.f.text(left))
        return out

    # -- smells
    def smells(self) -> list[dict]:
        f, sp, th, out = self.f, self.sp, self.th, []
        text = f.text(self.fn)

        def add(sid, evidence):
            out.append({"id": sid, "evidence": evidence})

        # branching: state dispatch / ladders / lookups
        flagged_state = flagged_ladder = flagged_lookup = False
        for head, branches, else_body in self.chains():
            conds = [c for c, _ in branches if c is not None]
            inputs = set().union(*(self.inputs(c) for c in conds)) if conds else set()
            state_members = sorted(i for i in inputs if STATE_RE.search(i.split(".")[-1]))
            bodies = [b for _, b in branches if b is not None] + ([else_body] if else_body is not None else [])
            assigned = set().union(*(self.assigned_targets(b) for b in bodies)) if bodies else set()
            if state_members and (set(state_members) & assigned) and len(branches) >= 3:
                if not flagged_state:
                    add("state_dispatch", f"if-chain at line {line(head)} switches on {', '.join(state_members)} "
                                          f"across {len(branches)} branches and assigns it in branches")
                flagged_state = True
                continue
            if len(branches) >= th["ladder_branches"] and len(inputs) >= th["ladder_inputs"]:
                if not flagged_ladder:
                    add("if_ladder", f"if/else chain at line {line(head)} with {len(branches)} branches over "
                                     f"{len(inputs)} inputs: {', '.join(sorted(inputs)[:6])}")
                flagged_ladder = True
                continue
            if (len(branches) >= th["lookup_branches"]
                    and all(self.is_lookup_branch(self.statements(b)) for _, b in branches if b is not None)):
                if not flagged_lookup:
                    add("lookup_switch", f"if-chain at line {line(head)}: {len(branches)} branches that only "
                                         "return or assign a value")
                flagged_lookup = True

        for sw, subject, cases in self.switches():
            subj = f.text(subject).strip("()") if subject is not None else ""
            stmts = [s for _, ss in cases for s in ss]
            assigned = set().union(*(self.assigned_targets(s) for s in stmts)) if stmts else set()
            throwing = sum(1 for _, ss in cases if any(self.contains(s, sp.throws) for s in ss))
            if STATE_RE.search(subj.split(".")[-1]) and (subj in assigned or throwing >= 2) and len(cases) >= 3:
                if not flagged_state:
                    add("state_dispatch", f"switch at line {line(sw)} on {subj} with {len(cases)} cases"
                                          + (f"; assigns {subj}" if subj in assigned else "")
                                          + (f"; {throwing} cases reject" if throwing else ""))
                flagged_state = True
            elif len(cases) >= th["lookup_branches"] and all(self.is_lookup_branch(ss) for _, ss in cases):
                if not (flagged_lookup or flagged_ladder):
                    add("lookup_switch", f"switch at line {line(sw)} on {subj}: {len(cases)} cases that only "
                                         "return or assign a value")
                flagged_lookup = True

        # loops that build collections
        for loop in self.nodes(sp.loops) + [c for c in self.nodes(sp.calls) if f.text(c).split("(")[0].endswith(".forEach")]:
            for n in walk(loop, f.inside_nested_function(self.fn)):
                hit = None
                if n.type in sp.calls:
                    callee = n.child_by_field_name("function") or (n.named_children[0] if n.named_children else None)
                    if callee is not None and f.text(callee).split(".")[-1] in APPEND_NAMES and "." in f.text(callee):
                        hit = f.text(callee)
                elif (n.type in sp.aug_assigns or (n.type in sp.assigns and f.op(n) == "+=")):
                    left = n.child_by_field_name("left")
                    if left is not None and left.type in sp.members:
                        hit = f.text(left) + " +="
                if hit:
                    add("manual_collection_loop", f"loop at line {line(loop)} builds a result via {hit}")
                    break
            else:
                continue
            break

        # steps interleaved with exits; guards
        params = self.params()
        pnames = {p for p, _ in params}
        stmts = self.statements(self.body)
        exits, steps, leading_guards, seen_step = [], [], 0, False
        for i, s in enumerate(stmts):
            is_guard = (s.type in sp.ifs and s.child_by_field_name("alternative") is None
                        and not any(c.type in ("elif_clause", "else_clause") for c in s.named_children))
            if is_guard:
                inner = self.statements(s.child_by_field_name("consequence"))
                if inner and len(inner) <= 2 and inner[-1].type in (sp.returns | sp.throws):
                    exits.append(i)
                    cond = s.child_by_field_name("condition")
                    reads_param = cond is not None and any(x.split(".")[0].split("[")[0] in pnames for x in self.inputs(cond))
                    if not seen_step and reads_param and inner[-1].type in (sp.throws | sp.returns):
                        leading_guards += 1
                    continue
            if s.type in ("try_statement",) and any(
                    self.contains(c, sp.returns) for c in walk(s) if c.type in sp.catches):
                exits.append(i)
            if self.contains(s, sp.calls) or self.contains(s, sp.awaits):
                steps.append(i)
                seen_step = True
        if len(exits) >= th["early_exits"] and len(steps) >= 2 and steps and max(exits) > min(steps):
            add("interleaved_error_checks", f"{len(steps)} steps interleaved with {len(exits)} early exits "
                                            "(returns, throws or catch-to-value)")
        if leading_guards >= th["guards"]:
            add("repeated_guards", f"{leading_guards} guard clauses validate raw parameters before the first step")

        raw = [f"{n}: {t}" for n, t in params if t and sp.raw_type.search(t.strip())]
        if raw:
            add("raw_input_types", "loosely typed parameters: " + ", ".join(raw))

        # concurrency
        conc = []
        if f.language == "csharp":
            mods = {f.text(c) for c in self.fn.children if c.type == "modifier"}
            ret = self.fn.child_by_field_name("returns") or self.fn.child_by_field_name("type")
            if "async" in mods and ret is not None and f.text(ret) == "void":
                conc.append("async void")
        for c in self.nodes(sp.calls):
            callee = c.child_by_field_name("function") or (c.named_children[0] if c.named_children else None)
            name = f.text(callee) if callee is not None else ""
            discarded = c.parent is not None and c.parent.type == "expression_statement"
            if sp.fire_and_forget.match(name) and (discarded or f.language == "typescript"):
                conc.append(f"{name}() not awaited (line {line(c)})")
            elif f.language == "csharp" and name.endswith((".Wait", ".GetResult")):
                conc.append(f"blocking {name}() (line {line(c)})")
            elif f.language == "typescript" and discarded and (name == "fetch" or name.endswith(".then")):
                conc.append(f"floating promise from {name}() (line {line(c)})")
            elif f.language == "typescript" and name.endswith(".forEach") and re.search(r"\bfetch\(|async\s", f.text(c)):
                conc.append(f"async work inside {name}() is never awaited (line {line(c)})")
        if conc:
            add("unstructured_concurrency", "; ".join(dict.fromkeys(conc)))

        # I/O mixed with logic; vendor calls outside adapters
        io_hits = list(dict.fromkeys(m.group(0).rstrip("(.") for m in sp.io.finditer(text)))
        awaits = len(self.nodes(sp.awaits))
        if self.cc >= th["io_min_cognitive"] and (io_hits or awaits):
            what = io_hits[:3] + ([f"{awaits} awaited calls"] if awaits and not io_hits else [])
            add("io_mixed_with_logic", f"cognitive complexity {self.cc} alongside I/O: {', '.join(what)}")
        vendor_hits = list(dict.fromkeys(m.group(0).rstrip("(.") for m in sp.vendor.finditer(text)))
        owner = self.f.name_of(self.fn).split(".")
        if vendor_hits and not any(ADAPTER_RE.search(o) for o in owner[:-1] + [self.f.path.rsplit("/", 1)[-1].split(".")[0]]):
            add("vendor_call_in_logic", f"calls {', '.join(vendor_hits[:3])} directly in {'.'.join(owner)}")

        # generic
        loc = self.fn.end_point[0] - self.fn.start_point[0] + 1
        if self.max_depth >= th["deep_nesting"]:
            add("deep_nesting", f"nesting depth {self.max_depth}")
        if loc >= th["long_function"]:
            add("long_function", f"{loc} lines")
        if self.cc >= th["high_cognitive"]:
            add("high_cognitive", f"cognitive complexity {self.cc}")
        return out

    def metrics(self) -> dict:
        return {"loc": self.fn.end_point[0] - self.fn.start_point[0] + 1, "cognitive": self.cc,
                "max_nesting": self.max_depth, "params": len(self.params())}


# ------------------------------------------------------------------ class analysis

def mutable_members(f: File, cls) -> list[str]:
    out = []
    for n in walk(cls, lambda x: x.id != cls.id and (x.type in f.spec.classes or f.is_function(x))):
        if f.language == "csharp" and n.type == "property_declaration":
            mods = {f.text(c) for c in n.children if c.type == "modifier"}
            acc = n.child_by_field_name("accessors")
            setters = [a for a in (acc.named_children if acc is not None else []) if a.type == "accessor_declaration"
                       and f.text(a.child_by_field_name("name") or a).startswith("set")
                       and not any(c.type == "modifier" for c in a.children)]
            if "public" in mods and setters:
                out.append(f.text(n.child_by_field_name("name")))
        elif f.language == "typescript" and n.type == "public_field_definition":
            words = {f.text(c) for c in n.children}
            if not ({"readonly", "private", "protected", "#"} & words) and not f.text(n).lstrip().startswith(("private", "protected", "readonly", "#")):
                nm = n.child_by_field_name("name")
                if nm is not None:
                    out.append(f.text(nm))
    return out


def external_member_writes(f: File) -> list[tuple[str, str]]:
    """(member name, 'path:line') for writes like `x.Status = ...` where x is not this/self."""
    out, sp = [], f.spec
    for n in walk(f.tree.root_node):
        if n.type in sp.assigns or n.type in sp.aug_assigns:
            left = n.child_by_field_name("left")
            if left is None or left.type not in sp.members:
                continue
            obj = left.child_by_field_name("expression") or left.child_by_field_name("object") or (
                left.named_children[0] if left.named_children else None)
            if obj is not None and f.text(obj) in sp.self_names:
                continue
            out.append((f.text(left).split(".")[-1], f"{f.path}:{line(n)}"))
    return out


# ------------------------------------------------------------------ public entry points

def analyze_file(path: str, source: bytes, language: str, grammar: str, th: dict) -> tuple[list[dict], list]:
    """Units for one file, plus its external member writes (for cross-file anemic-model detection)."""
    f = File(path, language, source, parse(source, grammar))
    units = []
    for n in walk(f.tree.root_node):
        if f.is_function(n):
            fa = FunctionAnalysis(f, n, th)
            units.append({"path": path, "language": language, "kind": "function", "name": f.name_of(n),
                          "line": line(n), "end_line": n.end_point[0] + 1, "metrics": fa.metrics(),
                          "smells": fa.smells(), "code": f.text(n)})
        elif n.type in f.spec.classes:
            nm = n.child_by_field_name("name")
            units.append({"path": path, "language": language, "kind": "class",
                          "name": f.text(nm) if nm is not None else "<class>", "line": line(n),
                          "end_line": n.end_point[0] + 1, "metrics": {"loc": n.end_point[0] - n.start_point[0] + 1},
                          "mutable_members": mutable_members(f, n), "smells": [], "code": f.text(n)})
    return units, external_member_writes(f)


def add_class_smells(units: list[dict], writes: list[tuple[str, str]], th: dict) -> None:
    by_member: dict[str, list[str]] = {}
    for member, where in writes:
        by_member.setdefault(member, []).append(where)
    for u in units:
        if u["kind"] != "class" or len(u.get("mutable_members", [])) < th["mutable_members"]:
            continue
        written = [m for m in u["mutable_members"] if m in by_member]
        if written:
            where = by_member[written[0]][0]
            u["smells"].append({"id": "anemic_model",
                                "evidence": f"{len(u['mutable_members'])} public setters; {', '.join(written)} "
                                            f"assigned from outside (e.g. {where})"})

