#!/usr/bin/env python3

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

PUSH = re.compile(r"\bgit\s+push\b")
BASE = "origin/main"
DICT_NAMES = {"dict", "Dict"}
PAYLOAD_OK = "open-payload: ok"
GIT_TIMEOUT = 30
OUTPUT_LIMIT = 4000


def block(reason: str) -> None:
    print(reason[-OUTPUT_LIMIT:], file=sys.stderr)
    sys.exit(2)


def resolve_cwd(command: str, cwd: Path) -> Path:
    before_push = command[: PUSH.search(command).start()]
    for raw in re.findall(r"\bcd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|]+)", before_push):
        target = Path(raw.strip("\"'")).expanduser()
        cwd = target if target.is_absolute() else cwd / target
    git_dirs = re.findall(r"\bgit\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+)\s+push\b", command)
    if git_dirs:
        target = Path(git_dirs[-1].strip("\"'")).expanduser()
        cwd = target if target.is_absolute() else cwd / target
    return cwd


def run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], check=False, cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT
    )


def is_test_path(path: str) -> bool:
    return "/tests/" in f"/{path}" or Path(path).name.startswith("test_")


def get_added_lines(root: Path) -> dict[str, set[int]]:
    result = run_git(["diff", "-U0", f"{BASE}...HEAD", "--", "*.py"], root)
    if result.returncode != 0:
        return {}
    added: dict[str, set[int]] = {}
    path, line_number = "", 0
    for line in result.stdout.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
        elif line.startswith("@@"):
            hunk = re.search(r"\+(\d+)", line)
            line_number = int(hunk.group(1)) if hunk else 0
        elif line.startswith("+") and path:
            added.setdefault(path, set()).add(line_number)
            line_number += 1
    return {path: lines for path, lines in added.items() if not is_test_path(path)}


def get_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else ""


def is_untyped_dict(node: ast.AST) -> bool:
    if not isinstance(node, ast.Subscript) or get_name(node.value) not in DICT_NAMES:
        return False
    parts = node.slice.elts if isinstance(node.slice, ast.Tuple) else []
    return len(parts) == 2 and get_name(parts[0]) == "str" and get_name(parts[1]) == "Any"


def find_untyped_dict_lines(source: str) -> set[int]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    return {node.lineno for node in ast.walk(tree) if is_untyped_dict(node)}


def find_untyped_payloads(root: Path) -> list[str]:
    hits: list[str] = []
    for path, added_lines in sorted(get_added_lines(root).items()):
        shown = run_git(["show", f"HEAD:{path}"], root)
        if shown.returncode != 0:
            continue
        source_lines = shown.stdout.splitlines()
        for line_number in sorted(find_untyped_dict_lines(shown.stdout) & added_lines):
            source_line = source_lines[line_number - 1]
            if PAYLOAD_OK not in source_line:
                hits.append(f"{path}:{line_number}: {source_line.strip()}")
    return hits


def check_typed_payloads(command: str, cwd: Path) -> None:
    if not PUSH.search(command) or "--dry-run" in command or "--delete" in command:
        return
    top = run_git(["rev-parse", "--show-toplevel"], resolve_cwd(command, cwd))
    if top.returncode != 0:
        return
    hits = find_untyped_payloads(Path(top.stdout.strip()))
    if hits:
        block(
            "Blocked push: new code types data as dict[str, Any]. Known-shape data is a typed "
            "model (TypedDict, dataclass, pydantic). For a genuinely open payload, add "
            f"'# {PAYLOAD_OK} <reason>' on that line.\n\n" + "\n".join(hits)
        )


def main() -> None:
    payload = json.load(sys.stdin)
    command = payload.get("tool_input", {}).get("command", "")
    try:
        check_typed_payloads(command, Path(payload.get("cwd") or "."))
    except (subprocess.TimeoutExpired, OSError) as error:
        print(f"typed-payloads: skipped ({error}); push allowed, check by hand.", file=sys.stderr)


if __name__ == "__main__":
    main()
