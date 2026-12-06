"""Survey facts: imports, namespaces and types per file, resolution to edges, components and level 0."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from crossroads import facts  # noqa: E402
from crossroads.facts import Edge, Import  # noqa: E402

REPOS = ROOT / "tests" / "fixtures" / "repos"


def load(name: str):
    """Scan one fixture repository the way the survey does: every path, build texts, scanned files."""
    base = REPOS / name
    paths, texts, files = [], {}, []
    for folder, _, names in os.walk(base):
        for file_name in names:
            full = Path(folder) / file_name
            rel = full.relative_to(base).as_posix()
            text = full.read_text(encoding="utf-8")
            paths.append(rel)
            if facts.is_build_file(rel):
                texts[rel] = text
            found = facts.scan(rel, text)
            if found:
                files.append(found)
    files.sort(key=lambda item: item.path)
    return sorted(paths), texts, files


def edge_set(files, texts):
    return {(e.source, e.target, e.spec, e.kind) for e in facts.resolve(files, texts)}


class ScanTests(unittest.TestCase):
    def test_unsupported_extension_and_broken_python(self):
        self.assertIsNone(facts.scan("README.md", "# hi"))
        broken = facts.scan("a/b.py", "def (:\n")
        self.assertEqual((broken.imports, broken.types), ((), 0))

    def test_python_imports_relative_and_names(self):
        text = "import os.path, json\nfrom . import a, b\nfrom ..pkg.mod import X as Y\nfrom __future__ import annotations\n"
        found = facts.scan("p/q/m.py", text)
        self.assertEqual(found.imports, (
            Import("os.path", 1), Import("json", 1), Import(".", 2, ("a", "b")),
            Import("..pkg.mod", 3, ("X",)), Import("__future__", 4, ("annotations",))))

    def test_python_abstract_types(self):
        text = ("from abc import ABC, ABCMeta, abstractmethod\nimport typing\n"
                "class A(ABC): pass\nclass P(typing.Protocol): pass\nclass M(metaclass=ABCMeta): pass\n"
                "class D:\n    @abstractmethod\n    def f(self): ...\nclass C: pass\n")
        found = facts.scan("m.py", text)
        self.assertEqual((found.types, found.abstract_types), (5, 4))

    def test_typescript_forms_and_blanked_text(self):
        text = ("import a from './a';\nimport {\n  b,\n} from \"./b\";\nimport './side';\nexport * from './c';\n"
                "export { d } from './d';\nconst e = require('e');\nconst f = await import('./f');\n"
                "// import g from './g';\nconst s = \"import h from './h'\";\n/* require('i') */\nArray.from('xyz');\n")
        found = facts.scan("src/x.tsx", text)
        self.assertEqual([(i.spec, i.line) for i in found.imports],
                         [("./a", 1), ("./b", 4), ("./side", 5), ("./c", 6), ("./d", 7), ("e", 8), ("./f", 9)])

    def test_typescript_types(self):
        text = "export interface I {}\nabstract class A {}\nclass B {}\nenum E { X }\ntype T = string;\n"
        found = facts.scan("x.ts", text)
        self.assertEqual((found.types, found.abstract_types), (4, 1))

    def test_typescript_props_interfaces_are_not_abstract(self):
        shapes = ("export interface Props { title: string; onClose: () => void; items?: Array<{ id: string }> }\n"
                  "interface Child extends Props {}\n"
                  "interface Row {\n  kind:\n    | 'a'\n    | 'b'\n  onPick: (\n    id: string,\n  ) => void\n}\n")
        found = facts.scan("src/Modal.tsx", shapes)
        self.assertEqual((found.types, found.abstract_types), (3, 0))
        contracts = ("interface Repo<T extends { id: string } = {}> {\n  get(id: string): Promise<T>\n  save(item: T): void\n}\n"
                     "interface Loader { load: (id: string) => Order; readonly clear: () => void }\n"
                     "interface Fn { (x: number): string }\ninterface Ctor { new (x: number): Foo }\n"
                     "interface Opt { title: string; render?(): string }\n")
        found = facts.scan("src/ports.ts", contracts)
        self.assertEqual((found.types, found.abstract_types), (5, 5))

    def test_csharp_usings_and_namespaces(self):
        text = ("global using System.Linq;\nusing static Acme.Math.Ops;\nusing L = System.Collections.Generic.List<int>;\n"
                "using Acme.Core;\n// using Acme.Hidden;\nnamespace Acme.App\n{\n  namespace Inner { class X {} }\n"
                "  class Y { void F() { using (var s = Open()) { } using var t = Open(); } }\n}\n")
        found = facts.scan("App/X.cs", text)
        self.assertEqual([(i.spec, i.line) for i in found.imports],
                         [("System.Linq", 1), ("Acme.Math.Ops", 2), ("System.Collections.Generic.List", 3), ("Acme.Core", 4)])
        self.assertEqual(found.namespaces, ("Acme.App", "Acme.App.Inner"))
        self.assertEqual(facts.scan("Y.cs", "namespace A.B;\nclass Z {}\n").namespaces, ("A.B",))

    def test_csharp_types_skip_constraints(self):
        text = ("public interface I {}\npublic abstract class A {}\npublic sealed record R(int X);\n"
                "public record struct P(int X);\npublic class G<T> where T : class, new() {}\n"
                "class H<T> where T : struct\n{}\nenum E { A }\n")
        found = facts.scan("T.cs", text)
        self.assertEqual((found.types, found.abstract_types), (7, 2))

    def test_go_imports_package_and_types(self):
        text = ('// import "fake"\npackage store\n\nimport "fmt"\nimport x "a.b/c"\nimport (\n\t"os"\n\t_ "embed"\n'
                '\ty "a.b/d" // "comment"\n\t. "a.b/e"\n)\n\ntype S struct{}\ntype I interface{}\ntype N int\n'
                'type A = S\ntype G[T any] struct{ v T }\ntype (\n\tP struct{}\n\tQ interface{ M() }\n)\n')
        found = facts.scan("store/s.go", text)
        self.assertEqual(found.namespaces, ("store",))
        self.assertEqual([(i.spec, i.line) for i in found.imports],
                         [("fmt", 4), ("a.b/c", 5), ("os", 7), ("embed", 8), ("a.b/d", 9), ("a.b/e", 10)])
        self.assertEqual((found.types, found.abstract_types), (5, 2))

    def test_test_files(self):
        for path in ("tests/x.py", "pkg/test_x.py", "pkg/x_test.py", "conftest.py", "src/a.test.ts", "src/a.spec.tsx",
                     "web/__tests__/a.ts", "pkg/a_test.go", "Shop.Tests/A.cs", "src/OrderTests.cs"):
            self.assertTrue(facts.is_test(path), path)
        for path in ("src/testing_utils.ts", "pkg/contest.py", "src/Order.cs", "pkg/a.go", "src/latest.ts"):
            self.assertFalse(facts.is_test(path), path)

    def test_build_globs(self):
        for path in ("tsconfig.json", "web/tsconfig.app.json", "go.mod", "src/A/A.csproj", "pyproject.toml",
                     "Dockerfile", "deploy/k8s/app.yaml", "docker-compose.prod.yml", "src/Api/appsettings.Development.json",
                     ".env.example", "packages/x/package.json"):
            self.assertTrue(facts.is_build_file(path), path)
        self.assertFalse(facts.is_build_file("src/config.yaml"))


class JsoncTests(unittest.TestCase):
    def test_comments_and_trailing_commas(self):
        text = '{\n // c\n "a": "http://x/*y*/", /* b */\n "p": {"@/*": ["src/*",],},\n}'
        self.assertEqual(facts._load_json(text), {"a": "http://x/*y*/", "p": {"@/*": ["src/*"]}})


class PythonRepoTests(unittest.TestCase):
    def test_edges(self):
        _, texts, files = load("python")
        self.assertEqual(edge_set(files, texts), {
            ("src/shop/billing/invoice.py", None, "os.path", "external"),
            ("src/shop/billing/invoice.py", None, "typing", "external"),
            ("src/shop/billing/invoice.py", "src/shop/domain/order.py", "..domain.order", "internal"),
            ("src/shop/billing/invoice.py", "src/shop/billing/tax.py", ".", "internal"),
            ("src/shop/cli.py", "src/shop/domain/order.py", "shop.domain.order", "internal"),
            ("src/shop/cli.py", None, "requests", "external"),
            ("src/shop/cli.py", "src/shop/billing/__init__.py", "shop", "internal"),
            ("src/shop/cli.py", "src/shop/domain/__init__.py", "shop", "internal"),
            ("src/shop/cli.py", None, "shop.missing", "unresolved"),
            ("src/shop/cli.py", "nsdemo/util.py", "nsdemo", "internal"),
            ("src/shop/cli.py", "src/shop/billing/tax.py", ".billing.tax", "internal"),
            ("src/shop/domain/order.py", None, "abc", "external"),
            ("src/shop/domain/order.py", None, "flask", "external"),
            ("src/shop/domain/order.py", "src/shop/billing/invoice.py", "shop.billing", "internal"),
            ("tests/test_order.py", None, "unittest", "external"),
            ("tests/test_order.py", "src/shop/domain/order.py", "shop.domain.order", "internal"),
        })

    def test_types_and_tests(self):
        _, _, files = load("python")
        by_path = {item.path: item for item in files}
        self.assertEqual((by_path["src/shop/domain/order.py"].types, by_path["src/shop/domain/order.py"].abstract_types), (2, 1))
        self.assertEqual(by_path["src/shop/billing/invoice.py"].abstract_types, 1)
        self.assertEqual([item.path for item in files if item.is_test], ["tests/test_order.py"])

    def test_components_show_the_cycle(self):
        _, texts, files = load("python")
        roots = facts.source_roots(files, texts)
        # src/ holds the single package `shop`, so components are taken one level below it at the default depth
        self.assertEqual(facts.component("src/shop/domain/order.py", roots), "shop/domain")
        self.assertEqual(facts.component("src/shop/billing/invoice.py", roots), "shop/billing")
        self.assertEqual(facts.component("src/shop/cli.py", roots), "shop/cli")
        self.assertEqual(facts.component("src/shop/__init__.py", roots), "shop")
        self.assertEqual(facts.component("src/shop/domain/order.py", roots, 2), "shop/domain")
        pairs = {(facts.component(e.source, roots), facts.component(e.target, roots))
                 for e in facts.resolve(files, texts) if e.kind == "internal"}
        self.assertIn(("shop/domain", "shop/billing"), pairs)
        self.assertIn(("shop/billing", "shop/domain"), pairs)

    def test_flat_layout_and_nearest_root(self):
        files = [facts.scan(p, t) for p, t in (
            ("a/pkg/__init__.py", ""), ("a/pkg/m.py", "import pkg.n\nimport pkg.m\n"), ("a/pkg/n.py", ""),
            ("b/pkg/__init__.py", ""), ("b/pkg/m.py", ""))]
        edges = facts.resolve(files, {})
        self.assertEqual([(e.target, e.kind) for e in edges], [("a/pkg/n.py", "internal"), ("a/pkg/m.py", "internal")])

    def test_level0(self):
        paths, texts, files = load("python")
        found = facts.level0(paths, texts, files, facts.source_roots(files, texts))
        self.assertEqual({(d["name"], d["kind"]) for d in found["deployables"]},
                         {(".", "container"), ("web", "compose-service"), ("shop", "python-project")})
        self.assertEqual({(d["name"], d["kind"], d["evidence"]) for d in found["data_stores"]},
                         {("DATABASE_URL", "env", ".env.example:1"), ("db", "postgres", "docker-compose.yml:6"),
                          ("cache", "redis", "docker-compose.yml:8")})
        self.assertEqual([d["name"] for d in found["external_services"]], ["PAYMENT_API_URL"])
        self.assertIn({"name": "shop", "kind": "python-script", "evidence": "pyproject.toml:6", "target": "shop.cli:main"},
                      found["entry_points"])
        self.assertEqual(found["tested"], {"nsdemo/util": False, "shop": False, "shop/billing": False, "shop/cli": False,
                                          "shop/domain": True})


class TypeScriptRepoTests(unittest.TestCase):
    def test_edges(self):
        _, texts, files = load("typescript")
        self.assertEqual(edge_set(files, texts), {
            ("src/billing/invoice.ts", "src/domain/order.ts", "../domain/order", "internal"),
            ("src/billing/invoice.ts", "src/domain/order.ts", "../domain/order.js", "internal"),
            ("src/billing/invoice.ts", "src/util/index.ts", "../util", "internal"),
            ("src/billing/invoice.ts", "src/billing/tax.ts", "./tax", "internal"),
            ("src/billing/invoice.ts", "packages/shared/src/index.ts", "@acme/shared", "internal"),
            ("src/billing/invoice.ts", "packages/shared/src/money.ts", "@acme/shared/money", "internal"),
            ("src/billing/invoice.ts", "packages/shared/src/index.ts", "@shared", "internal"),
            ("src/billing/invoice.ts", None, "fs", "external"),
            ("src/billing/invoice.ts", "src/billing/lazy.ts", "./lazy", "internal"),
            ("src/domain/order.test.ts", "src/domain/order.ts", "./order", "internal"),
            ("src/domain/order.ts", None, "express", "external"),
            ("src/domain/order.ts", "src/billing/invoice.ts", "@/billing/invoice", "internal"),
            ("src/index.ts", "src/domain/order.ts", "./domain/order.js", "internal"),
            ("src/index.ts", None, "@/nope", "unresolved"),
            ("src/index.ts", None, "node:path", "external"),
            ("src/index.ts", None, "./missing", "unresolved"),
        })

    def test_extends_and_nested_config(self):
        texts = {"tsconfig.base.json": '{"compilerOptions": {"baseUrl": "./", "paths": {"~/*": ["app/src/*"]}}}',
                 "app/tsconfig.json": '{"extends": "../tsconfig.base.json", // base\n}'}
        files = [facts.scan("app/src/a.ts", "import b from '~/b';\nimport c from 'lib/c';\n"),
                 facts.scan("app/src/b.ts", ""), facts.scan("lib/c.ts", "")]
        self.assertEqual([(e.target, e.kind) for e in facts.resolve(files, texts)],
                         [("app/src/b.ts", "internal"), ("lib/c.ts", "internal")])

    def test_components(self):
        _, texts, files = load("typescript")
        roots = facts.source_roots(files, texts)
        self.assertEqual(facts.component("src/domain/order.ts", roots), "domain")
        self.assertEqual(facts.component("packages/shared/src/money.ts", roots), "@acme/shared")
        self.assertEqual(facts.component("src/index.ts", roots), "index")

    def test_level0(self):
        paths, texts, files = load("typescript")
        found = facts.level0(paths, texts, files, facts.source_roots(files, texts))
        self.assertEqual({(d["name"], d["kind"]) for d in found["deployables"]},
                         {(".", "container"), ("web", "node-app"), ("@acme/shared", "node-package")})
        self.assertTrue(found["tested"]["domain"])
        self.assertFalse(found["tested"]["billing"])


class GoRepoTests(unittest.TestCase):
    def test_edges(self):
        _, texts, files = load("go")
        self.assertEqual(edge_set(files, texts), {
            ("cmd/server/main.go", None, "fmt", "external"),
            ("cmd/server/main.go", None, "net/http", "external"),
            ("cmd/server/main.go", "internal/domain/order.go", "example.com/shop/internal/domain", "internal"),
            ("internal/billing/invoice.go", "internal/domain/order.go", "example.com/shop/internal/domain", "internal"),
            ("internal/billing/invoice.go", None, "example.com/shop/internal/missing", "unresolved"),
            ("internal/billing/invoice_test.go", None, "testing", "external"),
            ("internal/domain/order.go", None, "github.com/gin-gonic/gin", "external"),
            ("internal/domain/order.go", "internal/billing/invoice.go", "example.com/shop/internal/billing", "internal"),
            ("tools/gen/gen.go", "tools/lib/lib.go", "example.com/tools/lib", "internal"),
        })

    def test_scan_and_components(self):
        _, texts, files = load("go")
        order = next(item for item in files if item.path == "internal/domain/order.go")
        self.assertEqual((order.namespaces, order.types, order.abstract_types), (("domain",), 4, 2))
        roots = facts.source_roots(files, texts)
        self.assertEqual(facts.component("internal/domain/order.go", roots), "domain")
        self.assertEqual(facts.component("tools/lib/lib.go", roots, 2), "tools/lib")

    def test_level0(self):
        paths, texts, files = load("go")
        found = facts.level0(paths, texts, files, facts.source_roots(files, texts))
        self.assertEqual([(d["name"], d["kind"]) for d in found["entry_points"] if d["kind"] == "go-main"],
                         [("cmd/server", "go-main"), ("tools/gen", "go-main")])
        self.assertIn(("example.com/tools", "go-module"), {(d["name"], d["kind"]) for d in found["deployables"]})
        self.assertEqual(found["tested"]["billing"], True)
        self.assertEqual(found["tested"]["domain"], False)


class CSharpRepoTests(unittest.TestCase):
    def test_edges_scoped_by_project_references(self):
        _, texts, files = load("csharp")
        self.assertEqual(edge_set(files, texts), {
            ("src/Shop.Api/Program.cs", "src/Shop/Domain/Order.cs", "Shop.Domain", "internal"),
            ("src/Shop.Api/Program.cs", None, "Shop.Missing", "unresolved"),
            ("src/Shop.Api/Program.cs", None, "Newtonsoft.Json", "external"),
            ("src/Shop.Api/Program.cs", None, "Shop", "unresolved"),
            ("src/Shop/Billing/Invoice.cs", None, "System.Linq", "external"),
            ("src/Shop/Billing/Invoice.cs", "src/Shop/Domain/Order.cs", "Shop.Domain", "internal"),
            ("src/Shop/Billing/Invoice.cs", "src/Shop/Billing/Invoice.cs", "Shop.Billing.Internal.Rates", "internal"),
            ("src/Shop/Billing/Invoice.cs", "src/Shop/Domain/Order.cs", "Shop.Domain.Order", "internal"),
            ("src/Shop/Domain/Order.cs", None, "Microsoft.AspNetCore.Mvc", "external"),
            ("src/Shop/Domain/Order.cs", "src/Shop/Billing/Invoice.cs", "Shop.Billing", "internal"),
            ("tests/Shop.Tests/OrderTests.cs", "src/Shop/Domain/Order.cs", "Shop.Domain", "internal"),
            ("tests/Shop.Tests/OrderTests.cs", None, "Xunit", "external"),
        })

    def test_without_csproj_every_declaring_project_is_reached(self):
        _, texts, files = load("csharp")
        texts = {path: text for path, text in texts.items() if not path.endswith(".csproj")}
        targets = {e.target for e in facts.resolve(files, texts) if e.source == "src/Shop.Api/Program.cs" and e.spec == "Shop.Domain"}
        self.assertEqual(targets, {"src/Other/Dup.cs"})

    def test_types_and_components(self):
        _, texts, files = load("csharp")
        order = next(item for item in files if item.path == "src/Shop/Domain/Order.cs")
        self.assertEqual((order.namespaces, order.types, order.abstract_types), (("Shop.Domain",), 6, 2))
        roots = facts.source_roots(files, texts)
        self.assertEqual(facts.component("src/Shop/Domain/Order.cs", roots), "Shop")
        self.assertEqual(facts.component("src/Shop/Domain/Order.cs", roots, 2), "Shop/Domain")
        self.assertEqual(facts.component("src/Shop.Api/Program.cs", roots), "Shop.Api")

    def test_level0(self):
        paths, texts, files = load("csharp")
        found = facts.level0(paths, texts, files, facts.source_roots(files, texts))
        kinds = {(d["name"], d["kind"]) for d in found["deployables"]}
        self.assertTrue({("Shop.Api", "dotnet-web"), ("Shop", "dotnet-library"), ("Shop.Tests", "dotnet-test"),
                         ("shop-api", "k8s-Deployment")} <= kinds)
        self.assertNotIn("shop-svc", {d["name"] for d in found["deployables"]})
        self.assertEqual(found["data_stores"], [{"name": "Default", "kind": "connection-string",
                                                 "evidence": "src/Shop.Api/appsettings.json:3"}])
        self.assertEqual(found["external_services"][0]["name"], "Payments:BaseUrl")
        self.assertEqual(found["entry_points"][0]["kind"], "dotnet-program")
        self.assertEqual(found["tested"], {"Other": False, "Shop": True, "Shop.Api": False})


class ComponentTests(unittest.TestCase):
    def test_a_root_holding_one_folder_is_split_below_it(self):
        paths = ["lib/__init__.py", "lib/app/__init__.py", "lib/app/a.py", "lib/app/b/c.py", "lib/app/b/d/e.py"]
        roots = facts.split_roots({"": "", "lib": ""}, paths)
        self.assertEqual(roots["lib/app"], "app/")
        self.assertEqual([facts.component(p, roots) for p in paths], ["__init__", "app", "app/a", "app/b", "app/b"])
        self.assertEqual(facts.component("lib/app/b/d/e.py", roots, 2), "app/b/d")
        self.assertEqual(facts.component("lib/app/a.py", roots, 3), "app/a")

    def test_split_needs_one_folder_and_only_trivial_files_beside_it(self):
        self.assertEqual(facts.split_roots({"": ""}, ["a/x.ts", "b/y.ts"]), {"": ""})
        self.assertEqual(facts.split_roots({"": ""}, ["app/x.go", "tool.go"]), {"": ""})
        self.assertEqual(facts.split_roots({"": ""}, ["app/x.go", "main.go"]), {"": "", "app": "app/"})
        self.assertEqual(facts.split_roots({"": ""}, ["web/x.ts", "index.ts"]), {"": "", "web": "web/"})

    def test_a_dominant_folder_is_split_and_its_siblings_stay_whole(self):
        paths = [f"pkg/m{i}/x.py" for i in range(8)] + ["notebooks/a.py", "scripts/b.py", "setup.py", "__init__.py"]
        roots = facts.split_roots({"": ""}, paths)
        self.assertEqual(roots, {"": "", "pkg": "pkg/"})
        self.assertEqual([facts.component(p, roots) for p in ("pkg/m3/x.py", "notebooks/a.py", "setup.py")],
                         ["pkg/m3", "notebooks", "setup"])
        # pkg holds 8 of the 11 non-trivial files (the loose setup.py counts, the trivial __init__.py does not)
        self.assertEqual(facts.split_roots({"": ""}, paths, share=0.72), {"": "", "pkg": "pkg/"})
        self.assertEqual(facts.split_roots({"": ""}, paths, share=0.73), {"": ""})
        self.assertEqual(facts.split_roots({"": ""}, paths, share=1.0), {"": ""})

    def test_source_roots_pass_the_share_on(self):
        files = [facts.scan(p, "") for p in ("src/core/a.ts", "src/core/b.ts", "src/core/c.ts", "src/ui/d.ts")]
        texts = {"package.json": "{}"}
        self.assertEqual(facts.source_roots(files, texts).get("src/core"), "core/")
        self.assertIsNone(facts.source_roots(files, texts, 0.8).get("src/core"))

    def test_labelled_roots_and_existing_roots_are_not_split(self):
        roots = {"": "", "svc": "svc", "web": "", "web/src": ""}
        self.assertEqual(facts.split_roots(roots, ["svc/inner/x.go", "web/src/a/x.ts", "web/src/b/y.ts"]), roots)

    def test_the_plugin_splits_its_package_into_modules(self):
        files = []
        for folder in ("lib/crossroads", "scripts", "tests"):
            for full in sorted((ROOT / folder).glob("*.py")):
                files.append(facts.scan(full.relative_to(ROOT).as_posix(), full.read_text(encoding="utf-8")))
        roots = facts.source_roots(files, {})
        self.assertEqual(facts.component("lib/crossroads/facts.py", roots), "crossroads/facts")
        self.assertEqual(facts.component("lib/crossroads/survey.py", roots), "crossroads/survey")
        self.assertEqual(facts.component("lib/crossroads/__init__.py", roots), "crossroads")
        names = {facts.component(item.path, roots) for item in files if not item.is_test}
        self.assertGreater(len({name for name in names if name.startswith("crossroads/")}), 10)

    def test_default_roots(self):
        self.assertEqual(facts.component("src/orders/api/x.ts"), "orders")
        self.assertEqual(facts.component("src/orders/api/x.ts", depth=2), "orders/api")
        self.assertEqual(facts.component("crossroads/lib/crossroads/facts.py"), "crossroads")
        self.assertEqual(facts.component("scripts/run.py"), "scripts")
        self.assertEqual(facts.component("main.go"), "main")

    def test_longest_labelled_root_wins(self):
        roots = {"": "", "svc": "svc", "svc/internal": ""}
        self.assertEqual(facts.component("svc/internal/db/x.go", roots), "db")
        self.assertEqual(facts.component("svc/cmd/x.go", roots, 2), "svc/cmd")
        self.assertEqual(facts.component("other/a/b.go", roots), "other")


if __name__ == "__main__":
    unittest.main()
