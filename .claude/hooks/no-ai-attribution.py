#!/usr/bin/env python3

from __future__ import annotations

import itertools
import json
import re
import shlex
import sys
from pathlib import Path

AI_ATTRIBUTION = re.compile(
    r"co-authored-by:[^\n\"']*(claude|anthropic|copilot|cursor|codex|openai|gemini|devin)"
    r"|generated (with|by) \[?(claude|copilot|cursor|codex|chatgpt|gemini|devin)"
    r"|created (with|by) \[?(claude|copilot|cursor|codex|chatgpt|gemini|devin)"
    r"|noreply@anthropic\.com",
    re.IGNORECASE,
)
WRITES_TEXT = re.compile(
    r"\bgit\s+(commit|tag)\b|\bgh\s+(pr|issue)\s+(create|edit|comment|review)\b|\bgh\s+api\b"
)
FILE_FLAGS = ("-F", "--file", "--body-file")
OUTPUT_LIMIT = 4000


def block(reason: str) -> None:
    print(reason[-OUTPUT_LIMIT:], file=sys.stderr)
    sys.exit(2)


def read_flag_files(command: str, cwd: Path) -> str:
    try:
        tokens = shlex.split(command)
    except ValueError:
        return ""
    texts = []
    for flag, value in itertools.pairwise(tokens):
        if flag in FILE_FLAGS and value != "-":
            path = (cwd / value).expanduser()
            if path.is_file():
                texts.append(path.read_text(errors="ignore"))
    return "\n".join(texts)


def check_attribution(command: str, cwd: Path) -> None:
    if not WRITES_TEXT.search(command):
        return
    match = AI_ATTRIBUTION.search(command + "\n" + read_flag_files(command, cwd))
    if match:
        block(
            f"Blocked: AI attribution found ({match.group(0)!r}). Commits, PRs, issues and "
            "comments must not name an AI agent as author or co-author, or carry a "
            "'Generated with' footer. Remove it and retry."
        )


def main() -> None:
    payload = json.load(sys.stdin)
    command = payload.get("tool_input", {}).get("command", "")
    check_attribution(command, Path(payload.get("cwd") or "."))


if __name__ == "__main__":
    main()
