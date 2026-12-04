"""What the code says about its own structure: imports, namespaces, type counts and build facts. Pure.

`scan` reads one file. Python is read from its syntax tree; TypeScript and JavaScript, C# and Go are read
from text with strings and comments blanked out by `measure.blank`, and the import specs are then copied
back from the original text at the same positions, so an import inside a comment or a string is never seen.
`resolve` turns the imports of every scanned file into edges between repository files, `component` names
the part of the code a file belongs to, and `level0` reads deployables, data stores, external services,
entry points and test coverage from build and deploy files. Nothing here reads the disk or runs a process:
the caller hands in the texts.

The resolution is approximate in known ways, listed on each resolver below. The kinds are:
"internal" when the import names a file in the repository, "external" when it clearly names something
outside (the standard library, a third-party package, `System.*`), and "unresolved" when it looks internal
but no file was found.
"""
from __future__ import annotations

import ast
import fnmatch
import json
import posixpath
import re
import sys
from dataclasses import dataclass

from .measure import blank

LANG_EXT: dict[str, str] = {
    ".py": "python",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
    ".js": "typescript", ".jsx": "typescript", ".mjs": "typescript", ".cjs": "typescript",
    ".cs": "csharp",
    ".go": "go",
}

BUILD_GLOBS: tuple[str, ...] = (
    # A pattern without a slash is matched against the base name, one with a slash against the whole
    # repository-relative path (fnmatch's `*` crosses slashes). `is_build_file` applies exactly this.
    "tsconfig*.json", "jsconfig*.json", "package.json",
    "go.mod",
    "*.csproj", "Directory.Build.props",
    "pyproject.toml", "setup.cfg",
    "Dockerfile", "Dockerfile.*", "*.Dockerfile", "docker-compose*.yml", "docker-compose*.yaml",
    "compose.yml", "compose.yaml",
    "appsettings*.json", ".env.example", ".env.sample",
    "*k8s/*.yaml", "*k8s/*.yml", "*kubernetes/*.yaml", "*kubernetes/*.yml", "*manifests/*.yaml", "*manifests/*.yml",
)

TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "testing", "e2e"}
TEST_DIR_SUFFIXES = (".Tests", ".Test", ".UnitTests", ".IntegrationTests", ".Specs")
TS_EXTS = (".ts", ".tsx", ".d.ts", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
CS_EXTERNAL_ROOTS = {"System", "Microsoft", "Windows", "Newtonsoft", "Xunit", "NUnit", "Moq", "FluentAssertions",
                     "AutoMapper", "MediatR", "Serilog", "Polly", "Dapper", "Npgsql", "StackExchange", "Grpc",
                     "Google", "Amazon", "Azure", "NSubstitute", "Bogus", "FluentValidation", "Castle", "Humanizer"}
DATA_STORE_IMAGES = {
    "postgres": "postgres", "postgis": "postgres", "mysql": "mysql", "mariadb": "mysql", "mongo": "mongodb",
    "redis": "redis", "valkey": "redis", "memcached": "memcached", "elasticsearch": "elasticsearch",
    "opensearch": "elasticsearch", "mssql": "sqlserver", "sqlserver": "sqlserver", "cassandra": "cassandra",
    "rabbitmq": "queue", "kafka": "queue", "nats": "queue", "minio": "object-store", "azurite": "object-store",
    "localstack": "object-store", "neo4j": "neo4j", "clickhouse": "clickhouse", "influxdb": "influxdb",
}
DATA_STORE_WORDS = {"DATABASE", "DB", "POSTGRES", "PG", "PGHOST", "MYSQL", "MONGO", "MONGODB", "REDIS", "SQL",
                    "ELASTIC", "ELASTICSEARCH", "RABBIT", "RABBITMQ", "AMQP", "KAFKA", "CACHE", "BUCKET"}
K8S_WORKLOADS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "Pod"}


@dataclass(frozen=True)
class Import:
    spec: str
    line: int
    names: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileFacts:
    path: str
    lang: str
    imports: tuple[Import, ...]
    namespaces: tuple[str, ...]
    types: int
    abstract_types: int
    is_test: bool


@dataclass(frozen=True)
class Edge:
    source: str
    target: str | None
    spec: str
    line: int
    kind: str


def is_build_file(path: str) -> bool:
    """Whether `path` matches BUILD_GLOBS the way the orchestrator should read them."""
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatchcase(path if "/" in glob else name, glob) for glob in BUILD_GLOBS)


def lang_of(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1]
    dot = name.rfind(".")
    return LANG_EXT.get(name[dot:].lower()) if dot > 0 else None


# ------------------------------------------------------------------ scan

def scan(path: str, text: str) -> FileFacts | None:
    """The facts of one source file, or None when its extension is not one of LANG_EXT."""
    lang = lang_of(path)
    if lang is None:
        return None
    if lang == "python":
        imports, types, abstract = _scan_python(text)
        namespaces: tuple[str, ...] = ()
    elif lang == "typescript":
        imports, types, abstract = _scan_ts(text)
        namespaces = ()
    elif lang == "csharp":
        imports, namespaces, types, abstract = _scan_cs(text)
    else:
        imports, namespaces, types, abstract = _scan_go(text)
    return FileFacts(path, lang, tuple(imports), tuple(namespaces), types, abstract, is_test(path))


def is_test(path: str) -> bool:
    """Test files by name (test_x.py, x_test.py, x.test.ts, x.spec.ts, x_test.go, XTests.cs) or by folder."""
    parts = path.split("/")
    name = parts[-1]
    for folder in parts[:-1]:
        if folder.lower() in TEST_DIRS or folder.endswith(TEST_DIR_SUFFIXES):
            return True
    stem = name.rsplit(".", 1)[0]
    if name.endswith(".py"):
        return stem.startswith("test_") or stem.endswith("_test") or stem == "conftest"
    if name.endswith(".go"):
        return stem.endswith("_test")
    if name.endswith(".cs"):
        return stem.endswith(("Tests", "Test", "Spec", "Specs"))
    return bool(re.search(r"\.(test|spec)\.[cm]?[jt]sx?$", name))


