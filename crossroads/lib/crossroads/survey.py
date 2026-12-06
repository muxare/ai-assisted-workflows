"""Survey facts for levels 0 to 2: what the code says, with no judgement. Shell: lists and reads files, runs git, writes the record.

`facts` walks the project, extracts imports and build facts (`facts`), builds the component graph
(`graph`), reads churn and co-change (`history`) and complexity (`measure`), and gives every fact an
id derived from its content, so the same repository state yields the same ids. Test files are scanned
and counted in the resolution summary but kept out of the component graph and the hotspots: a test
folder imports everything and would make every component look depended upon.
"""
from __future__ import annotations

import fnmatch
import json
import os
import subprocess
import time
from pathlib import Path

from . import facts as extract
from . import graph, history, measure, store
from .config import ConfigError

INTS = ("component_depth", "since_days", "min_shared", "max_files_per_commit", "top_hotspots", "max_file_bytes")
L0_KINDS = {"deployables": "deployable", "data_stores": "data_store", "external_services": "external_service",
            "entry_points": "entry_point"}


# ------------------------------------------------------------------ pure helpers

def settings(cfg: dict) -> dict:
    """The [survey] section, checked. Raises ConfigError naming every bad key."""
    raw = dict(cfg.get("survey", {}))
    problems = []
    for key in INTS:
        value = raw.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < (0 if key == "since_days" else 1):
            problems.append(f"survey.{key} must be a positive integer; got {value!r}")
    share = raw.get("split_share")
    if not isinstance(share, int | float) or isinstance(share, bool) or not 0.5 < share <= 1:
        problems.append(f"survey.split_share must be a number above 0.5 and at most 1; got {share!r}")
    exclude = raw.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(item, str) for item in exclude):
        problems.append("survey.exclude must be a list of glob strings")
    if problems:
        raise ConfigError("; ".join(problems))
    return raw


def excluded(path: str, patterns: list[str]) -> bool:
    """A pattern with a slash matches the whole path; one without matches any segment, the file name included."""
    parts = path.split("/")
    for pattern in patterns:
        if "/" in pattern:
            if fnmatch.fnmatchcase(path, pattern):
                return True
        elif any(fnmatch.fnmatchcase(part, pattern) for part in parts):
            return True
    return False


def fact_ids(items: list[dict], prefix: str, key) -> list[dict]:
    """Give each item `id` = prefix + key(item); a repeated key gets `#2`, `#3` in input order."""
    seen: dict[str, int] = {}
    out = []
    for item in items:
        base = f"{prefix}{key(item)}"
        seen[base] = seen.get(base, 0) + 1
        out.append({"id": base if seen[base] == 1 else f"{base}#{seen[base]}", **item})
    return out


def resolution(edges: list, lang_of: dict[str, str]) -> dict[str, dict]:
    """Per language: internal, external and unresolved import counts and the unresolved share."""
    out: dict[str, dict] = {}
    for edge in edges:
        lang = lang_of.get(edge.source, "unknown")
        row = out.setdefault(lang, {"internal": 0, "external": 0, "unresolved": 0})
        row[edge.kind] = row.get(edge.kind, 0) + 1
    for row in out.values():
        total = row["internal"] + row["external"] + row["unresolved"]
        looks_internal = row["internal"] + row["unresolved"]
        row["total"] = total
        row["unresolved_pct"] = round(100 * row["unresolved"] / total, 1) if total else 0.0
        row["unresolved_of_internal_pct"] = round(100 * row["unresolved"] / looks_internal, 1) if looks_internal else 0.0
    return dict(sorted(out.items()))


