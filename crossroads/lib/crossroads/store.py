"""Case files and the decision log under <project>/.crossroads/. Shell: reads and writes files."""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

CASE_RE = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")
DIR = ".crossroads"


class StoreError(Exception):
    pass


def project_root(env: dict | None = None, cwd: str | None = None) -> Path:
    env = os.environ if env is None else env
    for name in ("CROSSROADS_PROJECT", "CLAUDE_PROJECT_DIR"):
        value = env.get(name, "").strip()
        if value and "${" not in value and Path(value).is_dir():
            return Path(value).resolve()
    return Path(cwd or os.getcwd()).resolve()


def resolve_file(project: Path, file: str) -> Path:
    """A file inside the project. Anything else is refused."""
    path = Path(file).expanduser()
    path = (path if path.is_absolute() else project / path).resolve()
    if project != path and project not in path.parents:
        raise StoreError(f"{file} is outside the project root {project}")
    if DIR in path.relative_to(project).parts:
        raise StoreError(f"{file} is inside {DIR}/")
    if not path.is_file():
        raise StoreError(f"{file} is not a file")
    return path


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_case_id(stamp: str, file: str, unit: str) -> str:
    digest = hashlib.sha256(f"{stamp}|{file}|{unit}|{os.getpid()}".encode()).hexdigest()[:6]
    return f"{stamp[0:4]}{stamp[5:7]}{stamp[8:10]}-{stamp[11:13]}{stamp[14:16]}{stamp[17:19]}-{digest}"


def _home(project: Path) -> Path:
    home = project / DIR
    (home / "cases").mkdir(parents=True, exist_ok=True)
    ignore = home / ".gitignore"
    if not ignore.exists():
        ignore.write_text("# case files are working state; decisions.jsonl is the record worth keeping\ncases/\n", encoding="utf-8")
    return home


def save_case(project: Path, case: dict) -> None:
    path = _home(project) / "cases" / f"{case['id']}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(path)


def load_case(project: Path, case_id: str) -> dict:
    if not CASE_RE.match(str(case_id)):
        raise StoreError(f"{case_id!r} is not a case id")
    path = project / DIR / "cases" / f"{case_id}.json"
    if not path.is_file():
        raise StoreError(f"no case {case_id} in {project / DIR}")
    return json.loads(path.read_text(encoding="utf-8"))


def append_log(project: Path, record: dict) -> None:
    with (_home(project) / "decisions.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_log(project: Path) -> list[dict]:
    path = project / DIR / "decisions.jsonl"
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records
