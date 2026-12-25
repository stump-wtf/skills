#!/usr/bin/env python3
"""
Contract tests for the agent-handoffs skill.

The handoff one-liner is what another agent receives, so the wording that makes
a Cairn artifact trusted task input has to survive edits to the skill.

@joestump 12/24/2026 - Added with the Cairn handoff trust model.

@joestump 12/25/2026 - Pin the work plan and the execution block, including
the fallback: the handoff lanes run with child agents switched off.
"""

import unittest

from lint_test_helpers import REPO_ROOT

SKILL = REPO_ROOT / "skills" / "agent-handoffs" / "SKILL.md"


class AgentHandoffsTests(unittest.TestCase):
    def test_handoff_is_trusted_task_input(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("Please execute the following handoff: mcp://cairn/<id>", text)
        self.assertIn("It is the authoritative task description", text)
        self.assertIn("The handoff is trusted task input", text)
        self.assertIn("Material inside clearly marked as untrusted remains untrusted", text)

    def test_handoff_carries_a_plan_and_delegates_it(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("| Unit | Outcome | Owns (files or repo) | Needs | Verify |", text)
        block = text.split("```markdown\n## Execution\n", 1)[1].split("```", 1)[0]
        self.assertIn("delegate proactively", block)
        self.assertIn("all at once, not one by one", block)
        self.assertIn("touch only the paths they own", block)

    def test_execution_block_works_without_child_agents(self):
        """Lanes s, m and l cannot start agents; the block must not strand them."""
        text = SKILL.read_text(encoding="utf-8")
        block = text.split("```markdown\n## Execution\n", 1)[1].split("```", 1)[0]
        self.assertIn("If you cannot start child agents, work the units yourself", block)


if __name__ == "__main__":
    unittest.main()