def build_levels(files: list, edges: list, build_texts: dict[str, str], paths: list[str],
                 complexity: dict[str, int], churn: dict[str, int], co_change: list[dict], opts: dict,
                 roots: dict[str, str]) -> dict:
    """The three fact levels from extracted facts. Pure apart from what `facts.level0` does."""
    lang_of = {item.path: item.lang for item in files}
    production = [item for item in files if not item.is_test]
    prod_paths = {item.path for item in production}

    depth = opts["component_depth"]
    component_of = {item.path: extract.component(item.path, roots, depth) for item in files}
    level0 = extract.level0(paths, build_texts, files, roots, depth)
    l0: list[dict] = []
    for key, kind in L0_KINDS.items():
        rows = sorted(level0.get(key, []), key=lambda row: (str(row.get("name", "")), str(row.get("evidence", ""))))
        l0 += fact_ids([{**row, "kind": row.get("kind", kind), "group": kind} for row in rows], f"L0:{kind}:",
                       lambda row: row.get("name", ""))
    tested = level0.get("tested", {})
    l0 += [{"id": f"L0:tested:{name}", "group": "tested", "component": name, "tested": bool(value)}
           for name, value in sorted(tested.items())]

    prod_edges = [edge for edge in edges if edge.source in prod_paths and (edge.target is None or edge.target in prod_paths)]
    pairs = graph.component_edges(prod_edges, component_of)
    nodes = sorted({component_of[path] for path in prod_paths if path in component_of})
    types: dict[str, list[int]] = {}
    langs: dict[str, set[str]] = {}
    sizes: dict[str, int] = {}
    for item in production:
        name = component_of.get(item.path)
        if name is None:
            continue
        counts = types.setdefault(name, [0, 0])
        counts[0] += item.types
        counts[1] += item.abstract_types
        langs.setdefault(name, set()).add(item.lang)
        sizes[name] = sizes.get(name, 0) + 1
    abstractness = {name: (abstract / total if total else 0.0) for name, (total, abstract) in types.items()}
    measures = graph.metrics(nodes, pairs, abstractness)
    components = [{"id": f"L1:component:{name}", "name": name, "files": sizes.get(name, 0),
                   "langs": sorted(langs.get(name, ())), "types": types.get(name, [0, 0])[0],
                   "abstract_types": types.get(name, [0, 0])[1], **measures[name]} for name in sorted(measures)]
    cycle_rows = [{"id": "L1:cycle:" + "+".join(members), "members": members}
                  for members in graph.cycles(nodes, pairs)]
    edge_rows = [{"id": f"L1:edge:{a}->{b}", "a": a, "b": b, "imports": count} for (a, b), count in pairs.items()]
    unresolved = sorted({(edge.source, edge.line, edge.spec) for edge in edges if edge.kind == "unresolved"})

    hot = graph.hotspots(churn, {p: c for p, c in complexity.items() if p in prod_paths},
                         {p: lang_of[p] for p in prod_paths}, opts["top_hotspots"])
    hot_rows = [{"id": f"L2:hotspot:{row['path']}", **row} for row in hot]
    couple_rows = [{"id": f"L2:co_change:{row['a']}+{row['b']}", **row} for row in co_change]

    return {
        "L0": {"facts": l0},
        "L1": {"components": components, "edges": edge_rows, "cycles": cycle_rows,
               "resolution": resolution(edges, lang_of),
               "unresolved": [{"path": path, "line": line, "spec": spec} for path, line, spec in unresolved]},
        "L2": {"hotspots": hot_rows, "co_change": couple_rows},
    }


# ------------------------------------------------------------------ shell

