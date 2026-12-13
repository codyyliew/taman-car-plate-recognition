from __future__ import annotations

import unittest

from check_context_files import MAX_LINES, find_missing_claude_files, find_problems
from check_python_comments import find_violations

DIAGRAM = "# x\n\n    browser ─> api ─> db\n"


class PythonCommentsTest(unittest.TestCase):
    def test_flags_comment_and_docstrings(self) -> None:
        source = '"""Module."""\n\n\ndef run():\n    """Doc."""\n    return 1  # why\n'
        kinds = [(violation.line, violation.kind) for violation in find_violations("a.py", source)]
        self.assertEqual(kinds, [(1, "docstring"), (5, "docstring"), (6, "comment")])

    def test_allows_pragmas_shebang_and_hash_in_strings(self) -> None:
        source = (
            "#!/usr/bin/env python3\n"
            "import os  # noqa: F401\n"
            "value: int = 'x'  # type: ignore[assignment]\n"
            "rows: dict = {}  # open-payload: ok webhook\n"
            "text = '# not a comment'\n"
            "doc = '''# also a string'''\n"
        )
        self.assertEqual(find_violations("a.py", source), [])

    def test_shebang_only_counts_on_first_line(self) -> None:
        violations = find_violations("a.py", "x = 1\n#!/bin/sh\n")
        self.assertEqual([violation.line for violation in violations], [2])


class ContextFilesTest(unittest.TestCase):
    def test_accepts_indented_and_fenced_diagrams(self) -> None:
        fenced = "# x\n\n```\nbrowser --> api\n```\n"
        self.assertEqual(find_problems("CLAUDE.md", DIAGRAM), [])
        self.assertEqual(find_problems("CLAUDE.md", fenced), [])

    def test_rejects_arrows_in_prose_only(self) -> None:
        problems = find_problems("CLAUDE.md", "# x\n\nThe browser -> api path.\n")
        self.assertIn("no flow diagram", problems[0])

    def test_rejects_long_file(self) -> None:
        text = DIAGRAM + "line\n" * MAX_LINES
        self.assertIn("lines, max", find_problems("CLAUDE.md", text)[0])

    def test_agents_file_needs_sibling_claude_file(self) -> None:
        paths = ["AGENTS.md", "CLAUDE.md", "web/AGENTS.md", "api/CLAUDE.md"]
        problems = find_missing_claude_files(paths)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("web/AGENTS.md"))


if __name__ == "__main__":
    unittest.main()