def _line_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _string_at(original: str, blanked: str, quote_pos: int) -> str | None:
    """The original contents of the string literal whose opening quote is at `quote_pos`."""
    quote = blanked[quote_pos]
    end = blanked.find(quote, quote_pos + 1)
    if end < 0:
        return None
    return original[quote_pos + 1:end]


# python

def _scan_python(text: str) -> tuple[list[Import], int, int]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return [], 0, 0
    imports: list[Import] = []
    types = abstract = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(Import(alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            spec = "." * node.level + (node.module or "")
            imports.append(Import(spec, node.lineno, tuple(alias.name for alias in node.names)))
        elif isinstance(node, ast.ClassDef):
            types += 1
            abstract += _py_abstract(node)
    imports.sort(key=lambda item: item.line)
    return imports, types, abstract


def _dotted(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _dotted(node.value)
    return ""


def _py_abstract(node: ast.ClassDef) -> bool:
    """ABC or Protocol base, ABCMeta metaclass, or an @abstractmethod member."""
    if any(_dotted(base) in {"ABC", "Protocol"} for base in node.bases):
        return True
    if any(kw.arg == "metaclass" and _dotted(kw.value) == "ABCMeta" for kw in node.keywords):
        return True
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(_dotted(dec) == "abstractmethod" for dec in item.decorator_list):
                return True
    return False


# typescript / javascript

TS_IMPORT = re.compile(
    r"(?<![\w$.])(?:from\s*|import\s*|import\s*\(\s*|require\s*\(\s*)(['\"])")
TS_TYPE = re.compile(r"(?<![\w$.])(abstract\s+class|class|interface|enum)\s+[A-Za-z_$]")


def _scan_ts(text: str) -> tuple[list[Import], int, int]:
    blanked = blank(text)
    imports = []
    for match in TS_IMPORT.finditer(blanked):
        spec = _string_at(text, blanked, match.start(1))
        if spec:
            imports.append(Import(spec, _line_at(text, match.start(1))))
    types = abstract = 0
    for match in TS_TYPE.finditer(blanked):
        types += 1
        if match.group(1) == "interface":
            abstract += _ts_contract(blanked, match.end())
        else:
            abstract += match.group(1) != "class" and match.group(1) != "enum"
    return imports, types, abstract


TS_OPEN, TS_CLOSE = "({[<", ")}]>"
TS_METHOD = re.compile(r"^(?:readonly\s+)?(?:[A-Za-z_$][\w$]*|\[\])\??\s*(?:<>)?\s*\(\)")
TS_CALL = re.compile(r"^(?:new\s*)?(?:<>)?\s*\(\)")
TS_FN_PROP = re.compile(r"^(?:readonly\s+)?(?:[A-Za-z_$][\w$]*|\[\])\??\s*:\s*(?:new\s*)?(?:<>)?\s*\(\)\s*=>")
TS_CONTINUES = ("|", "&", "=>", ":", "?", "=")


def _ts_contract(blanked: str, start: int) -> bool:
    """Whether the interface whose name starts just before `start` is a behaviour contract, not a data shape.

    A contract declares a method signature (`save(order: Order): void`), a call or construct signature, or has
    members that are all function-typed (`load: (id: string) => Order`). A props or data interface is mostly
    plain properties; callbacks among them (`onClose: () => void`) do not make it a contract, which is how
    React props carry behaviour. An empty interface, or one that only extends others, is not a contract.
    """
    body = _ts_interface_body(blanked, start)
    members = _ts_members(body) if body is not None else []
    if not members:
        return False
    if any(TS_METHOD.match(member) or TS_CALL.match(member) for member in members):
        return True
    return all(TS_FN_PROP.match(member) for member in members)


def _ts_interface_body(blanked: str, start: int) -> str | None:
    """The text between the braces of the interface body, skipping `<...>` type parameters in the header."""
    angle = 0
    pos = start
    while pos < len(blanked):
        char = blanked[pos]
        if char == "<":
            angle += 1
        elif char == ">" and blanked[pos - 1] != "=":
            angle -= 1
        elif char == "{" and angle <= 0:
            break
        elif char in ";" and angle <= 0:
            return None
        pos += 1
    else:
        return None
    depth = 0
    for end in range(pos, len(blanked)):
        if blanked[end] == "{":
            depth += 1
        elif blanked[end] == "}":
            depth -= 1
            if depth == 0:
                return blanked[pos + 1:end]
    return None


def _ts_members(body: str) -> list[str]:
    """The body's members, each with everything inside brackets dropped: `m(a: T): U` reads as `m(): U`.

    Members end at `;`, `,` or a line break at the top level; a line that starts or ends with a type operator
    (`|`, `&`, `=>`, `:`) continues the member before it.
    """
    flat: list[str] = []
    depth = 0
    for pos, char in enumerate(body):
        if char in TS_OPEN:
            if depth == 0:
                flat.append(char)
            depth += 1
        elif char in TS_CLOSE and not (char == ">" and pos and body[pos - 1] == "="):
            depth = max(depth - 1, 0)
            if depth == 0:
                flat.append(char)
        elif depth == 0:
            flat.append(char)
    members: list[str] = []
    for piece in re.split(r"[;,\n]", "".join(flat)):
        piece = piece.strip()
        if not piece:
            continue
        if members and (piece.startswith(TS_CONTINUES) or members[-1].endswith(TS_CONTINUES)):
            members[-1] += " " + piece
        else:
            members.append(piece)
    return members


# c#

CS_USING = re.compile(
    r"^[ \t]*(?:global\s+)?using\s+(?:static\s+)?(?:([A-Za-z_]\w*)\s*=\s*)?([A-Za-z_][\w.]*(?:<[^;]*>)?)\s*;",
    re.MULTILINE)
CS_NS = re.compile(r"\bnamespace\s+([A-Za-z_][\w.]*)\s*([;{])|[{}]")
CS_TYPE = re.compile(r"\b(class|struct|interface|record|enum)\s+(?=([A-Za-z_]\w*))")


def _scan_cs(text: str) -> tuple[list[Import], list[str], int, int]:
    blanked = blank(text)
    imports = []
    for match in CS_USING.finditer(blanked):
        spec = re.sub(r"<.*$", "", match.group(2))
        imports.append(Import(spec, _line_at(text, match.start(2))))
    namespaces: list[str] = []
    stack: list[tuple[str, int]] = []
    depth = 0
    for match in CS_NS.finditer(blanked):
        token = match.group(0)
        if match.group(1):
            full = f"{stack[-1][0]}.{match.group(1)}" if stack else match.group(1)
            if full not in namespaces:
                namespaces.append(full)
            if match.group(2) == "{":
                depth += 1
                stack.append((full, depth))
            else:
                stack.append((full, -1))
        elif token == "{":
            depth += 1
        else:
            if stack and stack[-1][1] == depth:
                stack.pop()
            depth -= 1
    types = abstract = 0
    for match in CS_TYPE.finditer(blanked):
        before = blanked[:match.start()].rstrip()
        if before.endswith((":", ",", "<")) or match.group(2) in {"class", "struct", "where"}:
            continue  # a generic constraint (`where T : class`) or the first word of `record struct`
        types += 1
        line_start = blanked.rfind("\n", 0, match.start()) + 1
        if match.group(1) == "interface" or re.search(r"\babstract\b", blanked[line_start:match.start()]):
            abstract += 1
    return imports, namespaces, types, abstract


# go

GO_PACKAGE = re.compile(r"^\s*package\s+([A-Za-z_]\w*)", re.MULTILINE)
GO_IMPORT = re.compile(r"\bimport\s*(\(|(?:[\w.]+\s+)?([\"`]))")
GO_GROUP_ITEM = re.compile(r"(?:^|[\s;])(?:[\w.]+\s+)?([\"`])")
GO_TYPE = re.compile(r"\btype\s+[A-Za-z_]\w*\s*(?:\[[^\]=]*\]\s*)?(struct|interface)\b")
GO_TYPE_GROUP = re.compile(r"\btype\s*\(")
GO_GROUP_TYPE = re.compile(r"^\s*[A-Za-z_]\w*\s*(?:\[[^\]=]*\]\s*)?(struct|interface)\b", re.MULTILINE)


def _scan_go(text: str) -> tuple[list[Import], list[str], int, int]:
    blanked = blank(text)
    package = GO_PACKAGE.search(blanked)
    imports = []
    for match in GO_IMPORT.finditer(blanked):
        if match.group(1) == "(":
            end = blanked.find(")", match.end())
            end = len(blanked) if end < 0 else end
            pos = match.end()
            while True:
                item = GO_GROUP_ITEM.search(blanked, pos, end)
                if not item:
                    break
                close = blanked.find(blanked[item.start(1)], item.start(1) + 1)
                if close < 0:
                    break
                if close > item.start(1) + 1:
                    imports.append(Import(text[item.start(1) + 1:close], _line_at(text, item.start(1))))
                pos = close + 1
        else:
            spec = _string_at(text, blanked, match.start(2))
            if spec:
                imports.append(Import(spec, _line_at(text, match.start(2))))
    kinds = [m.group(1) for m in GO_TYPE.finditer(blanked)]
    for group in GO_TYPE_GROUP.finditer(blanked):
        end = _matching_paren(blanked, group.end() - 1)
        kinds.extend(m.group(1) for m in GO_GROUP_TYPE.finditer(blanked, group.end(), end))
    return imports, [package.group(1)] if package else [], len(kinds), kinds.count("interface")


def _matching_paren(text: str, start: int) -> int:
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return len(text)


# ------------------------------------------------------------------ resolve

def resolve(files: list[FileFacts], build_texts: dict[str, str]) -> list[Edge]:
    """Edges for every import of every file, in file order then import order. See the per-language notes."""
    by_lang: dict[str, list[FileFacts]] = {}
    for item in files:
        by_lang.setdefault(item.lang, []).append(item)
    resolvers = {"python": _PyResolver, "typescript": _TsResolver, "csharp": _CsResolver, "go": _GoResolver}
    ready = {lang: resolvers[lang](group, build_texts) for lang, group in by_lang.items()}
    edges: list[Edge] = []
    for item in files:
        resolver = ready[item.lang]
        for imp in item.imports:
            edges.extend(resolver.edges(item, imp))
    return edges


def _dir(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else ""


def _join(*parts: str) -> str:
    joined = posixpath.normpath(posixpath.join(*[part for part in parts if part]) or ".")
    return "" if joined == "." else joined


def _under(path: str, root: str) -> bool:
    return not root or path.startswith(root + "/")


def _common(a: str, b: str) -> int:
    count = 0
    for x, y in zip(a.split("/"), b.split("/")):
        if x != y:
            break
        count += 1
    return count


def _nearest(source: str, candidates: list[str]) -> str:
    return sorted(candidates, key=lambda path: (-_common(source, path), path))[0]


class _PyResolver:
    """Python imports against module names under every package root.

    Package roots: the repository root, every folder holding pyproject.toml or setup.cfg, the folder their
    `where`/`package_dir` names (and their `src/`), every folder named `src`, and the parent of every
    top-most folder with `__init__.py`. Folders without `__init__.py` still count as packages (namespace
    packages). When a module name exists under several roots, the file sharing the longest path prefix with
    the importer wins. Relative imports are resolved by path. `from pkg import a` points at `pkg/a.py` when
    that is a module and at the package otherwise, one edge per distinct target. A standard-library name
    always counts as external, even if a local file shadows it. An absolute import is unresolved when its
    top-level name is an internal package or module but the full name is not, and external otherwise.
    Imports inside `if TYPE_CHECKING:` and `try/except ImportError` count like any other.
    """

    def __init__(self, files: list[FileFacts], build_texts: dict[str, str]):
        paths = sorted(item.path for item in files)
        self.files = set(paths)
        roots = {""}
        for path, text in build_texts.items():
            name = path.rsplit("/", 1)[-1]
            if name not in ("pyproject.toml", "setup.cfg"):
                continue
            base = _dir(path)
            roots.add(base)
            roots.add(_join(base, "src"))
            for where in re.findall(r"where\s*=\s*\[([^\]]*)\]", text):
                roots.update(_join(base, w) for w in re.findall(r"['\"]([^'\"]+)['\"]", where))
            for found in re.findall(r"package[-_]dir\s*=\s*\{[^}]*?['\"]{2}\s*=\s*['\"]([^'\"]+)['\"]", text):
                roots.add(_join(base, found))
            for found in re.findall(r"package_dir\s*=\s*\n?\s*=\s*(\S+)", text):
                roots.add(_join(base, found))
        for path in paths:
            parts = path.split("/")
            if "src" in parts[:-1]:
                roots.add("/".join(parts[:parts.index("src") + 1]))
            if parts[-1] == "__init__.py":
                folder = _dir(path)
                while folder and _join(_dir(folder), "__init__.py") in self.files:
                    folder = _dir(folder)
                roots.add(_dir(folder))
        self.modules: dict[str, list[str]] = {}
        for root in sorted(roots):
            for path in paths:
                if not _under(path, root):
                    continue
                rest = path[len(root) + 1:] if root else path
                parts = rest[:-3].split("/")
                if parts[-1] == "__init__":
                    parts = parts[:-1]
                if parts and all(part.isidentifier() for part in parts):
                    self.modules.setdefault(".".join(parts), []).append(path)
        self.tops = {name.split(".")[0] for name in self.modules}
        self.stdlib = set(getattr(sys, "stdlib_module_names", ())) | set(sys.builtin_module_names)

    def _module(self, source: str, name: str) -> str | None:
        found = self.modules.get(name)
        return _nearest(source, found) if found else None

    def _path(self, base: str) -> str | None:
        for candidate in (base + ".py", _join(base, "__init__.py")):
            if candidate in self.files:
                return candidate
        return None

    def edges(self, item: FileFacts, imp: Import) -> list[Edge]:
        spec = imp.spec
        if spec.startswith("."):
            level = len(spec) - len(spec.lstrip("."))
            base = _dir(item.path)
            for _ in range(level - 1):
                base = _dir(base)
            module = spec[level:]
            base = _join(base, *module.split(".")) if module else base
            targets = self._targets(imp, lambda sub: self._path(_join(base, sub)), self._path(base))
            return self._out(item, imp, targets, "unresolved")
        top = spec.split(".")[0]
        if top in self.stdlib:
            return [Edge(item.path, None, spec, imp.line, "external")]
        targets = self._targets(imp, lambda sub: self._module(item.path, f"{spec}.{sub}"),
                                self._module(item.path, spec))
        return self._out(item, imp, targets, "unresolved" if top in self.tops else "external")

    @staticmethod
    def _targets(imp: Import, submodule, package: str | None) -> list[str]:
        targets: list[str] = []
        for name in imp.names:
            found = submodule(name) if name != "*" else None
            found = found or package
            if found and found not in targets:
                targets.append(found)
        if not imp.names and package:
            targets.append(package)
        return targets

    @staticmethod
    def _out(item: FileFacts, imp: Import, targets: list[str], missing: str) -> list[Edge]:
        if not targets:
            return [Edge(item.path, None, imp.spec, imp.line, missing)]
        return [Edge(item.path, target, imp.spec, imp.line, "internal") for target in targets]


def strip_jsonc(text: str) -> str:
    """JSON with comments and trailing commas made plain JSON, as tsconfig allows."""
    out: list[str] = []
    i = 0
    size = len(text)
    while i < size:
        char = text[i]
        if char == '"':
            end = i + 1
            while end < size and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            out.append(text[i:end + 1])
            i = end + 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = size if end < 0 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = size if end < 0 else end + 2
        else:
            out.append(char)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def _load_json(text: str) -> dict:
    try:
        value = json.loads(strip_jsonc(text))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


class _TsResolver:
    """TypeScript and JavaScript specs against the scanned files.

    Relative specs resolve by path, trying the spec as written, with each of TS_EXTS appended, with a
    `.js`/`.jsx`/`.mjs`/`.cjs` suffix swapped for its TypeScript twin, and as a folder with `index.*`.
    Other specs go through the nearest tsconfig/jsconfig: `paths` patterns (one `*`, longest prefix first,
    each substitute in order), then `baseUrl`; then through workspace packages, matched by the `name` in
    each package.json other than the root one, resolving the rest of the spec below the package folder,
    or its `source`/`types`/`module`/`main`, `src/index.*` or `index.*`. A relative `extends` is followed
    one level for `compilerOptions`; an `extends` naming an npm package is ignored. A spec that matched an
    alias or a workspace package but no file is unresolved, a relative spec with no file is unresolved,
    and every other bare spec (an npm package, `node:fs`) is external. A package.json `exports` map is
    not read.
    """

    def __init__(self, files: list[FileFacts], build_texts: dict[str, str]):
        self.files = {item.path for item in files}
        self.configs: dict[str, dict] = {}
        for path in sorted(build_texts):
            name = path.rsplit("/", 1)[-1]
            if fnmatch.fnmatchcase(name, "tsconfig*.json") or fnmatch.fnmatchcase(name, "jsconfig*.json"):
                folder = _dir(path)
                if folder in self.configs and name not in ("tsconfig.json", "jsconfig.json"):
                    continue
                options = self._options(path, build_texts)
                if folder not in self.configs or name in ("tsconfig.json", "jsconfig.json"):
                    self.configs[folder] = options
        self.packages: dict[str, tuple[str, dict]] = {}
        for path in sorted(build_texts):
            if path.rsplit("/", 1)[-1] == "package.json" and "/" in path:
                data = _load_json(build_texts[path])
                if isinstance(data.get("name"), str):
                    self.packages[data["name"]] = (_dir(path), data)

    @staticmethod
    def _options(path: str, build_texts: dict[str, str]) -> dict:
        data = _load_json(build_texts[path])
        options = dict(data.get("compilerOptions") or {})
        folder = _dir(path)
        base_dir = folder
        parent = data.get("extends")
        if isinstance(parent, str) and parent.startswith("."):
            parent_path = _join(folder, parent if parent.endswith(".json") else parent + ".json")
            if parent_path in build_texts:
                inherited = dict(_load_json(build_texts[parent_path]).get("compilerOptions") or {})
                parent_dir = _dir(parent_path)
                if "baseUrl" in inherited and "baseUrl" not in options:
                    inherited["baseUrl"] = _join(parent_dir, inherited["baseUrl"])
                    inherited["_abs"] = True
                if "paths" in inherited and "paths" not in options and "baseUrl" not in inherited:
                    inherited["_paths_dir"] = parent_dir
                inherited.update(options)
                options = inherited
        if "baseUrl" in options and not options.pop("_abs", False):
            options["baseUrl"] = _join(base_dir, options["baseUrl"])
        options.setdefault("_paths_dir", options.get("baseUrl", base_dir))
        return options

    def _config_for(self, path: str) -> dict:
        folder = _dir(path)
        while True:
            if folder in self.configs:
                return self.configs[folder]
            if not folder:
                return {}
            folder = _dir(folder)

    def _file(self, base: str) -> str | None:
        candidates = [base] + [base + ext for ext in TS_EXTS]
        stem, dot, ext = base.rpartition(".")
        twins = {"js": ("ts", "tsx"), "jsx": ("tsx",), "mjs": ("mts",), "cjs": ("cts",)}
        if dot and ext in twins:
            candidates += [f"{stem}.{twin}" for twin in twins[ext]]
        candidates += [_join(base, "index" + ext) for ext in TS_EXTS]
        return next((candidate for candidate in candidates if candidate in self.files), None)

    def edges(self, item: FileFacts, imp: Import) -> list[Edge]:
        spec = imp.spec
        target, looks_internal = self._resolve(item.path, spec)
        if target:
            kind = "internal"
        else:
            kind = "unresolved" if looks_internal else "external"
        return [Edge(item.path, target, spec, imp.line, kind)]

    def _resolve(self, source: str, spec: str) -> tuple[str | None, bool]:
        if spec.startswith(".") or spec.startswith("/"):
            base = _join(_dir(source), spec) if spec.startswith(".") else spec.lstrip("/")
            return self._file(base), True
        options = self._config_for(source)
        paths = options.get("paths") or {}
        matched = False
        for pattern in sorted(paths, key=lambda key: (-len(key.split("*")[0]), key)):
            prefix, star, suffix = pattern.partition("*")
            if star:
                if not (spec.startswith(prefix) and spec.endswith(suffix) and len(spec) >= len(prefix) + len(suffix)):
                    continue
                middle = spec[len(prefix):len(spec) - len(suffix)]
            elif spec != pattern:
                continue
            else:
                middle = ""
            matched = True
            for substitute in paths[pattern] or []:
                found = self._file(_join(options["_paths_dir"], substitute.replace("*", middle)))
                if found:
                    return found, True
            break
        if matched:
            return None, True
        if "baseUrl" in options:
            found = self._file(_join(options["baseUrl"], spec))
            if found:
                return found, True
        for name in sorted(self.packages, key=len, reverse=True):
            if spec != name and not spec.startswith(name + "/"):
                continue
            folder, data = self.packages[name]
            rest = spec[len(name) + 1:]
            if rest:
                return self._file(_join(folder, rest)) or self._file(_join(folder, "src", rest)), True
            for key in ("source", "types", "module", "main"):
                if isinstance(data.get(key), str):
                    found = self._file(_join(folder, data[key]))
                    if found:
                        return found, True
            return self._file(_join(folder, "src", "index")) or self._file(_join(folder, "index")), True
        return None, False


class _GoResolver:
    """Go import paths against the module path of every go.mod.

    The go.mod with the longest module path that prefixes the spec wins; the rest of the spec is a folder
    below that go.mod. A Go import names a package, which is a folder, so the edge points at one
    representative file: the first non-test `.go` file in that folder by name. A spec under a module with
    no such folder is unresolved; every other spec (the standard library, third-party modules) is external.
    `replace` directives and vendored modules are not read.
    """

    def __init__(self, files: list[FileFacts], build_texts: dict[str, str]):
        self.modules: list[tuple[str, str]] = []
        for path, text in build_texts.items():
            if path.rsplit("/", 1)[-1] == "go.mod":
                found = re.search(r"^\s*module\s+(\S+)", text, re.MULTILINE)
                if found:
                    self.modules.append((found.group(1).strip('"'), _dir(path)))
        self.modules.sort(key=lambda pair: (-len(pair[0]), pair[0]))
        self.by_dir: dict[str, list[str]] = {}
        for item in sorted(files, key=lambda f: (f.is_test, f.path)):
            self.by_dir.setdefault(_dir(item.path), []).append(item.path)

    def edges(self, item: FileFacts, imp: Import) -> list[Edge]:
        for module, folder in self.modules:
            if imp.spec == module or imp.spec.startswith(module + "/"):
                target_dir = _join(folder, imp.spec[len(module) + 1:])
                found = self.by_dir.get(target_dir)
                if found:
                    return [Edge(item.path, found[0], imp.spec, imp.line, "internal")]
                return [Edge(item.path, None, imp.spec, imp.line, "unresolved")]
        return [Edge(item.path, None, imp.spec, imp.line, "external")]


class _CsResolver:
    """C# `using` directives against the namespaces the scanned files declare.

    A `using static`, or an alias naming a type, is shortened one segment at a time until a declared
    namespace matches. The files that may be reached are those of the importer's own project (the nearest
    *.csproj above it) and of the projects it references through ProjectReference, transitively; when no
    such file declares the namespace, every file is considered, and when no csproj is known, every file is.
    One edge is made per distinct project reached, pointing at the first file by path in that project that
    declares the namespace. A namespace spread over several folders of one project is therefore one edge.
    Not seen at all: references to types in the importer's own or an enclosing namespace (they need no
    `using`), fully qualified names in code, and the reach of a `global using` beyond the file declaring it.
    A namespace that is only a prefix of declared ones (`using MyApp;` when only `MyApp.Domain` is declared)
    is unresolved, a namespace whose first segment is a known framework root (System, Microsoft, ...) or
    matches no declared namespace's first segment is external.
    """

    def __init__(self, files: list[FileFacts], build_texts: dict[str, str]):
        self.projects = sorted(_dir(path) for path in build_texts if path.endswith(".csproj"))
        refs: dict[str, set[str]] = {}
        for path, text in build_texts.items():
            if path.endswith(".csproj"):
                folder = _dir(path)
                for include in re.findall(r"<ProjectReference\s+Include\s*=\s*\"([^\"]+)\"", text):
                    refs.setdefault(folder, set()).add(_dir(_join(folder, include.replace("\\", "/"))))
        self.reach: dict[str, set[str]] = {}
        for project in self.projects:
            seen = {project}
            todo = [project]
            while todo:
                for nxt in refs.get(todo.pop(), ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        todo.append(nxt)
            self.reach[project] = seen
        self.declared: dict[str, list[str]] = {}
        for item in sorted(files, key=lambda f: f.path):
            for namespace in item.namespaces:
                self.declared.setdefault(namespace, []).append(item.path)
        self.tops = {name.split(".")[0] for name in self.declared}

    def project_of(self, path: str) -> str | None:
        best = None
        for project in self.projects:
            if _under(path, project) and (best is None or len(project) > len(best)):
                best = project
        return best

    def edges(self, item: FileFacts, imp: Import) -> list[Edge]:
        name = imp.spec
        while name and name not in self.declared:
            name = name.rpartition(".")[0]
        if not name:
            top = imp.spec.split(".")[0]
            looks_internal = top in self.tops and top not in CS_EXTERNAL_ROOTS
            return [Edge(item.path, None, imp.spec, imp.line, "unresolved" if looks_internal else "external")]
        candidates = self.declared[name]
        own = self.project_of(item.path)
        if own is not None:
            allowed = [path for path in candidates if self.project_of(path) in self.reach[own]]
            candidates = allowed or candidates
        targets: dict[str | None, str] = {}
        for path in candidates:
            targets.setdefault(self.project_of(path), path)
        return [Edge(item.path, target, imp.spec, imp.line, "internal") for target in sorted(targets.values())]


# ------------------------------------------------------------------ components

TRIVIAL_FILES = {"__init__.py", "main.go"} | {"index" + ext for ext in TS_EXTS}
SPLIT_SHARE = 0.7   # the [survey] split_share default; see `split_roots`


def component(path: str, roots: dict[str, str] | None = None, depth: int = 1) -> str:
    """The component a file belongs to: the first `depth` folders below its source root.

    `roots` maps a source-root folder (repository-relative, "" for the repository root) to a label that is
    put first in the name ("" for none); the longest root containing the file wins. A file directly in a
    root with no label is its own component, named by its file name without extension. Without `roots`,
    the source root is the folder up to and including the first `src` or `lib` segment, or the repository
    root. `source_roots` builds a better mapping from the scanned files and build files.

    A label ending in "/" is a prefix that does not count toward `depth`: `source_roots` gives one to a root
    it has split. When one top-level folder F holds at least the split share of an unlabelled source root's
    production files (trivial files directly in the root, TRIVIAL_FILES: `__init__.py`, `index.*`, `main.go`,
    not counted; see `split_roots`), components are taken one level below F while its siblings stay whole:
    `lib/crossroads/facts.py` is `crossroads/facts` rather than `crossroads`, and `src/shop/domain/order.py`
    is `shop/domain`. A file directly in F is named F/<stem>, a trivial one just F. A depth above 1 still adds
    levels below that. Labelled roots (a C# project, a Go module, a workspace package) are never split: their
    label already names one unit, and a repository that wants them cut finer sets `component_depth` to 2.
    """
    parts = path.split("/")
    if roots is None:
        cut = next((index + 1 for index, part in enumerate(parts[:-1]) if part in ("src", "lib")), 0)
        root, label = "/".join(parts[:cut]), ""
    else:
        candidates = [root for root in roots if _under(path, root)]
        root = max(candidates, key=len) if candidates else ""
        label = roots.get(root, "") if candidates else ""
    rest = (path[len(root) + 1:] if root else path).split("/")
    if label.endswith("/"):
        prefix = label[:-1]
        if len(rest) > 1:
            below = rest[:-1]
        else:
            below = [] if rest[-1] in TRIVIAL_FILES else [rest[-1].split(".")[0]]
        return "/".join([prefix] + below[:max(depth, 1)])
    names = ([label] if label else []) + rest[:-1]
    if not names:
        names = [rest[-1].split(".")[0]]
    return "/".join(names[:max(depth, 1)])


def split_roots(roots: dict[str, str], paths: list[str], share: float = SPLIT_SHARE) -> dict[str, str]:
    """`roots` with every unlabelled root whose production files mostly sit in one top-level folder split one level down.

    `paths` are the production source files. A folder F under an unlabelled root R is dominant when it holds at
    least `share` of R's non-trivial production files (TRIVIAL_FILES directly in R are not counted; files beside F
    and in sibling folders are). With `share` above one half at most one folder can qualify. The split root R/F
    is added with the label "F/" (see `component`); R itself stays, so sibling folders and loose files keep their
    names. A folder that already is a root is not split again. `share` 1.0 is the old rule: split only when
    nothing but trivial files sits beside F.
    """
    out = dict(roots)
    counts: dict[str, dict[str, int]] = {}
    totals: dict[str, int] = {}
    for path in sorted(paths):
        candidates = [root for root in roots if _under(path, root)]
        if not candidates:
            continue
        root = max(candidates, key=len)
        if roots[root]:
            continue
        rest = (path[len(root) + 1:] if root else path).split("/")
        if len(rest) == 1 and rest[0] in TRIVIAL_FILES:
            continue
        totals[root] = totals.get(root, 0) + 1
        if len(rest) > 1:
            folders = counts.setdefault(root, {})
            folders[rest[0]] = folders.get(rest[0], 0) + 1
    for root, folders in sorted(counts.items()):
        for folder, count in sorted(folders.items()):
            if count / totals[root] >= share:
                split = _join(root, folder)
                if split not in roots:
                    out[split] = folder + "/"
    return out


def source_roots(files: list[FileFacts], build_texts: dict[str, str], share: float = SPLIT_SHARE) -> dict[str, str]:
    """Source roots for `component`, derived from the build files and the scanned files.

    Python package roots (see `_PyResolver`) with no label; each *.csproj folder labelled with the project
    name; each go.mod folder labelled with the last segment of its module path, with its `internal/` and
    `pkg/` folders as unlabelled roots; each non-root package.json folder labelled with its package name, and
    `src/` under any package.json folder as a root (labelled like its package). Finally `split_roots` splits
    every unlabelled root where one top-level folder holds at least `share` of the production files.
    """
    roots: dict[str, str] = {"": ""}
    python = [item for item in files if item.lang == "python"]
    if python:
        resolver = _PyResolver(python, build_texts)
        used = {path for paths in resolver.modules.values() for path in paths}
        for path in used:
            for root in _py_roots_of(path, resolver):
                roots.setdefault(root, "")
    for path, text in sorted(build_texts.items()):
        name = path.rsplit("/", 1)[-1]
        folder = _dir(path)
        if name.endswith(".csproj"):
            roots[folder] = name[:-len(".csproj")]
        elif name == "go.mod":
            found = re.search(r"^\s*module\s+(\S+)", text, re.MULTILINE)
            if found:
                roots[folder] = found.group(1).strip('"').rsplit("/", 1)[-1]
                roots[_join(folder, "internal")] = ""
                roots[_join(folder, "pkg")] = ""
        elif name == "package.json":
            label = _load_json(text).get("name", "") if folder else ""
            label = label if isinstance(label, str) else ""
            if folder:
                roots[folder] = label
            roots[_join(folder, "src")] = label
    return split_roots(roots, [item.path for item in files if not item.is_test], share)


def _py_roots_of(path: str, resolver: _PyResolver) -> list[str]:
    folder = _dir(path)
    if path.endswith("/__init__.py") or path == "__init__.py":
        while folder and _join(_dir(folder), "__init__.py") in resolver.files:
            folder = _dir(folder)
        return [_dir(folder)] if folder else []
    parts = path.split("/")
    if "src" in parts[:-1]:
        return ["/".join(parts[:parts.index("src") + 1])]
    return []


# ------------------------------------------------------------------ level 0

def level0(paths: list[str], build_texts: dict[str, str], files: list[FileFacts],
           roots: dict[str, str] | None = None, depth: int = 1) -> dict:
    """Deployables, data stores, external services, entry points and which components have tests.

    Read from *.csproj (Web SDK or OutputType Exe), package.json (`bin`, `main`, a `start` script),
    go.mod plus `package main` folders, pyproject.toml (`[project.scripts]`), Dockerfiles (CMD/ENTRYPOINT),
    docker-compose services (images matched against well-known data stores), Kubernetes workloads,
    appsettings*.json (`ConnectionStrings`, http(s) URLs) and .env.example (variable names). YAML is read
    line by line, not parsed. A component counts as tested when a test file lives in it or a test file
    has an internal edge into it; `roots` and `depth` are passed to `component`.
    """
    out: dict = {"deployables": [], "data_stores": [], "external_services": [], "entry_points": [], "tested": {}}
    for path in sorted(build_texts):
        text = build_texts[path]
        name = path.rsplit("/", 1)[-1]
        if name.endswith(".csproj"):
            _csproj(path, text, out)
        elif name == "package.json":
            _package_json(path, text, out)
        elif name == "go.mod":
            found = re.search(r"^\s*module\s+(\S+)", text, re.MULTILINE)
            if found:
                out["deployables"].append({"name": found.group(1), "kind": "go-module", "evidence": f"{path}:{_line_at(text, found.start(1))}"})
        elif name == "pyproject.toml":
            _pyproject(path, text, out)
        elif fnmatch.fnmatchcase(name, "Dockerfile*") or name.endswith(".Dockerfile"):
            _dockerfile(path, text, out)
        elif fnmatch.fnmatchcase(name, "docker-compose*.y*ml") or name in ("compose.yml", "compose.yaml"):
            _compose(path, text, out)
        elif fnmatch.fnmatchcase(name, "appsettings*.json"):
            _appsettings(path, text, out)
        elif name in (".env.example", ".env.sample"):
            _env(path, text, out)
        elif name.endswith((".yaml", ".yml")):
            _k8s(path, text, out)
    for item in sorted(files, key=lambda f: f.path):
        if item.lang == "go" and item.namespaces == ("main",) and not item.is_test:
            folder = _dir(item.path) or "."
            if not any(entry["name"] == folder and entry["kind"] == "go-main" for entry in out["entry_points"]):
                out["entry_points"].append({"name": folder, "kind": "go-main", "evidence": item.path})
        elif item.lang == "python" and item.path.rsplit("/", 1)[-1] == "__main__.py":
            out["entry_points"].append({"name": _dir(item.path) or ".", "kind": "python-main", "evidence": item.path})
        elif item.lang == "csharp" and item.path.rsplit("/", 1)[-1] == "Program.cs":
            out["entry_points"].append({"name": _dir(item.path) or ".", "kind": "dotnet-program", "evidence": item.path})
    tested = {component(item.path, roots, depth): False for item in files if not item.is_test}
    tests = [item for item in files if item.is_test]
    for item in tests:
        own = component(item.path, roots, depth)
        if own in tested:
            tested[own] = True
    for edge in resolve(files, build_texts):
        if edge.kind == "internal" and edge.target and is_test(edge.source):
            target = component(edge.target, roots, depth)
            if target in tested:
                tested[target] = True
    out["tested"] = dict(sorted(tested.items()))
    for key in ("deployables", "data_stores", "external_services", "entry_points"):
        out[key].sort(key=lambda entry: (entry["evidence"], entry["name"], entry["kind"]))
    return out


def _csproj(path: str, text: str, out: dict) -> None:
    name = path.rsplit("/", 1)[-1][:-len(".csproj")]
    sdk = re.search(r"<Project\s+Sdk\s*=\s*\"([^\"]+)\"", text)
    exe = re.search(r"<OutputType>\s*(\w+)\s*</OutputType>", text)
    if sdk and sdk.group(1).startswith("Microsoft.NET.Sdk.Web"):
        kind = "dotnet-web"
    elif exe and exe.group(1).lower() in ("exe", "winexe"):
        kind = "dotnet-exe"
    elif re.search(r"<IsTestProject>\s*true", text, re.IGNORECASE) or re.search(r"Microsoft\.NET\.Test\.Sdk", text):
        kind = "dotnet-test"
    else:
        kind = "dotnet-library"
    out["deployables"].append({"name": name, "kind": kind, "evidence": f"{path}:1"})


def _package_json(path: str, text: str, out: dict) -> None:
    data = _load_json(text)
    name = data.get("name") if isinstance(data.get("name"), str) else (_dir(path) or ".")
    scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
    runnable = bool(data.get("bin")) or "start" in scripts
    out["deployables"].append({"name": name, "kind": "node-app" if runnable else "node-package", "evidence": f"{path}:1"})
    bins = data.get("bin")
    if isinstance(bins, str):
        bins = {name: bins}
    for key, value in sorted((bins or {}).items()):
        out["entry_points"].append({"name": key, "kind": "node-bin", "evidence": f"{path}:1", "target": value})
    if isinstance(data.get("main"), str):
        out["entry_points"].append({"name": name, "kind": "node-main", "evidence": f"{path}:1", "target": data["main"]})
    if isinstance(scripts.get("start"), str):
        out["entry_points"].append({"name": f"{name}:start", "kind": "node-start", "evidence": f"{path}:1",
                                    "target": scripts["start"]})


def _pyproject(path: str, text: str, out: dict) -> None:
    found = re.search(r"^\[project\][^\[]*?^name\s*=\s*['\"]([^'\"]+)['\"]", text, re.MULTILINE | re.DOTALL)
    out["deployables"].append({"name": found.group(1) if found else (_dir(path) or "."), "kind": "python-project",
                               "evidence": f"{path}:1"})
    section = re.search(r"^\[(?:project\.scripts|tool\.poetry\.scripts)\]\s*$(.*?)(?=^\[|\Z)", text, re.MULTILINE | re.DOTALL)
    if section:
        for match in re.finditer(r"^\s*['\"]?([\w.-]+)['\"]?\s*=\s*['\"]([^'\"]+)['\"]", section.group(1), re.MULTILINE):
            line = _line_at(text, section.start(1) + match.start(1))
            out["entry_points"].append({"name": match.group(1), "kind": "python-script", "evidence": f"{path}:{line}",
                                        "target": match.group(2)})


def _dockerfile(path: str, text: str, out: dict) -> None:
    name = _dir(path) or "."
    out["deployables"].append({"name": name, "kind": "container", "evidence": f"{path}:1"})
    for index, line in enumerate(text.splitlines(), 1):
        found = re.match(r"\s*(CMD|ENTRYPOINT)\s+(.+)", line, re.IGNORECASE)
        if found:
            out["entry_points"].append({"name": name, "kind": f"docker-{found.group(1).lower()}",
                                        "evidence": f"{path}:{index}", "target": found.group(2).strip()})


def _image_store(image: str) -> str | None:
    base = image.split("@")[0].rsplit("/", 1)[-1].split(":")[0].lower()
    for key, kind in DATA_STORE_IMAGES.items():
        if key in base:
            return kind
    return None


def _compose(path: str, text: str, out: dict) -> None:
    lines = text.splitlines()
    in_services = False
    service_indent = None
    current = None
    found: dict[str, dict] = {}
    for index, raw in enumerate(lines, 1):
        line = raw.split(" #", 1)[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if indent == 0:
            in_services = line.startswith("services:")
            service_indent = None
            continue
        if not in_services:
            continue
        if service_indent is None:
            service_indent = indent
        if indent == service_indent and line.strip().endswith(":"):
            current = line.strip()[:-1].strip("'\"")
            found[current] = {"line": index, "image": None, "build": False}
        elif current and indent > service_indent:
            key = line.strip()
            if key.startswith("image:"):
                found[current]["image"] = key[len("image:"):].strip().strip("'\"")
            elif key.startswith("build:"):
                found[current]["build"] = True
    for service, info in found.items():
        evidence = f"{path}:{info['line']}"
        store = _image_store(info["image"]) if info["image"] else None
        if store and not info["build"]:
            out["data_stores"].append({"name": service, "kind": store, "evidence": evidence, "image": info["image"]})
        else:
            entry = {"name": service, "kind": "compose-service", "evidence": evidence}
            if info["image"]:
                entry["image"] = info["image"]
            out["deployables"].append(entry)


def _k8s(path: str, text: str, out: dict) -> None:
    starts = [0] + [m.end() for m in re.finditer(r"^---[^\n]*$", text, re.MULTILINE)]
    ends = [m.start() for m in re.finditer(r"^---[^\n]*$", text, re.MULTILINE)] + [len(text)]
    for offset, end in zip(starts, ends):
        document = text[offset:end]
        kind = re.search(r"^kind:\s*(\w+)", document, re.MULTILINE)
        name = re.search(r"^metadata:\s*\n(?:\s+.*\n)*?\s+name:\s*['\"]?([\w.-]+)", document, re.MULTILINE)
        if kind and name:
            line = _line_at(text, offset + kind.start())
            if kind.group(1) in K8S_WORKLOADS:
                out["deployables"].append({"name": name.group(1), "kind": f"k8s-{kind.group(1)}", "evidence": f"{path}:{line}"})


def _appsettings(path: str, text: str, out: dict) -> None:
    data = _load_json(text)

    def line_of(needle: str) -> int:
        pos = text.find(f'"{needle}"')
        return _line_at(text, pos) if pos >= 0 else 1

    strings = data.get("ConnectionStrings")
    if isinstance(strings, dict):
        for key in sorted(strings):
            out["data_stores"].append({"name": key, "kind": "connection-string", "evidence": f"{path}:{line_of(key)}"})

    def walk(node, trail: list[str]) -> None:
        if isinstance(node, dict):
            for key in sorted(node):
                if trail == [] and key == "ConnectionStrings":
                    continue
                walk(node[key], trail + [key])
        elif isinstance(node, str) and re.match(r"https?://", node) and trail:
            out["external_services"].append({"name": ":".join(trail), "kind": "url", "evidence": f"{path}:{line_of(trail[-1])}",
                                             "url": node})

    walk(data, [])


def _env(path: str, text: str, out: dict) -> None:
    for index, line in enumerate(text.splitlines(), 1):
        found = re.match(r"\s*(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=\s*(.*)", line)
        if not found:
            continue
        key, value = found.group(1), found.group(2).strip().strip("'\"")
        if DATA_STORE_WORDS & set(key.split("_")) or re.match(r"(postgres|mysql|mongodb|redis|amqp)", value):
            out["data_stores"].append({"name": key, "kind": "env", "evidence": f"{path}:{index}"})
        elif key.endswith(("_URL", "_URI", "_ENDPOINT", "_HOST", "_API_KEY")) or re.match(r"https?://", value):
            out["external_services"].append({"name": key, "kind": "env", "evidence": f"{path}:{index}"})
