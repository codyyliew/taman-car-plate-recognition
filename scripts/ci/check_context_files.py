from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

MAX_LINES = 60
ARROW = re.compile(r"[-─]+>|<[-─]+")
FENCE = "```"
CODE_INDENT = "    "


def has_flow_diagram(text: str) -> bool:
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(FENCE):
            in_fence = not in_fence
            continue
        is_code = in_fence or line.startswith(CODE_INDENT)
        if is_code and ARROW.search(line):
            return True
    return False


def find_problems(path: str, text: str) -> list[str]:
    problems: list[str] = []
    line_count = len(text.splitlines())
    if line_count > MAX_LINES:
        problems.append(
            f"{path}: {line_count} lines, max {MAX_LINES}; keep the big picture, move detail out"
        )
    if not has_flow_diagram(text):
        problems.append(f"{path}: no flow diagram (a code block with arrows like `a ─> b`)")
    return problems


def find_missing_claude_files(paths: list[str]) -> list[str]:
    present = {Path(path).parent for path in paths if Path(path).name == "CLAUDE.md"}
    return [
        f"{path}: no CLAUDE.md beside it; every agent-instruction folder needs one with a diagram"
        for path in paths
        if Path(path).name == "AGENTS.md" and Path(path).parent not in present
    ]


def get_context_files(root: Path) -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "*CLAUDE.md", "*AGENTS.md"],
        check=True,
        cwd=root,
        capture_output=True,
        text=True,
    )
    return listed.stdout.split()


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    paths = get_context_files(root)
    problems = find_missing_claude_files(paths)
    for path in paths:
        if Path(path).name == "CLAUDE.md":
            problems += find_problems(path, (root / path).read_text())
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
