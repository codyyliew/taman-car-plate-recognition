from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TYPES = ("feat", "fix", "chore", "ci", "docs", "refactor", "test", "perf", "build", "style", "revert")
MAX_LENGTH = 72
TITLE_PATTERN = re.compile(rf"^({'|'.join(TYPES)})\(([a-z0-9][a-z0-9-]*)\)!?: \S.*$")
GIT_GENERATED_PREFIXES = ("Merge ", 'Revert "', "fixup! ", "squash! ", "amend! ")
EXAMPLE = "feat(plate-recognition): read plates from an RTSP stream"


def find_title_problems(title: str) -> list[str]:
    if title.startswith(GIT_GENERATED_PREFIXES):
        return []
    problems: list[str] = []
    if not TITLE_PATTERN.match(title):
        problems.append(
            f"'{title}' must be type(scope): description, type one of {', '.join(TYPES)}, "
            f"scope in lowercase-kebab, e.g. '{EXAMPLE}'"
        )
    if len(title) > MAX_LENGTH:
        problems.append(f"'{title}' is {len(title)} characters, max {MAX_LENGTH}")
    return problems


def read_first_line(message_path: Path) -> str:
    lines = [line for line in message_path.read_text().splitlines() if not line.startswith("#")]
    return lines[0].strip() if lines else ""


def main() -> None:
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--title")
    source.add_argument("--message-file", type=Path)
    arguments = parser.parse_args()
    title = arguments.title if arguments.title is not None else read_first_line(arguments.message_file)
    problems = find_title_problems(title)
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
