from __future__ import annotations

import ast
import io
import re
import subprocess
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

PRAGMA = re.compile(
    r"#\s*(noqa\b|type:\s*ignore|pragma:|pyright:|ruff:|fmt:|mypy:|open-payload: ok)"
)
DOCSTRING_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
GENERATED_DIR = "migrations"


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    kind: str


def find_comment_lines(source: str) -> list[int]:
    lines: list[int] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        is_shebang = token.start == (1, 0) and token.string.startswith("#!")
        if not is_shebang and not PRAGMA.match(token.string):
            lines.append(token.start[0])
    return lines


def is_docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def find_docstring_lines(source: str) -> list[int]:
    return [
        node.body[0].lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, DOCSTRING_OWNERS) and node.body and is_docstring(node.body[0])
    ]


def find_violations(path: str, source: str) -> list[Violation]:
    comments = [Violation(path, line, "comment") for line in find_comment_lines(source)]
    docstrings = [Violation(path, line, "docstring") for line in find_docstring_lines(source)]
    return sorted(comments + docstrings, key=lambda violation: violation.line)


def get_python_files(root: Path) -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "*.py"], check=True, cwd=root, capture_output=True, text=True
    )
    return [path for path in listed.stdout.split() if GENERATED_DIR not in Path(path).parts]


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    violations: list[Violation] = []
    for path in get_python_files(root):
        violations += find_violations(path, (root / path).read_text())
    for violation in violations:
        print(f"{violation.path}:{violation.line}: {violation.kind} not allowed")
    if violations:
        print(
            "No comments or docstrings in code (CLAUDE.md). Say it with names and types; "
            "tool pragmas (noqa, type: ignore) are allowed."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