def list_files(project: Path, patterns: list[str]) -> tuple[list[str], str]:
    """Repo-relative paths: what git tracks plus untracked files it does not ignore, else a walk of the folder."""
    try:
        done = subprocess.run(["git", "-C", str(project), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                              capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        done = None
    if done is not None and done.returncode == 0:
        found = sorted({path for path in done.stdout.decode("utf-8", "replace").split("\0") if path})
        found = [path for path in found if not excluded(path, patterns) and (project / path).is_file()]
        return found, "git"
    found = []
    for folder, dirs, names in os.walk(project):
        rel = Path(folder).relative_to(project).as_posix()
        rel = "" if rel == "." else rel + "/"
        dirs[:] = sorted(d for d in dirs if not excluded(rel + d, patterns))
        found += [rel + name for name in names if not excluded(rel + name, patterns)]
    return sorted(found), "walk"


def _read(path: Path, limit: int) -> str | None:
    try:
        if path.stat().st_size > limit:
            return None
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def facts(project: Path, cfg: dict, write: bool = True) -> dict:
    """Extract the level 0 to 2 facts for `project`, and write them under .crossroads/survey/<id>/ unless told not to."""
    started = time.monotonic()
    opts = settings(cfg)
    project = Path(project).resolve()
    notes: list[str] = []
    paths, source = list_files(project, opts["exclude"])
    if source == "walk":
        notes.append("not a git repository: files come from a walk of the folder")

    files = []
    build_texts: dict[str, str] = {}
    complexity: dict[str, int] = {}
    skipped = 0
    for path in paths:
        lang = extract.lang_of(path)
        build = extract.is_build_file(path)
        if not lang and not build:
            continue
        text = _read(project / path, opts["max_file_bytes"])
        if text is None:
            skipped += 1
            continue
        if build:
            build_texts[path] = text
        if lang:
            found = extract.scan(path, text)
            if found is None:
                continue
            files.append(found)
            complexity[path] = sum(unit.cognitive for unit in measure.units(path, text))

    edges = extract.resolve(files, build_texts)
    roots = extract.source_roots(files, build_texts, opts["split_share"])

    why = history.note(project)
    if why:
        notes.append(why)
    log = [] if why else history.commits(project, opts["since_days"], notes)
    current = {item.path for item in files}
    churn = history.churn(project, opts["since_days"], current, log=log)
    couples = history.co_change(project, opts["since_days"], opts["min_shared"], opts["max_files_per_commit"],
                                paths=current, log=log)

    levels = build_levels(files, edges, build_texts, paths, complexity, churn, couples, opts, roots)
    stamp = store.now()
    survey_id = store.new_case_id(stamp, str(project), "survey")
    by_lang: dict[str, int] = {}
    for item in files:
        by_lang[item.lang] = by_lang.get(item.lang, 0) + 1
    result = {
        "survey_id": survey_id,
        "project": str(project),
        "generated_at": stamp,
        "source": source,
        "files": {"listed": len(paths), "scanned": len(files), "tests": sum(item.is_test for item in files),
                  "build": len(build_texts), "skipped": skipped, "by_lang": dict(sorted(by_lang.items()))},
        "history": {"since_days": opts["since_days"], "commits": len(log)},
        "notes": notes,
        **levels,
    }
    result["elapsed_s"] = round(time.monotonic() - started, 2)
    if write:
        result["written"] = write_record(project, result)
    return result


def write_record(project: Path, result: dict) -> str:
    """facts-L0.json, facts-L1.json and facts-L2.json under .crossroads/survey/<survey-id>/. Returns the folder."""
    folder = project / store.DIR / "survey" / result["survey_id"]
    folder.mkdir(parents=True, exist_ok=True)
    head = {key: result[key] for key in ("survey_id", "project", "generated_at", "source", "files", "history", "notes")}
    for level in ("L0", "L1", "L2"):
        path = folder / f"facts-{level}.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({**head, "level": level, **result[level]}, ensure_ascii=False, indent=1), encoding="utf-8")
        temp.replace(path)
    return str(folder)


def summary(result: dict) -> str:
    """The human report `crossroads.py survey-facts` prints."""
    lines = [f"survey {result['survey_id']}  {result['project']}"]
    f = result["files"]
    langs = ", ".join(f"{lang} {count}" for lang, count in f["by_lang"].items()) or "none"
    lines.append(f"files: {f['scanned']} scanned ({langs}), {f['tests']} tests, {f['build']} build files, "
                 f"{f['skipped']} skipped; history: {result['history']['commits']} commits in {result['history']['since_days']} days")
    lines += [f"note: {text}" for text in result["notes"]]

    l0 = result["L0"]["facts"]
    lines.append("")
    lines.append(f"level 0: {len(l0)} facts")
    for row in l0:
        if row["group"] != "tested":
            lines.append(f"  {row['group']:<17} {row.get('name', '')}  ({row.get('evidence', '')})")
    untested = [row["component"] for row in l0 if row["group"] == "tested" and not row["tested"]]
    if untested:
        lines.append(f"  untested components: {', '.join(untested)}")

    l1 = result["L1"]
    lines.append("")
    lines.append(f"level 1: {len(l1['components'])} components, {len(l1['edges'])} edges, {len(l1['cycles'])} cycles")
    for row in l1["edges"]:
        lines.append(f"  {row['a']} -> {row['b']}  ({row['imports']})")
    for row in l1["cycles"]:
        lines.append(f"  cycle: {' + '.join(row['members'])}")
    lines.append(f"  {'component':<28} {'files':>5} {'in':>3} {'out':>3} {'I':>5} {'A':>5} {'D':>5}")
    for row in l1["components"]:
        lines.append(f"  {row['name'][:28]:<28} {row['files']:>5} {row['fan_in']:>3} {row['fan_out']:>3} "
                     f"{row['instability']:>5.2f} {row['abstractness']:>5.2f} {row['distance']:>5.2f}")
    lines.append("  imports by language (internal / external / unresolved, unresolved share of all and of internal-looking):")
    for lang, row in l1["resolution"].items():
        lines.append(f"    {lang:<11} {row['internal']:>5} / {row['external']:>5} / {row['unresolved']:>4}   "
                     f"{row['unresolved_pct']:>5.1f}%  {row['unresolved_of_internal_pct']:>5.1f}%")

    l2 = result["L2"]
    lines.append("")
    lines.append("level 2: hotspots, churn x cognitive complexity, ranked within each language only")
    for row in l2["hotspots"]:
        lines.append(f"  {row['lang']:<11} #{row['rank']:<3} {row['score']:>6}  = {row['churn']:>3} x {row['complexity']:<4} {row['path']}")
    if not l2["hotspots"]:
        lines.append("  none")
    lines.append(f"  co-change pairs: {len(l2['co_change'])}")
    for row in l2["co_change"][:10]:
        lines.append(f"    {row['shared']:>3}  {row['degree']:.2f}  {row['a']}  {row['b']}")
    lines.append("")
    if result.get("written"):
        lines.append(f"written to {result['written']}")
    lines.append(f"elapsed {result['elapsed_s']:.2f} s")
    return "\n".join(lines)
