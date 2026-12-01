"""The component graph and its structural measures, and hotspots from churn and complexity. Pure.

Hotspot scores multiply churn by the cognitive complexity from `measure`. Python's complexity comes
from the syntax tree and the brace languages' from text, so the numbers are not comparable across
languages: hotspots are ranked within one language only, and nothing in the survey gates on them.
"""
from __future__ import annotations

from typing import Iterable


def component_edges(edges: Iterable, component_of: dict[str, str]) -> dict[tuple[str, str], int]:
    """Internal file-level imports folded into component pairs. Self-edges are dropped; the value counts imports."""
    out: dict[tuple[str, str], int] = {}
    for edge in edges:
        if edge.kind != "internal" or edge.target is None:
            continue
        source = component_of.get(edge.source)
        target = component_of.get(edge.target)
        if source is None or target is None or source == target:
            continue
        out[(source, target)] = out.get((source, target), 0) + 1
    return dict(sorted(out.items()))


def cycles(nodes: list[str], edges: dict[tuple[str, str], int]) -> list[list[str]]:
    """Strongly connected components with more than one node, each sorted, the list sorted. Tarjan, iterative."""
    every = sorted(set(nodes) | {a for a, _ in edges} | {b for _, b in edges})
    succ: dict[str, list[str]] = {node: [] for node in every}
    for a, b in sorted(edges):
        if a != b:
            succ[a].append(b)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    found: list[list[str]] = []
    counter = 0
    for root in every:
        if root in index:
            continue
        work: list[tuple[str, int]] = [(root, 0)]
        while work:
            node, i = work.pop()
            if i == 0:
                index[node] = low[node] = counter
                counter += 1
                stack.append(node)
                on_stack.add(node)
            recurse = False
            for j in range(i, len(succ[node])):
                nxt = succ[node][j]
                if nxt not in index:
                    work.append((node, j + 1))
                    work.append((nxt, 0))
                    recurse = True
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            if recurse:
                continue
            if low[node] == index[node]:
                group: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    group.append(member)
                    if member == node:
                        break
                if len(group) > 1:
                    found.append(sorted(group))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
    return sorted(found)


def metrics(nodes: list[str], edges: dict[tuple[str, str], int], abstractness: dict[str, float]) -> dict[str, dict]:
    """Per component: fan-in and fan-out in distinct components, instability, abstractness, distance from the main sequence."""
    every = sorted(set(nodes) | {a for a, _ in edges} | {b for _, b in edges})
    fan_in = {node: set() for node in every}
    fan_out = {node: set() for node in every}
    for a, b in edges:
        if a != b:
            fan_out[a].add(b)
            fan_in[b].add(a)
    out: dict[str, dict] = {}
    for node in every:
        ins, outs = len(fan_in[node]), len(fan_out[node])
        instability = outs / (ins + outs) if ins + outs else 0.0
        abstract = float(abstractness.get(node, 0.0))
        out[node] = {
            "fan_in": ins,
            "fan_out": outs,
            "instability": round(instability, 3),
            "abstractness": round(abstract, 3),
            "distance": round(abs(abstract + instability - 1), 3),
        }
    return out


def hotspots(churn: dict[str, int], complexity: dict[str, int], lang_of: dict[str, str], top: int) -> list[dict]:
    """Files by churn times complexity, ranked within each language only; `rank` counts from 1 per language.

    Files with a zero score are left out. Ties break on path, so the order is deterministic.
    """
    by_lang: dict[str, list[dict]] = {}
    for path, lang in lang_of.items():
        changes = int(churn.get(path, 0))
        cognitive = int(complexity.get(path, 0))
        score = changes * cognitive
        if score <= 0:
            continue
        by_lang.setdefault(lang, []).append({"path": path, "lang": lang, "churn": changes, "complexity": cognitive, "score": score})
    ranked: list[dict] = []
    for lang in sorted(by_lang):
        rows = sorted(by_lang[lang], key=lambda row: (-row["score"], row["path"]))[:max(0, top)]
        for rank, row in enumerate(rows, 1):
            ranked.append({**row, "rank": rank})
    return ranked
