"""Pure language/framework detection."""
from __future__ import annotations

import fnmatch
import posixpath
from collections import Counter


def extension(path: str) -> str:
    base = posixpath.basename(path)
    dot = base.rfind(".")
    return base[dot:].lower() if dot > 0 else ""


def detect_languages(paths, ext_map: dict, min_share: float, forced=()) -> dict[str, float]:
    """Share of each language among `paths`, highest first. Labels (`lang:x`) win outright."""
    if forced:
        return {lang: round(1 / len(forced), 3) for lang in forced}
    counts = Counter(ext_map[ext] for p in paths if (ext := extension(p)) in ext_map)
    total = sum(counts.values())
    if not total:
        return {}
    shares = sorted(((c / total, lang) for lang, c in counts.items()), key=lambda t: (-t[0], t[1]))
    return {lang: round(s, 3) for s, lang in shares if s >= min_share}


def detect_frameworks(repo_files, rules: list[dict], read) -> list[str]:
    """`read(path) -> str` is injected so this stays testable."""
    tags = set()
    for rule in rules:
        for f in repo_files:
            if fnmatch.fnmatch(posixpath.basename(f), rule["file_glob"]):
                try:
                    if rule.get("contains", "") in read(f):
                        tags.add(rule["tag"])
                        break
                except OSError:
                    continue
    return sorted(tags)
