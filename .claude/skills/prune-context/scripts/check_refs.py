#!/usr/bin/env python3

from __future__ import annotations

import argparse
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

BACKTICK = re.compile(r"`([^`\n]{2,200})`")
PATH_LIKE = re.compile(r"^[~\w.@-]*(/[\w.@*{}\[\]()-]+)+/?$|^[\w.-]+\.(py|ts|tsx|js|mjs|md|json|ya?ml|toml|sh|sql|kt|swift|txt|csv)$")
PATH_LINE = re.compile(r"^(?P<path>[^\s:]+):(?P<line>\d+)$")
IDENTIFIER = re.compile(r"^_?[a-z][a-z0-9]*(_[a-z0-9]+)+$|^_[a-z][a-z0-9_]*$|^[A-Z][a-z0-9]+([A-Z][a-z0-9]+)+$")
GLOB_CHARS = set("*{}[]<>")


@dataclass(frozen=True)
class Ref:
    file: Path
    line: int
    kind: str
    token: str


def parse_refs(file: Path) -> list[Ref]:
    refs: list[Ref] = []
    for number, text in enumerate(file.read_text(errors="ignore").splitlines(), 1):
        for token in BACKTICK.findall(text):
            token = token.strip()
            if " " in token or token.startswith("@"):
                continue
            match = PATH_LINE.match(token)
            if match and PATH_LIKE.match(match["path"]):
                refs.append(Ref(file, number, "path:line", token))
            elif PATH_LIKE.match(token) and not GLOB_CHARS & set(token) and "://" not in token:
                refs.append(Ref(file, number, "path", token))
            elif IDENTIFIER.match(token):
                refs.append(Ref(file, number, "identifier", token))
    return refs


def is_path_present(token: str, file: Path, repo: Path) -> bool:
    raw = token.rstrip("/")
    candidates = [Path(raw).expanduser()] if raw.startswith(("~", "/")) else [
        repo / raw,
        file.parent / raw,
    ]
    if any(c.exists() for c in candidates):
        return True
    if "/" not in raw:
        found = subprocess.run(["git", "ls-files", f"*{raw}"], cwd=repo, capture_output=True, text=True)
        return bool(found.stdout.strip())
    found = subprocess.run(["git", "ls-files", f"*{raw}*"], cwd=repo, capture_output=True, text=True)
    return bool(found.stdout.strip())


def is_line_valid(token: str, file: Path, repo: Path) -> bool:
    match = PATH_LINE.match(token)
    path = repo / match["path"]
    if not path.is_file():
        return False
    return int(match["line"]) <= len(path.read_text(errors="ignore").splitlines())


def is_identifier_present(token: str, repo: Path, context_files: set[Path]) -> bool:
    found = subprocess.run(["git", "grep", "-l", "-w", "-F", token], cwd=repo, capture_output=True, text=True)
    hits = {(repo / line).resolve() for line in found.stdout.splitlines()}
    return bool(hits - context_files)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    repo = Path(
        subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=args.repo, capture_output=True, text=True).stdout.strip()
        or args.repo
    )
    context_files = {f.resolve() for f in args.files}
    missing = 0
    for file in args.files:
        for ref in parse_refs(file):
            if ref.kind == "path":
                ok = is_path_present(ref.token, file, repo)
            elif ref.kind == "path:line":
                ok = is_line_valid(ref.token, file, repo)
            else:
                ok = is_identifier_present(ref.token, repo, context_files)
            missing += not ok
            print(f"{'OK     ' if ok else 'MISSING'} {ref.file}:{ref.line} {ref.kind} {ref.token}")
    print(f"\n{missing} missing reference(s)")


if __name__ == "__main__":
    main()
