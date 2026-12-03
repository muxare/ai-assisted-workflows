"""Configuration and catalog. `parse_catalog` and `merge` are pure; the loaders read files."""
from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
OTHER_RE = re.compile(r"^other:[a-z0-9][a-z0-9-]{1,40}$")
ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,40}$")
DECIDERS = ("auto", "jev", "claude")
CHOOSERS = ("auto", "human", "agent", "handoff")
# The catalog scopes smells and entries by these names. A unit's own label (ground.language) is kept on the
# case; only catalog scoping reads it through this table, so JavaScript sees what TypeScript sees.
CATALOG_LANGUAGE = {"javascript": "typescript"}
UNVERSIONED = "unversioned"


def catalog_language(lang: str) -> str:
    """The language name the catalog's `languages` lists are matched against."""
    return CATALOG_LANGUAGE.get(lang, lang)


def language_offered(languages: tuple[str, ...], lang: str) -> bool:
    """An empty `languages` list means every language."""
    return not languages or catalog_language(lang) in languages


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Smell:
    id: str
    cue: str
    points_to: tuple[str, ...]
    weight: int
    languages: tuple[str, ...] = ()

    def offered(self, lang: str) -> bool:
        return language_offered(self.languages, lang)


@dataclass(frozen=True)
class Entry:
    id: str
    kind: str
    title: str
    summary: str
    card: str
    languages: tuple[str, ...] = ()

    def offered(self, lang: str) -> bool:
        return language_offered(self.languages, lang)


@dataclass(frozen=True)
class Catalog:
    smells: dict[str, Smell]
    entries: dict[str, Entry]
    source: str
    version: str = ""


def merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for key, value in over.items():
        out[key] = merge(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def load_config(project: Path | None = None, env: dict | None = None) -> dict:
    env = os.environ if env is None else env
    cfg = tomllib.loads((PLUGIN_ROOT / "config.toml").read_text(encoding="utf-8"))
    local = project / ".crossroads" / "config.toml" if project else None
    if local and local.is_file():
        try:
            cfg = merge(cfg, tomllib.loads(local.read_text(encoding="utf-8")))
        except tomllib.TOMLDecodeError as error:
            raise ConfigError(f"{local}: {error}") from error
    for key, allowed in (("decider", DECIDERS), ("chooser", CHOOSERS)):
        value = env.get(f"CROSSROADS_{key.upper()}", "").strip() or cfg.get(key, "auto")
        if value not in allowed:
            raise ConfigError(f"{key} must be one of {', '.join(allowed)}; got {value!r}")
        cfg[key] = value
    return cfg


def _languages(raw: dict, what: str, problems: list[str]) -> tuple[str, ...]:
    value = raw.get("languages", ())
    if not isinstance(value, list | tuple) or not all(isinstance(lang, str) and lang.strip() for lang in value):
        problems.append(f"{what}: languages must be a list of language names")
        return ()
    for lang in value:
        if lang in CATALOG_LANGUAGE:
            problems.append(f"{what}: list {CATALOG_LANGUAGE[lang]!r}, not {lang!r}; the catalog reads {lang} as {CATALOG_LANGUAGE[lang]}")
    return tuple(value)


def parse_catalog(data: dict, cards: dict[str, str], source: str) -> Catalog:
    """Build the catalog, or raise ConfigError naming every problem at once."""
    problems: list[str] = []
    version = data.get("version", "")
    if not isinstance(version, str):
        problems.append("version must be a string")
        version = ""
    entries: dict[str, Entry] = {}
    for entry_id, raw in data.get("entries", {}).items():
        if not ID_RE.match(entry_id):
            problems.append(f"entry id {entry_id!r} is not kebab-case")
        missing = [k for k in ("kind", "title", "summary") if not str(raw.get(k, "")).strip()]
        if missing:
            problems.append(f"entry {entry_id}: missing {', '.join(missing)}")
        if not cards.get(entry_id, "").strip():
            problems.append(f"entry {entry_id}: no card at cards/{entry_id}.md")
        entries[entry_id] = Entry(
            entry_id,
            str(raw.get("kind", "")),
            str(raw.get("title", "")),
            str(raw.get("summary", "")),
            cards.get(entry_id, ""),
            _languages(raw, f"entry {entry_id}", problems),
        )
    smells: dict[str, Smell] = {}
    for smell_id, raw in data.get("smells", {}).items():
        if not ID_RE.match(smell_id):
            problems.append(f"smell id {smell_id!r} is not snake_case")
        if not str(raw.get("cue", "")).strip():
            problems.append(f"smell {smell_id}: missing cue")
        points_to = tuple(raw.get("points_to", ()))
        for target in points_to:
            if target not in entries:
                problems.append(f"smell {smell_id}: points to unknown entry {target!r}")
        weight = raw.get("weight", 1)
        if not isinstance(weight, int) or weight < 1:
            problems.append(f"smell {smell_id}: weight must be a positive integer")
            weight = 1
        smells[smell_id] = Smell(smell_id, str(raw.get("cue", "")), points_to, weight, _languages(raw, f"smell {smell_id}", problems))
    if not smells:
        problems.append("no smells defined")
    reachable = {target for smell in smells.values() for target in smell.points_to}
    for entry_id in entries:
        if entry_id not in reachable:
            problems.append(f"entry {entry_id}: no smell points to it")
    if problems:
        raise ConfigError(f"catalog {source}: " + "; ".join(problems))
    return Catalog(smells, entries, source, version.strip())


def load_catalog(cfg: dict, project: Path | None = None) -> Catalog:
    custom = str(cfg.get("catalog", {}).get("dir", "")).strip()
    if custom:
        if project is None:
            raise ConfigError("catalog.dir is set but there is no project root to resolve it against")
        root = (project / custom).resolve()
    else:
        root = PLUGIN_ROOT / "catalog"
    index = root / "catalog.toml"
    if not index.is_file():
        raise ConfigError(f"no catalog.toml in {root}")
    try:
        data = tomllib.loads(index.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{index}: {error}") from error
    cards = {path.stem: path.read_text(encoding="utf-8") for path in sorted((root / "cards").glob("*.md"))}
    return parse_catalog(data, cards, str(root))
