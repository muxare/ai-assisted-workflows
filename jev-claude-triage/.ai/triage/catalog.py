"""Load and validate the strategy/structure catalog."""
from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .smells import GENERIC, SMELLS

KINDS = ("strategy", "structure")


@dataclass(frozen=True)
class Entry:
    id: str
    kind: str
    name: str
    when: str
    languages: tuple[str, ...]
    pairs_with: tuple[str, ...] = ()
    conflicts_with: tuple[str, ...] = ()
    examples: dict = field(default_factory=dict, hash=False, compare=False)
    signals: tuple[str, ...] = ()

    def fits(self, languages) -> bool:
        return "any" in self.languages or bool(set(self.languages) & set(languages))


@dataclass(frozen=True)
class Catalog:
    entries: dict
    error_styles: dict
    version: str = ""

    def of_kind(self, kind: str) -> list[Entry]:
        return [e for e in self.entries.values() if e.kind == kind]

    def kind_of(self, entry_id: str) -> str | None:
        e = self.entries.get(entry_id)
        return e.kind if e else None

    def conflicts(self, a: str, b: str) -> bool:
        ea, eb = self.entries.get(a), self.entries.get(b)
        return bool(ea and eb and (b in ea.conflicts_with or a in eb.conflicts_with))

    def any_conflict(self, ids) -> tuple[str, str] | None:
        ids = list(ids)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if self.conflicts(a, b):
                    return a, b
        return None


def parse(data: dict, version: str = "") -> Catalog:
    problems: list[str] = []
    entries: dict[str, Entry] = {}
    for raw in data.get("entry", []):
        try:
            e = Entry(
                id=raw["id"], kind=raw["kind"], name=raw["name"], when=raw["when"],
                languages=tuple(raw["languages"]),
                pairs_with=tuple(raw.get("pairs_with", ())),
                conflicts_with=tuple(raw.get("conflicts_with", ())),
                examples=dict(raw.get("examples", {})),
                signals=tuple(raw.get("signals", ())),
            )
        except KeyError as missing:
            problems.append(f"entry {raw.get('id', '?')}: missing field {missing}")
            continue
        if e.kind not in KINDS:
            problems.append(f"{e.id}: kind must be one of {KINDS}")
        if e.id in entries:
            problems.append(f"{e.id}: duplicate id")
        if e.id in ("none", "other"):
            problems.append(f"{e.id}: reserved id")
        entries[e.id] = e

    for e in entries.values():
        for ref in e.pairs_with + e.conflicts_with:
            if ref not in entries:
                problems.append(f"{e.id}: unknown reference '{ref}'")
        if set(e.pairs_with) & set(e.conflicts_with):
            problems.append(f"{e.id}: same id in pairs_with and conflicts_with")
        for s in e.signals:
            if s not in SMELLS or s in GENERIC:
                problems.append(f"{e.id}: unknown or generic signal '{s}'")

    error_styles = {r["id"]: r["when"] for r in data.get("error_style", [])}
    if len(error_styles) < 2:
        problems.append("need at least two [[error_style]] entries (Jev choice needs 2+ options)")
    if not any(e.kind == "structure" for e in entries.values()):
        problems.append("need at least one structure")

    if problems:
        raise ValueError("Invalid catalog:\n  " + "\n  ".join(problems))
    return Catalog(entries, error_styles, version)


def load(catalog_dir: Path) -> Catalog:
    """Load catalog.toml; version = hash of every file in the catalog dir (for eval reproducibility)."""
    digest = hashlib.sha256()
    for p in sorted(catalog_dir.rglob("*")):
        if p.is_file():
            digest.update(p.relative_to(catalog_dir).as_posix().encode())
            digest.update(p.read_bytes())
    data = tomllib.loads((catalog_dir / "catalog.toml").read_text(encoding="utf-8"))
    return parse(data, digest.hexdigest()[:12])


def missing_instruction_files(cat: Catalog, catalog_dir: Path) -> list[str]:
    missing = [f"{e.id}/common.md" for e in cat.entries.values()
               if not (catalog_dir / e.id / "common.md").is_file()]
    missing += [f"_errors/{k}.md" for k in cat.error_styles
                if not (catalog_dir / "_errors" / f"{k}.md").is_file()]
    return missing
